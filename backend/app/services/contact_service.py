from typing import List, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database.models import Contact
from backend.app.integrations.whatsapp.adapter import WhatsAppAdapter
from backend.app.schemas.contact import ContactOut


class ContactService:
    @staticmethod
    async def list_contacts(
        db: AsyncSession,
        search: Optional[str] = None,
    ) -> List[ContactOut]:
        stmt = select(Contact)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Contact.name.ilike(pattern),
                    Contact.push_name.ilike(pattern),
                    Contact.phone.ilike(pattern),
                    Contact.jid.ilike(pattern),
                )
            )
        stmt = stmt.order_by(Contact.name, Contact.push_name, Contact.phone)
        result = await db.execute(stmt)
        return [ContactOut.model_validate(c) for c in result.scalars().all()]

    @staticmethod
    async def sync_contacts(db: AsyncSession, adapter: WhatsAppAdapter) -> List[ContactOut]:
        fetched = await adapter.fetch_contacts()
        for item in fetched:
            existing = await db.get(Contact, item.jid)
            if existing is None:
                existing = Contact(jid=item.jid)
                db.add(existing)
            existing.phone = item.phone or existing.phone
            existing.name = item.name or existing.name
            existing.push_name = item.push_name or existing.push_name
            existing.is_business = item.is_business
        await db.commit()
        return await ContactService.list_contacts(db)

    @staticmethod
    async def get_contact(db: AsyncSession, jid: str) -> Optional[ContactOut]:
        c = await db.get(Contact, jid)
        return ContactOut.model_validate(c) if c else None

    @staticmethod
    async def set_blocked(
        db: AsyncSession,
        adapter: WhatsAppAdapter,
        jid: str,
        block: bool,
    ) -> Optional[ContactOut]:
        await adapter.update_blocklist(jid, block)
        c = await db.get(Contact, jid)
        if c is None:
            c = Contact(jid=jid, phone=jid.split("@")[0] if "@" in jid else jid)
            db.add(c)
        c.is_blocked = block
        await db.commit()
        await db.refresh(c)
        return ContactOut.model_validate(c)
