import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.core.security import sanitize_filename
from backend.app.database.models import MediaFile, Message
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.message import MessageOut
from backend.app.services.chat_service import ChatService
from backend.app.services.message_service import message_to_out

ALLOWED_PREFIXES = ("image/", "video/", "audio/", "application/", "text/")


def classify_media_type(mime_type: str, is_voice: bool = False) -> str:
    if is_voice:
        return "voice"
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("video/"):
        return "video"
    if mime_type.startswith("audio/"):
        return "audio"
    return "document"


class MediaService:
    @staticmethod
    async def save_and_send_upload(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        chat_jid: str,
        upload: UploadFile,
        caption: str = "",
        is_voice: bool = False,
    ) -> MessageOut:
        settings = get_settings()
        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

        content = await upload.read()
        if len(content) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file.")
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_MB} MB limit.",
            )

        mime_type = upload.content_type or "application/octet-stream"
        if not mime_type.startswith(ALLOWED_PREFIXES):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported file type.")

        safe_name = sanitize_filename(upload.filename or "upload.bin")
        media_id = uuid.uuid4().hex
        rel_name = f"{media_id}_{safe_name}"
        dest_path: Path = settings.media_path / rel_name
        dest_path.write_bytes(content)

        media_type = classify_media_type(mime_type, is_voice=is_voice)

        resp = await adapter.send_media(
            chat_jid=chat_jid,
            file_path=str(dest_path),
            media_type=media_type,
            mime_type=mime_type,
            filename=safe_name,
            caption=caption,
        )
        msg_id = resp["id"]
        ts = resp.get("timestamp") or datetime.now(timezone.utc)

        media_record = MediaFile(
            id=media_id,
            message_id=msg_id,
            chat_jid=chat_jid,
            media_type=media_type,
            mime_type=mime_type,
            filename=safe_name,
            file_size=len(content),
            storage_path=rel_name,
            downloaded=True,
        )
        db.add(media_record)

        status_info = adapter.get_status()
        my_jid = (status_info.device.jid if status_info.device else None) or "me"
        chat = await ChatService.upsert_chat(db, jid=chat_jid)

        msg = Message(
            id=msg_id,
            chat_jid=chat_jid,
            sender_jid=my_jid,
            sender_name=status_info.device.push_name if status_info.device else "Me",
            from_me=True,
            message_type=media_type,
            body=caption or safe_name,
            timestamp=ts,
            status="sent",
            media_id=media_id,
            media_mime=mime_type,
            media_filename=safe_name,
            media_size=len(content),
            media_url=f"/api/media/files/{media_id}",
        )
        db.add(msg)

        chat.last_message_id = msg_id
        chat.last_message_preview = caption or f"[{media_type.capitalize()}] {safe_name}"
        chat.last_message_at = ts
        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)

    @staticmethod
    async def list_chat_media(
        db: AsyncSession,
        chat_jid: str,
        media_type: Optional[str] = None,
    ) -> List[dict]:
        stmt = select(MediaFile).where(MediaFile.chat_jid == chat_jid)
        if media_type:
            stmt = stmt.where(MediaFile.media_type == media_type)
        stmt = stmt.order_by(desc(MediaFile.created_at))
        result = await db.execute(stmt)
        files = result.scalars().all()
        return [
            {
                "id": f.id,
                "message_id": f.message_id,
                "media_type": f.media_type,
                "mime_type": f.mime_type,
                "filename": f.filename,
                "file_size": f.file_size,
                "url": f"/api/media/files/{f.id}",
                "created_at": f.created_at,
            }
            for f in files
        ]
