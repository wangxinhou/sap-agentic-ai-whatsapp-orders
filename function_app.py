print("### FUNCTION_APP.PY LOADED ###")

import os
import logging
import azure.functions as func

app = func.FunctionApp()

# ---- queue names resolved at import time (safe, built-in only) ----
QUEUE_INBOUND = os.getenv("QUEUE_INBOUND", "whatsapp-inbound")
QUEUE_SAP = os.getenv("QUEUE_SAP", "ai-intent-outbound")

@app.function_name(name="healthz")
@app.route(route="healthz", auth_level=func.AuthLevel.ANONYMOUS, methods=["GET"])
def healthz(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse("OK", status_code=200)

@app.function_name(name="whatsapp_webhook")
@app.route(route="whatsapp_webhook", auth_level=func.AuthLevel.ANONYMOUS, methods=["POST"])
def whatsapp_webhook(req: func.HttpRequest) -> func.HttpResponse:
    try:
        from config.settings import get_settings
        from ingestion.whatsapp_webhook import handle_webhook
        settings = get_settings()
        return handle_webhook(req, settings)
    except Exception:
        logging.exception("whatsapp_webhook runtime error")
        return func.HttpResponse("Internal error", status_code=500)

@app.function_name(name="ai_worker")
@app.queue_trigger(arg_name="msg", queue_name=QUEUE_INBOUND, connection="AzureWebJobsStorage")
def ai_worker(msg: func.QueueMessage):
    try:
        from config.settings import get_settings
        from workers.ai_worker import handle_ai_worker
        settings = get_settings()
        handle_ai_worker(msg, settings)
    except Exception:
        logging.exception("ai_worker runtime error")

@app.function_name(name="sap_worker")
@app.queue_trigger(arg_name="msg", queue_name=QUEUE_SAP, connection="AzureWebJobsStorage")
def sap_worker(msg: func.QueueMessage):
    try:
        from config.settings import get_settings
        from workers.sap_worker import handle_sap_worker
        settings = get_settings()
        handle_sap_worker(msg, settings)
    except Exception:
        logging.exception("sap_worker runtime error")