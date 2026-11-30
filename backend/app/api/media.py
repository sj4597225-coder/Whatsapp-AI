from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_adapter, get_ws_manager
from backend.app.core.config import get_settings
from backend.app.core.security import safe_resolve_media_path, verify_app_token
from backend.app.database.connection import get_db
from backend.app.database.models import MediaFile
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.message import MessageOut
from backend.app.services.media_service import MediaService, classify_media_type
from backend.app.services.message_service import message_to_out
from backend.app.services.ws_manager import WebSocketManager
from backend.app.database.models import Message
import uuid

router = APIRouter(
    prefix="/api/media",
    tags=["media"],
    dependencies=[Depends(verify_app_token)],
)


@router.post("/upload", response_model=MessageOut)
async def upload_and_send_media(
    chat_jid: str = Form(...),
    caption: str = Form(default=""),
    is_voice: bool = Form(default=False),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    try:
        msg = await MediaService.save_and_send_upload(
            db=db,
            adapter=adapter,
            chat_jid=chat_jid,
            upload=file,
            caption=caption,
            is_voice=is_voice,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    await ws.broadcast("message", msg.model_dump(mode="json"))
    return msg


@router.get("/chat/{chat_jid}")
async def list_chat_media(
    chat_jid: str,
    media_type: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    return await MediaService.list_chat_media(db, chat_jid=chat_jid, media_type=media_type)


@router.get("/files/{media_id}")
async def download_media_file(
    media_id: str,
    db: AsyncSession = Depends(get_db),
):
    record = await db.get(MediaFile, media_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")
    settings = get_settings()
    target = safe_resolve_media_path(settings.media_path, record.storage_path)
    if not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing on disk")
    return FileResponse(
        path=str(target),
        media_type=record.mime_type,
        filename=record.filename,
    )


@router.post("/download/{message_id}", response_model=MessageOut)
async def download_message_media(
    message_id: str,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    msg = await db.get(Message, message_id)
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    if msg.media_url:
        return message_to_out(msg)

    settings = get_settings()
    info = await adapter.download_message_media(msg.chat_jid, msg.id, str(settings.media_path))
    if not info:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media unavailable for download")

    media_id = uuid.uuid4().hex
    media_type = classify_media_type(info["mime_type"], is_voice=(msg.message_type == "voice"))
    record = MediaFile(
        id=media_id,
        message_id=msg.id,
        chat_jid=msg.chat_jid,
        media_type=media_type,
        mime_type=info["mime_type"],
        filename=info["filename"],
        file_size=info["file_size"],
        storage_path=info["storage_path"],
        downloaded=True,
    )
    db.add(record)

    msg.media_id = media_id
    msg.media_mime = info["mime_type"]
    msg.media_filename = info["filename"]
    msg.media_size = info["file_size"]
    msg.media_url = f"/api/media/files/{media_id}"
    await db.commit()
    await db.refresh(msg)
    return message_to_out(msg)
