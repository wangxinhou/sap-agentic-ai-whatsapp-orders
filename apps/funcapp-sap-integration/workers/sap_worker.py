import json
import logging
import azure.functions as func

from config.settings import settings
from services.queue_service import send_json
from services.sap_service import (
    create_sales_order_mock, create_sales_order_odata, create_sales_order_rfc,
    check_stock_mock, check_stock_odata, check_stock_rfc,
    get_order_status_mock, get_order_status_odata, get_order_status_rfc,
)
from domain.order_draft import OrderDraft
from domain.sap_gate import decide_sap_action

bp = func.Blueprint()

READ_ONLY_INTENTS = {"stock_check", "inventory_query", "inventory_check", "order_status", "order_status_query"}
WRITE_INTENTS = {"order_create", "sales_order_create"}

_MODE = lambda: str(settings.SAP_MODE).upper()


# ---------------------------------------------------------------------------
# Read-only: Stock check
# ---------------------------------------------------------------------------

def _handle_stock_check(draft: dict, sender: str, draft_id: str) -> None:
    items = draft.get("items") or []
    try:
        if _MODE() == "RFC":
            stock = check_stock_rfc(items)
        elif _MODE() == "ODATA":
            stock = check_stock_odata(items)
        else:
            stock = check_stock_mock(items)

        lines = []
        for s in stock:
            if "error" in s:
                lines.append(f"  {s['material']}: ERROR — {s['error']}")
            else:
                lines.append(f"  {s['material']}: {s['available_qty']} {s['unit']} (plant {s['plant']})")

        result = {
            "status":    "OK",
            "mode":      f"SAP-{_MODE()}",
            "sales_order": None,
            "message":   "Stock check:\n" + "\n".join(lines),
            "sender":    sender,
            "draft_id":  draft_id,
            "stock":     stock,
            "draft_echo": draft,
        }
    except Exception as exc:
        logging.exception("[APP2][sap_worker] stock_check failed: %s", exc)
        result = {
            "status": "ERROR", "mode": f"SAP-{_MODE()}",
            "sales_order": None, "message": str(exc),
            "sender": sender, "draft_id": draft_id, "draft_echo": draft,
        }

    send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
    logging.info("[APP2][sap_worker] stock_check → sap-result (status=%s)", result["status"])


# ---------------------------------------------------------------------------
# Read-only: Order status
# ---------------------------------------------------------------------------

def _extract_order_number(draft: dict) -> str:
    """Best-effort: look for an order number in items or raw text."""
    import re
    order_re = re.compile(r'^\d{7,10}$')

    for it in (draft.get("items") or []):
        if isinstance(it, dict):
            for key in ("order_number", "sales_order", "material", "description", "text"):
                v = str(it.get(key) or "").strip()
                if order_re.match(v):
                    return v

    # rawText key (direct from ai_worker) or raw.raw (after OrderDraft serialization)
    raw_text = str(draft.get("rawText") or "").strip()
    if not raw_text:
        raw = draft.get("raw")
        if isinstance(raw, dict):
            raw_text = str(raw.get("raw") or raw.get("rawText") or "").strip()

    m = re.search(r'\b(\d{7,10})\b', raw_text)
    return m.group(1) if m else ""


def _handle_order_status(draft: dict, sender: str, draft_id: str) -> None:
    order_number = _extract_order_number(draft)
    if not order_number:
        result = {
            "status": "ERROR", "mode": f"SAP-{_MODE()}",
            "sales_order": None,
            "message": "Could not extract a sales order number from your message. Please send the order number directly.",
            "sender": sender, "draft_id": draft_id, "draft_echo": draft,
        }
        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        return

    try:
        if _MODE() == "RFC":
            status = get_order_status_rfc(order_number)
        elif _MODE() == "ODATA":
            status = get_order_status_odata(order_number)
        else:
            status = get_order_status_mock(order_number)

        lines = [f"Order {order_number} status:"]
        for s in status.get("status_items") or []:
            lines.append(f"  Item {s.get('item','?')}: overall={s.get('overall_status','?')} "
                         f"delivery={s.get('delivery_status','?')} billing={s.get('billing_status','?')}")

        result = {
            "status":    "OK",
            "mode":      f"SAP-{_MODE()}",
            "sales_order": order_number,
            "message":   "\n".join(lines),
            "sender":    sender,
            "draft_id":  draft_id,
            "sap_status": status,
            "draft_echo": draft,
        }
    except Exception as exc:
        logging.exception("[APP2][sap_worker] order_status failed: %s", exc)
        result = {
            "status": "ERROR", "mode": f"SAP-{_MODE()}",
            "sales_order": None, "message": str(exc),
            "sender": sender, "draft_id": draft_id, "draft_echo": draft,
        }

    send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
    logging.info("[APP2][sap_worker] order_status → sap-result (status=%s)", result["status"])


