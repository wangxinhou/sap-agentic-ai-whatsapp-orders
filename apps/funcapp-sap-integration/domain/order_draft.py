# domain/order_draft.py
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional
import time
import uuid

from domain.approval_state import ApprovalState


@dataclass
class OrderItem:
    text: str = ""
    material: Optional[str] = None
    qty: Optional[float] = None
    uom: Optional[str] = None


@dataclass
class OrderDraft:
    draft_id: str = field(default_factory=lambda: f"DRAFT-{uuid.uuid4().hex[:6].upper()}")
    correlation_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    channel: str = "whatsapp"
    sender: str = ""
    intent: str = "unknown"                 # e.g. order_create / inventory_query / order_status
    confidence: float = 0.0
    items: List[OrderItem] = field(default_factory=list)

    approval_status: ApprovalState = ApprovalState.PENDING
    approver: Optional[str] = None          # internal coordinator WhatsApp number

    raw: Dict[str, Any] = field(default_factory=dict)  # raw inbound payload
    meta: Dict[str, Any] = field(default_factory=dict) # trace fields
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["approval_status"] = self.approval_status.value
        return d

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "OrderDraft":
        items_raw = data.get("items") or []
        items: List[OrderItem] = []
        for it in items_raw:
            if isinstance(it, dict):
                items.append(OrderItem(
                    text=str(it.get("text") or it.get("description") or ""),
                    material=it.get("material"),
                    qty=it.get("qty") if it.get("qty") is not None else it.get("quantity"),
                    uom=it.get("uom"),
                ))
            else:
                items.append(OrderItem(text=str(it)))

        return OrderDraft(
            draft_id=str(data.get("draft_id") or f"DRAFT-{uuid.uuid4().hex[:10].upper()}"),
            correlation_id=str(data.get("correlation_id") or uuid.uuid4().hex),
            channel=str(data.get("channel") or "whatsapp"),
            sender=str(data.get("sender") or data.get("from") or ""),
            intent=str(data.get("intent") or "unknown"),
            confidence=float(data.get("confidence") or 0.0),
            items=items,
            approval_status=ApprovalState.normalise(data.get("approval_status")),
            approver=data.get("approver"),
            raw=(lambda r, rt: r if isinstance(r, dict) else {"raw": rt or r})(data.get("raw"), data.get("rawText")),
            meta=data.get("meta") if isinstance(data.get("meta"), dict) else {},
            created_at=float(data.get("created_at") or time.time()),
        )