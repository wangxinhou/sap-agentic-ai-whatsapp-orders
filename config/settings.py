import os
from dataclasses import dataclass
from typing import Set, Optional


def _get(name: str, default: str = "") -> str:
    val = os.getenv(name, default)
    return val.strip() if isinstance(val, str) else default


def _get_set(name: str, default: str = "") -> Set[str]:
    raw = _get(name, default)
    if not raw:
        return set()
    return {x.strip() for x in raw.split(",") if x.strip()}


@dataclass(frozen=True)
class Settings:
    AZURE_STORAGE_CONNECTION: str

    QUEUE_INBOUND: str
    QUEUE_AI_OUT: str
    QUEUE_APPROVAL: str
    QUEUE_SAP: str

    AZURE_OPENAI_ENDPOINT: str
    AZURE_OPENAI_KEY: str
    AZURE_OPENAI_DEPLOYMENT: str
    AZURE_OPENAI_API_VERSION: str

    APPROVER_WHITELIST: Set[str]
    AUTO_APPROVE_CONFIDENCE: float

    SAP_BASE_URL: str
    SAP_AUTH_TYPE: str
    SAP_USER: str
    SAP_PASSWORD: str


_settings: Optional[Settings] = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings(
            AZURE_STORAGE_CONNECTION=_get("AzureWebJobsStorage"),

            QUEUE_INBOUND=_get("QUEUE_INBOUND", "whatsapp-inbound"),
            QUEUE_AI_OUT=_get("QUEUE_AI_OUT", "ai-out"),
            QUEUE_APPROVAL=_get("QUEUE_APPROVAL", "approval"),
            QUEUE_SAP=_get("QUEUE_SAP", "sap-outbound"),

            AZURE_OPENAI_ENDPOINT=_get("AZURE_OPENAI_ENDPOINT"),
            AZURE_OPENAI_KEY=_get("AZURE_OPENAI_KEY"),
            AZURE_OPENAI_DEPLOYMENT=_get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"),
            AZURE_OPENAI_API_VERSION=_get("AZURE_OPENAI_API_VERSION", "2024-06-01"),

            APPROVER_WHITELIST=_get_set("APPROVER_WHITELIST"),
            AUTO_APPROVE_CONFIDENCE=float(_get("AUTO_APPROVE_CONFIDENCE", "0.92") or 0.92),

            SAP_BASE_URL=_get("SAP_BASE_URL"),
            SAP_AUTH_TYPE=_get("SAP_AUTH_TYPE", "basic"),
            SAP_USER=_get("SAP_USER"),
            SAP_PASSWORD=_get("SAP_PASSWORD"),
        )
    return _settings