# ---------------------------------------------------------------------------
# Write: Create Sales Order
# ---------------------------------------------------------------------------

def _handle_order_create(draft: dict, sender: str, draft_id: str) -> None:
    try:
        if _MODE() == "RFC":
            sap_resp = create_sales_order_rfc(draft)
            so = sap_resp.get("SalesOrder", "")
            result = {
                "status":    "OK",
                "mode":      "SAP-RFC",
                "sales_order": so,
                "message":   f"Sales order {so} created via SAP RFC/BAPI.",
                "sender":    sender,
                "draft_id":  draft_id,
                "draft_echo": draft,
                "sap_response": sap_resp,
            }
        elif _MODE() == "ODATA":
            sap_resp = create_sales_order_odata(draft)
            so = (sap_resp.get("d", {}) or {}).get("SalesOrder") or sap_resp.get("SalesOrder")
            result = {
                "status":    "OK",
                "mode":      "SAP-ODATA",
                "sales_order": so,
                "message":   "Sales order created via SAP OData.",
                "sender":    sender,
                "draft_id":  draft_id,
                "draft_echo": draft,
                "sap_response": sap_resp,
            }
        else:
            sap_resp = create_sales_order_mock(draft)
            result = {
                "status":    "OK",
                "mode":      "POC-MOCK",
                "sales_order": sap_resp.get("SalesOrder"),
                "message":   "Sales order created (mock).",
                "sender":    sender,
                "draft_id":  draft_id,
                "draft_echo": draft,
                "sap_response": sap_resp,
            }
    except Exception as exc:
        logging.exception("[APP2][sap_worker] order_create failed: %s", exc)
        result = {
            "status": "ERROR", "mode": _MODE(),
            "sales_order": None, "message": str(exc),
            "sender": sender, "draft_id": draft_id, "draft_echo": draft,
        }

    send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
    logging.info("[APP2][sap_worker] order_create → sap-result (status=%s, so=%s)",
                 result["status"], result.get("sales_order"))


# ---------------------------------------------------------------------------
# Queue trigger entry point
# ---------------------------------------------------------------------------

@bp.function_name(name="sap_worker")
@bp.queue_trigger(arg_name="msg", queue_name="order-draft", connection="AzureWebJobsStorage")
def handle_order_draft(msg: func.QueueMessage) -> None:
    raw = msg.get_body().decode("utf-8", errors="replace")
    logging.info("[APP2][sap_worker] received order-draft: %s", raw)

    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            payload = {"raw": payload}
    except Exception:
        logging.exception("[APP2][sap_worker] invalid JSON")
        payload = {"raw": raw, "approval_status": "PENDING", "intent": "unknown"}

    draft = OrderDraft.from_dict(payload).to_dict()
    sender   = draft.get("sender", "")
    draft_id = draft.get("draft_id", "")
    intent   = str(draft.get("intent") or "unknown").strip().lower()

    # SAP Gate: hard approval check for write operations
    gate = decide_sap_action(draft)
    if not gate.allowed:
        if gate.requires_approval:
            from services.table_service import save_draft
            save_draft(draft)
        result = {
            "status":    "PENDING_APPROVAL" if gate.requires_approval else "BLOCKED",
            "mode":      "GATE",
            "sales_order": None,
            "message":   gate.reason,
            "sender":    sender,
            "draft_id":  draft_id,
            "items":     draft.get("items", []),
            "draft_echo": draft,
        }
        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.info("[APP2][sap_worker] gate blocked → sap-result (status=%s)", result["status"])
        return

    # Route by intent
    if intent in {"stock_check", "inventory_query", "inventory_check"}:
        _handle_stock_check(draft, sender, draft_id)
    elif intent in {"order_status", "order_status_query"}:
        _handle_order_status(draft, sender, draft_id)
    elif intent in WRITE_INTENTS:
        _handle_order_create(draft, sender, draft_id)
    else:
        result = {
            "status": "BLOCKED", "mode": "GATE",
            "sales_order": None,
            "message": f"Unknown intent '{intent}', no SAP action taken.",
            "sender": sender, "draft_id": draft_id, "draft_echo": draft,
        }
        send_json(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        logging.warning("[APP2][sap_worker] unknown intent=%s → blocked", intent)
