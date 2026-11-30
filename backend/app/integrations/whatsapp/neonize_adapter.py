import asyncio
import base64
import io
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import qrcode
from neonize.aioze.client import NewAClient
from neonize.events import (
    ChatPresenceEv,
    ClientOutdatedEv,
    ConnectFailureEv,
    ConnectedEv,
    DisconnectedEv,
    HistorySyncEv,
    KeepAliveRestoredEv,
    KeepAliveTimeoutEv,
    LoggedOutEv,
    MessageEv,
    PairStatusEv,
    ReceiptEv,
    StreamReplacedEv,
    TemporaryBanEv,
)
from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message as WAMessage
from neonize.utils.enum import (
    BlocklistAction,
    ChatPresence,
    ChatPresenceMedia,
    Presence,
    ReceiptType,
)
from neonize.utils.jid import JID, JIDToNonAD, Jid2String, build_jid

from backend.app.integrations.whatsapp.adapter import EventCallback, WhatsAppAdapter
from backend.app.integrations.whatsapp.capabilities import CAPABILITIES
from backend.app.integrations.whatsapp.events import (
    ChatPresenceEvent,
    ConnectionEvent,
    IncomingMessageEvent,
    MessageReactionEvent,
    MessageRevokeEvent,
    MessageStatusEvent,
)
from backend.app.integrations.whatsapp.session import SessionManager
from backend.app.schemas.chat import GroupInfoOut, GroupParticipantOut
from backend.app.schemas.connection import (
    ConnectionState,
    ConnectionStatusResponse,
    DeviceInfo,
)
from backend.app.schemas.contact import ContactOut

logger = logging.getLogger("pulsewa.neonize")


def parse_jid_str(jid_str: str) -> JID:
    """Parse a JID string such as '1234567890@s.whatsapp.net' or '12345@g.us' into a neonize JID."""
    clean = (jid_str or "").strip()
    if "@" in clean:
        user, server = clean.split("@", 1)
        if ":" in user:
            user = user.split(":", 1)[0]
        return build_jid(user, server)
    return build_jid(clean, "s.whatsapp.net")


def format_jid(jid_obj: Any) -> str:
    if jid_obj is None:
        return ""
    try:
        non_ad = JIDToNonAD(jid_obj)
        return Jid2String(non_ad)
    except Exception:
        return str(jid_obj)


def generate_qr_data_url(qr_bytes: bytes) -> str:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(qr_bytes.decode("utf-8", errors="ignore"))
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0b141a", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


