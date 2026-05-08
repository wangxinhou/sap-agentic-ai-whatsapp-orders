import json
import logging
import azure.functions as func

from config.settings import settings
from services.queue_service import send_json
from services.sap_service import create_sales_order_mock, create_sales_order_odata

def handle_order_draft(msg: func.QueueMessage) -> None:
    raw = msg.get_body().decode("utf-8")
    logging.info("[APP2][sap_worker] received order-draft: %s", raw)

    try:
        draft = json.loads(raw)
    except Exception as e:
        logging.exception("[APP2][sap_worker] invalid JSON, treat as raw text. err=%s", str(e))
        draft = {"raw": raw, "approval_status": "PENDING"}

    approval_status = (draft.get("approval_status") or "PENDING").upper()

    # Gate: safest default for POC
    if approval_status != "APPROVED":
        result = {
            "status": "PENDING_APPROVAL",
            "mode": "GATE",
            "sales_order": None,
            "message": f"Draft not approved (approval_status={approval_status}).",
            "draft_echo": draft
        }
        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.info("[APP2][sap_worker] pushed result to sap-result (pending approval).")
        return

    # Approved: proceed
    try:
        if settings.SAP_MODE.upper() == "ODATA":
            sap_resp = create_sales_order_odata(draft)
            # best effort extraction (depends on SAP response shape)
            so = sap_resp.get("d", {}).get("SalesOrder") or sap_resp.get("SalesOrder")
            result = {
                "status": "OK",
                "mode": "SAP-ODATA",
                "sales_order": so,
                "message": "Sales order created via SAP OData.",
                "draft_echo": draft,
                "sap_response": sap_resp
            }
        else:
            sap_resp = create_sales_order_mock(draft)
            result = {
                "status": "OK",
                "mode": "POC-MOCK",
                "sales_order": sap_resp.get("SalesOrder"),
                "message": "Sales order created (mock).",
                "draft_echo": draft,
                "sap_response": sap_resp
            }

        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.info("[APP2][sap_worker] pushed result to sap-result (OK).")

    except Exception as e:
        logging.exception("[APP2][sap_worker] SAP create failed: %s", str(e))
        result = {
            "status": "ERROR",
            "mode": settings.SAP_MODE.upper(),
            "sales_order": None,
            "message": str(e),
            "draft_echo": draft
        }
        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.info("[APP2][sap_worker] pushed result to sap-result (ERROR).")