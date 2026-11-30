from fastapi import APIRouter, Depends

from backend.app.api.deps import get_adapter
from backend.app.core.security import verify_app_token
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.integrations.whatsapp.capabilities import CAPABILITIES
from backend.app.schemas.connection import ConnectionStatusResponse

router = APIRouter(
    prefix="/api/connection",
    tags=["connection"],
    dependencies=[Depends(verify_app_token)],
)


@router.get("/status", response_model=ConnectionStatusResponse)
async def get_status(adapter: WhatsAppAdapter = Depends(get_adapter)):
    return adapter.get_status()


@router.post("/connect", response_model=ConnectionStatusResponse)
async def connect_whatsapp(adapter: WhatsAppAdapter = Depends(get_adapter)):
    await adapter.start()
    return adapter.get_status()


@router.post("/refresh-qr", response_model=ConnectionStatusResponse)
async def refresh_qr(adapter: WhatsAppAdapter = Depends(get_adapter)):
    await adapter.refresh_qr()
    return adapter.get_status()


@router.post("/disconnect", response_model=ConnectionStatusResponse)
async def disconnect_whatsapp(adapter: WhatsAppAdapter = Depends(get_adapter)):
    await adapter.stop()
    return adapter.get_status()


@router.post("/logout", response_model=ConnectionStatusResponse)
async def logout_whatsapp(adapter: WhatsAppAdapter = Depends(get_adapter)):
    await adapter.logout()
    return adapter.get_status()


@router.get("/capabilities")
async def get_capabilities():
    return CAPABILITIES
