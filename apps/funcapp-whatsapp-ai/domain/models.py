from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

@dataclass
class NormalizedInbound:
    channel: str = "whatsapp"
    sender: str = ""
    rawText: str = ""
    numMedia: int = 0
    meta: Dict[str, Any] = field(default_factory=dict)

@dataclass
class OrderDraft:
    sender: str = ""
    rawText: str = ""
    intent: str = "order_create"
    items: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.5
    approval_status: str = "PENDING"  # PENDING | APPROVED
    reason: str = ""
    meta: Dict[str, Any] = field(default_factory=dict)