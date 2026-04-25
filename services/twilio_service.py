from xml.sax.saxutils import escape

def twiml_message(text: str) -> str:
    safe = escape(text or "")
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{safe}</Message></Response>'