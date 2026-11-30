import asyncio
import json
import logging
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import websockets

from backend.app.integrations.whatsapp.adapter import EventCallback, WhatsAppAdapter
from backend.app.integrations.whatsapp.capabilities import CAPABILITIES
from backend.app.integrations.whatsapp.events import (
    ConnectionEvent,
    IncomingMessageEvent,
    MessageReactionEvent,
    MessageRevokeEvent,
    MessageStatusEvent,
)
from backend.app.schemas.chat import GroupInfoOut, GroupParticipantOut
from backend.app.schemas.connection import (
    ConnectionState,
    ConnectionStatusResponse,
    DeviceInfo,
)
from backend.app.schemas.contact import ContactOut

logger = logging.getLogger("pulsewa.wwebjs")

PROJECT_ROOT = Path(__file__).resolve().parents[4]
BRIDGE_SCRIPT = PROJECT_ROOT / "bridge" / "server.js"


def _parse_dt(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str) and val:
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        except Exception:
            pass
    return datetime.now(timezone.utc)


class WWebJSWhatsAppAdapter(WhatsAppAdapter):
    """WhatsApp Web Chromium bridge adapter backed by whatsapp-web.js + LocalAuth."""

    def __init__(
        self,
        bridge_port: int = 8765,
        data_path: str = "./data/wwebjs_auth",
        headless: bool = True,
    ) -> None:
        self.bridge_port = bridge_port
        self.base_url = f"http://127.0.0.1:{bridge_port}"
        self.ws_url = f"ws://127.0.0.1:{bridge_port}/events"
        self.data_path = Path(data_path).resolve()
        self.data_path.mkdir(parents=True, exist_ok=True)
        self.headless = headless

        self._proc: Optional[subprocess.Popen] = None
        self._ws_task: Optional[asyncio.Task] = None
        self._callback: Optional[EventCallback] = None
        self._http = httpx.AsyncClient(base_url=self.base_url, timeout=30.0)

        self._state = ConnectionState.DISCONNECTED
        self._qr_data_url: Optional[str] = None
        self._device: Optional[DeviceInfo] = None
        self._error_message: Optional[str] = None
        self._stopping = False

    def set_event_callback(self, callback: EventCallback) -> None:
        self._callback = callback

    def has_saved_session(self) -> bool:
        return self.data_path.exists() and any(self.data_path.iterdir())

    def get_status(self) -> ConnectionStatusResponse:
        return ConnectionStatusResponse(
            state=self._state,
            qr_data_url=self._qr_data_url,
            device=self._device,
            error_message=self._error_message,
            has_saved_session=self.has_saved_session(),
            capabilities=CAPABILITIES,
        )

    async def _ensure_bridge_running(self) -> None:
        try:
            r = await self._http.get("/status", timeout=1.5)
            if r.status_code == 200:
                return
        except Exception:
            pass

        env = os.environ.copy()
        env["BRIDGE_PORT"] = str(self.bridge_port)
        env["WWEBJS_DATA_PATH"] = str(self.data_path)
        env["WWEBJS_HEADLESS"] = "true" if self.headless else "false"

        logger.info("Starting PulseWA Chromium Bridge (%s)...", BRIDGE_SCRIPT)
        self._proc = subprocess.Popen(
            ["node", str(BRIDGE_SCRIPT)],
            cwd=str(BRIDGE_SCRIPT.parent),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        for _ in range(30):
            await asyncio.sleep(0.3)
            try:
                r = await self._http.get("/status", timeout=1.5)
                if r.status_code == 200:
                    return
            except Exception:
                continue
        raise RuntimeError("Chromium bridge failed to start on port %d" % self.bridge_port)

    async def _listen_events(self) -> None:
        while not self._stopping:
            try:
                async with websockets.connect(self.ws_url) as ws:
                    async for raw in ws:
                        msg = json.loads(raw)
                        await self._dispatch_bridge_event(msg.get("event", ""), msg.get("data"))
            except asyncio.CancelledError:
                break
            except Exception as exc:
                if not self._stopping:
                    logger.debug("Bridge WS reconnect in 2s: %s", exc)
                    await asyncio.sleep(2)

    async def _dispatch_bridge_event(self, event: str, data: Any) -> None:
        if not self._callback:
            return
        if event == "connection" and isinstance(data, dict):
            raw_state = data.get("state", "disconnected")
            try:
                self._state = ConnectionState(raw_state)
            except ValueError:
                self._state = ConnectionState.DISCONNECTED
            self._qr_data_url = data.get("qr_data_url")
            self._error_message = data.get("error_message")
            dev = data.get("device")
            self._device = DeviceInfo(**dev) if isinstance(dev, dict) else None
            await self._callback(
                "connection",
                ConnectionEvent(
                    state=self._state,
                    qr_data_url=self._qr_data_url,
                    device=self._device,
                    error_message=self._error_message,
                ),
            )
        elif event == "chats_snapshot" and isinstance(data, list):
            await self._callback("chats_snapshot", data)
        elif event == "contacts_snapshot" and isinstance(data, list):
            await self._callback("contacts_snapshot", data)
        elif event == "avatars_batch" and isinstance(data, list):
            await self._callback("avatars_batch", data)
        elif event == "sync_completed":
            await self._callback("sync_completed", data or {"ok": True})
        elif event == "message" and isinstance(data, dict):
            await self._callback("message", self._to_incoming_event(data))
        elif event == "receipt" and isinstance(data, dict):
            await self._callback(
                "receipt",
                MessageStatusEvent(
                    message_ids=data.get("message_ids", []),
                    chat_jid=data.get("chat_jid", ""),
                    status=data.get("status", "delivered"),
                ),
            )
        elif event == "reaction" and isinstance(data, dict):
            await self._callback(
                "reaction",
                MessageReactionEvent(
                    message_id=data.get("message_id", ""),
                    chat_jid=data.get("chat_jid", ""),
                    sender_jid=data.get("sender_jid", ""),
                    emoji=data.get("emoji", ""),
                ),
            )
        elif event == "revoke" and isinstance(data, dict):
            await self._callback(
                "revoke",
                MessageRevokeEvent(
                    message_id=data.get("message_id", ""),
                    chat_jid=data.get("chat_jid", ""),
                ),
            )

    def _to_incoming_event(self, data: dict) -> IncomingMessageEvent:
        chat_jid = data.get("chat_jid", "")
        return IncomingMessageEvent(
            id=data.get("id", ""),
            chat_jid=chat_jid,
            sender_jid=data.get("sender_jid", chat_jid),
            sender_name=data.get("sender_name"),
            from_me=bool(data.get("from_me", False)),
            message_type=data.get("message_type", "text"),
            body=data.get("body", ""),
            timestamp=_parse_dt(data.get("timestamp")),
            is_group=chat_jid.endswith("@g.us"),
            reply_to_id=data.get("reply_to_id"),
            reply_to_body=data.get("reply_to_body"),
            is_forwarded=bool(data.get("is_forwarded", False)),
            is_edited=bool(data.get("is_edited", False)),
            media_mime=data.get("media_mime"),
            media_filename=data.get("media_filename"),
            media_size=data.get("media_size"),
        )

    async def start(self) -> None:
        self._stopping = False
        await self._ensure_bridge_running()
        if not self._ws_task or self._ws_task.done():
            self._ws_task = asyncio.create_task(self._listen_events())
        await self._http.post("/connect")

    async def stop(self) -> None:
        self._stopping = True
        try:
            await self._http.post("/disconnect", timeout=3.0)
        except Exception:
            pass
        if self._ws_task and not self._ws_task.done():
            self._ws_task.cancel()
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=4)
            except Exception:
                self._proc.kill()
            self._proc = None
        self._state = ConnectionState.DISCONNECTED

    async def refresh_qr(self) -> None:
        await self._ensure_bridge_running()
        await self._http.post("/refresh-qr")

    async def logout(self) -> None:
        try:
            await self._http.post("/logout", timeout=5.0)
        except Exception:
            pass
        self._state = ConnectionState.DISCONNECTED
        self._device = None

    async def fetch_chats(self, full: bool = True) -> List[Dict[str, Any]]:
        r = await self._http.get("/chats", params={"full": "true" if full else "false"}, timeout=60.0)
        r.raise_for_status()
        return r.json()

    async def fetch_chat_messages(self, chat_jid: str, limit: int = 80) -> List[Dict[str, Any]]:
        r = await self._http.get(f"/chats/{chat_jid}/messages", params={"limit": limit}, timeout=30.0)
        r.raise_for_status()
        return r.json()

    async def send_text(self, chat_jid: str, body: str, reply_to_id: Optional[str] = None) -> Dict[str, Any]:
        r = await self._http.post(
            "/messages/send",
            json={"chat_jid": chat_jid, "body": body, "reply_to_id": reply_to_id},
        )
        r.raise_for_status()
        data = r.json()
        return {"id": data["id"], "timestamp": _parse_dt(data.get("timestamp"))}

    async def edit_message(self, chat_jid: str, message_id: str, new_body: str) -> bool:
        r = await self._http.post(
            "/messages/edit",
            json={"chat_jid": chat_jid, "message_id": message_id, "new_body": new_body},
        )
        r.raise_for_status()
        return True

    async def delete_message(self, chat_jid: str, message_id: str) -> bool:
        r = await self._http.post(
            "/messages/delete",
            json={"chat_jid": chat_jid, "message_id": message_id},
        )
        r.raise_for_status()
        return True

    async def react_message(self, chat_jid: str, message_id: str, emoji: str) -> bool:
        r = await self._http.post(
            "/messages/react",
            json={"chat_jid": chat_jid, "message_id": message_id, "emoji": emoji},
        )
        r.raise_for_status()
        return True

    async def send_media(
        self,
        chat_jid: str,
        file_path: str,
        media_type: str,
        mime_type: str,
        filename: str,
        caption: str = "",
    ) -> Dict[str, Any]:
        r = await self._http.post(
            "/messages/send-media",
            json={
                "chat_jid": chat_jid,
                "file_path": file_path,
                "media_type": media_type,
                "mime_type": mime_type,
                "filename": filename,
                "caption": caption,
            },
            timeout=60.0,
        )
        r.raise_for_status()
        data = r.json()
        return {"id": data["id"], "timestamp": _parse_dt(data.get("timestamp"))}

    async def download_media(self, raw_message: Any, dest_path: str) -> Optional[str]:
        return None

    async def download_message_media(self, chat_jid: str, message_id: str, dest_dir: str) -> Optional[Dict[str, Any]]:
        import base64
        import mimetypes
        import uuid

        r = await self._http.get(f"/media/{chat_jid}/{message_id}", timeout=60.0)
        if r.status_code != 200:
            return None
        payload = r.json()
        mime = payload.get("mimetype") or "application/octet-stream"
        ext = mimetypes.guess_extension(mime.split(";")[0].strip()) or ".bin"
        filename = payload.get("filename") or f"{uuid.uuid4().hex[:10]}{ext}"
        raw_bytes = base64.b64decode(payload["data_base64"])
        rel_name = f"{uuid.uuid4().hex}_{filename}"
        dest_path = Path(dest_dir) / rel_name
        dest_path.write_bytes(raw_bytes)
        return {
            "mime_type": mime,
            "filename": filename,
            "file_size": len(raw_bytes),
            "storage_path": rel_name,
        }

    async def mark_read(self, chat_jid: str, message_ids: List[str], sender_jid: Optional[str] = None) -> None:
        try:
            await self._http.post("/messages/read", json={"chat_jid": chat_jid})
        except Exception:
            pass

    async def send_typing(self, chat_jid: str, is_typing: bool = True) -> None:
        try:
            await self._http.post("/messages/typing", json={"chat_jid": chat_jid, "is_typing": is_typing})
        except Exception:
            pass

    async def fetch_contacts(self) -> List[ContactOut]:
        r = await self._http.get("/contacts", timeout=30.0)
        r.raise_for_status()
        return [ContactOut(**c) for c in r.json()]

    async def fetch_joined_groups(self) -> List[GroupInfoOut]:
        chats = await self.fetch_chats()
        return [
            GroupInfoOut(
                jid=c["jid"],
                name=c["name"],
                topic=c.get("group_topic"),
                participant_count=c.get("participant_count", 0),
            )
            for c in chats
            if c.get("is_group")
        ]

    async def get_group_info(self, group_jid: str) -> Optional[GroupInfoOut]:
        r = await self._http.get(f"/groups/{group_jid}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        data = r.json()
        return GroupInfoOut(
            jid=data["jid"],
            name=data["name"],
            topic=data.get("topic"),
            owner_jid=data.get("owner_jid"),
            participant_count=data.get("participant_count", 0),
            participants=[GroupParticipantOut(**p) for p in data.get("participants", [])],
        )

    async def get_profile_picture_url(self, jid: str) -> Optional[str]:
        try:
            r = await self._http.get(f"/avatar/{jid}")
            return r.json().get("avatar_url")
        except Exception:
            return None

    async def update_blocklist(self, jid: str, block: bool) -> bool:
        try:
            r = await self._http.post("/contacts/block", json={"jid": jid, "block": block}, timeout=15.0)
            r.raise_for_status()
            return True
        except httpx.TimeoutException as exc:
            raise RuntimeError("WhatsApp Web timed out while updating blocklist.") from exc
        except httpx.HTTPStatusError as exc:
            detail = exc.response.json().get("detail", str(exc)) if exc.response else str(exc)
            raise RuntimeError(detail) from exc

    async def get_privacy_settings(self) -> Dict[str, Any]:
        return {"note": "Manage privacy settings in WhatsApp mobile app or Settings."}

    async def update_profile_name(self, name: str) -> bool:
        r = await self._http.post("/profile", json={"push_name": name})
        r.raise_for_status()
        return True

    async def update_status_message(self, status_text: str) -> bool:
        r = await self._http.post("/profile", json={"status_message": status_text})
        r.raise_for_status()
        return True
