from domain.rules import decide

def route_after_ai(ai: dict, settings, sender: str) -> dict:
    d = decide(
        intent=ai.get("intent", "unknown"),
        confidence=float(ai.get("confidence", 0.0) or 0.0),
        sender=sender,
        whitelist=settings.APPROVER_WHITELIST,
        threshold=settings.AUTO_APPROVE_CONFIDENCE,
    )
    return {"action": d.action, "reason": d.reason}