import json
import logging
import azure.functions as func

from services.twilio_service import send_whatsapp
from settings import settings

bp = func.Blueprint()


def _fmt_items(items: list) -> str:
    if not items:
        return "(no items)"
    lines = []
    for it in items:
        if isinstance(it, dict):
            qty = it.get("qty") or it.get("quantity") or "?"
            desc = it.get("text") or it.get("description") or it.get("material") or "item"
            uom = it.get("uom") or ""
            lines.append(f"  • {qty} {uom} {desc}".strip())
        else:
            lines.append(f"  • {it}")
    return "\n".join(lines)


@bp.function_name(name="sap_result_consumer")
@bp.queue_trigger(
    arg_name="msg",
    queue_name="sap-result",
    connection="AzureWebJobsStorage"
)
def sap_result_consumer(msg: func.QueueMessage):
    logging.info("[APP1][sap-result] invoked, dequeue_count=%s", msg.dequeue_count)

    raw = msg.get_body().decode("utf-8")
    logging.info("[APP1][sap-result] raw=%s", raw[:500])

    payload = json.loads(raw)

    sender   = payload.get("sender", "")
    status   = payload.get("status", "UNKNOWN")
    message  = payload.get("message", "")
    draft_id = payload.get("draft_id", "")
    items    = payload.get("items") or []

    logging.info("[APP1][sap-result] status=%s sender=%s draft_id=%s", status, sender, draft_id)

    if not sender:
        logging.warning("[APP1][sap-result] missing sender, skip")
        return

    if status == "PENDING_APPROVAL":
        logging.info("[APP1][sap-result] sending pending notification to sender=%s", sender)
        send_whatsapp(
            to_number=sender,
            body=(
                f"⏳ Your order ({draft_id}) is pending manager approval.\n"
                "You will be notified once a decision is made."
            )
        )
        approver = settings.APPROVER_WHATSAPP
        if approver:
            items_text = _fmt_items(items)
            logging.info("[APP1][sap-result] sending approval request to approver=%s", approver)
            # Message 1: order details
            send_whatsapp(
                to_number=approver,
                body=(
                    f"📋 *Approval Request*\n"
                    f"Order: {draft_id}\n"
                    f"From: {sender}\n"
                    f"Items:\n{items_text}"
                )
            )
            # Message 2: single-word reply instructions
            send_whatsapp(
                to_number=approver,
                body="Reply *APPROVE* or *REJECT*"
            )
            try:
                from services.table_service import set_pending_approval
                set_pending_approval(approver, draft_id)
                logging.info("[APP1][sap-result] pending recorded for approver=%s draft=%s", approver, draft_id)
            except Exception as exc:
                logging.error("[APP1][sap-result] set_pending_approval failed: %s", exc)
                # Don't re-raise — WhatsApp already sent; crashing here causes duplicate messages
        else:
            logging.warning("[APP1][sap-result] APPROVER_WHATSAPP not set — approval notification skipped")
        return

    # All other statuses: send result to the original requester
    status_emoji = {"OK": "✅", "ERROR": "❌", "BLOCKED": "🚫", "REJECTED": "❌"}.get(status, "ℹ️")
    body = f"{status_emoji} SAP Result: {status}\n{message}"
    if status == "OK" and payload.get("sales_order"):
        body += f"\nSales Order: {payload['sales_order']}"

    logging.info("[APP1][sap-result] sending result to sender=%s", sender)
    send_whatsapp(to_number=sender, body=body)
    logging.info("[APP1][sap-result] reply sent to %s (status=%s)", sender, status)
