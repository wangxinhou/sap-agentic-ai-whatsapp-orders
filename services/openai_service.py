import logging
from typing import Dict, Any
import json

def extract_intent(text: str, settings) -> Dict[str, Any]:
    if not settings.AZURE_OPENAI_ENDPOINT or not settings.AZURE_OPENAI_KEY:
        return {"intent": "unknown", "confidence": 0.0, "extracted": {"reason": "OpenAI not configured"}}

    try:
        from openai import AzureOpenAI  # lazy import

        client = AzureOpenAI(
            azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
            api_key=settings.AZURE_OPENAI_KEY,
            api_version=settings.AZURE_OPENAI_API_VERSION,
        )

        prompt = (
            "Return STRICT JSON with keys: intent, confidence, extracted.\n"
            "intent: sales_order_create | inventory_check | sales_order_query | unknown\n"
            f"Message: {text}\n"
        )

        resp = client.chat.completions.create(
            model=settings.AZURE_OPENAI_DEPLOYMENT,
            messages=[
                {"role": "system", "content": "Return JSON only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=250,
        )

        content = resp.choices[0].message.content or "{}"
        try:
            obj = json.loads(content)
            return {
                "intent": obj.get("intent", "unknown"),
                "confidence": float(obj.get("confidence", 0.0) or 0.0),
                "extracted": obj.get("extracted", {}),
            }
        except Exception:
            return {"intent": "unknown", "confidence": 0.0, "extracted": {"raw": content}}

    except Exception:
        logging.exception("OpenAI error")
        return {"intent": "unknown", "confidence": 0.0, "extracted": {"reason": "OpenAI error"}}