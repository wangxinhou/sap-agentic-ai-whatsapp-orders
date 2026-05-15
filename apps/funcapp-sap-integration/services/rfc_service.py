"""
RFC/BAPI wrapper for SAP ECC / NetWeaver.

Requires:
  1. SAP NW RFC SDK installed on the OS (nwrfcsdk).
     Download: https://support.sap.com/en/product/connectors/nwrfcsdk.html
  2. pyrfc Python package (pip install pyrfc).

Connection parameters come from config/settings.py (SAP_RFC_* env vars).
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from config.settings import settings


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------

def _conn():
    """Return an open pyrfc.Connection. Caller is responsible for closing."""
    try:
        from pyrfc import Connection
    except ImportError as exc:
        raise RuntimeError(
            "pyrfc not available. Install the SAP NW RFC SDK first, then: "
            "pip install pyrfc. See https://github.com/SAP/PyRFC"
        ) from exc

    if not settings.SAP_RFC_HOST:
        raise ValueError("SAP_RFC_HOST is not configured")
    if not settings.SAP_RFC_USER or not settings.SAP_RFC_PASSWORD:
        raise ValueError("SAP_RFC_USER / SAP_RFC_PASSWORD are not configured")

    return Connection(
        ashost=settings.SAP_RFC_HOST,
        sysnr=settings.SAP_RFC_SYSNR,
        client=settings.SAP_RFC_CLIENT,
        user=settings.SAP_RFC_USER,
        passwd=settings.SAP_RFC_PASSWORD,
        lang=settings.SAP_RFC_LANG,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sap_date(dt: Optional[datetime] = None) -> str:
    return (dt or datetime.today()).strftime("%Y%m%d")


def _pad_item(n: int) -> str:
    """SAP item number: 000010, 000020, …"""
    return str(n * 10).zfill(6)


def _extract_return_errors(return_table) -> List[str]:
    """Pull E/A-type messages from a BAPI RETURN table."""
    return [
        f"[{r.get('ID','')}:{r.get('NUMBER','')}] {r.get('MESSAGE','')}"
        for r in (return_table or [])
        if r.get("TYPE") in ("E", "A")
    ]


def _return_messages(return_table) -> List[Dict[str, str]]:
    return [
        {"type": r.get("TYPE", ""), "id": r.get("ID", ""),
         "number": r.get("NUMBER", ""), "message": r.get("MESSAGE", "")}
        for r in (return_table or [])
    ]


# ---------------------------------------------------------------------------
# 1. Create Sales Order — BAPI_SALESORDER_CREATEFROMDAT2
# ---------------------------------------------------------------------------

def create_sales_order(draft: Dict[str, Any]) -> Dict[str, Any]:
    """
    Creates a sales order via BAPI_SALESORDER_CREATEFROMDAT2.

    Required SAP master data (env vars):
      SAP_SALES_ORG, SAP_DIST_CHANNEL, SAP_DIVISION, SAP_DOC_TYPE,
      SAP_SOLD_TO_PARTY (customer number, padded to 10 digits by SAP).

    Each item in draft["items"] should have:
      material  – SAP material number (18 chars max)
      qty / quantity – numeric quantity
      uom – unit of measure (3 chars, e.g. "EA", "KG", "PC")

    Returns:
      {"SalesOrder": "0000000042", "messages": [...]}
    """
    sold_to = settings.SAP_SOLD_TO_PARTY
    ship_to = settings.SAP_SHIP_TO_PARTY or sold_to
    if not sold_to:
        raise ValueError("SAP_SOLD_TO_PARTY is not configured")

    req_date = _sap_date()

    order_items: List[Dict] = []
    schedules: List[Dict] = []

    for i, it in enumerate(draft.get("items") or [], start=1):
        itm_no = _pad_item(i)
        material = str(it.get("material") or it.get("description") or "").strip()[:18]
        qty = float(it.get("qty") or it.get("quantity") or 1)
        uom = str(it.get("uom") or "EA").strip()[:3].upper()

        order_items.append({
            "ITM_NUMBER": itm_no,
            "MATERIAL":   material,
            "TARGET_QU":  uom,
            **({"STORE_LOC": settings.SAP_STORAGE_LOC} if settings.SAP_STORAGE_LOC else {}),
        })
        schedules.append({
            "ITM_NUMBER": itm_no,
            "REQ_DATE":   req_date,
            "REQ_QTY":    qty,
        })

    conn = _conn()
    try:
        result = conn.call(
            "BAPI_SALESORDER_CREATEFROMDAT2",
            ORDER_HEADER_IN={
                "DOC_TYPE":   settings.SAP_DOC_TYPE,
                "SALES_ORG":  settings.SAP_SALES_ORG,
                "DISTR_CHAN": settings.SAP_DIST_CHANNEL,
                "DIVISION":   settings.SAP_DIVISION,
                "REQ_DATE_H": req_date,
                "PURCH_NO_C": draft.get("draft_id", "")[:35],
            },
            ORDER_PARTNERS=[
                {"PARTN_ROLE": "AG", "PARTN_NUMB": sold_to},
                {"PARTN_ROLE": "WE", "PARTN_NUMB": ship_to},
            ],
            ORDER_ITEMS_IN=order_items,
            ORDER_SCHEDULES_IN=schedules,
        )

        errors = _extract_return_errors(result.get("RETURN", []))
        if errors:
            # Rollback on BAPI errors
            conn.call("BAPI_TRANSACTION_ROLLBACK")
            raise RuntimeError("; ".join(errors))

        so = result.get("SALESDOCUMENT", "").strip()
        conn.call("BAPI_TRANSACTION_COMMIT", WAIT="X")
        logging.info("[RFC] create_sales_order → SO=%s", so)

        return {
            "SalesOrder": so,
            "messages": _return_messages(result.get("RETURN", [])),
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 2. Stock / Availability Check — BAPI_MATERIAL_AVAILABILITY
# ---------------------------------------------------------------------------

def check_stock(
    items: List[Dict[str, Any]],
    plant: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Calls BAPI_MATERIAL_AVAILABILITY for each item.

    Each entry in items should have:
      material – SAP material number
      uom      – unit of measure (default "EA")

    Returns list of:
      {"material": "...", "available_qty": 100.0, "unit": "EA", "plant": "1000"}
      or {"material": "...", "error": "..."}
    """
    plant = plant or settings.SAP_PLANT
    conn = _conn()
    try:
        results: List[Dict[str, Any]] = []
        for it in items:
            material = str(it.get("material") or it.get("description") or "").strip()
            uom = str(it.get("uom") or "EA").strip()[:3].upper()
            if not material:
                continue
            try:
                r = conn.call(
                    "BAPI_MATERIAL_AVAILABILITY",
                    PLANT=plant,
                    MATERIAL=material[:18].ljust(18),
                    UNIT=uom,
                )
                av_qty = float(r.get("AV_QTY_PLT") or 0)
                results.append({
                    "material":      material,
                    "available_qty": av_qty,
                    "unit":          uom,
                    "plant":         plant,
                })
                logging.info("[RFC] stock %s → %.2f %s", material, av_qty, uom)
            except Exception as exc:
                logging.warning("[RFC] stock check failed for %s: %s", material, exc)
                results.append({"material": material, "error": str(exc)})
        return results
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 3. Sales Order Status — BAPI_SALESORDER_GETSTATUS
# ---------------------------------------------------------------------------

