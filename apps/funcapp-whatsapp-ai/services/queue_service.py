import os
from azure.storage.queue import QueueClient, TextBase64EncodePolicy

def send_message(queue_name: str, payload: str) -> None:
    qc = QueueClient.from_connection_string(
        os.environ["AzureWebJobsStorage"],
        queue_name,
        message_encode_policy=TextBase64EncodePolicy()
    )
    qc.send_message(payload)