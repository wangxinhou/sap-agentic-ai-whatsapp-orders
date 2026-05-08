import json
import logging
import azure.functions as func

from settings import settings
from services.twilio_service import send_whatsapp

bp = func.Blueprint()

@bp.function_name(name="sap_result_consumer")
@bp.queue_trigger(arg_name="msg", queue_name="sap-result", connection="AzureWebJobsStorage")
def sap_result_consumer(msg: func.QueueMessage) -> None:
    raw = msg.get_body().decode("utf-8")
    logging.info("[APP1][sap_result] received sap-result: %s", raw)

    try:
        result = json.loads(raw)
    except Exception:
        result = {"status": "UNKNOWN", "message": raw}

    # try to locate sender from draft_echo if present
    sender = ""
    draft = result.get("draft_echo") or {}
    sender = draft.get("sender") or draft.get("From") or ""

    status = result.get("status", "UNKNOWN")
    sales_order = result.get("sales_order")
    message = result.get("message", "")

    # Build WhatsApp reply text
    if status == "OK":
        reply = f"✅ Order processed (POC). SalesOrder={sales_order or 'N/A'}"
    elif status == "PENDING_APPROVAL":
        reply = f"⏳ Pending manual approval (POC). {message}"
    else:
        reply = f"⚠️ Processing error (POC). {message}"

    # If we don't know sender, just log (still useful)
    if not sender:
        logging.warning("[APP1][sap_result] sender missing, cannot reply via Twilio. reply=%s", reply)
        return

    # Send back to WhatsApp via Twilio
    send_whatsapp(sender, reply)
    logging.info("[APP1][sap_result] replied to %s", sender)