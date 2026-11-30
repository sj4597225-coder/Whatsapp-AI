import io
import os
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database.connection import close_db
from backend.app.integrations.whatsapp.adapter import EventCallback, WhatsAppAdapter
from backend.app.integrations.whatsapp.capabilities import CAPABILITIES
from backend.app.integrations.whatsapp.events import (
    ConnectionEvent,
    IncomingMessageEvent,
    MessageStatusEvent,
)
from backend.app.main import create_app
from backend.app.schemas.chat import GroupInfoOut, GroupParticipantOut
from backend.app.schemas.connection import (
    ConnectionState,
    ConnectionStatusResponse,
    DeviceInfo,
)
from backend.app.schemas.contact import ContactOut


class MockTestWhatsAppAdapter(WhatsAppAdapter):
    """Test-only mock adapter used strictly for automated pytest verification."""

    def __init__(self) -> None:
        self._callback: Optional[EventCallback] = None
        self._state = ConnectionState.DISCONNECTED
        self._qr: Optional[str] = None
        self._device: Optional[DeviceInfo] = None
        self._seq = 0
        self.blocked: set[str] = set()

    def set_event_callback(self, callback: EventCallback) -> None:
        self._callback = callback

    async def start(self) -> None:
        self._state = ConnectionState.WAITING_FOR_QR
        self._qr = "data:image/png;base64,TESTQR"
        if self._callback:
            await self._callback(
                "connection",
                ConnectionEvent(state=self._state, qr_data_url=self._qr),
            )

    async def simulate_scan_connected(self) -> None:
        self._state = ConnectionState.CONNECTED
        self._qr = None
        self._device = DeviceInfo(
            jid="15550001111@s.whatsapp.net",
            phone="15550001111",
            push_name="Test Owner",
            platform="WhatsApp Multi-Device",
            device_name="PulseWA Test",
        )
        if self._callback:
            await self._callback(
                "connection",
                ConnectionEvent(state=self._state, device=self._device),
            )

    async def stop(self) -> None:
        self._state = ConnectionState.DISCONNECTED
        self._qr = None
        if self._callback:
            await self._callback("connection", ConnectionEvent(state=self._state))

    async def refresh_qr(self) -> None:
        await self.start()

    async def logout(self) -> None:
        self._device = None
        await self.stop()

    def get_status(self) -> ConnectionStatusResponse:
        return ConnectionStatusResponse(
            state=self._state,
            qr_data_url=self._qr,
            device=self._device,
            has_saved_session=self._device is not None,
            capabilities=CAPABILITIES,
        )

    async def send_text(
        self,
        chat_jid: str,
        body: str,
        reply_to_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if self._state != ConnectionState.CONNECTED:
            raise RuntimeError("WhatsApp is not connected.")
        self._seq += 1
        return {"id": f"OUT_{self._seq}", "timestamp": datetime.now(timezone.utc)}

    async def edit_message(self, chat_jid: str, message_id: str, new_body: str) -> bool:
        if self._state != ConnectionState.CONNECTED:
            raise RuntimeError("WhatsApp is not connected.")
        return True

    async def delete_message(self, chat_jid: str, message_id: str) -> bool:
        if self._state != ConnectionState.CONNECTED:
            raise RuntimeError("WhatsApp is not connected.")
        return True

    async def react_message(self, chat_jid: str, message_id: str, emoji: str) -> bool:
        if self._state != ConnectionState.CONNECTED:
            raise RuntimeError("WhatsApp is not connected.")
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
        if self._state != ConnectionState.CONNECTED:
            raise RuntimeError("WhatsApp is not connected.")
        self._seq += 1
        return {"id": f"MEDIA_{self._seq}", "timestamp": datetime.now(timezone.utc)}

    async def download_media(self, raw_message: Any, dest_path: str) -> Optional[str]:
        return None

    async def mark_read(self, chat_jid: str, message_ids: List[str], sender_jid: Optional[str] = None) -> None:
        return None

    async def send_typing(self, chat_jid: str, is_typing: bool = True) -> None:
        return None

    async def fetch_contacts(self) -> List[ContactOut]:
        return [
            ContactOut(
                jid="15551234567@s.whatsapp.net",
                phone="15551234567",
                name="Alice Example",
                push_name="Alice",
            )
        ]

    async def fetch_joined_groups(self) -> List[GroupInfoOut]:
        return [
            GroupInfoOut(
                jid="1203630001@g.us",
                name="Engineering Team",
                topic="Architecture & Releases",
                participant_count=2,
                participants=[
                    GroupParticipantOut(jid="15550001111@s.whatsapp.net", phone="15550001111", is_admin=True),
                    GroupParticipantOut(jid="15551234567@s.whatsapp.net", phone="15551234567"),
                ],
            )
        ]

    async def get_group_info(self, group_jid: str) -> Optional[GroupInfoOut]:
        groups = await self.fetch_joined_groups()
        return next((g for g in groups if g.jid == group_jid), None)

    async def get_profile_picture_url(self, jid: str) -> Optional[str]:
        return None

    async def update_blocklist(self, jid: str, block: bool) -> bool:
        if block:
            self.blocked.add(jid)
        else:
            self.blocked.discard(jid)
        return True

    async def get_privacy_settings(self) -> Dict[str, Any]:
        return {"last_seen": "contacts", "read_receipts": "all"}

    async def update_profile_name(self, name: str) -> bool:
        return True

    async def update_status_message(self, status_text: str) -> bool:
        return True


@pytest.fixture
def client_and_adapter(tmp_path):
    db_file = tmp_path / "test_app.db"
    media_dir = tmp_path / "media"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["MEDIA_DIR"] = str(media_dir)
    os.environ["WA_SESSION_DB"] = str(tmp_path / "wa_sess.db")
    get_settings.cache_clear()

    adapter = MockTestWhatsAppAdapter()
    app = create_app(adapter_override=adapter)
    with TestClient(app) as client:
        yield client, adapter

    import asyncio
    asyncio.run(close_db())
    get_settings.cache_clear()


def test_qr_connection_and_logout_flow(client_and_adapter):
    client, adapter = client_and_adapter

    res = client.get("/api/connection/status")
    assert res.status_code == 200
    assert res.json()["state"] == "disconnected"

    # Trigger QR generation
    res = client.post("/api/connection/connect")
    assert res.status_code == 200
    assert res.json()["state"] == "waiting_for_qr"
    assert res.json()["qr_data_url"].startswith("data:image/png;base64,")

    # Refresh QR
    res = client.post("/api/connection/refresh-qr")
    assert res.status_code == 200
    assert res.json()["state"] == "waiting_for_qr"

    # Logout clears state
    res = client.post("/api/connection/logout")
    assert res.status_code == 200
    assert res.json()["state"] == "disconnected"


def test_send_error_when_disconnected(client_and_adapter):
    client, _ = client_and_adapter
    res = client.post(
        "/api/messages/send",
        json={"chat_jid": "15551234567@s.whatsapp.net", "body": "Hello"},
    )
    assert res.status_code == 503


@pytest.mark.asyncio
async def test_messaging_media_contacts_groups_and_ws(client_and_adapter):
    client, adapter = client_and_adapter

    # Connect WebSocket and simulate QR scan
    with client.websocket_connect("/ws") as ws:
        initial = ws.receive_json()
        assert initial["event"] == "connection"

        await adapter.simulate_scan_connected()
        conn_evt = ws.receive_json()
        assert conn_evt["event"] == "connection"
        assert conn_evt["data"]["state"] == "connected"

        # Send a text message
        send_res = client.post(
            "/api/messages/send",
            json={"chat_jid": "15551234567@s.whatsapp.net", "body": "Hello Alice!"},
        )
        assert send_res.status_code == 200
        sent = send_res.json()
        assert sent["body"] == "Hello Alice!"
        assert sent["from_me"] is True

        # Reply, edit, react, forward, delete
        reply_res = client.post(
            "/api/messages/send",
            json={
                "chat_jid": "15551234567@s.whatsapp.net",
                "body": "Follow up",
                "reply_to_id": sent["id"],
            },
        )
        assert reply_res.status_code == 200
        assert reply_res.json()["reply_to_id"] == sent["id"]

        edit_res = client.post(f"/api/messages/{sent['id']}/edit", json={"body": "Hello Alice (edited)!"})
        assert edit_res.status_code == 200
        assert edit_res.json()["is_edited"] is True

        react_res = client.post(f"/api/messages/{sent['id']}/react", json={"emoji": "👍"})
        assert react_res.status_code == 200
        assert "👍" in react_res.json()["reactions"]

        fwd_res = client.post(
            f"/api/messages/{sent['id']}/forward",
            json={"target_chat_jids": ["1203630001@g.us"]},
        )
        assert fwd_res.status_code == 200
        assert len(fwd_res.json()) == 1

        del_res = client.post(f"/api/messages/{sent['id']}/delete")
        assert del_res.status_code == 200
        assert del_res.json()["is_deleted"] is True

    # Incoming message event & duplicate protection
    await adapter._callback(
        "message",
        IncomingMessageEvent(
            id="IN_1",
            chat_jid="15551234567@s.whatsapp.net",
            sender_jid="15551234567@s.whatsapp.net",
            sender_name="Alice",
            from_me=False,
            body="Real incoming message",
        ),
    )
    # Duplicate delivery of same ID should not duplicate rows
    await adapter._callback(
        "message",
        IncomingMessageEvent(
            id="IN_1",
            chat_jid="15551234567@s.whatsapp.net",
            sender_jid="15551234567@s.whatsapp.net",
            sender_name="Alice",
            from_me=False,
            body="Real incoming message",
        ),
    )

    msgs_res = client.get("/api/messages/15551234567@s.whatsapp.net?search=Real")
    assert msgs_res.status_code == 200
    assert len(msgs_res.json()) == 1

    # Receipt update
    await adapter._callback(
        "receipt",
        MessageStatusEvent(
            message_ids=[sent["id"]],
            chat_jid="15551234567@s.whatsapp.net",
            status="read",
        ),
    )

    # Media upload & download
    upload_res = client.post(
        "/api/media/upload",
        data={"chat_jid": "15551234567@s.whatsapp.net", "caption": "Sample doc", "is_voice": "false"},
        files={"file": ("notes.txt", io.BytesIO(b"hello media"), "text/plain")},
    )
    assert upload_res.status_code == 200
    media_url = upload_res.json()["media_url"]
    dl_res = client.get(media_url)
    assert dl_res.status_code == 200
    assert dl_res.content == b"hello media"

    # Empty file rejected
    empty_res = client.post(
        "/api/media/upload",
        data={"chat_jid": "15551234567@s.whatsapp.net"},
        files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
    )
    assert empty_res.status_code == 400

    # Contacts, groups & chat flags
    contacts_res = client.get("/api/contacts?search=Alice")
    assert contacts_res.status_code == 200
    assert len(contacts_res.json()) == 1

    block_res = client.post("/api/contacts/15551234567@s.whatsapp.net/block", json={"block": True})
    assert block_res.status_code == 200
    assert block_res.json()["is_blocked"] is True

    group_res = client.get("/api/groups/1203630001@g.us")
    assert group_res.status_code == 200
    assert group_res.json()["name"] == "Engineering Team"

    pin_res = client.patch(
        "/api/chats/15551234567@s.whatsapp.net",
        json={"is_pinned": True, "is_favorite": True},
    )
    assert pin_res.status_code == 200
    assert pin_res.json()["is_pinned"] is True


@pytest.mark.asyncio
async def test_per_chat_ai_takeover_only_replies_to_enabled_chat(client_and_adapter, monkeypatch):
    client, adapter = client_and_adapter
    await adapter.simulate_scan_connected()

    from backend.app.services.ai_service import AIService

    async def fake_generate_reply(history, chat_name, persona=None):
        return f"AI reply to {history[-1].body}"

    monkeypatch.setattr(AIService, "generate_reply", staticmethod(fake_generate_reply))

    # Create two chats by sending initial messages
    client.post("/api/messages/send", json={"chat_jid": "111@s.whatsapp.net", "body": "Hi 111"})
    client.post("/api/messages/send", json={"chat_jid": "222@s.whatsapp.net", "body": "Hi 222"})

    # Enable AI takeover ONLY on 111@s.whatsapp.net
    res = client.patch("/api/chats/111@s.whatsapp.net", json={"ai_takeover": True})
    assert res.status_code == 200
    assert res.json()["ai_takeover"] is True

    # Incoming message on 111 -> should trigger AI reply
    await adapter._callback(
        "message",
        IncomingMessageEvent(
            id="AI_IN_1",
            chat_jid="111@s.whatsapp.net",
            sender_jid="111@s.whatsapp.net",
            sender_name="User 111",
            from_me=False,
            body="Hey, are you free?",
        ),
    )
    import asyncio
    msgs_111 = []
    for _ in range(20):
        await asyncio.sleep(0.05)
        msgs_111 = client.get("/api/messages/111@s.whatsapp.net").json()
        if any(m["from_me"] and m["body"] == "AI reply to Hey, are you free?" for m in msgs_111):
            break
    assert any(m["from_me"] and m["body"] == "AI reply to Hey, are you free?" for m in msgs_111)

    # Incoming message on 222 (ai_takeover=False) -> should NOT trigger AI reply
    await adapter._callback(
        "message",
        IncomingMessageEvent(
            id="AI_IN_2",
            chat_jid="222@s.whatsapp.net",
            sender_jid="222@s.whatsapp.net",
            sender_name="User 222",
            from_me=False,
            body="Hello 222?",
        ),
    )
    msgs_222 = client.get("/api/messages/222@s.whatsapp.net").json()
    assert not any(m["body"].startswith("AI reply to") for m in msgs_222)

    # Verify mood switching (roast & flood) + periodic catchphrase prompt
    roast_res = client.patch("/api/chats/111@s.whatsapp.net", json={"ai_takeover": True, "ai_persona": "roast"})
    assert roast_res.status_code == 200
    assert roast_res.json()["ai_persona"] == "roast"

    flood_res = client.patch("/api/chats/111@s.whatsapp.net", json={"ai_takeover": True, "ai_persona": "flood"})
    assert flood_res.status_code == 200
    assert flood_res.json()["ai_persona"] == "flood"

    prompt_roast = AIService._build_system_prompt("User 111", "roast", include_catchphrase=True)
    assert "RELATIONSHIP ROAST MODE" in prompt_roast
    assert "Shiromani Akali Dal" in prompt_roast

    prompt_flood = AIService._build_system_prompt("User 111", "flood", include_catchphrase=False)
    assert "PYAAR / FLOOD MODE" in prompt_flood
    assert "Shiromani Akali Dal" not in prompt_flood


@pytest.mark.asyncio
async def test_automation_maker_and_trigger(client_and_adapter):
    client, adapter = client_and_adapter
    await adapter.simulate_scan_connected()

    # Create a custom send_message automation
    create_res = client.post(
        "/api/automations",
        json={
            "name": "Morning Ping",
            "icon": "⚡",
            "color": "#10b981",
            "action_type": "send_message",
            "target_jids": ["15551234567@s.whatsapp.net"],
            "payload": {"message": "Good morning from Automation!"},
        },
    )
    assert create_res.status_code == 201
    auto = create_res.json()
    assert auto["name"] == "Morning Ping"

    # Trigger it
    trig_res = client.post(f"/api/automations/{auto['id']}/trigger")
    assert trig_res.status_code == 200
    assert trig_res.json()["messages_sent"] == 1

    # Verify message was actually sent and persisted
    msgs = client.get("/api/messages/15551234567@s.whatsapp.net").json()
    assert any(m["body"] == "Good morning from Automation!" for m in msgs)

    # Verify run_count incremented
    listed = client.get("/api/automations").json()
    assert listed[0]["run_count"] == 1

    # Delete automation
    del_res = client.delete(f"/api/automations/{auto['id']}")
    assert del_res.status_code == 200
    assert client.get("/api/automations").json() == []
