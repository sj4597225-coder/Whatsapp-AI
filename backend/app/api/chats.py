from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_adapter, get_ws_manager
from backend.app.core.security import verify_app_token
from backend.app.database.connection import get_db
from backend.app.database.models import Message
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.chat import ChatOut, ChatUpdateRequest
from backend.app.services.chat_service import ChatService
from backend.app.services.ws_manager import WebSocketManager

router = APIRouter(
    prefix="/api/chats",
    tags=["chats"],
    dependencies=[Depends(verify_app_token)],
)


@router.get("", response_model=List[ChatOut])
async def list_chats(
    filter: str = Query(default="all"),
    search: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    return await ChatService.list_chats(db, filter_type=filter, search=search)


@router.post("/sync", response_model=List[ChatOut])
async def sync_chats(
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    try:
        items = await adapter.fetch_chats()
        for item in items:
            from datetime import datetime
            ts_val = item.get("last_message_at")
            parsed_ts = None
            if isinstance(ts_val, str) and ts_val:
                try:
                    parsed_ts = datetime.fromisoformat(ts_val.replace("Z", "+00:00"))
                except Exception:
                    parsed_ts = None
            chat = await ChatService.upsert_chat(
                db,
                jid=item["jid"],
                name=item.get("name"),
                is_group=item.get("is_group"),
                unread_count=item.get("unread_count"),
                is_archived=item.get("is_archived"),
                is_pinned=item.get("is_pinned"),
                group_topic=item.get("group_topic"),
                participant_count=item.get("participant_count"),
                last_message_at=parsed_ts,
            )
            if item.get("last_message_preview") and not chat.last_message_preview:
                chat.last_message_preview = str(item["last_message_preview"])[:160]
                await db.commit()
    except Exception:
        pass
    return await ChatService.list_chats(db)


@router.get("/{chat_jid}", response_model=ChatOut)
async def get_chat(chat_jid: str, db: AsyncSession = Depends(get_db)):
    chat = await ChatService.get_chat(db, chat_jid)
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    return chat


@router.patch("/{chat_jid}", response_model=ChatOut)
async def update_chat(
    chat_jid: str,
    payload: ChatUpdateRequest,
    db: AsyncSession = Depends(get_db),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    updated = await ChatService.update_chat_flags(db, chat_jid, payload)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    await ws.broadcast("chat_updated", updated.model_dump(mode="json"))
    return updated


@router.post("/{chat_jid}/read")
async def mark_chat_read(
    chat_jid: str,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    stmt = (
        select(Message.id, Message.sender_jid)
        .where(Message.chat_jid == chat_jid, Message.from_me.is_(False))
        .order_by(Message.timestamp.desc())
        .limit(20)
    )
    rows = (await db.execute(stmt)).all()
    if rows:
        msg_ids = [r[0] for r in rows]
        sender = rows[0][1]
        await adapter.mark_read(chat_jid, msg_ids, sender_jid=sender)
    await ChatService.reset_unread(db, chat_jid)
    chat = await ChatService.get_chat(db, chat_jid)
    if chat:
        await ws.broadcast("chat_updated", chat.model_dump(mode="json"))
    return {"ok": True}