def get_order_status(order_number: str) -> Dict[str, Any]:
    """
    Calls BAPI_SALESORDER_GETSTATUS for a given sales order number.

    Returns:
      {"order_number": "...", "status_items": [...], "messages": [...]}
    """
    padded = order_number.strip().zfill(10)
    conn = _conn()
    try:
        r = conn.call("BAPI_SALESORDER_GETSTATUS", SALESDOCUMENT=padded)
        status_items = [
            {
                "item":           row.get("ITM_NUMBER", "").strip(),
                "overall_status": row.get("GBSTA", ""),
                "delivery_status": row.get("LFSTA", ""),
                "billing_status": row.get("FKSTA", ""),
            }
            for row in (r.get("STATUS_DETAIL_INFORMATION") or [])
        ]
        logging.info(
            "[RFC] get_order_status(%s) → %d items", order_number, len(status_items)
        )
        return {
            "order_number": order_number,
            "status_items": status_items,
            "messages":     _return_messages(r.get("RETURN", [])),
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 4. Material Master lookup (helper for resolving description → material no.)
# ---------------------------------------------------------------------------

def find_material(description: str, max_rows: int = 5) -> List[Dict[str, Any]]:
    """
    Searches material master by description using BAPI_MATERIAL_GETLIST.
    Useful to resolve a free-text description to a real material number.

    Returns list of {"material": "...", "description": "..."}
    """
    conn = _conn()
    try:
        r = conn.call(
            "BAPI_MATERIAL_GETLIST",
            MATNRSELECTION=[{"SIGN": "I", "OPTION": "CP", "MATNR_LOW": "*"}],
            MAKTSELECTION=[{"SIGN": "I", "OPTION": "CP", "MAKTX_LOW": f"*{description[:20]}*"}],
        )
        materials = [
            {"material": row.get("MATERIAL", "").strip(),
             "description": row.get("MATL_DESC", "").strip()}
            for row in (r.get("MATNRLIST") or [])[:max_rows]
        ]
        logging.info("[RFC] find_material('%s') → %d hits", description, len(materials))
        return materials
    finally:
        conn.close()
