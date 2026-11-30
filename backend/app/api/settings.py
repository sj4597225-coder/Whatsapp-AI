from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_adapter
from backend.app.core.security import verify_app_token
from backend.app.database.connection import get_db
from backend.app.database.models import AppSetting
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter

router = APIRouter(
    prefix="/api/settings",
    tags=["settings"],
    dependencies=[Depends(verify_app_token)],
)


class ProfileUpdateRequest(BaseModel):
    push_name: str | None = None
    status_message: str | None = None


@router.get("")
async def get_app_settings(db: AsyncSession = Depends(get_db)) -> Dict[str, str]:
    result = await db.execute(select(AppSetting))
    rows = result.scalars().all()
    return {r.key: r.value for r in rows}


@router.put("")
async def update_app_settings(
    payload: Dict[str, str],
    db: AsyncSession = Depends(get_db),
) -> Dict[str, str]:
    for key, val in payload.items():
        res = await db.execute(select(AppSetting).where(AppSetting.key == key))
        setting = res.scalar_one_or_none()
        if setting is None:
            db.add(AppSetting(key=key, value=str(val)))
        else:
            setting.value = str(val)
    await db.commit()
    return await get_app_settings(db)


@router.get("/privacy")
async def get_whatsapp_privacy(adapter: WhatsAppAdapter = Depends(get_adapter)):
    try:
        return await adapter.get_privacy_settings()
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.post("/profile")
async def update_whatsapp_profile(
    payload: ProfileUpdateRequest,
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    try:
        if payload.push_name is not None:
            await adapter.update_profile_name(payload.push_name)
        if payload.status_message is not None:
            await adapter.update_status_message(payload.status_message)
        return {"ok": True}
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
