# workers/sap_worker.py
import json
import logging
import azure.functions as func

from config.settings import settings
from services.queue_service import send_json
from services.sap_service import create_sales_order_mock, create_sales_order_odata
from domain.order_draft import OrderDraft
from domain.sap_gate import decide_sap_action

bp = func.Blueprint()

@bp.function_name(name="sap_worker")
@bp.queue_trigger(arg_name="msg", queue_name="order-draft", connection="AzureWebJobsStorage")
def handle_order_draft(msg: func.QueueMessage) -> None:
    raw = msg.get_body().decode("utf-8", errors="replace")
    logging.info("[APP2][sap_worker] received order-draft: %s", raw)

    # 1) Parse
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            payload = {"raw": payload}
    except Exception as e:
        logging.exception("[APP2][sap_worker] invalid JSON, treat as raw. err=%s", str(e))
        payload = {"raw": raw, "approval_status": "PENDING", "intent": "unknown"}

    # 2) Normalise model (optional but recommended)
    draft = OrderDraft.from_dict(payload).to_dict()

    sender = draft.get("sender", "")
    draft_id = draft.get("draft_id", "")

    # 3) HARD GATE (single source of truth)
    gate = decide_sap_action(draft)
    if not gate.allowed:
        if gate.requires_approval:
            from services.table_service import save_draft
            save_draft(draft)
        result = {
            "status": "PENDING_APPROVAL" if gate.requires_approval else "BLOCKED",
            "mode": "GATE",
            "sales_order": None,
            "message": gate.reason,
            "sender": sender,
            "draft_id": draft_id,
            "items": draft.get("items", []),
            "draft_echo": draft,
        }
        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.info("[APP2][sap_worker] gate blocked → sap-result (status=%s)", result["status"])
        return

    # 4) Allowed: call SAP
    try:
        if str(settings.SAP_MODE).upper() == "ODATA":
            sap_resp = create_sales_order_odata(draft)
            so = (sap_resp.get("d", {}) or {}).get("SalesOrder") or sap_resp.get("SalesOrder")
            result = {
                "status": "OK",
                "mode": "SAP-ODATA",
                "sales_order": so,
                "message": "Sales order created via SAP OData.",
                "sender": sender,
                "draft_id": draft_id,
                "draft_echo": draft,
                "sap_response": sap_resp,
            }
        else:
            sap_resp = create_sales_order_mock(draft)
            result = {
                "status": "OK",
                "mode": "POC-MOCK",
                "sales_order": sap_resp.get("SalesOrder"),
                "message": "Sales order created (mock).",
                "sender": sender,
                "draft_id": draft_id,
                "draft_echo": draft,
                "sap_response": sap_resp,
            }

        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.info("[APP2][sap_worker] pushed to sap-result (OK, so=%s)", result.get("sales_order"))

    except Exception as e:
        logging.exception("[APP2][sap_worker] SAP create failed: %s", str(e))
        result = {
            "status": "ERROR",
            "mode": str(settings.SAP_MODE).upper(),
            "sales_order": None,
            "message": str(e),
            "sender": sender,
            "draft_id": draft_id,
            "draft_echo": draft,
        }
        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.info("[APP2][sap_worker] pushed to sap-result (ERROR)")