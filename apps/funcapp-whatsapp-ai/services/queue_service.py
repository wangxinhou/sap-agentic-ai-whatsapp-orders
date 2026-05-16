import os
from azure.storage.queue import QueueClient

def send_message(queue_name: str, payload: str) -> None:
    qc = QueueClient.from_connection_string(
        os.environ["AzureWebJobsStorage"],
        queue_name,
    )
    qc.send_message(payload)