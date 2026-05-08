import re
from settings import settings

def _simple_parse(raw: str):
    """
    Rule-based parser fallback:
    - Split by comma/newline
    - Try to detect "<number> <unit> <desc>"
    """
    items = []
    parts = [p.strip() for p in re.split(r"[,;\n]+", raw) if p.strip()]
    for p in parts:
        m = re.match(r"^(?P<qty>\d+)\s*(?P<uom>[a-zA-Z]+)?\s*(?P<desc>.+)$", p)
        if m:
            qty = float(m.group("qty"))
            uom = (m.group("uom") or "").upper()
            desc = m.group("desc").strip()
            items.append({"text": p, "quantity": qty, "uom": uom, "material": None, "description": desc})
        else:
            items.append({"text": p, "quantity": None, "uom": None, "material": None, "description": p})
    confidence = 0.65 if items else 0.2
    return items, confidence

def extract_order(raw: str):
    """
    If AOAI env vars exist, you can later implement a real call.
    For now: fallback to rule-based parsing to keep POC stable.
    """
    # If AOAI not configured, fallback
    if not settings.AZURE_OPENAI_ENDPOINT or not settings.AZURE_OPENAI_API_KEY:
        return _simple_parse(raw)

    # Placeholder: keep stable. (You can later replace with real AOAI call)
    return _simple_parse(raw)