# domain/approval_state.py
from __future__ import annotations
from enum import Enum


class ApprovalState(str, Enum):
    # core states
    PENDING = "PENDING"                 # draft created but not yet approved
    AWAITING_APPROVAL = "AWAITING_APPROVAL"  # approval request has been sent
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"

    # exceptional / audit-friendly states
    EXPIRED = "EXPIRED"                 # no response within TTL
    UNAUTHORIZED = "UNAUTHORIZED"       # response from non-whitelisted approver
    INVALID = "INVALID"                 # malformed payload / missing required fields

    @staticmethod
    def normalise(value: str | None, default: "ApprovalState" = None) -> "ApprovalState":
        if default is None:
            default = ApprovalState.PENDING
        if not value:
            return default
        v = str(value).strip().upper()
        for s in ApprovalState:
            if s.value == v:
                return s
        return ApprovalState.INVALID