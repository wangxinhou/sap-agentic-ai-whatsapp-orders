import base64
import json
import logging
import re
from typing import Any, Dict, List, Tuple

import azure.functions as func

from settings import settings
from services.queue_service import send_message
from domain.rules import should_auto_approve, is_whitelisted

bp = func.Blueprint()

# Matches "APPROVE" / "REJECT" with optional trailing draft ID
_APPROVAL_RE = re.compile(r'^\s*(APPROVE|REJECT)(?:\s+(DRAFT-[A-F0-9]+))?\s*$', re.IGNORECASE)


def _handle_approval_response(sender: str, action: str, draft_id: str | None) -> None:
    from services.table_service import get_draft, update_draft_approval, get_pending_draft_id, clear_pending_approval
    from services.twilio_service import send_whatsapp

    if not draft_id:
        draft_id = get_pending_draft_id(sender)
    if not draft_id:
        send_whatsapp(to_number=sender, body="⚠️ No pending order found. Nothing to approve or reject.")
        logging.warning("[APP1][approval] no pending draft for %s", sender)
        return

    draft = get_draft(draft_id)
    if not draft:
        send_whatsapp(to_number=sender, body=f"⚠️ Draft {draft_id} not found or already processed.")
        logging.warning("[APP1][approval] %s requested by %s — not found in table", draft_id, sender)
        clear_pending_approval(sender)
        return

    if action == "APPROVE":
        updated = update_draft_approval(draft_id, "APPROVED")
        if updated:
            send_message(settings.QUEUE_ORDER_DRAFT, json.dumps(updated, ensure_ascii=False))
            send_whatsapp(to_number=sender, body=f"✅ {draft_id} approved. SAP order is being created.")
            logging.info("[APP1][approval] %s APPROVED by %s → re-queued to order-draft", draft_id, sender)
        else:
            send_whatsapp(to_number=sender, body=f"⚠️ Could not update {draft_id}. Please try again.")
            return
    else:
        draft["approval_status"] = "REJECTED"
        result = {
            "status": "REJECTED",
            "mode": "HUMAN",
            "sales_order": None,
            "message": "Order rejected by approver.",
            "sender": draft.get("sender", ""),
            "draft_id": draft_id,
            "draft_echo": draft,
        }
        send_message(settings.QUEUE_SAP_RESULT, json.dumps(result, ensure_ascii=False))
        send_whatsapp(to_number=sender, body=f"❌ {draft_id} rejected.")
        logging.info("[APP1][approval] %s REJECTED by %s", draft_id, sender)

    clear_pending_approval(sender)


# -----------------------------
# Helpers
# -----------------------------
def _safe_json_load(raw: str) -> Dict[str, Any]:
    try:
        return json.loads(raw)
    except Exception:
        return {"sender": "", "rawText": raw, "numMedia": 0}

def _get_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except Exception:
        return default

