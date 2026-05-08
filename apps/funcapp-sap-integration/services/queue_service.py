import os
from azure.storage.queue import QueueClient

def get_queue_client(queue_name: str) -> QueueClient:
    conn = os.environ["AzureWebJobsStorage"]
    return QueueClient.from_connection_string(conn, queue_name)

def send_json(queue_name: str, payload_json_str: str) -> None:
    qc = get_queue_client(queue_name)
    qc.send_message(payload_json_str)
