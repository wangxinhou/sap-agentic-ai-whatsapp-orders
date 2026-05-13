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
    try:
        raw = msg.get_body().decode("utf-8")
        logging.info("[APP1][sap-result] raw=%s", raw)

        payload = json.loads(raw)

        sender   = payload.get("sender", "")
        status   = payload.get("status", "UNKNOWN")
        message  = payload.get("message", "")
        draft_id = payload.get("draft_id", "")
        items    = payload.get("items") or []

        if not sender:
            logging.warning("[APP1][sap-result] missing sender, skip")
            return

        if status == "PENDING_APPROVAL":
            # Tell the requester their order is waiting
            send_whatsapp(
                to_number=sender,
                body=(
                    f"⏳ Your order ({draft_id}) requires manager approval.\n"
                    "You will be notified once a decision is made."
                )
            )
            # Notify the designated approver
            approver = settings.APPROVER_WHATSAPP
            if approver:
                items_text = _fmt_items(items)
                send_whatsapp(
                    to_number=approver,
                    body=(
                        f"📋 *Order Approval Needed*\n"
                        f"ID: {draft_id}\n"
                        f"From: {sender}\n"
                        f"Items:\n{items_text}\n\n"
                        f"Reply with:\n"
                        f"  APPROVE {draft_id}\n"
                        f"  REJECT {draft_id}"
                    )
                )
                logging.info("[APP1][sap-result] approval request sent to %s", approver)
            else:
                logging.warning("[APP1][sap-result] APPROVER_WHATSAPP not set — approval notification skipped")
            return

        # All other statuses: send result to the original requester
        status_emoji = {"OK": "✅", "ERROR": "❌", "BLOCKED": "🚫", "REJECTED": "❌"}.get(status, "ℹ️")
        body = f"{status_emoji} SAP Result: {status}\n{message}"
        if status == "OK" and payload.get("sales_order"):
            body += f"\nSales Order: {payload['sales_order']}"

        send_whatsapp(to_number=sender, body=body)
        logging.info("[APP1][sap-result] reply sent to %s (status=%s)", sender, status)

    except Exception:
        logging.exception("[APP1][sap-result] error processing message")
