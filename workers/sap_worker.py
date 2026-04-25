import logging
import uuid
import time

def handle_sap_worker(msg, settings) -> None:
    from services.queue_service import decode_queue_message

    raw = msg.get_body().decode("utf-8")
    req = decode_queue_message(raw)

    # POC: mock SAP create
    time.sleep(0.1)
    so = f"SO-{uuid.uuid4().hex[:8].upper()}"
    logging.info(f"[SAP] mock created {so} for from={req.get('event',{}).get('from_number')}")