class NeonizeWhatsAppAdapter(WhatsAppAdapter):
    """Real WhatsApp Multi-Device adapter backed by neonize (whatsmeow)."""

    def __init__(self, session_db_path: str, device_name: str = "PulseWA Desktop"):
        self.session_manager = SessionManager(session_db_path)
        self.session_db_path = str(self.session_manager.session_path)
        self.device_name = device_name

        self._client: Optional[NewAClient] = None
        self._connect_task: Optional[asyncio.Task] = None
        self._qr_expiry_task: Optional[asyncio.Task] = None
        self._reconnect_task: Optional[asyncio.Task] = None
        self._callback: Optional[EventCallback] = None

        self._state: ConnectionState = ConnectionState.DISCONNECTED
        self._qr_data_url: Optional[str] = None
        self._qr_expires_at: Optional[datetime] = None
        self._device: Optional[DeviceInfo] = None
        self._error_message: Optional[str] = None
        self._manual_stop: bool = False
        self._reconnect_attempt: int = 0

    def set_event_callback(self, callback: EventCallback) -> None:
        self._callback = callback

    async def _emit(self, event_type: str, payload: Any) -> None:
        if self._callback:
            try:
                await self._callback(event_type, payload)
            except Exception as exc:
                logger.exception("Event callback error for %s: %s", event_type, exc)

    async def _set_state(
        self,
        state: ConnectionState,
        qr_data_url: Optional[str] = None,
        qr_expires_at: Optional[datetime] = None,
        device: Optional[DeviceInfo] = None,
        error_message: Optional[str] = None,
    ) -> None:
        self._state = state
        if state != ConnectionState.WAITING_FOR_QR:
            self._qr_data_url = None
            self._qr_expires_at = None
        else:
            self._qr_data_url = qr_data_url
            self._qr_expires_at = qr_expires_at

        if device is not None:
            self._device = device
        if state in (ConnectionState.DISCONNECTED, ConnectionState.AUTH_FAILED):
            if state == ConnectionState.DISCONNECTED:
                self._device = None
        self._error_message = error_message

        await self._emit(
            "connection",
            ConnectionEvent(
                state=self._state,
                qr_data_url=self._qr_data_url,
                qr_expires_at=self._qr_expires_at,
                device=self._device,
                error_message=self._error_message,
            ),
        )

    def get_status(self) -> ConnectionStatusResponse:
        return ConnectionStatusResponse(
            state=self._state,
            qr_data_url=self._qr_data_url,
            qr_expires_at=self._qr_expires_at,
            device=self._device,
            error_message=self._error_message,
            has_saved_session=self.session_manager.has_saved_session(),
            capabilities=CAPABILITIES,
        )

    def _create_client(self) -> NewAClient:
        client = NewAClient(name=self.session_db_path)

        @client.event.qr
        async def on_qr(_: NewAClient, data: bytes) -> None:
            try:
                data_url = generate_qr_data_url(data)
                expires_at = datetime.now(timezone.utc) + timedelta(seconds=20)
                await self._set_state(
                    ConnectionState.WAITING_FOR_QR,
                    qr_data_url=data_url,
                    qr_expires_at=expires_at,
                )
                self._schedule_qr_expiry(22)
            except Exception as exc:
                logger.exception("Failed to render QR code: %s", exc)

        @client.event(PairStatusEv)
        async def on_pair_status(_: NewAClient, ev: PairStatusEv) -> None:
            self._cancel_qr_expiry()
            await self._set_state(ConnectionState.AUTHENTICATING)

        @client.event(ConnectedEv)
        async def on_connected(c: NewAClient, _: ConnectedEv) -> None:
            self._cancel_qr_expiry()
            self._reconnect_attempt = 0
            device_info = await self._load_device_info(c)
            await self._set_state(ConnectionState.CONNECTED, device=device_info)
            logger.info("WhatsApp connected as %s", device_info.jid if device_info else "unknown")

        @client.event(DisconnectedEv)
        async def on_disconnected(_: NewAClient, __: DisconnectedEv) -> None:
            self._cancel_qr_expiry()
            if self._manual_stop:
                await self._set_state(ConnectionState.DISCONNECTED)
                return
            await self._set_state(
                ConnectionState.CONNECTION_LOST,
                error_message="Connection to WhatsApp lost.",
            )
            self._schedule_reconnect()

        @client.event(LoggedOutEv)
        async def on_logged_out(_: NewAClient, ev: LoggedOutEv) -> None:
            self._cancel_qr_expiry()
            self._manual_stop = True
            self.session_manager.clear_session()
            await self._set_state(
                ConnectionState.DISCONNECTED,
                error_message="Logged out from WhatsApp.",
            )

        @client.event(ConnectFailureEv)
        async def on_connect_failure(_: NewAClient, ev: ConnectFailureEv) -> None:
            self._cancel_qr_expiry()
            await self._set_state(
                ConnectionState.AUTH_FAILED,
                error_message=f"Connection failed: {getattr(ev, 'Reason', 'unknown')}",
            )

        @client.event(StreamReplacedEv)
        async def on_stream_replaced(_: NewAClient, __: StreamReplacedEv) -> None:
            self._manual_stop = True
            await self._set_state(
                ConnectionState.DISCONNECTED,
                error_message="Session stream replaced by another instance.",
            )

        @client.event(TemporaryBanEv)
        async def on_temp_ban(_: NewAClient, ev: TemporaryBanEv) -> None:
            self._manual_stop = True
            await self._set_state(
                ConnectionState.AUTH_FAILED,
                error_message=f"Temporary ban reported by WhatsApp: {ev}",
            )

        @client.event(ClientOutdatedEv)
        async def on_outdated(_: NewAClient, __: ClientOutdatedEv) -> None:
            await self._set_state(
                ConnectionState.AUTH_FAILED,
                error_message="WhatsApp client protocol version is outdated. Update neonize.",
            )

        @client.event(KeepAliveTimeoutEv)
        async def on_ka_timeout(_: NewAClient, __: KeepAliveTimeoutEv) -> None:
            if self._state == ConnectionState.CONNECTED:
                await self._set_state(
                    ConnectionState.CONNECTION_LOST,
                    error_message="Keep-alive timeout.",
                )

        @client.event(KeepAliveRestoredEv)
        async def on_ka_restored(c: NewAClient, __: KeepAliveRestoredEv) -> None:
            device_info = await self._load_device_info(c)
            await self._set_state(ConnectionState.CONNECTED, device=device_info)

        @client.event(MessageEv)
        async def on_message(_: NewAClient, ev: MessageEv) -> None:
            await self._handle_message_ev(ev)

        @client.event(HistorySyncEv)
        async def on_history_sync(_: NewAClient, ev: HistorySyncEv) -> None:
            await self._handle_history_sync(ev)

        @client.event(ReceiptEv)
        async def on_receipt(_: NewAClient, ev: ReceiptEv) -> None:
            await self._handle_receipt_ev(ev)

        @client.event(ChatPresenceEv)
        async def on_chat_presence(_: NewAClient, ev: ChatPresenceEv) -> None:
            await self._handle_presence_ev(ev)

        return client

    async def _load_device_info(self, client: NewAClient) -> Optional[DeviceInfo]:
        try:
            me = await client.get_me()
            jid_str = format_jid(getattr(me, "JID", None))
            phone = jid_str.split("@")[0] if "@" in jid_str else jid_str
            return DeviceInfo(
                jid=jid_str,
                phone=phone,
                push_name=getattr(me, "PushName", None) or None,
                platform="WhatsApp Multi-Device",
                device_name=self.device_name,
            )
        except Exception as exc:
            logger.debug("Could not load get_me info: %s", exc)
            return DeviceInfo(device_name=self.device_name, platform="WhatsApp Multi-Device")

    def _cancel_qr_expiry(self) -> None:
        if self._qr_expiry_task and not self._qr_expiry_task.done():
            self._qr_expiry_task.cancel()
            self._qr_expiry_task = None

    def _schedule_qr_expiry(self, seconds: int) -> None:
        self._cancel_qr_expiry()

        async def _expire() -> None:
            await asyncio.sleep(seconds)
            if self._state == ConnectionState.WAITING_FOR_QR:
                await self._set_state(
                    ConnectionState.QR_EXPIRED,
                    error_message="QR code expired. Click Refresh QR to generate a new one.",
                )

        self._qr_expiry_task = asyncio.create_task(_expire())

    def _schedule_reconnect(self) -> None:
        if self._reconnect_task and not self._reconnect_task.done():
            return

        async def _reconnect() -> None:
            self._reconnect_attempt += 1
            delay = min(30, 2 ** min(self._reconnect_attempt, 5))
            await self._set_state(
                ConnectionState.RECONNECTING,
                error_message=f"Reconnecting in {delay}s (attempt {self._reconnect_attempt})...",
            )
            await asyncio.sleep(delay)
            if not self._manual_stop and self._state in (
                ConnectionState.RECONNECTING,
                ConnectionState.CONNECTION_LOST,
            ):
                await self.start()

        self._reconnect_task = asyncio.create_task(_reconnect())

    async def start(self) -> None:
        if self._connect_task and not self._connect_task.done():
            return
        self._manual_stop = False
        await self._set_state(ConnectionState.INITIALIZING)
        self._client = self._create_client()

        async def _run_client() -> None:
            try:
                assert self._client is not None
                await self._client.connect()
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.exception("Neonize client connect error: %s", exc)
                if not self._manual_stop:
                    await self._set_state(
                        ConnectionState.AUTH_FAILED,
                        error_message=str(exc),
                    )

        self._connect_task = asyncio.create_task(_run_client())

    async def stop(self) -> None:
        self._manual_stop = True
        self._cancel_qr_expiry()
        if self._reconnect_task and not self._reconnect_task.done():
            self._reconnect_task.cancel()
        if self._client is not None:
            try:
                await self._client.disconnect()
            except Exception as exc:
                logger.debug("Disconnect error (ignored): %s", exc)
            try:
                await self._client.stop()
            except Exception:
                pass
        if self._connect_task and not self._connect_task.done():
            self._connect_task.cancel()
        self._client = None
        await self._set_state(ConnectionState.DISCONNECTED)

    async def refresh_qr(self) -> None:
        await self.stop()
        await asyncio.sleep(0.4)
        await self.start()

    async def logout(self) -> None:
        self._manual_stop = True
        self._cancel_qr_expiry()
        if self._client is not None:
            try:
                await self._client.logout()
            except Exception as exc:
                logger.warning("Logout error: %s", exc)
        await self.stop()
        self.session_manager.clear_session()
        await self._set_state(ConnectionState.DISCONNECTED)

    async def _handle_message_ev(self, ev: MessageEv) -> None:
        try:
            info = ev.Info
            src = info.MessageSource
            chat_jid = format_jid(src.Chat)
            sender_jid = format_jid(src.Sender)
            from_me = bool(getattr(src, "IsFromMe", False))
            is_group = bool(getattr(src, "IsGroup", False))
            msg_id = str(getattr(info, "ID", ""))
            push_name = getattr(info, "Pushname", None) or None
            ts_raw = getattr(info, "Timestamp", 0)
            ts = (
                datetime.fromtimestamp(ts_raw / 1000 if ts_raw > 1e12 else ts_raw, tz=timezone.utc)
                if ts_raw
                else datetime.now(timezone.utc)
            )

            msg = ev.Message
            # Handle reaction messages
            if msg.HasField("reactionMessage"):
                rx = msg.reactionMessage
                target_id = getattr(rx.key, "ID", "")
                emoji = getattr(rx, "text", "")
                await self._emit(
                    "reaction",
                    MessageReactionEvent(
                        message_id=target_id,
                        chat_jid=chat_jid,
                        sender_jid=sender_jid,
                        emoji=emoji,
                    ),
                )
                return

            # Handle protocol messages (revoke / edit)
            if msg.HasField("protocolMessage"):
                proto = msg.protocolMessage
                proto_type = getattr(proto, "type", None)
                # 0 = REVOKE, 14 = MESSAGE_EDIT
                if proto_type == 0:
                    target_id = getattr(proto.key, "ID", "")
                    await self._emit(
                        "revoke",
                        MessageRevokeEvent(message_id=target_id, chat_jid=chat_jid),
                    )
                    return
                if proto_type == 14 and proto.HasField("editedMessage"):
                    edited_body = self._extract_text(proto.editedMessage)
                    target_id = getattr(proto.key, "ID", "") or msg_id
                    await self._emit(
                        "message",
                        IncomingMessageEvent(
                            id=target_id,
                            chat_jid=chat_jid,
                            sender_jid=sender_jid,
                            sender_name=push_name,
                            from_me=from_me,
                            message_type="text",
                            body=edited_body,
                            timestamp=ts,
                            is_group=is_group,
                            is_edited=True,
                        ),
                    )
                    return

            parsed = self._parse_message_content(msg)
            await self._emit(
                "message",
                IncomingMessageEvent(
                    id=msg_id,
                    chat_jid=chat_jid,
                    sender_jid=sender_jid,
                    sender_name=push_name,
                    from_me=from_me,
                    message_type=parsed["type"],
                    body=parsed["body"],
                    timestamp=ts,
                    is_group=is_group,
                    reply_to_id=parsed.get("reply_to_id"),
                    reply_to_sender=parsed.get("reply_to_sender"),
                    reply_to_body=parsed.get("reply_to_body"),
                    is_forwarded=parsed.get("is_forwarded", False),
                    is_edited=bool(getattr(ev, "IsEdit", False)),
                    media_mime=parsed.get("media_mime"),
                    media_filename=parsed.get("media_filename"),
                    media_size=parsed.get("media_size"),
                    raw_message=msg,
                ),
            )
        except Exception as exc:
            logger.exception("Error parsing MessageEv: %s", exc)

    def _extract_text(self, msg: WAMessage) -> str:
        if msg.HasField("conversation"):
            return msg.conversation
        if msg.HasField("extendedTextMessage"):
            return msg.extendedTextMessage.text
        return ""

    def _parse_message_content(self, msg: WAMessage) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "type": "text",
            "body": "",
            "is_forwarded": False,
        }
        ctx = None

        if msg.HasField("conversation"):
            result["body"] = msg.conversation
        elif msg.HasField("extendedTextMessage"):
            ext = msg.extendedTextMessage
            result["body"] = ext.text
            ctx = ext.contextInfo if ext.HasField("contextInfo") else None
        elif msg.HasField("imageMessage"):
            img = msg.imageMessage
            result["type"] = "image"
            result["body"] = img.caption or ""
            result["media_mime"] = img.mimetype or "image/jpeg"
            result["media_size"] = int(img.fileLength or 0)
            ctx = img.contextInfo if img.HasField("contextInfo") else None
        elif msg.HasField("videoMessage"):
            vid = msg.videoMessage
            result["type"] = "video"
            result["body"] = vid.caption or ""
            result["media_mime"] = vid.mimetype or "video/mp4"
            result["media_size"] = int(vid.fileLength or 0)
            ctx = vid.contextInfo if vid.HasField("contextInfo") else None
        elif msg.HasField("audioMessage"):
            aud = msg.audioMessage
            result["type"] = "voice" if getattr(aud, "PTT", False) else "audio"
            result["media_mime"] = aud.mimetype or "audio/ogg"
            result["media_size"] = int(aud.fileLength or 0)
            ctx = aud.contextInfo if aud.HasField("contextInfo") else None
        elif msg.HasField("documentMessage"):
            doc = msg.documentMessage
            result["type"] = "document"
            result["body"] = doc.caption or doc.fileName or ""
            result["media_mime"] = doc.mimetype or "application/octet-stream"
            result["media_filename"] = doc.fileName or "document"
            result["media_size"] = int(doc.fileLength or 0)
            ctx = doc.contextInfo if doc.HasField("contextInfo") else None
        elif msg.HasField("stickerMessage"):
            stk = msg.stickerMessage
            result["type"] = "sticker"
            result["media_mime"] = stk.mimetype or "image/webp"
            result["media_size"] = int(stk.fileLength or 0)
        else:
            result["type"] = "unknown"
            result["body"] = "[Unsupported message type]"

        if ctx is not None:
            if getattr(ctx, "isForwarded", False):
                result["is_forwarded"] = True
            if getattr(ctx, "stanzaID", ""):
                result["reply_to_id"] = ctx.stanzaID
                result["reply_to_sender"] = getattr(ctx, "participant", None) or None
                if ctx.HasField("quotedMessage"):
                    result["reply_to_body"] = self._extract_text(ctx.quotedMessage) or "[Media]"

        return result

    async def _handle_history_sync(self, ev: HistorySyncEv) -> None:
        try:
            data = ev.Data
            pushname_map: Dict[str, str] = {}
            for pn in getattr(data, "pushnames", []) or []:
                pid = getattr(pn, "ID", "")
                pname = getattr(pn, "pushname", "")
                if pid and pname:
                    pushname_map[pid] = pname

            for conv in getattr(data, "conversations", []):
                chat_jid = getattr(conv, "ID", "")
                if not chat_jid or chat_jid == "status@broadcast":
                    continue
                chat_name = (
                    getattr(conv, "name", None)
                    or getattr(conv, "displayName", None)
                    or pushname_map.get(chat_jid)
                    or ""
                )
                unread_count = int(getattr(conv, "unreadCount", 0) or 0)
                is_group = chat_jid.endswith("@g.us")
                conv_ts_raw = int(
                    getattr(conv, "conversationTimestamp", 0)
                    or getattr(conv, "lastMsgTimestamp", 0)
                    or 0
                )
                conv_ts = (
                    datetime.fromtimestamp(conv_ts_raw, tz=timezone.utc)
                    if conv_ts_raw
                    else None
                )
                await self._emit(
                    "chat_sync",
                    {
                        "jid": chat_jid,
                        "name": chat_name,
                        "is_group": is_group,
                        "unread_count": unread_count,
                        "is_archived": bool(getattr(conv, "archived", False)),
                        "is_pinned": bool(getattr(conv, "pinned", 0)),
                        "last_message_at": conv_ts,
                    },
                )
                for hist_msg in getattr(conv, "messages", []):
                    web_msg = getattr(hist_msg, "message", None)
                    if web_msg is None or not web_msg.HasField("message"):
                        continue
                    key = web_msg.key
                    msg_id = getattr(key, "ID", "")
                    if not msg_id:
                        continue
                    from_me = bool(getattr(key, "fromMe", False))
                    sender_jid = getattr(key, "participant", "") or (
                        self._device.jid if (from_me and self._device) else chat_jid
                    )
                    ts_raw = int(getattr(web_msg, "messageTimestamp", 0) or 0)
                    ts = (
                        datetime.fromtimestamp(ts_raw, tz=timezone.utc)
                        if ts_raw
                        else datetime.now(timezone.utc)
                    )
                    parsed = self._parse_message_content(web_msg.message)
                    await self._emit(
                        "message",
                        IncomingMessageEvent(
                            id=msg_id,
                            chat_jid=chat_jid,
                            sender_jid=sender_jid,
                            sender_name=getattr(web_msg, "pushName", None) or None,
                            from_me=from_me,
                            message_type=parsed["type"],
                            body=parsed["body"],
                            timestamp=ts,
                            is_group=is_group,
                            chat_name=chat_name,
                            reply_to_id=parsed.get("reply_to_id"),
                            reply_to_sender=parsed.get("reply_to_sender"),
                            reply_to_body=parsed.get("reply_to_body"),
                            is_forwarded=parsed.get("is_forwarded", False),
                            media_mime=parsed.get("media_mime"),
                            media_filename=parsed.get("media_filename"),
                            media_size=parsed.get("media_size"),
                            raw_message=web_msg.message,
                        ),
                    )
            await self._emit("sync_completed", {"chunk": int(getattr(data, "chunkOrder", 0) or 0)})
        except Exception as exc:
            logger.exception("Error processing HistorySyncEv: %s", exc)

    async def _handle_receipt_ev(self, ev: ReceiptEv) -> None:
        try:
            chat_jid = format_jid(ev.MessageSource.Chat)
            msg_ids = list(getattr(ev, "MessageIDs", []))
            if not msg_ids:
                return
            r_type = getattr(ev, "Type", None)
            if r_type == ReceiptType.READ or str(r_type).endswith("READ"):
                status = "read"
            else:
                status = "delivered"
            await self._emit(
                "receipt",
                MessageStatusEvent(message_ids=msg_ids, chat_jid=chat_jid, status=status),
            )
        except Exception as exc:
            logger.debug("ReceiptEv parse error: %s", exc)

    async def _handle_presence_ev(self, ev: ChatPresenceEv) -> None:
        try:
            chat_jid = format_jid(ev.MessageSource.Chat)
            sender_jid = format_jid(ev.MessageSource.Sender)
            state_str = "composing"
            if ev.State == ChatPresence.CHAT_PRESENCE_PAUSED:
                state_str = "paused"
            elif ev.Media == ChatPresenceMedia.CHAT_PRESENCE_MEDIA_AUDIO:
                state_str = "recording"
            await self._emit(
                "presence",
                ChatPresenceEvent(chat_jid=chat_jid, sender_jid=sender_jid, state=state_str),
            )
        except Exception as exc:
            logger.debug("ChatPresenceEv parse error: %s", exc)

    def _ensure_connected(self) -> NewAClient:
        if self._client is None or self._state != ConnectionState.CONNECTED:
            raise RuntimeError("WhatsApp is not connected.")
        return self._client

    async def send_text(
        self,
        chat_jid: str,
        body: str,
        reply_to_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        client = self._ensure_connected()
        jid = parse_jid_str(chat_jid)
        if reply_to_id:
            # Build extendedTextMessage with contextInfo stanzaID for quoted reply
            msg = WAMessage()
            msg.extendedTextMessage.text = body
            msg.extendedTextMessage.contextInfo.stanzaID = reply_to_id
            msg.extendedTextMessage.contextInfo.participant = chat_jid
            resp = await client.send_message(jid, msg)
        else:
            resp = await client.send_message(jid, body)
        return {
            "id": str(getattr(resp, "ID", "")),
            "timestamp": datetime.now(timezone.utc),
        }

    async def edit_message(self, chat_jid: str, message_id: str, new_body: str) -> bool:
        client = self._ensure_connected()
        jid = parse_jid_str(chat_jid)
        msg = WAMessage(conversation=new_body)
        await client.edit_message(jid, message_id, msg)
        return True

    async def delete_message(self, chat_jid: str, message_id: str) -> bool:
        client = self._ensure_connected()
        jid = parse_jid_str(chat_jid)
        sender_jid = parse_jid_str(self._device.jid) if (self._device and self._device.jid) else jid
        await client.revoke_message(jid, sender_jid, message_id)
        return True

    async def react_message(self, chat_jid: str, message_id: str, emoji: str) -> bool:
        client = self._ensure_connected()
        jid = parse_jid_str(chat_jid)
        sender_jid = parse_jid_str(self._device.jid) if (self._device and self._device.jid) else jid
        reaction_msg = await client.build_reaction(jid, sender_jid, message_id, emoji)
        await client.send_message(jid, reaction_msg)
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
        client = self._ensure_connected()
        jid = parse_jid_str(chat_jid)
        if media_type == "image":
            resp = await client.send_image(jid, file_path, caption=caption)
        elif media_type == "video":
            resp = await client.send_video(jid, file_path, caption=caption)
        elif media_type in ("audio", "voice"):
            resp = await client.send_audio(jid, file_path, ptt=(media_type == "voice"))
        else:
            resp = await client.send_document(jid, file_path, caption=caption, filename=filename)
        return {
            "id": str(getattr(resp, "ID", "")),
            "timestamp": datetime.now(timezone.utc),
        }

    async def download_media(self, raw_message: Any, dest_path: str) -> Optional[str]:
        client = self._ensure_connected()
        if raw_message is None:
            return None
        data = await client.download_any(raw_message)
        if not data:
            return None
        with open(dest_path, "wb") as f:
            f.write(data)
        return dest_path

    async def mark_read(self, chat_jid: str, message_ids: List[str], sender_jid: Optional[str] = None) -> None:
        if not message_ids or self._state != ConnectionState.CONNECTED or self._client is None:
            return
        jid = parse_jid_str(chat_jid)
        sender = parse_jid_str(sender_jid or chat_jid)
        try:
            await self._client.mark_read(*message_ids, chat=jid, sender=sender)
        except Exception as exc:
            logger.debug("mark_read error: %s", exc)

    async def send_typing(self, chat_jid: str, is_typing: bool = True) -> None:
        if self._state != ConnectionState.CONNECTED or self._client is None:
            return
        jid = parse_jid_str(chat_jid)
        presence = ChatPresence.CHAT_PRESENCE_COMPOSING if is_typing else ChatPresence.CHAT_PRESENCE_PAUSED
        try:
            await self._client.send_chat_presence(jid, presence, ChatPresenceMedia.CHAT_PRESENCE_MEDIA_TEXT)
        except Exception:
            pass

    async def fetch_contacts(self) -> List[ContactOut]:
        client = self._ensure_connected()
        raw_contacts = await client.contact.get_all_contacts()
        contacts: List[ContactOut] = []
        for c in raw_contacts or []:
            jid_str = format_jid(getattr(c, "JID", None))
            if not jid_str:
                continue
            phone = jid_str.split("@")[0] if "@" in jid_str else jid_str
            info = getattr(c, "Info", c)
            contacts.append(
                ContactOut(
                    jid=jid_str,
                    phone=phone,
                    name=getattr(info, "FullName", None) or getattr(info, "FirstName", None) or None,
                    push_name=getattr(info, "PushName", None) or None,
                    is_business=bool(getattr(info, "BusinessName", "")),
                )
            )
        return contacts

    async def fetch_joined_groups(self) -> List[GroupInfoOut]:
        client = self._ensure_connected()
        raw_groups = await client.get_joined_groups()
        groups: List[GroupInfoOut] = []
        for g in raw_groups or []:
            groups.append(self._map_group_info(g))
        return groups

    async def get_group_info(self, group_jid: str) -> Optional[GroupInfoOut]:
        client = self._ensure_connected()
        g = await client.get_group_info(parse_jid_str(group_jid))
        if g is None:
            return None
        return self._map_group_info(g)

    def _map_group_info(self, g: Any) -> GroupInfoOut:
        jid_str = format_jid(getattr(g, "JID", None))
        participants: List[GroupParticipantOut] = []
        for p in getattr(g, "Participants", []) or []:
            p_jid = format_jid(getattr(p, "JID", None))
            participants.append(
                GroupParticipantOut(
                    jid=p_jid,
                    phone=p_jid.split("@")[0] if "@" in p_jid else p_jid,
                    is_admin=bool(getattr(p, "IsAdmin", False)),
                    is_super_admin=bool(getattr(p, "IsSuperAdmin", False)),
                )
            )
        group_name_obj = getattr(g, "GroupName", None)
        topic_obj = getattr(g, "GroupTopic", None)
        return GroupInfoOut(
            jid=jid_str,
            name=getattr(group_name_obj, "Name", "") or jid_str,
            topic=getattr(topic_obj, "Topic", None) or None,
            owner_jid=format_jid(getattr(g, "OwnerJID", None)) or None,
            participant_count=len(participants),
            participants=participants,
        )

    async def get_profile_picture_url(self, jid: str) -> Optional[str]:
        if self._state != ConnectionState.CONNECTED or self._client is None:
            return None
        try:
            pic = await self._client.get_profile_picture(parse_jid_str(jid))
            return getattr(pic, "URL", None) or None
        except Exception:
            return None

    async def update_blocklist(self, jid: str, block: bool) -> bool:
        client = self._ensure_connected()
        action = BlocklistAction.BLOCK if block else BlocklistAction.UNBLOCK
        await client.update_blocklist(parse_jid_str(jid), action)
        return True

    async def get_privacy_settings(self) -> Dict[str, Any]:
        client = self._ensure_connected()
        settings = await client.get_privacy_settings()
        return {
            "group_add": str(getattr(settings, "GroupAdd", "unknown")),
            "last_seen": str(getattr(settings, "LastSeen", "unknown")),
            "status": str(getattr(settings, "Status", "unknown")),
            "profile": str(getattr(settings, "Profile", "unknown")),
            "read_receipts": str(getattr(settings, "ReadReceipts", "unknown")),
            "call_add": str(getattr(settings, "CallAdd", "unknown")),
            "online": str(getattr(settings, "Online", "unknown")),
        }

    async def update_profile_name(self, name: str) -> bool:
        client = self._ensure_connected()
        await client.set_profile_name(name)
        return True

    async def update_status_message(self, status_text: str) -> bool:
        client = self._ensure_connected()
        await client.set_status_message(status_text)
        return True
