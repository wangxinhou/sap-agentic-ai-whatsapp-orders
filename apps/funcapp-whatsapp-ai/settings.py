import os

def getenv(key: str, default: str = "") -> str:
    v = os.getenv(key)
    return v if v is not None and v != "" else default

def parse_whitelist(raw: str) -> set[str]:
    if not raw:
        return set()
    return {x.strip().lower() for x in raw.split(",") if x.strip()}

def is_approver(sender: str, whitelist_raw: str) -> bool:
    wl = parse_whitelist(whitelist_raw)
    return sender.strip().lower() in wl

class Settings:
    APP_NAME = getenv("APP_NAME", "funcapp-whatsapp-ai")

    QUEUE_WHATSAPP_INBOUND = getenv("QUEUE_WHATSAPP_INBOUND", "whatsapp-inbound")
    QUEUE_ORDER_DRAFT = getenv("QUEUE_ORDER_DRAFT", "order-draft")
    QUEUE_SAP_RESULT = getenv("QUEUE_SAP_RESULT", "sap-result")

    # Twilio
    TWILIO_ACCOUNT_SID = getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN  = getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_FROM        = getenv("TWILIO_FROM", "whatsapp:+14155238886")

    # OpenAI (optional)
    AZURE_OPENAI_ENDPOINT   = getenv("AZURE_OPENAI_ENDPOINT", "")
    AZURE_OPENAI_API_KEY    = getenv("AZURE_OPENAI_API_KEY", "")
    AZURE_OPENAI_DEPLOYMENT = getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

    # rules
    APPROVER_WHITELIST = getenv("APPROVER_WHITELIST", "")
    AUTO_APPROVE_CONFIDENCE = float(getenv("AUTO_APPROVE_CONFIDENCE", "0.92"))

    # human-in-the-loop
    APPROVER_WHATSAPP = getenv("APPROVER_WHATSAPP", "")   # e.g. whatsapp:+6512345678
    TABLE_DRAFT_NAME  = getenv("TABLE_DRAFT_NAME", "orderdrafts")

settings = Settings()