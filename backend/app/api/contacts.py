from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_adapter
from backend.app.core.security import verify_app_token
from backend.app.database.connection import get_db
from backend.app.database.models import Contact
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.contact import BlockContactRequest, ContactOut
from backend.app.services.contact_service import ContactService

router = APIRouter(
    prefix="/api/contacts",
    tags=["contacts"],
    dependencies=[Depends(verify_app_token)],
)


@router.get("", response_model=List[ContactOut])
async def list_contacts(
    search: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    return await ContactService.list_contacts(db, search=search)


@router.post("/sync", response_model=List[ContactOut])
async def sync_contacts(
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    try:
        return await ContactService.sync_contacts(db, adapter)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.get("/{jid}", response_model=ContactOut)
async def get_contact(jid: str, db: AsyncSession = Depends(get_db)):
    contact = await ContactService.get_contact(db, jid)
    if not contact:
        # Return minimal contact from JID if not yet in contacts table
        phone = jid.split("@")[0] if "@" in jid else jid
        return ContactOut(jid=jid, phone=phone)
    return contact


@router.post("/{jid}/block", response_model=ContactOut)
async def block_contact(
    jid: str,
    payload: BlockContactRequest,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    try:
        return await ContactService.set_blocked(db, adapter, jid, payload.block)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.get("/{jid}/avatar")
async def get_avatar(
    jid: str,
    db: AsyncSession = Depends(get_db),
    adapter: WhatsAppAdapter = Depends(get_adapter),
):
    from backend.app.database.models import Chat

    url = await adapter.get_profile_picture_url(jid)
    if url:
        contact = await db.get(Contact, jid)
        if contact:
            contact.avatar_url = url
        chat = await db.get(Chat, jid)
        if chat:
            chat.avatar_url = url
        await db.commit()
    return {"jid": jid, "avatar_url": url}