def _collect_twilio_media(inbound: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Supports:
      - Twilio style keys: MediaUrl0 / MediaContentType0
      - Or alternative lower-case: mediaUrl0 / mediaContentType0
      - Or list: inbound["media"] = [{"url":..., "contentType":...}, ...]
    """
    media: List[Dict[str, str]] = []

    # list style
    if isinstance(inbound.get("media"), list):
        for m in inbound["media"]:
            if isinstance(m, dict) and m.get("url"):
                media.append({
                    "url": m.get("url", ""),
                    "contentType": m.get("contentType", "") or ""
                })

    n = _get_int(inbound.get("numMedia", 0), 0)
    for i in range(n):
        url = inbound.get(f"MediaUrl{i}") or inbound.get(f"mediaUrl{i}") or ""
        ctype = inbound.get(f"MediaContentType{i}") or inbound.get(f"mediaContentType{i}") or ""
        if url:
            media.append({"url": url, "contentType": ctype or ""})

    return media

def _download_twilio_media(url: str) -> Tuple[bytes, str]:
    """
    Twilio MediaUrl is usually protected (requires Twilio basic auth).
    Needs TWILIO_ACCOUNT_SID & TWILIO_AUTH_TOKEN in App1 settings. 
    """
    import requests
    from requests.auth import HTTPBasicAuth

    sid = getattr(settings, "TWILIO_ACCOUNT_SID", "") or ""
    token = getattr(settings, "TWILIO_AUTH_TOKEN", "") or ""

    if not sid or not token:
        raise RuntimeError("Missing TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN for media download")

    r = requests.get(url, auth=HTTPBasicAuth(sid, token), timeout=30)
    r.raise_for_status()
    content_type = r.headers.get("Content-Type", "") or ""
    return r.content, content_type

def _is_image(content_type: str) -> bool:
    ct = (content_type or "").lower()
    return ct.startswith("image/") or ("jpeg" in ct) or ("png" in ct) or ("webp" in ct)

def _aoai_ready() -> bool:
    return bool(getattr(settings, "AZURE_OPENAI_ENDPOINT", "") and getattr(settings, "AZURE_OPENAI_API_KEY", "") and getattr(settings, "AZURE_OPENAI_DEPLOYMENT", ""))

def _call_gpt4o_extract(sender: str, text: str, images_data_urls: List[str]) -> Dict[str, Any]:
    """
    Calls Azure OpenAI GPT-4o with JSON-only output.
    Returns dict with fields:
      intent, items, confidence, needs_human_review, reason
    """
    from openai import AzureOpenAI

    client = AzureOpenAI(
        api_key=settings.AZURE_OPENAI_API_KEY,
        azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_version="2024-02-15-preview",
    )

    # System prompt: strict JSON
    sys = (
        "You are an enterprise order extraction engine.\n"
        "Return STRICT JSON only (no markdown), with schema:\n"
        "{\n"
        '  "intent": "order_create" | "stock_check" | "order_status" | "unknown",\n'
        '  "items": [ { "description": string, "quantity": number|null, "uom": string|null } ],\n'
        '  "confidence": number,  // 0.0 to 1.0\n'
        '  "needs_human_review": boolean,\n'
        '  "reason": string\n'
        "}\n"
        "Rules:\n"
        "- If details are missing/ambiguous, set needs_human_review=true and lower confidence.\n"
        "- If message is not an order, set items=[] and intent accordingly.\n"
    )

    user_content: List[Dict[str, Any]] = []
    if text and text.strip():
        user_content.append({"type": "text", "text": f"WhatsApp sender: {sender}\nMessage:\n{text.strip()}"})
    else:
        user_content.append({"type": "text", "text": f"WhatsApp sender: {sender}\nMessage: (no text)\nPlease infer from images if any."})

    # Attach images (data URLs)
    for data_url in images_data_urls[:2]:  # POC: cap to 2 images
        user_content.append({"type": "image_url", "image_url": {"url": data_url}})

    # JSON mode (best-effort). If Azure rejects response_format, we'll still parse.
    try:
        resp = client.chat.completions.create(
            model=settings.AZURE_OPENAI_DEPLOYMENT,
            messages=[
                {"role": "system", "content": sys},
                {"role": "user", "content": user_content},
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
    except Exception:
        resp = client.chat.completions.create(
            model=settings.AZURE_OPENAI_DEPLOYMENT,
            messages=[
                {"role": "system", "content": sys},
                {"role": "user", "content": user_content},
            ],
            temperature=0,
        )

    content = (resp.choices[0].message.content or "").strip()

    # Robust JSON parse
    try:
        return json.loads(content)
    except Exception:
        # Last resort: wrap as unknown
        return {
            "intent": "unknown",
            "items": [],
            "confidence": 0.2,
            "needs_human_review": True,
            "reason": f"Model output not JSON: {content[:200]}",
        }

# -----------------------------
# Main worker
# -----------------------------
@bp.function_name(name="ai_worker")
@bp.queue_trigger(arg_name="msg", queue_name="whatsapp-inbound", connection="AzureWebJobsStorage")
def ai_worker(msg: func.QueueMessage) -> None:
    raw = msg.get_body().decode("utf-8")
    logging.info("[APP1][ai_worker] received whatsapp-inbound: %s", raw)  # 

    inbound = _safe_json_load(raw)

    sender = inbound.get("sender", "") or inbound.get("From", "") or ""
    text = inbound.get("rawText", "") or inbound.get("Body", "") or ""
    num_media = _get_int(inbound.get("numMedia", 0), 0)

    # Short-circuit: approver responding to a pending approval request
    _approval_match = _APPROVAL_RE.match(text.strip() if text else "")
    if _approval_match and is_whitelisted(sender):
        raw_id = _approval_match.group(2)
        _handle_approval_response(
            sender=sender,
            action=_approval_match.group(1).upper(),
            draft_id=raw_id.upper() if raw_id else None,
        )
        return

    media_entries = _collect_twilio_media(inbound)

    meta: Dict[str, Any] = {
        "source": "app1.ai_worker",
        "numMedia": num_media,
        "mediaCount": len(media_entries),
        "mediaTypes": [],
        "mediaErrors": [],
        "model": "gpt4o" if _aoai_ready() else "fallback",
    }

    # Build image data URLs (download -> base64 -> data URL)
    images_data_urls: List[str] = []
    for i, m in enumerate(media_entries):
        if i >= 2:  # POC cap
            break
        url = m.get("url", "")
        ctype_hint = m.get("contentType", "")
        if not url:
            continue
        try:
            content, resp_ct = _download_twilio_media(url)
            ctype = (ctype_hint or resp_ct or "application/octet-stream")
            if _is_image(ctype):
                meta["mediaTypes"].append(ctype)
                b64 = base64.b64encode(content).decode("utf-8")
                # data URL is supported by GPT-4o image_url input
                images_data_urls.append(f"data:{ctype};base64,{b64}")
            else:
                meta["mediaTypes"].append(ctype)
                # For now: only image supported per your request
        except Exception as e:
            err = f"media[{i}] download failed: {str(e)}"
            meta["mediaErrors"].append(err)
            logging.warning("[APP1][ai_worker] %s", err)

    # 1) Call GPT-4o if configured, else keep behaviour stable (rule fallback)
    if _aoai_ready():
        ai = _call_gpt4o_extract(sender=sender, text=text, images_data_urls=images_data_urls)
        intent = ai.get("intent", "unknown") or "unknown"
        items = ai.get("items", []) or []
        confidence = float(ai.get("confidence", 0.0) or 0.0)
        needs_review = bool(ai.get("needs_human_review", False))
        reason = ai.get("reason", "") or ""
    else:
        # fallback: keep your existing behaviour stable (text only)
        from services.openai_service import extract_order  # your existing fallback parser 
        items, confidence = extract_order(text)
        intent = "order_create"
        needs_review = True if num_media > 0 else False
        reason = "AOAI not configured; used fallback text parser"

    # 2) Human-in-the-loop gate (business decision)
    # Read-only queries run immediately — no approval needed
    READ_ONLY = {"stock_check", "inventory_query", "inventory_check", "order_status", "order_status_query"}
    if intent in READ_ONLY:
        approval = "APPROVED"
    else:
        auto_ok = should_auto_approve(confidence, sender)  # whitelist + threshold gate
        approval = "APPROVED" if (auto_ok and not needs_review) else "PENDING"

    draft = {
        "sender": sender,
        "rawText": text,
        "intent": intent,
        "items": items,
        "confidence": confidence,
        "approval_status": approval,
        "reason": reason,
        "meta": meta,
    }

    send_message(settings.QUEUE_ORDER_DRAFT, json.dumps(draft, ensure_ascii=False))  # 
    logging.info(
        "[APP1][ai_worker] pushed order-draft (intent=%s, approval_status=%s, confidence=%.2f, media=%s)",
        intent, approval, confidence, meta.get("mediaTypes", []),
    )