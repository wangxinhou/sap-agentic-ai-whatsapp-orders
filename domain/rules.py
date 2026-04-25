from dataclasses import dataclass
from typing import Set
from domain.intents import Intents

@dataclass(frozen=True)
class RuleDecision:
    action: str   # "auto" or "approval"
    reason: str

def decide(intent: str, confidence: float, sender: str, whitelist: Set[str], threshold: float) -> RuleDecision:
    whitelisted = sender in whitelist if whitelist else False

    if intent == Intents.SALES_ORDER_CREATE:
        if whitelisted and confidence >= threshold:
            return RuleDecision("auto", "create: high confidence & whitelisted")
        return RuleDecision("approval", "create requires approval")
    if intent in (Intents.INVENTORY_CHECK, Intents.SALES_ORDER_QUERY):
        return RuleDecision("auto", "read-only intent")
    return RuleDecision("approval", "unknown intent")