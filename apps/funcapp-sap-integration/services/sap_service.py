import json
import time
import logging
import requests
from requests.auth import HTTPBasicAuth
from config.settings import settings


# ---------------------------------------------------------------------------
# Shared HTTP session helpers
# ---------------------------------------------------------------------------

def _base_headers() -> dict:
    """Headers common to all SAP OData requests."""
    h = {"Accept": "application/json", "Content-Type": "application/json"}
    if settings.SAP_APIKEY:
        h["APIKey"] = settings.SAP_APIKEY
    return h


def _auth():
    if settings.SAP_USERNAME and settings.SAP_PASSWORD:
        return HTTPBasicAuth(settings.SAP_USERNAME, settings.SAP_PASSWORD)
    return None


def _base_url() -> str:
    return settings.SAP_BASE_URL.rstrip("/")


def _fetch_csrf_token(session: requests.Session, url: str) -> str:
    """
    SAP OData requires a CSRF token for POST/PUT/DELETE.
    Try fetching from the service document root first, then the given url.
    If the token returned is 'Required' or empty, return empty string (sandbox may not need it).
    """
    for fetch_url in [url, _base_url() + "/sap/opu/odata/sap/API_SALES_ORDER_SRV/"]:
        try:
            r = session.get(
                fetch_url,
                headers={**_base_headers(), "X-CSRF-Token": "Fetch"},
                auth=_auth(),
                timeout=15,
            )
            token = r.headers.get("X-CSRF-Token", "")
            if token and token.lower() not in ("required", "fetch"):
                logging.info("[OData] CSRF token fetched from %s", fetch_url)
                return token
        except Exception as exc:
            logging.warning("[OData] CSRF fetch failed for %s: %s", fetch_url, exc)
    logging.warning("[OData] CSRF token not available — proceeding without it")
    return ""


# ---------------------------------------------------------------------------
# Mock (always available, no external deps)
# ---------------------------------------------------------------------------

def create_sales_order_mock(draft: dict) -> dict:
    so = f"SIM{int(time.time())}"
    return {"SalesOrder": so, "Status": "Created (MOCK)", "Echo": draft}


def check_stock_mock(items: list) -> list:
    return [
        {
            "material":      it.get("material") or it.get("description") or "?",
            "available_qty": 999.0,
            "unit":          it.get("uom") or "EA",
            "plant":         settings.SAP_PLANT,
            "note":          "MOCK",
        }
        for it in items
    ]


def get_order_status_mock(order_number: str) -> dict:
    return {
        "order_number": order_number,
        "status_items": [{"item": "000010", "overall_status": "C", "note": "MOCK"}],
        "messages": [],
    }


# ---------------------------------------------------------------------------
# OData — Create Sales Order  (POST A_SalesOrder)
# ---------------------------------------------------------------------------

def create_sales_order_odata(draft: dict) -> dict:
    if not settings.SAP_BASE_URL:
        raise ValueError("SAP_BASE_URL is empty")

    collection_url = _base_url() + "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder"

    payload = {
        "SalesOrderType":       settings.SAP_DOC_TYPE,
        "SalesOrganization":    settings.SAP_SALES_ORG,
        "DistributionChannel":  settings.SAP_DIST_CHANNEL,
        "OrganizationDivision": settings.SAP_DIVISION,
        "SoldToParty":          settings.SAP_SOLD_TO_PARTY,
        "to_Item": {
            "results": [
                {
                    "SalesOrderItem":        str(i * 10).zfill(6),
                    "Material":              it.get("material") or "TG11",
                    "RequestedQuantity":     str(it.get("qty") or it.get("quantity") or 1),
                    "RequestedQuantityUnit": it.get("uom") or "EA",
                }
                for i, it in enumerate(draft.get("items") or [], start=1)
            ]
        },
    }

    session = requests.Session()
    csrf = _fetch_csrf_token(session, collection_url + "?$top=1")

    headers = {**_base_headers()}
    if csrf:
        headers["X-CSRF-Token"] = csrf
    r = session.post(
        collection_url,
        data=json.dumps(payload),
        headers=headers,
        auth=_auth(),
        timeout=30,
    )
    logging.info("[OData] POST A_SalesOrder → %s", r.status_code)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# OData — Check Stock  (GET A_MatlStkInAcctMod)
# ---------------------------------------------------------------------------

def check_stock_odata(items: list) -> list:
    """
    Query stock per material using API_MATERIAL_STOCK_SRV.
    Returns list of {material, available_qty, unit, plant}.
    """
    base = _base_url() + "/sap/opu/odata/sap/API_MATERIAL_STOCK_SRV/A_MatlStkInAcctMod"
    results = []

    for it in items:
        material = str(it.get("material") or it.get("description") or "").strip()
        if not material:
            continue
        try:
            params = {
                "$filter": f"Material eq '{material}' and Plant eq '{settings.SAP_PLANT}'",
                "$select": "Material,Plant,StorageLocation,MatlWrhsStkQtyInMatlBaseUnit",
                "$top": "5",
                "$format": "json",
            }
            r = requests.get(base, params=params, headers=_base_headers(),
                             auth=_auth(), timeout=15)
            r.raise_for_status()
            rows = r.json().get("d", {}).get("results", [])
            total = sum(
                float(row.get("MatlWrhsStkQtyInMatlBaseUnit") or 0)
                for row in rows
            )
            results.append({
                "material":      material,
                "available_qty": total,
                "unit":          it.get("uom") or "EA",
                "plant":         settings.SAP_PLANT,
            })
            logging.info("[OData] stock %s → %.2f", material, total)
        except Exception as exc:
            logging.warning("[OData] stock check failed for %s: %s", material, exc)
            results.append({"material": material, "error": str(exc)})

    return results


# ---------------------------------------------------------------------------
# OData — Order Status  (GET A_SalesOrder)
# ---------------------------------------------------------------------------

def get_order_status_odata(order_number: str) -> dict:
    """
    Fetch sales order header + items status from API_SALES_ORDER_SRV.
    """
    url = (
        _base_url()
        + f"/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder('{order_number}')"
    )
    params = {
        "$expand": "to_Item",
        "$select": "SalesOrder,OverallSDProcessStatus,OverallDeliveryStatus,OverallBillingStatus"
                   ",to_Item/SalesOrderItem,to_Item/OverallSDProcessStatus",
        "$format": "json",
    }
    r = requests.get(url, params=params, headers=_base_headers(),
                     auth=_auth(), timeout=15)
    logging.info("[OData] GET A_SalesOrder('%s') → %s", order_number, r.status_code)
    r.raise_for_status()
    d = r.json().get("d", {})

    items = [
        {
            "item":            row.get("SalesOrderItem", ""),
            "overall_status":  row.get("OverallSDProcessStatus", ""),
        }
        for row in (d.get("to_Item", {}).get("results") or [])
    ]
    return {
        "order_number":    order_number,
        "overall_status":  d.get("OverallSDProcessStatus", ""),
        "delivery_status": d.get("OverallDeliveryStatus", ""),
        "billing_status":  d.get("OverallBillingStatus", ""),
        "status_items":    items,
        "messages":        [],
    }


# ---------------------------------------------------------------------------
# RFC delegates (SAP_MODE=RFC)
# ---------------------------------------------------------------------------

def create_sales_order_rfc(draft: dict) -> dict:
    from services.rfc_service import create_sales_order
    return create_sales_order(draft)


def check_stock_rfc(items: list) -> list:
    from services.rfc_service import check_stock
    return check_stock(items)


def get_order_status_rfc(order_number: str) -> dict:
    from services.rfc_service import get_order_status
    return get_order_status(order_number)
