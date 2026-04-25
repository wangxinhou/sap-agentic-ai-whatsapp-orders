import logging
import azure.functions as func

def handle_webhook(req: func.HttpRequest, settings) -> func.HttpResponse:
    try:
        from domain.models import InboundEvent
        from services.queue_service import enqueue_json
        from services.twilio_service import twiml_message

        form = req.form
        evt = InboundEvent(
            from_number=form.get("From", ""),
            message_text=form.get("Body", ""),
            message_id=form.get("MessageSid"),
            raw=dict(form),
        )

        enqueue_json(settings.QUEUE_INBOUND, evt.model_dump(), connection_name="AzureWebJobsStorage")

        return func.HttpResponse(
            twiml_message("✅ Received. Processing..."),
            mimetype="application/xml",
            status_code=200,
        )
    except Exception:
        logging.exception("handle_webhook error")
        return func.HttpResponse("Webhook error", status_code=500)