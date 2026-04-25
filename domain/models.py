from pydantic import BaseModel, Field
from typing import Any, Dict, Optional
import time
import uuid

class InboundEvent(BaseModel):
    from_number: str = ""
    message_text: str = ""
    message_id: Optional[str] = None
    raw: Dict[str, Any] = Field(default_factory=dict)
    received_ts: float = Field(default_factory=lambda: time.time())
    correlation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))