from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class MessageOut(BaseModel):
    id: str
    chat_jid: str
    sender_jid: str
    sender_name: Optional[str] = None
    from_me: bool = False
    message_type: str = "text"
    body: Optional[str] = None
    timestamp: datetime
    status: str = "sent"
    is_edited: bool = False
    is_deleted: bool = False
    is_forwarded: bool = False
    reply_to_id: Optional[str] = None
    reply_to_sender: Optional[str] = None
    reply_to_body: Optional[str] = None
    reactions: Dict[str, List[str]] = Field(default_factory=dict)
    media_id: Optional[str] = None
    media_mime: Optional[str] = None
    media_filename: Optional[str] = None
    media_size: Optional[int] = None
    media_url: Optional[str] = None


class SendMessageRequest(BaseModel):
    chat_jid: str
    body: str = Field(..., min_length=1, max_length=65536)
    reply_to_id: Optional[str] = None


class EditMessageRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=65536)


class ReactMessageRequest(BaseModel):
    emoji: str = Field(default="", max_length=16)


class ForwardMessageRequest(BaseModel):
    target_chat_jids: List[str] = Field(..., min_length=1)
