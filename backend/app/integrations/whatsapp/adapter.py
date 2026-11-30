from abc import ABC, abstractmethod
from typing import Any, Callable, Coroutine, Dict, List, Optional

from backend.app.schemas.chat import GroupInfoOut
from backend.app.schemas.connection import ConnectionStatusResponse
from backend.app.schemas.contact import ContactOut


EventCallback = Callable[[str, Any], Coroutine[Any, Any, None]]


class WhatsAppAdapter(ABC):
    """Abstract WhatsApp integration adapter so the app never couples to a specific library."""

    @abstractmethod
    def set_event_callback(self, callback: EventCallback) -> None:
        ...

    @abstractmethod
    async def start(self) -> None:
        ...

    @abstractmethod
    async def stop(self) -> None:
        ...

    @abstractmethod
    async def refresh_qr(self) -> None:
        ...

    @abstractmethod
    async def logout(self) -> None:
        ...

    @abstractmethod
    def get_status(self) -> ConnectionStatusResponse:
        ...

    @abstractmethod
    async def send_text(
        self,
        chat_jid: str,
        body: str,
        reply_to_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def edit_message(self, chat_jid: str, message_id: str, new_body: str) -> bool:
        ...

    @abstractmethod
    async def delete_message(self, chat_jid: str, message_id: str) -> bool:
        ...

    @abstractmethod
    async def react_message(self, chat_jid: str, message_id: str, emoji: str) -> bool:
        ...

    @abstractmethod
    async def send_media(
        self,
        chat_jid: str,
        file_path: str,
        media_type: str,
        mime_type: str,
        filename: str,
        caption: str = "",
    ) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def download_media(self, raw_message: Any, dest_path: str) -> Optional[str]:
        ...

    @abstractmethod
    async def mark_read(self, chat_jid: str, message_ids: List[str], sender_jid: Optional[str] = None) -> None:
        ...

    @abstractmethod
    async def send_typing(self, chat_jid: str, is_typing: bool = True) -> None:
        ...

    @abstractmethod
    async def fetch_contacts(self) -> List[ContactOut]:
        ...

    @abstractmethod
    async def fetch_joined_groups(self) -> List[GroupInfoOut]:
        ...

    @abstractmethod
    async def get_group_info(self, group_jid: str) -> Optional[GroupInfoOut]:
        ...

    @abstractmethod
    async def get_profile_picture_url(self, jid: str) -> Optional[str]:
        ...

    @abstractmethod
    async def update_blocklist(self, jid: str, block: bool) -> bool:
        ...

    @abstractmethod
    async def get_privacy_settings(self) -> Dict[str, Any]:
        ...

    @abstractmethod
    async def update_profile_name(self, name: str) -> bool:
        ...

    @abstractmethod
    async def update_status_message(self, status_text: str) -> bool:
        ...

    async def fetch_chats(self) -> List[Dict[str, Any]]:
        """Optional: pull full chat list on demand (supported by Chromium bridge)."""
        return []

    async def fetch_chat_messages(self, chat_jid: str, limit: int = 80) -> List[Dict[str, Any]]:
        """Optional: pull message history for a specific chat on demand."""
        return []

    async def download_message_media(self, chat_jid: str, message_id: str, dest_dir: str) -> Optional[Dict[str, Any]]:
        """Optional: download media for a specific message_id into dest_dir."""
        return None
