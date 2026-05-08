import json
import logging
import azure.functions as func

from settings import settings
from services.queue_service import send_message

bp = func.Blueprint()

@bp.function_name(name="whatsapp_webhook")
@bp.route(route="whatsapp_webhook", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
def whatsapp_webhook(req: func.HttpRequest) -> func.HttpResponse:
    """
    Twilio inbound webhook -> enqueue whatsapp-inbound -> return TwiML quickly
    """
    try:
        sender = req.form.get("From", "")
        body = req.form.get("Body", "")
        num_media = int(req.form.get("NumMedia", "0") or "0")

        logging.info("[APP1][webhook] From=%s Body=%s NumMedia=%s", sender, body, num_media)

        payload = {
            "channel": "whatsapp",
            "sender": sender,
            "rawText": body,
            "numMedia": num_media
        }
        send_message(settings.QUEUE_WHATSAPP_INBOUND, json.dumps(payload, ensure_ascii=False))

        # Twilio expects quick response (TwiML)
        twiml = f"""<Response><Message>✅ Received. Processing (POC)...</Message></Response>"""
        return func.HttpResponse(twiml, mimetype="application/xml", status_code=200)

    except Exception as e:
        logging.exception("[APP1][webhook] error: %s", str(e))
        twiml = f"""<Response><Message>⚠️ Received. We are checking.</Message></Response>"""
        return func.HttpResponse(twiml, mimetype="application/xml", status_code=200)