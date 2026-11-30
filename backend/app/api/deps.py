from fastapi import Request

from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.services.ws_manager import WebSocketManager


def get_adapter(request: Request) -> WhatsAppAdapter:
    return request.app.state.wa_adapter


def get_ws_manager(request: Request) -> WebSocketManager:
    return request.app.state.ws_manager
