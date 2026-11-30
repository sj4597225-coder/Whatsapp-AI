from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

AutomationActionType = Literal[
    "send_message",
    "ai_message",
    "toggle_ai_takeover",
    "send_sequence",
]


class AutomationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=500)
    icon: str = Field(default="⚡", max_length=16)
    color: str = Field(default="#10b981", max_length=32)
    action_type: AutomationActionType
    target_jids: List[str] = Field(..., min_length=1)
    payload: Dict[str, Any] = Field(default_factory=dict)


class AutomationUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=500)
    icon: Optional[str] = Field(default=None, max_length=16)
    color: Optional[str] = Field(default=None, max_length=32)
    action_type: Optional[AutomationActionType] = None
    target_jids: Optional[List[str]] = None
    payload: Optional[Dict[str, Any]] = None


class AutomationOut(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    icon: str
    color: str
    action_type: str
    target_jids: List[str]
    payload: Dict[str, Any]
    run_count: int
    last_run_at: Optional[datetime] = None
    created_at: datetime


class AutomationTriggerResult(BaseModel):
    automation_id: str
    name: str
    action_type: str
    targets_processed: int
    messages_sent: int
    details: List[str] = Field(default_factory=list)
