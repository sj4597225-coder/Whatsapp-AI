import json
from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import asc, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database.models import Chat, Message
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.integrations.whatsapp.events import (
    IncomingMessageEvent,
    MessageReactionEvent,
    MessageRevokeEvent,
    MessageStatusEvent,
)
from backend.app.schemas.message import MessageOut
from backend.app.services.chat_service import ChatService


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_reactions(raw: Optional[str]) -> Dict[str, List[str]]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def message_to_out(msg: Message) -> MessageOut:
    return MessageOut(
        id=msg.id,
        chat_jid=msg.chat_jid,
        sender_jid=msg.sender_jid,
        sender_name=msg.sender_name,
        from_me=msg.from_me,
        message_type=msg.message_type,
        body=msg.body,
        timestamp=msg.timestamp,
        status=msg.status,
        is_edited=msg.is_edited,
        is_deleted=msg.is_deleted,
        is_forwarded=msg.is_forwarded,
        reply_to_id=msg.reply_to_id,
        reply_to_sender=msg.reply_to_sender,
        reply_to_body=msg.reply_to_body,
        reactions=_parse_reactions(msg.reactions_json),
        media_id=msg.media_id,
        media_mime=msg.media_mime,
        media_filename=msg.media_filename,
        media_size=msg.media_size,
        media_url=msg.media_url,
    )


