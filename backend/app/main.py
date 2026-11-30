from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api import (
    automations,
    chats,
    connection,
    contacts,
    groups,
    media,
    messages,
    settings as settings_router,
    ws,
)
from backend.app.core.config import get_settings
from backend.app.core.logging import setup_logging
from backend.app.database.connection import close_db, get_session_factory, init_db
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.integrations.whatsapp.events import (
    ChatPresenceEvent,
    ConnectionEvent,
    IncomingMessageEvent,
    MessageReactionEvent,
    MessageRevokeEvent,
    MessageStatusEvent,
)
from backend.app.integrations.whatsapp.neonize_adapter import NeonizeWhatsAppAdapter
from backend.app.integrations.whatsapp.wwebjs_adapter import WWebJSWhatsAppAdapter
from backend.app.schemas.connection import ConnectionState
from backend.app.services.chat_service import ChatService
from backend.app.services.message_service import MessageService
from backend.app.services.ws_manager import WebSocketManager

logger = setup_logging()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"


def create_whatsapp_event_handler(app: FastAPI):
    async def handle_event(event_type: str, payload: Any) -> None:
        ws_manager: WebSocketManager = app.state.ws_manager
        adapter: WhatsAppAdapter = app.state.wa_adapter
        session_factory = get_session_factory()

        if event_type == "connection" and isinstance(payload, ConnectionEvent):
            status_resp = adapter.get_status()
            await ws_manager.broadcast("connection", status_resp.model_dump(mode="json"))

            # When connected, trigger background contact & group sync
            if payload.state == ConnectionState.CONNECTED:
                try:
                    from backend.app.services.contact_service import ContactService

                    async with session_factory() as db:
                        await ContactService.sync_contacts(db, adapter)
                        groups_list = await adapter.fetch_joined_groups()
                        for g in groups_list:
                            await ChatService.upsert_chat(
                                db,
                                jid=g.jid,
                                name=g.name,
                                is_group=True,
                                group_topic=g.topic,
                                participant_count=g.participant_count,
                            )
                    await ws_manager.broadcast("sync_completed", {"ok": True})
                except Exception as exc:
                    logger.warning("Initial sync warning: %s", exc)
            return

        async with session_factory() as db:
            if event_type == "message" and isinstance(payload, IncomingMessageEvent):
                msg_out = await MessageService.record_incoming_event(db, payload)
                await ws_manager.broadcast("message", msg_out.model_dump(mode="json"))
                chat_out = await ChatService.get_chat(db, payload.chat_jid)
                if chat_out:
                    await ws_manager.broadcast("chat_updated", chat_out.model_dump(mode="json"))
                    if chat_out.ai_takeover and not payload.from_me:
                        import asyncio
                        from backend.app.services.ai_service import AIService

                        async def _run_ai_reply(
                            c_jid: str = payload.chat_jid,
                            c_name: str = chat_out.name,
                            takeover: bool = chat_out.ai_takeover,
                            persona: str | None = chat_out.ai_persona,
                            in_msg=msg_out,
                        ) -> None:
                            try:
                                async with session_factory() as ai_db:
                                    ai_msg = await AIService.maybe_auto_reply(
                                        db=ai_db,
                                        adapter=adapter,
                                        chat_jid=c_jid,
                                        chat_name=c_name,
                                        ai_takeover=takeover,
                                        ai_persona=persona,
                                        incoming_msg=in_msg,
                                    )
                                    if ai_msg:
                                        await ws_manager.broadcast("message", ai_msg.model_dump(mode="json"))
                                        updated_chat = await ChatService.get_chat(ai_db, c_jid)
                                        if updated_chat:
                                            await ws_manager.broadcast("chat_updated", updated_chat.model_dump(mode="json"))
                            except Exception as exc:
                                logger.error("Background AI reply error: %s", exc)

                        asyncio.create_task(_run_ai_reply())
            elif event_type == "chats_snapshot" and isinstance(payload, list):
                for item in payload:
                    ts_val = item.get("last_message_at")
                    parsed_ts = None
                    if isinstance(ts_val, str) and ts_val:
                        try:
                            from datetime import datetime
                            parsed_ts = datetime.fromisoformat(ts_val.replace("Z", "+00:00"))
                        except Exception:
                            parsed_ts = None
                    chat = await ChatService.upsert_chat(
                        db,
                        jid=item["jid"],
                        name=item.get("name"),
                        is_group=item.get("is_group"),
                        unread_count=item.get("unread_count"),
                        is_archived=item.get("is_archived"),
                        is_pinned=item.get("is_pinned"),
                        group_topic=item.get("group_topic"),
                        participant_count=item.get("participant_count"),
                        last_message_at=parsed_ts,
                    )
                    if item.get("last_message_preview") and not chat.last_message_preview:
                        chat.last_message_preview = str(item["last_message_preview"])[:160]
                        await db.commit()
            elif event_type == "contacts_snapshot" and isinstance(payload, list):
                from backend.app.database.models import Contact

                for item in payload:
                    jid = item.get("jid", "")
                    if not jid:
                        continue
                    existing = await db.get(Contact, jid)
                    if existing is None:
                        existing = Contact(jid=jid)
                        db.add(existing)
                    existing.phone = item.get("phone") or existing.phone
                    existing.name = item.get("name") or existing.name
                    existing.push_name = item.get("push_name") or existing.push_name
                    existing.is_business = bool(item.get("is_business", False))
                    existing.is_blocked = bool(item.get("is_blocked", False))
                await db.commit()
            elif event_type == "avatars_batch" and isinstance(payload, list):
                from backend.app.database.models import Chat, Contact

                for item in payload:
                    jid = item.get("jid", "")
                    url = item.get("avatar_url")
                    if not jid or not url:
                        continue
                    chat = await db.get(Chat, jid)
                    if chat:
                        chat.avatar_url = url
                    contact = await db.get(Contact, jid)
                    if contact:
                        contact.avatar_url = url
                await db.commit()
                await ws_manager.broadcast("sync_completed", {"avatars": len(payload)})
            elif event_type == "chat_sync" and isinstance(payload, dict):
                await ChatService.upsert_chat(
                    db,
                    jid=payload["jid"],
                    name=payload.get("name"),
                    is_group=payload.get("is_group"),
                    unread_count=payload.get("unread_count"),
                    is_archived=payload.get("is_archived"),
                    is_pinned=payload.get("is_pinned"),
                    last_message_at=payload.get("last_message_at"),
                )
            elif event_type == "sync_completed":
                try:
                    from backend.app.services.contact_service import ContactService

                    contacts_list = await ContactService.sync_contacts(db, adapter)
                    for ct in contacts_list:
                        display = ct.name or ct.push_name
                        if display:
                            await ChatService.upsert_chat(db, jid=ct.jid, name=display)
                except Exception as exc:
                    logger.debug("Post-history contact sync note: %s", exc)
                await ws_manager.broadcast("sync_completed", payload if isinstance(payload, dict) else {"ok": True})
            elif event_type == "receipt" and isinstance(payload, MessageStatusEvent):
                updated_ids = await MessageService.apply_receipt(db, payload)
                if updated_ids:
                    await ws_manager.broadcast(
                        "receipt",
                        {
                            "chat_jid": payload.chat_jid,
                            "message_ids": updated_ids,
                            "status": payload.status,
                        },
                    )
            elif event_type == "reaction" and isinstance(payload, MessageReactionEvent):
                updated = await MessageService.apply_reaction(db, payload)
                if updated:
                    await ws_manager.broadcast("message", updated.model_dump(mode="json"))
            elif event_type == "revoke" and isinstance(payload, MessageRevokeEvent):
                updated = await MessageService.apply_revoke(db, payload)
                if updated:
                    await ws_manager.broadcast("message", updated.model_dump(mode="json"))
            elif event_type == "presence" and isinstance(payload, ChatPresenceEvent):
                await ws_manager.broadcast(
                    "presence",
                    {
                        "chat_jid": payload.chat_jid,
                        "sender_jid": payload.sender_jid,
                        "state": payload.state,
                    },
                )

    return handle_event


