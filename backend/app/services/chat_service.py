from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database.models import Chat
from backend.app.schemas.chat import ChatOut, ChatUpdateRequest


class ChatService:
    @staticmethod
    async def list_chats(
        db: AsyncSession,
        filter_type: str = "all",
        search: Optional[str] = None,
    ) -> List[ChatOut]:
        stmt = select(Chat)

        if filter_type == "archived":
            stmt = stmt.where(Chat.is_archived.is_(True))
        else:
            stmt = stmt.where(Chat.is_archived.is_(False))
            if filter_type == "unread":
                stmt = stmt.where(Chat.unread_count > 0)
            elif filter_type == "favorites":
                stmt = stmt.where(Chat.is_favorite.is_(True))
            elif filter_type == "groups":
                stmt = stmt.where(Chat.is_group.is_(True))

        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Chat.name.ilike(pattern),
                    Chat.jid.ilike(pattern),
                    Chat.last_message_preview.ilike(pattern),
                )
            )

        stmt = stmt.order_by(desc(Chat.is_pinned), desc(Chat.last_message_at), Chat.name)
        result = await db.execute(stmt)
        chats = result.scalars().all()
        return [ChatOut.model_validate(c) for c in chats]

    @staticmethod
    async def get_chat(db: AsyncSession, chat_jid: str) -> Optional[ChatOut]:
        chat = await db.get(Chat, chat_jid)
        return ChatOut.model_validate(chat) if chat else None

    @staticmethod
    async def upsert_chat(
        db: AsyncSession,
        jid: str,
        name: Optional[str] = None,
        is_group: Optional[bool] = None,
        unread_count: Optional[int] = None,
        is_archived: Optional[bool] = None,
        is_pinned: Optional[bool] = None,
        group_topic: Optional[str] = None,
        participant_count: Optional[int] = None,
        avatar_url: Optional[str] = None,
        last_message_at: Optional[datetime] = None,
    ) -> Chat:
        chat = await db.get(Chat, jid)
        if chat is None:
            display_name = name or (jid.split("@")[0] if "@" in jid else jid)
            chat = Chat(
                jid=jid,
                name=display_name,
                is_group=bool(is_group) if is_group is not None else jid.endswith("@g.us"),
            )
            db.add(chat)

        if name and (not chat.name or chat.name == chat.jid.split("@")[0]):
            chat.name = name
        if is_group is not None:
            chat.is_group = is_group
        if unread_count is not None:
            chat.unread_count = max(0, unread_count)
        if is_archived is not None:
            chat.is_archived = is_archived
        if is_pinned is not None:
            chat.is_pinned = is_pinned
        if group_topic is not None:
            chat.group_topic = group_topic
        if participant_count is not None:
            chat.participant_count = participant_count
        if avatar_url:
            chat.avatar_url = avatar_url
        if last_message_at and chat.last_message_at is None:
            chat.last_message_at = last_message_at

        chat.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(chat)
        return chat

    @staticmethod
    async def update_chat_flags(
        db: AsyncSession,
        chat_jid: str,
        payload: ChatUpdateRequest,
    ) -> Optional[ChatOut]:
        chat = await db.get(Chat, chat_jid)
        if chat is None:
            return None
        if payload.is_pinned is not None:
            chat.is_pinned = payload.is_pinned
        if payload.is_archived is not None:
            chat.is_archived = payload.is_archived
        if payload.is_muted is not None:
            chat.is_muted = payload.is_muted
        if payload.is_favorite is not None:
            chat.is_favorite = payload.is_favorite
        if payload.ai_takeover is not None:
            chat.ai_takeover = payload.ai_takeover
        if payload.ai_persona is not None:
            chat.ai_persona = payload.ai_persona
        chat.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(chat)
        return ChatOut.model_validate(chat)

    @staticmethod
    async def reset_unread(db: AsyncSession, chat_jid: str) -> None:
        chat = await db.get(Chat, chat_jid)
        if chat and chat.unread_count > 0:
            chat.unread_count = 0
            await db.commit()
