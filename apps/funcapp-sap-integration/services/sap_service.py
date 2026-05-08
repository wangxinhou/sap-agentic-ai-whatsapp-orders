import json
import time
import requests
from requests.auth import HTTPBasicAuth
from config.settings import settings

def create_sales_order_mock(draft: dict) -> dict:
    # deterministic-ish mock
    so = f"SIM{int(time.time())}"
    return {
        "SalesOrder": so,
        "Status": "Created (MOCK)",
        "Echo": draft
    }

def create_sales_order_odata(draft: dict) -> dict:
    """
    Minimal OData create.
    You must map draft -> SAP payload properly later.
    For now, we keep a minimal skeleton.
    """
    if not settings.SAP_BASE_URL:
        raise ValueError("SAP_BASE_URL is empty")
    url = settings.SAP_BASE_URL + settings.SAP_ODATA_PATH

    # TODO: map your draft to real SAP A_SalesOrder payload
    payload = {
        "SalesOrderType": "OR",
        "SalesOrganization": "1000",
        "DistributionChannel": "10",
        "OrganizationDivision": "00",
        "SoldToParty": "1000123",
        "to_Item": []
    }

    # naive item mapping (placeholder)
    for it in (draft.get("items") or []):
        payload["to_Item"].append({
            "Material": it.get("material") or "MAT001",
            "RequestedQuantity": str(it.get("quantity") or 1),
            "RequestedQuantityUnit": it.get("uom") or "EA"
        })

    auth = HTTPBasicAuth(settings.SAP_USERNAME, settings.SAP_PASSWORD) if settings.SAP_USERNAME else None
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    r = requests.post(url, data=json.dumps(payload), headers=headers, auth=auth, timeout=30)
    r.raise_for_status()
    return r.json()
