import requests
from requests.auth import HTTPBasicAuth
from settings import settings

def send_whatsapp(to_number: str, body: str) -> None:
    """
    Send WhatsApp message via Twilio.
    Requires:
      TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM
    """
    if not settings.TWILIO_ACCOUNT_SID or not settings.TWILIO_AUTH_TOKEN:
        raise ValueError("Twilio credentials missing (TWILIO_ACCOUNT_SID/TWILIO_AUTH_TOKEN).")

    url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
    data = {
        "From": settings.TWILIO_FROM,
        "To": to_number,
        "Body": body
    }
    r = requests.post(url, data=data, auth=HTTPBasicAuth(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN), timeout=30)
    r.raise_for_status()