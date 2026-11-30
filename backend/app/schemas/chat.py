from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class ChatOut(BaseModel):
    jid: str
    name: str
    is_group: bool = False
    avatar_url: Optional[str] = None
    last_message_id: Optional[str] = None
    last_message_preview: Optional[str] = None
    last_message_at: Optional[datetime] = None
    unread_count: int = 0
    is_pinned: bool = False
    is_archived: bool = False
    is_muted: bool = False
    is_favorite: bool = False
    ai_takeover: bool = False
    ai_persona: Optional[str] = None
    group_topic: Optional[str] = None
    participant_count: int = 0

    model_config = {"from_attributes": True}


class ChatUpdateRequest(BaseModel):
    is_pinned: Optional[bool] = None
    is_archived: Optional[bool] = None
    is_muted: Optional[bool] = None
    is_favorite: Optional[bool] = None
    ai_takeover: Optional[bool] = None
    ai_persona: Optional[str] = None


class GroupParticipantOut(BaseModel):
    jid: str
    phone: Optional[str] = None
    name: Optional[str] = None
    is_admin: bool = False
    is_super_admin: bool = False


class GroupInfoOut(BaseModel):
    jid: str
    name: str
    topic: Optional[str] = None
    owner_jid: Optional[str] = None
    participant_count: int = 0
    participants: List[GroupParticipantOut] = []
    invite_link: Optional[str] = None