class MessageService:
    @staticmethod
    async def list_messages(
        db: AsyncSession,
        chat_jid: str,
        limit: int = 80,
        search: Optional[str] = None,
    ) -> List[MessageOut]:
        stmt = select(Message).where(Message.chat_jid == chat_jid)
        if search:
            stmt = stmt.where(Message.body.ilike(f"%{search.strip()}%"))
        stmt = stmt.order_by(desc(Message.timestamp)).limit(limit)
        result = await db.execute(stmt)
        rows = list(reversed(result.scalars().all()))
        return [message_to_out(m) for m in rows]

    @staticmethod
    async def record_incoming_event(db: AsyncSession, ev: IncomingMessageEvent) -> MessageOut:
        chat = await ChatService.upsert_chat(
            db,
            jid=ev.chat_jid,
            name=ev.chat_name or (ev.sender_name if not ev.from_me and not ev.is_group else None),
            is_group=ev.is_group,
        )

        existing = await db.get(Message, ev.id)
        if existing is not None:
            if ev.is_edited and ev.body is not None:
                existing.body = ev.body
                existing.is_edited = True
                await db.commit()
                await db.refresh(existing)
            return message_to_out(existing)

        msg = Message(
            id=ev.id,
            chat_jid=ev.chat_jid,
            sender_jid=ev.sender_jid,
            sender_name=ev.sender_name,
            from_me=ev.from_me,
            message_type=ev.message_type,
            body=ev.body,
            timestamp=ev.timestamp,
            status="sent" if ev.from_me else "delivered",
            is_edited=ev.is_edited,
            is_forwarded=ev.is_forwarded,
            reply_to_id=ev.reply_to_id,
            reply_to_sender=ev.reply_to_sender,
            reply_to_body=ev.reply_to_body,
            media_mime=ev.media_mime,
            media_filename=ev.media_filename,
            media_size=ev.media_size,
        )
        db.add(msg)

        preview = ev.body or f"[{ev.message_type.capitalize()}]"
        ev_ts = _as_utc(ev.timestamp)
        last_ts = _as_utc(chat.last_message_at)
        if last_ts is None or (ev_ts is not None and ev_ts >= last_ts):
            chat.last_message_id = ev.id
            chat.last_message_preview = preview[:160]
            chat.last_message_at = ev_ts
        if not ev.from_me:
            chat.unread_count = (chat.unread_count or 0) + 1

        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)

    @staticmethod
    async def send_text(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        chat_jid: str,
        body: str,
        reply_to_id: Optional[str] = None,
    ) -> MessageOut:
        # Send via real WhatsApp adapter first — never fabricate sent state on failure
        resp = await adapter.send_text(chat_jid=chat_jid, body=body, reply_to_id=reply_to_id)
        msg_id = resp["id"]
        ts = resp.get("timestamp") or datetime.now(timezone.utc)

        reply_sender = None
        reply_body = None
        if reply_to_id:
            quoted = await db.get(Message, reply_to_id)
            if quoted:
                reply_sender = quoted.sender_name or quoted.sender_jid
                reply_body = quoted.body or f"[{quoted.message_type}]"

        status_info = adapter.get_status()
        my_jid = (status_info.device.jid if status_info.device else None) or "me"

        chat = await ChatService.upsert_chat(db, jid=chat_jid)
        existing = await db.get(Message, msg_id)
        if existing is None:
            msg = Message(
                id=msg_id,
                chat_jid=chat_jid,
                sender_jid=my_jid,
                sender_name=status_info.device.push_name if status_info.device else "Me",
                from_me=True,
                message_type="text",
                body=body,
                timestamp=ts,
                status="sent",
                reply_to_id=reply_to_id,
                reply_to_sender=reply_sender,
                reply_to_body=reply_body,
            )
            db.add(msg)
        else:
            msg = existing

        chat.last_message_id = msg_id
        chat.last_message_preview = body[:160]
        chat.last_message_at = ts
        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)

    @staticmethod
    async def edit_message(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        message_id: str,
        new_body: str,
    ) -> Optional[MessageOut]:
        msg = await db.get(Message, message_id)
        if msg is None:
            return None
        await adapter.edit_message(msg.chat_jid, msg.id, new_body)
        msg.body = new_body
        msg.is_edited = True
        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)

    @staticmethod
    async def delete_message(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        message_id: str,
    ) -> Optional[MessageOut]:
        msg = await db.get(Message, message_id)
        if msg is None:
            return None
        await adapter.delete_message(msg.chat_jid, msg.id)
        msg.is_deleted = True
        msg.body = "This message was deleted"
        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)

    @staticmethod
    async def react_message(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        message_id: str,
        emoji: str,
    ) -> Optional[MessageOut]:
        msg = await db.get(Message, message_id)
        if msg is None:
            return None
        await adapter.react_message(msg.chat_jid, msg.id, emoji)
        status_info = adapter.get_status()
        my_jid = (status_info.device.jid if status_info.device else None) or "me"
        reactions = _parse_reactions(msg.reactions_json)
        # Remove previous reaction from me
        for k in list(reactions.keys()):
            if my_jid in reactions[k]:
                reactions[k] = [u for u in reactions[k] if u != my_jid]
                if not reactions[k]:
                    del reactions[k]
        if emoji:
            reactions.setdefault(emoji, []).append(my_jid)
        msg.reactions_json = json.dumps(reactions)
        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)

    @staticmethod
    async def forward_message(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        message_id: str,
        target_chat_jids: List[str],
    ) -> List[MessageOut]:
        orig = await db.get(Message, message_id)
        if orig is None:
            return []
        forwarded: List[MessageOut] = []
        for target_jid in target_chat_jids:
            if orig.body:
                sent = await MessageService.send_text(db, adapter, target_jid, orig.body)
                db_msg = await db.get(Message, sent.id)
                if db_msg:
                    db_msg.is_forwarded = True
                    await db.commit()
                    await db.refresh(db_msg)
                    sent = message_to_out(db_msg)
                forwarded.append(sent)
        return forwarded

    @staticmethod
    async def apply_receipt(db: AsyncSession, ev: MessageStatusEvent) -> List[str]:
        updated_ids: List[str] = []
        for mid in ev.message_ids:
            msg = await db.get(Message, mid)
            if msg:
                if msg.status == "read" and ev.status == "delivered":
                    continue
                msg.status = ev.status
                updated_ids.append(mid)
        if updated_ids:
            await db.commit()
        return updated_ids

    @staticmethod
    async def apply_reaction(db: AsyncSession, ev: MessageReactionEvent) -> Optional[MessageOut]:
        msg = await db.get(Message, ev.message_id)
        if not msg:
            return None
        reactions = _parse_reactions(msg.reactions_json)
        for k in list(reactions.keys()):
            if ev.sender_jid in reactions[k]:
                reactions[k] = [u for u in reactions[k] if u != ev.sender_jid]
                if not reactions[k]:
                    del reactions[k]
        if ev.emoji:
            reactions.setdefault(ev.emoji, []).append(ev.sender_jid)
        msg.reactions_json = json.dumps(reactions)
        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)

    @staticmethod
    async def apply_revoke(db: AsyncSession, ev: MessageRevokeEvent) -> Optional[MessageOut]:
        msg = await db.get(Message, ev.message_id)
        if not msg:
            return None
        msg.is_deleted = True
        msg.body = "This message was deleted"
        await db.commit()
        await db.refresh(msg)
        return message_to_out(msg)
