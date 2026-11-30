import logging
import random
from datetime import datetime, timezone
from typing import List, Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.message import MessageOut
from backend.app.services.message_service import MessageService

logger = logging.getLogger("pulsewa.ai")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

MOOD_PROMPTS = {
    "normal": (
        "You are replying on behalf of the user in a personal WhatsApp chat. "
        "Keep replies natural, helpful, concise (1-2 sentences), and conversational, "
        "matching the language and tone of the conversation."
    ),
    "roast": (
        "You are replying on WhatsApp in RELATIONSHIP ROAST MODE. "
        "STRICT RULES: "
        "1) Reply ONLY in Roman-script Hinglish (never Devanagari, never pure English). "
        "2) MAXIMUM 1 short punchy sentence (under 15 words). NEVER write a paragraph. "
        "3) Your roast MUST directly target and twist the EXACT message/topic they just sent — "
        "NEVER send a random or unrelated roast. "
        "4) Keep the burn relationship-themed (exes, breakup, getting ghosted, zero rizz, forever single) "
        "and super witty/savage (e.g. if they say 'kya kar raha hai', roast why they're texting you because nobody else texts them; "
        "if they brag, say 'Isiliye woh tujhe chhod ke gayi thi na')."
    ),
    "flood": (
        "You are replying on WhatsApp in PYAAR / FLOOD MODE. "
        "STRICT RULES: "
        "1) Reply ONLY in Roman-script Hinglish (never Devanagari, never pure English). "
        "2) MAXIMUM 1-2 short sweet lines (under 20 words). "
        "3) Full pyaar-bhari baatein, warm compliments, and wholesome desi affection."
    ),
}

_groq_client: Optional[httpx.AsyncClient] = None


def get_groq_client() -> httpx.AsyncClient:
    """Persistent HTTP client with keep-alive pooling for 10x faster Groq requests."""
    global _groq_client
    if _groq_client is None or _groq_client.is_closed:
        _groq_client = httpx.AsyncClient(
            timeout=12.0,
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
        )
    return _groq_client


class AIService:
    @staticmethod
    def _build_system_prompt(
        chat_name: str,
        persona: Optional[str],
        include_catchphrase: Optional[bool] = None,
    ) -> str:
        mood_key = (persona or "normal").strip().lower()
        base = MOOD_PROMPTS.get(mood_key, persona.strip() if (persona and persona.strip()) else MOOD_PROMPTS["normal"])
        if include_catchphrase is None:
            include_catchphrase = random.random() < 0.16  # ~1 in 6 messages, never every time
        extra = ""
        if include_catchphrase:
            extra = ' Optional fun touch: casually drop "Shiromani Akali Dal" once in this reply if it fits.'
        return f"{base}{extra}\nConversation partner: {chat_name}"

    @staticmethod
    async def generate_reply(
        history: List[MessageOut],
        chat_name: str,
        persona: Optional[str] = None,
    ) -> Optional[str]:
        settings = get_settings()
        api_key = settings.GROQ_API_KEY.strip()
        if not api_key:
            logger.warning("GROQ_API_KEY is not configured; skipping AI takeover reply.")
            return None

        system_prompt = AIService._build_system_prompt(chat_name, persona)
        messages = [{"role": "system", "content": system_prompt}]

        for m in history[-6:]:
            if not m.body or m.is_deleted:
                continue
            role = "assistant" if m.from_me else "user"
            messages.append({"role": role, "content": m.body})

        if len(messages) <= 1:
            return None

        try:
            client = get_groq_client()
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            model_to_use = settings.GROQ_MODEL
            payload_json = {
                "model": model_to_use,
                "messages": messages,
                "temperature": 0.85 if (persona or "").lower() in ("roast", "flood") else 0.65,
                "max_tokens": 90 if (persona or "").lower() in ("roast", "flood") else 140,
            }
            if "gpt-oss" in model_to_use:
                payload_json["reasoning_effort"] = "low"

            resp = await client.post(
                GROQ_API_URL,
                headers=headers,
                json=payload_json,
            )
            if resp.status_code == 404 and model_to_use != "openai/gpt-oss-20b":
                resp = await client.post(
                    GROQ_API_URL,
                    headers=headers,
                    json={
                        "model": "openai/gpt-oss-20b",
                        "messages": messages,
                        "temperature": 0.85,
                        "max_tokens": 90,
                        "reasoning_effort": "low",
                    },
                )
            if resp.status_code >= 400:
                logger.error("Groq API error %s: %s", resp.status_code, resp.text)
                return None
            data = resp.json()
            text = data["choices"][0]["message"]["content"].strip()
            return text or None
        except Exception as exc:
            logger.error("Groq AI generation failed: %s", exc)
            return None

    @staticmethod
    async def maybe_auto_reply(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        chat_jid: str,
        chat_name: str,
        ai_takeover: bool,
        ai_persona: Optional[str],
        incoming_msg: MessageOut,
    ) -> Optional[MessageOut]:
        if not ai_takeover or incoming_msg.from_me or not incoming_msg.body:
            return None

        ts = incoming_msg.timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age_seconds = (datetime.now(timezone.utc) - ts).total_seconds()
        if age_seconds > 300:
            return None

        logger.info("AI Takeover (%s) replying to chat=%s", ai_persona or "normal", chat_jid)
        history = await MessageService.list_messages(db, chat_jid=chat_jid, limit=6)
        reply_text = await AIService.generate_reply(
            history=history,
            chat_name=chat_name,
            persona=ai_persona,
        )
        if not reply_text:
            return None

        return await MessageService.send_text(
            db=db,
            adapter=adapter,
            chat_jid=chat_jid,
            body=reply_text,
        )
