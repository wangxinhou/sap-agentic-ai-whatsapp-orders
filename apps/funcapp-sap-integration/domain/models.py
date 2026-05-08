from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

@dataclass
class OrderItem:
    material: Optional[str] = None
    description: Optional[str] = None
    quantity: Optional[float] = None
    uom: Optional[str] = None

@dataclass
class OrderDraft:
    source: str = "unknown"
    sender: Optional[str] = None
    rawText: Optional[str] = None
    items: List[OrderItem] = field(default_factory=list)

    approval_status: str = "PENDING"  # PENDING | APPROVED | REJECTED
    meta: Dict[str, Any] = field(default_factory=dict)

@dataclass
class SapResult:
    status: str = "UNKNOWN"           # OK | ERROR | PENDING_APPROVAL
    mode: str = "POC-MOCK"            # POC-MOCK | SAP-ODATA
    sales_order: Optional[str] = None
    message: Optional[str] = None
    draft_echo: Dict[str, Any] = field(default_factory=dict)
    sap_response: Dict[str, Any] = field(default_factory=dict)