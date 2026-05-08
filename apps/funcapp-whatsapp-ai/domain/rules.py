from settings import settings

def is_whitelisted(sender: str) -> bool:
    wl = [x.strip() for x in settings.APPROVER_WHITELIST.split(",") if x.strip()]
    return sender in wl if wl else False

def should_auto_approve(confidence: float, sender: str) -> bool:
    if is_whitelisted(sender) and confidence >= settings.AUTO_APPROVE_CONFIDENCE:
        return True
    return False