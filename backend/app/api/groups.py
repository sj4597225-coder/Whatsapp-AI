from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_adapter
from backend.app.core.security import verify_app_token
from backend.app.database.connection import get_db
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.chat import ChatOut, GroupInfoOut
from backend.app.services.chat_service import ChatService

router = APIRouter(
    prefix="/api/groups",
    tags=["groups"],
    dependencies=[Depends(verify_app_token)],
)


@router.get("", response_model=List[ChatOut])
async def list_groups(db: AsyncSession = Depends(get_db)):
    return await ChatService.list_chats(db, filter_type="groups")


@router.post("/sync", response_model=List[GroupInfoOut])
async def sync_groups(
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    try:
        groups = await adapter.fetch_joined_groups()
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    for g in groups:
        await ChatService.upsert_chat(
            db,
            jid=g.jid,
            name=g.name,
            is_group=True,
            group_topic=g.topic,
            participant_count=g.participant_count,
        )
    return groups


@router.get("/{group_jid}", response_model=GroupInfoOut)
async def get_group_info(
    group_jid: str,
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    try:
        info = await adapter.get_group_info(group_jid)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if not info:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group not found")
    return info
