from dataclasses import dataclass

@dataclass(frozen=True)
class Intents:
    SALES_ORDER_CREATE: str = "sales_order_create"
    INVENTORY_CHECK: str = "inventory_check"
    SALES_ORDER_QUERY: str = "sales_order_query"
    UNKNOWN: str = "unknown"