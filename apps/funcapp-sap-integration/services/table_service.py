import json
import os

from azure.data.tables import TableServiceClient
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError


def _client():
    conn = os.environ["AzureWebJobsStorage"]
    table_name = os.environ.get("TABLE_DRAFT_NAME", "orderdrafts")
    svc = TableServiceClient.from_connection_string(conn)
    try:
        svc.create_table(table_name)
    except ResourceExistsError:
        pass
    return svc.get_table_client(table_name)


def save_draft(draft: dict) -> None:
    entity = {
        "PartitionKey": "draft",
        "RowKey": draft["draft_id"],
        "payload": json.dumps(draft, ensure_ascii=False),
    }
    _client().upsert_entity(entity)


def get_draft(draft_id: str) -> dict | None:
    try:
        entity = _client().get_entity("draft", draft_id)
        return json.loads(entity["payload"])
    except (ResourceNotFoundError, KeyError):
        return None
