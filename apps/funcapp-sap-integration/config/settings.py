import os

def getenv(key: str, default: str = "") -> str:
    v = os.getenv(key)
    return v if v is not None and v != "" else default

class Settings:
    # queues
    QUEUE_ORDER_DRAFT = getenv("QUEUE_ORDER_DRAFT", "order-draft")
    QUEUE_SAP_RESULT  = getenv("QUEUE_SAP_RESULT", "sap-result")

    # SAP
    SAP_MODE = getenv("SAP_MODE", "MOCK")  # MOCK | ODATA
    SAP_BASE_URL = getenv("SAP_BASE_URL", "").rstrip("/")
    SAP_ODATA_PATH = getenv("SAP_ODATA_PATH", "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder")
    SAP_USERNAME = getenv("SAP_USERNAME", "")
    SAP_PASSWORD = getenv("SAP_PASSWORD", "")

    # approval state persistence
    TABLE_DRAFT_NAME = getenv("TABLE_DRAFT_NAME", "orderdrafts")

    # misc
    APP_NAME = getenv("APP_NAME", "funcapp-sap-integration")

settings = Settings()