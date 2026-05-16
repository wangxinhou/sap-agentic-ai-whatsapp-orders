# domain/sap_gate.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any

from domain.approval_state import ApprovalState


READ_ONLY_INTENTS = {
    "stock_check",
    "inventory_query",
    "inventory_check",
    "order_status",
    "order_status_query",
}

WRITE_INTENTS = {
    "order_create",
    "sales_order_create",
}


@dataclass
class SapGateDecision:
    allowed: bool
    reason: str
    requires_approval: bool


def decide_sap_action(draft: Dict[str, Any]) -> SapGateDecision:
    intent = str(draft.get("intent") or "unknown").strip().lower()
    approval = ApprovalState.normalise(draft.get("approval_status"))

    # Read-only: no approval needed, but still auditable
    if intent in READ_ONLY_INTENTS:
        return SapGateDecision(
            allowed=True,
            reason="Read-only intent: no approval required",
            requires_approval=False
        )

    # Write intent: must be approved
    if intent in WRITE_INTENTS:
        if approval == ApprovalState.APPROVED:
            return SapGateDecision(
                allowed=True,
                reason="Approved write intent",
                requires_approval=True
            )
        return SapGateDecision(
            allowed=False,
            reason=f"SAP write blocked: approval_status={approval.value}",
            requires_approval=True
        )

    # Unknown / ambiguous intent: block by default (safest)
    return SapGateDecision(
        allowed=False,
        reason=f"Blocked: unknown intent={intent}",
        requires_approval=True
    )