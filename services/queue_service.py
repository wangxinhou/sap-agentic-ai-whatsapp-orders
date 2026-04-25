import json
import os
from typing import Any, Dict

def _conn(connection_name: str) -> str:
    val = os.getenv(connection_name, "")
    if not val:
        raise RuntimeError(f"Missing env var: {connection_name}")
    return val

def enqueue_json(queue_name: str, payload: Dict[str, Any], connection_name: str = "AzureWebJobsStorage") -> None:
    from azure.storage.queue import QueueClient  # lazy import
    qc = QueueClient.from_connection_string(_conn(connection_name), queue_name)
    qc.send_message(json.dumps(payload, ensure_ascii=False))

def decode_queue_message(raw: str) -> Dict[str, Any]:
    return json.loads(raw)