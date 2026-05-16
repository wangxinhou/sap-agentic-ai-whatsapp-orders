import json
import os

from azure.data.tables import TableServiceClient
from azure.core.exceptions import ResourceNotFoundError


def _client():
    conn = os.environ["AzureWebJobsStorage"]
    table_name = os.environ.get("TABLE_DRAFT_NAME", "orderdrafts")
    return TableServiceClient.from_connection_string(conn).get_table_client(table_name)


def get_draft(draft_id: str) -> dict | None:
    try:
        entity = _client().get_entity("draft", draft_id)
        return json.loads(entity["payload"])
    except (ResourceNotFoundError, KeyError):
        return None


def update_draft_approval(draft_id: str, approval_status: str) -> dict | None:
    try:
        tc = _client()
        entity = tc.get_entity("draft", draft_id)
        draft = json.loads(entity["payload"])
        draft["approval_status"] = approval_status
        entity["payload"] = json.dumps(draft, ensure_ascii=False)
        tc.update_entity(entity)
        return draft
    except (ResourceNotFoundError, KeyError):
        return None


def _approver_key(approver: str) -> str:
    return approver.replace("whatsapp:", "").lstrip("+").replace("+", "")


def set_pending_approval(approver: str, draft_id: str) -> None:
    key = _approver_key(approver)
    entity = {"PartitionKey": "pending", "RowKey": key, "draft_id": draft_id}
    _client().upsert_entity(entity)


def get_pending_draft_id(approver: str) -> str | None:
    key = _approver_key(approver)
    try:
        entity = _client().get_entity("pending", key)
        return entity.get("draft_id")
    except ResourceNotFoundError:
        return None


def clear_pending_approval(approver: str) -> None:
    key = _approver_key(approver)
    try:
        _client().delete_entity("pending", key)
    except ResourceNotFoundError:
        pass
