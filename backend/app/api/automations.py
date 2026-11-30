from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_adapter, get_ws_manager
from backend.app.core.security import verify_app_token
from backend.app.database.connection import get_db
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.automation import (
    AutomationCreate,
    AutomationOut,
    AutomationTriggerResult,
    AutomationUpdate,
)
from backend.app.services.automation_service import AutomationService
from backend.app.services.ws_manager import WebSocketManager

router = APIRouter(
    prefix="/api/automations",
    tags=["automations"],
    dependencies=[Depends(verify_app_token)],
)


@router.get("", response_model=List[AutomationOut])
async def list_automations(db: AsyncSession = Depends(get_db)):
    return await AutomationService.list_automations(db)


@router.post("", response_model=AutomationOut, status_code=status.HTTP_201_CREATED)
async def create_automation(
    payload: AutomationCreate,
    db: AsyncSession = Depends(get_db),
):
    return await AutomationService.create_automation(db, payload)


@router.patch("/{automation_id}", response_model=AutomationOut)
async def update_automation(
    automation_id: str,
    payload: AutomationUpdate,
    db: AsyncSession = Depends(get_db),
):
    updated = await AutomationService.update_automation(db, automation_id, payload)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Automation not found")
    return updated


@router.delete("/{automation_id}")
async def delete_automation(
    automation_id: str,
    db: AsyncSession = Depends(get_db),
):
    ok = await AutomationService.delete_automation(db, automation_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Automation not found")
    return {"ok": True}


@router.post("/{automation_id}/trigger", response_model=AutomationTriggerResult)
async def trigger_automation(
    automation_id: str,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
    ws: WebSocketManager = Depends(get_ws_manager),
):
    try:
        result = await AutomationService.trigger_automation(db, adapter, ws, automation_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Automation not found")
    return result
