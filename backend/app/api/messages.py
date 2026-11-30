from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_adapter, get_ws_manager
from backend.app.core.security import verify_app_token
from backend.app.database.connection import get_db
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.message import (
    EditMessageRequest,
    ForwardMessageRequest,
    MessageOut,
    ReactMessageRequest,
    SendMessageRequest,
)
from backend.app.services.message_service import MessageService
from backend.app.services.ws_manager import WebSocketManager

router = APIRouter(
    prefix="/api/messages",
    tags=["messages"],
    dependencies=[Depends(verify_app_token)],
)


@router.get("/{chat_jid}", response_model=List[MessageOut])
async def list_messages(
    chat_jid: str,
    limit: int = Query(default=80, ge=1, le=500),
    search: Optional[str] = Query(default=None),
    refresh: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    msgs = await MessageService.list_messages(db, chat_jid=chat_jid, limit=limit, search=search)
    if not search and (refresh or len(msgs) < 5):
        try:
            remote_msgs = await adapter.fetch_chat_messages(chat_jid, limit=limit)
            if remote_msgs:
                from backend.app.integrations.whatsapp.wwebjs_adapter import _parse_dt
                from backend.app.integrations.whatsapp.events import IncomingMessageEvent

                for rm in remote_msgs:
                    ev = IncomingMessageEvent(
                        id=rm.get("id", ""),
                        chat_jid=chat_jid,
                        sender_jid=rm.get("sender_jid", chat_jid),
                        sender_name=rm.get("sender_name"),
                        from_me=bool(rm.get("from_me", False)),
                        message_type=rm.get("message_type", "text"),
                        body=rm.get("body", ""),
                        timestamp=_parse_dt(rm.get("timestamp")),
                        is_group=chat_jid.endswith("@g.us"),
                        reply_to_id=rm.get("reply_to_id"),
                        reply_to_body=rm.get("reply_to_body"),
                        is_forwarded=bool(rm.get("is_forwarded", False)),
                        media_mime=rm.get("media_mime"),
                        media_filename=rm.get("media_filename"),
                        media_size=rm.get("media_size"),
                    )
                    if ev.id:
                        await MessageService.record_incoming_event(db, ev)
                msgs = await MessageService.list_messages(db, chat_jid=chat_jid, limit=limit, search=search)
        except Exception:
            pass
    return msgs


@router.post("/send", response_model=MessageOut)
async def send_message(
    payload: SendMessageRequest,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    try:
        msg = await MessageService.send_text(
            db=db,
            adapter=adapter,
            chat_jid=payload.chat_jid,
            body=payload.body,
            reply_to_id=payload.reply_to_id,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Failed to send message: {exc}")

    await ws.broadcast("message", msg.model_dump(mode="json"))
    return msg


@router.post("/{message_id}/edit", response_model=MessageOut)
async def edit_message(
    message_id: str,
    payload: EditMessageRequest,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    try:
        updated = await MessageService.edit_message(db, adapter, message_id, payload.body)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    await ws.broadcast("message", updated.model_dump(mode="json"))
    return updated


@router.post("/{message_id}/delete", response_model=MessageOut)
async def delete_message(
    message_id: str,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    try:
        updated = await MessageService.delete_message(db, adapter, message_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    await ws.broadcast("message", updated.model_dump(mode="json"))
    return updated


@router.post("/{message_id}/react", response_model=MessageOut)
async def react_message(
    message_id: str,
    payload: ReactMessageRequest,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    try:
        updated = await MessageService.react_message(db, adapter, message_id, payload.emoji)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    await ws.broadcast("message", updated.model_dump(mode="json"))
    return updated


@router.post("/{message_id}/forward", response_model=List[MessageOut])
async def forward_message(
    message_id: str,
    payload: ForwardMessageRequest,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    try:
        forwarded = await MessageService.forward_message(
            db, adapter, message_id, payload.target_chat_jids
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    for msg in forwarded:
        await ws.broadcast("message", msg.model_dump(mode="json"))
    return forwarded


@router.post("/typing/{chat_jid}")
async def send_typing(
    chat_jid: str,
    is_typing: bool = Query(default=True),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    await adapter.send_typing(chat_jid, is_typing=is_typing)
    return {"ok": True}
