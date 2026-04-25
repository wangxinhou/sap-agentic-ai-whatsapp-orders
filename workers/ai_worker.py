import logging

def handle_ai_worker(msg, settings) -> None:
    from services.queue_service import decode_queue_message, enqueue_json
    from services.openai_service import extract_intent
    from workers.approval_worker import route_after_ai

    raw = msg.get_body().decode("utf-8")
    evt = decode_queue_message(raw)

    sender = evt.get("from_number", "")
    text = evt.get("message_text", "")

    ai = extract_intent(text, settings=settings)
    decision = route_after_ai(ai, settings=settings, sender=sender)

    logging.info(f"[AI] intent={ai.get('intent')} conf={ai.get('confidence')} decision={decision}")

    if decision["action"] == "approval":
        enqueue_json(settings.QUEUE_APPROVAL, {"event": evt, "ai": ai, "decision": decision}, "AzureWebJobsStorage")
    else:
        enqueue_json(settings.QUEUE_SAP, {"event": evt, "ai": ai, "decision": decision}, "AzureWebJobsStorage")