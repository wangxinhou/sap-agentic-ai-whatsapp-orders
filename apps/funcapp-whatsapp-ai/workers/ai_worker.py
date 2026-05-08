import json
import logging
import azure.functions as func

from settings import settings
from services.queue_service import send_message
from services.openai_service import extract_order
from domain.rules import should_auto_approve

bp = func.Blueprint()

@bp.function_name(name="ai_worker")
@bp.queue_trigger(arg_name="msg", queue_name="whatsapp-inbound", connection="AzureWebJobsStorage")
def ai_worker(msg: func.QueueMessage) -> None:
    raw = msg.get_body().decode("utf-8")
    logging.info("[APP1][ai_worker] received whatsapp-inbound: %s", raw)

    try:
        inbound = json.loads(raw)
    except Exception:
        inbound = {"sender": "", "rawText": raw, "numMedia": 0}

    sender = inbound.get("sender", "")
    text = inbound.get("rawText", "")

    items, confidence = extract_order(text)
    approval = "APPROVED" if should_auto_approve(confidence, sender) else "PENDING"

    draft = {
        "sender": sender,
        "rawText": text,
        "intent": "order_create",
        "items": items,
        "confidence": confidence,
        "approval_status": approval,
        "meta": {"source": "app1.ai_worker"}
    }

    send_message(settings.QUEUE_ORDER_DRAFT, json.dumps(draft, ensure_ascii=False))
    logging.info("[APP1][ai_worker] pushed order-draft (approval_status=%s, confidence=%.2f)", approval, confidence)
