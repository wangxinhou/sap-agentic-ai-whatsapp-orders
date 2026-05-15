import os

def getenv(key: str, default: str = "") -> str:
    v = os.getenv(key)
    return v if v is not None and v != "" else default

class Settings:
    # queues
    QUEUE_ORDER_DRAFT = getenv("QUEUE_ORDER_DRAFT", "order-draft")
    QUEUE_SAP_RESULT  = getenv("QUEUE_SAP_RESULT", "sap-result")

    # SAP mode: MOCK | ODATA | RFC
    SAP_MODE = getenv("SAP_MODE", "MOCK")

    # --- OData settings (SAP_MODE=ODATA) ---
    SAP_BASE_URL   = getenv("SAP_BASE_URL", "").rstrip("/")
    SAP_ODATA_PATH = getenv("SAP_ODATA_PATH", "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder")
    SAP_USERNAME   = getenv("SAP_USERNAME", "")
    SAP_PASSWORD   = getenv("SAP_PASSWORD", "")
    SAP_APIKEY     = getenv("SAP_APIKEY", "")   # SAP API Business Hub sandbox key

    # --- RFC / BAPI settings (SAP_MODE=RFC) ---
    SAP_RFC_HOST     = getenv("SAP_RFC_HOST", "")        # e.g. "10.0.0.1" or "sap.company.com"
    SAP_RFC_SYSNR    = getenv("SAP_RFC_SYSNR", "00")     # 2-digit system number
    SAP_RFC_CLIENT   = getenv("SAP_RFC_CLIENT", "100")   # 3-digit client/mandant
    SAP_RFC_USER     = getenv("SAP_RFC_USER", "")
    SAP_RFC_PASSWORD = getenv("SAP_RFC_PASSWORD", "")
    SAP_RFC_LANG     = getenv("SAP_RFC_LANG", "EN")

    # SAP business defaults (used when AI cannot extract them)
    SAP_SALES_ORG    = getenv("SAP_SALES_ORG", "1000")   # VKORG
    SAP_DIST_CHANNEL = getenv("SAP_DIST_CHANNEL", "10")  # VTWEG
    SAP_DIVISION     = getenv("SAP_DIVISION", "00")       # SPART
    SAP_DOC_TYPE     = getenv("SAP_DOC_TYPE", "OR")       # AUART
    SAP_PLANT        = getenv("SAP_PLANT", "1000")        # WERKS
    SAP_STORAGE_LOC  = getenv("SAP_STORAGE_LOC", "")     # LGORT (optional)
    SAP_SOLD_TO_PARTY = getenv("SAP_SOLD_TO_PARTY", "")  # KUNNR of AG partner
    SAP_SHIP_TO_PARTY = getenv("SAP_SHIP_TO_PARTY", "")  # KUNNR of WE partner (falls back to sold-to)

    # approval state persistence
    TABLE_DRAFT_NAME = getenv("TABLE_DRAFT_NAME", "orderdrafts")

    # misc
    APP_NAME = getenv("APP_NAME", "funcapp-sap-integration")

settings = Settings()