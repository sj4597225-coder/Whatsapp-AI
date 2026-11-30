from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ContactOut(BaseModel):
    jid: str
    phone: Optional[str] = None
    name: Optional[str] = None
    push_name: Optional[str] = None
    about: Optional[str] = None
    avatar_url: Optional[str] = None
    is_business: bool = False
    is_blocked: bool = False
    last_seen: Optional[datetime] = None
    is_online: bool = False

    model_config = {"from_attributes": True}


class BlockContactRequest(BaseModel):
    block: bool
