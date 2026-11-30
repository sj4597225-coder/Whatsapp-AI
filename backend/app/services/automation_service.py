import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.database.models import Automation
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.automation import (
    AutomationCreate,
    AutomationOut,
    AutomationTriggerResult,
    AutomationUpdate,
)
from backend.app.schemas.chat import ChatUpdateRequest
from backend.app.services.ai_service import GROQ_API_URL, get_groq_client
from backend.app.services.chat_service import ChatService
from backend.app.services.message_service import MessageService
from backend.app.services.ws_manager import WebSocketManager


def _to_out(row: Automation) -> AutomationOut:
    try:
        targets = json.loads(row.target_jids_json or "[]")
    except Exception:
        targets = []
    try:
        payload = json.loads(row.payload_json or "{}")
    except Exception:
        payload = {}
    return AutomationOut(
        id=row.id,
        name=row.name,
        description=row.description,
        icon=row.icon,
        color=row.color,
        action_type=row.action_type,
        target_jids=targets,
        payload=payload,
        run_count=row.run_count,
        last_run_at=row.last_run_at,
        created_at=row.created_at,
    )


class AutomationService:
    @staticmethod
    async def list_automations(db: AsyncSession) -> List[AutomationOut]:
        stmt = select(Automation).order_by(desc(Automation.created_at))
        res = await db.execute(stmt)
        return [_to_out(r) for r in res.scalars().all()]

    @staticmethod
    async def create_automation(db: AsyncSession, data: AutomationCreate) -> AutomationOut:
        row = Automation(
            id=uuid.uuid4().hex[:16],
            name=data.name.strip(),
            description=data.description,
            icon=data.icon or "⚡",
            color=data.color or "#10b981",
            action_type=data.action_type,
            target_jids_json=json.dumps(data.target_jids),
            payload_json=json.dumps(data.payload),
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return _to_out(row)

    @staticmethod
    async def update_automation(
        db: AsyncSession,
        automation_id: str,
        data: AutomationUpdate,
    ) -> Optional[AutomationOut]:
        row = await db.get(Automation, automation_id)
        if not row:
            return None
        if data.name is not None:
            row.name = data.name.strip()
        if data.description is not None:
            row.description = data.description
        if data.icon is not None:
            row.icon = data.icon
        if data.color is not None:
            row.color = data.color
        if data.action_type is not None:
            row.action_type = data.action_type
        if data.target_jids is not None:
            row.target_jids_json = json.dumps(data.target_jids)
        if data.payload is not None:
            row.payload_json = json.dumps(data.payload)
        await db.commit()
        await db.refresh(row)
        return _to_out(row)

    @staticmethod
    async def delete_automation(db: AsyncSession, automation_id: str) -> bool:
        row = await db.get(Automation, automation_id)
        if not row:
            return False
        await db.delete(row)
        await db.commit()
        return True

    @staticmethod
    async def _generate_custom_ai_text(prompt: str) -> str:
        settings = get_settings()
        api_key = settings.GROQ_API_KEY.strip()
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        client = get_groq_client()
        payload: Dict[str, Any] = {
            "model": settings.GROQ_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": "Write a concise, natural WhatsApp message for the user's request. Output ONLY the message text.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.8,
            "max_tokens": 120,
        }
        if "gpt-oss" in settings.GROQ_MODEL:
            payload["reasoning_effort"] = "low"
        resp = await client.post(
            GROQ_API_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()

    @staticmethod
    async def trigger_automation(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        ws: WebSocketManager,
        automation_id: str,
    ) -> Optional[AutomationTriggerResult]:
        row = await db.get(Automation, automation_id)
        if not row:
            return None

        auto = _to_out(row)
        targets = auto.target_jids
        payload = auto.payload
        messages_sent = 0
        details: List[str] = []

        if auto.action_type == "send_message":
            text = str(payload.get("message", "")).strip()
            if not text:
                raise ValueError("Automation message text is empty.")
            for jid in targets:
                msg = await MessageService.send_text(db, adapter, jid, text)
                await ws.broadcast("message", msg.model_dump(mode="json"))
                messages_sent += 1
                details.append(f"Sent to {jid}")

        elif auto.action_type == "ai_message":
            prompt = str(payload.get("ai_prompt", "")).strip()
            if not prompt:
                raise ValueError("Automation AI prompt is empty.")
            generated = await AutomationService._generate_custom_ai_text(prompt)
            for jid in targets:
                msg = await MessageService.send_text(db, adapter, jid, generated)
                await ws.broadcast("message", msg.model_dump(mode="json"))
                messages_sent += 1
                details.append(f"AI sent to {jid}")

        elif auto.action_type == "send_sequence":
            seq = payload.get("messages") or []
            if isinstance(seq, str):
                seq = [line.strip() for line in seq.splitlines() if line.strip()]
            delay = min(10.0, max(0.0, float(payload.get("delay_seconds", 0.5))))
            for jid in targets:
                for idx, line in enumerate(seq):
                    if not str(line).strip():
                        continue
                    msg = await MessageService.send_text(db, adapter, jid, str(line).strip())
                    await ws.broadcast("message", msg.model_dump(mode="json"))
                    messages_sent += 1
                    if delay > 0 and idx < len(seq) - 1:
                        await asyncio.sleep(delay)
                details.append(f"Sequence ({len(seq)} msgs) sent to {jid}")

        elif auto.action_type == "toggle_ai_takeover":
            takeover = bool(payload.get("ai_takeover", True))
            persona = str(payload.get("ai_persona", "normal"))
            for jid in targets:
                await ChatService.upsert_chat(db, jid=jid)
                updated = await ChatService.update_chat_flags(
                    db,
                    jid,
                    ChatUpdateRequest(ai_takeover=takeover, ai_persona=persona),
                )
                if updated:
                    await ws.broadcast("chat_updated", updated.model_dump(mode="json"))
                details.append(f"AI Takeover={takeover} ({persona}) on {jid}")

        row.run_count = (row.run_count or 0) + 1
        row.last_run_at = datetime.now(timezone.utc)
        await db.commit()

        return AutomationTriggerResult(
            automation_id=row.id,
            name=row.name,
            action_type=row.action_type,
            targets_processed=len(targets),
            messages_sent=messages_sent,
            details=details,
        )
