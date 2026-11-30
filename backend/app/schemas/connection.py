from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel


class ConnectionState(str, Enum):
    DISCONNECTED = "disconnected"
    INITIALIZING = "initializing"
    WAITING_FOR_QR = "waiting_for_qr"
    QR_EXPIRED = "qr_expired"
    AUTHENTICATING = "authenticating"
    CONNECTED = "connected"
    CONNECTION_LOST = "connection_lost"
    RECONNECTING = "reconnecting"
    AUTH_FAILED = "auth_failed"


class DeviceInfo(BaseModel):
    jid: Optional[str] = None
    phone: Optional[str] = None
    push_name: Optional[str] = None
    platform: Optional[str] = None
    device_name: Optional[str] = None


class ConnectionStatusResponse(BaseModel):
    state: ConnectionState
    qr_data_url: Optional[str] = None
    qr_expires_at: Optional[datetime] = None
    device: Optional[DeviceInfo] = None
    error_message: Optional[str] = None
    has_saved_session: bool = False
    capabilities: Dict[str, Any] = {}