def create_app(adapter_override: WhatsAppAdapter | None = None) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await init_db()
        ws_manager = WebSocketManager()
        if adapter_override is not None:
            adapter = adapter_override
        elif settings.WA_ADAPTER.lower() == "neonize":
            adapter = NeonizeWhatsAppAdapter(
                session_db_path=settings.WA_SESSION_DB,
                device_name=settings.WA_DEVICE_NAME,
            )
        else:
            adapter = WWebJSWhatsAppAdapter(
                bridge_port=settings.WWEBJS_BRIDGE_PORT,
                data_path=settings.WWEBJS_DATA_PATH,
                headless=settings.WWEBJS_HEADLESS,
            )
        app.state.ws_manager = ws_manager
        app.state.wa_adapter = adapter
        adapter.set_event_callback(create_whatsapp_event_handler(app))

        # Auto-reconnect if a saved session exists on disk
        if isinstance(adapter, NeonizeWhatsAppAdapter) and adapter.session_manager.has_saved_session():
            logger.info("Saved Neonize WhatsApp session found; initiating automatic connection...")
            await adapter.start()
        elif isinstance(adapter, WWebJSWhatsAppAdapter) and adapter.has_saved_session():
            logger.info("Saved Chromium WhatsApp session found; initiating automatic connection...")
            await adapter.start()

        yield

        await adapter.stop()
        await close_db()

    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(connection.router)
    app.include_router(chats.router)
    app.include_router(messages.router)
    app.include_router(contacts.router)
    app.include_router(groups.router)
    app.include_router(media.router)
    app.include_router(settings_router.router)
    app.include_router(automations.router)
    app.include_router(ws.router)

    if FRONTEND_DIR.exists():
        assets_dir = FRONTEND_DIR / "assets"
        components_dir = FRONTEND_DIR / "components"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
        if components_dir.exists():
            app.mount("/components", StaticFiles(directory=str(components_dir)), name="components")

    @app.get("/health")
    async def health():
        return {"status": "ok", "app": settings.APP_NAME}

    @app.get("/")
    async def serve_index():
        index_path = FRONTEND_DIR / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
        return {"message": f"{settings.APP_NAME} backend running"}

    return app


app = create_app()
