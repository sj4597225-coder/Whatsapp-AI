from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.app.schemas.connection import ConnectionState, DeviceInfo


@dataclass
class ConnectionEvent:
    state: ConnectionState
    qr_data_url: Optional[str] = None
    qr_expires_at: Optional[datetime] = None
    device: Optional[DeviceInfo] = None
    error_message: Optional[str] = None


@dataclass
class IncomingMessageEvent:
    id: str
    chat_jid: str
    sender_jid: str
    sender_name: Optional[str] = None
    from_me: bool = False
    message_type: str = "text"
    body: Optional[str] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_group: bool = False
    chat_name: Optional[str] = None
    reply_to_id: Optional[str] = None
    reply_to_sender: Optional[str] = None
    reply_to_body: Optional[str] = None
    is_forwarded: bool = False
    is_edited: bool = False
    media_mime: Optional[str] = None
    media_filename: Optional[str] = None
    media_size: Optional[int] = None
    raw_message: Any = None


@dataclass
class MessageStatusEvent:
    message_ids: List[str]
    chat_jid: str
    status: str  # delivered, read


@dataclass
class MessageReactionEvent:
    message_id: str
    chat_jid: str
    sender_jid: str
    emoji: str


@dataclass
class MessageRevokeEvent:
    message_id: str
    chat_jid: str


@dataclass
class ChatPresenceEvent:
    chat_jid: str
    sender_jid: str
    state: str  # composing, paused, recording
