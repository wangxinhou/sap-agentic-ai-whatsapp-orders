# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Two decoupled Azure Function Apps (Python) that connect WhatsApp to SAP S/4HANA via an AI agent:

- **`funcapp-whatsapp-ai`** (App 1) — channel + AI layer: receives Twilio webhooks, calls Azure OpenAI GPT-4o for intent extraction, manages human-in-the-loop approval over WhatsApp, sends results back to users.
- **`funcapp-sap-integration`** (App 2) — SAP layer: consumes order drafts from queue, enforces approval gate, routes to SAP via MOCK/OData/RFC, publishes results.

The apps communicate **exclusively through Azure Queue Storage** — they share no direct function calls or network connections.

## Commands

### Local Development

Each app is run independently with Azure Functions Core Tools v4:

```bash
# App 1 — WhatsApp/AI layer
cd apps/funcapp-whatsapp-ai
pip install -r requirements.txt
func start

# App 2 — SAP integration layer (separate terminal)
cd apps/funcapp-sap-integration
pip install -r requirements.txt
func start
```

Both require a `local.settings.json` (copy from `.example` and fill in values):
```bash
cp apps/funcapp-whatsapp-ai/local.settings.json.example apps/funcapp-whatsapp-ai/local.settings.json
cp apps/funcapp-sap-integration/local.settings.json.example apps/funcapp-sap-integration/local.settings.json
```

Set `SAP_MODE=MOCK` in App 2's `local.settings.json` to run without a real SAP system.

### Deploy to Azure (PowerShell)

```powershell
.\deploy.ps1              # deploy both apps
.\deploy.ps1 -Target app1 # deploy funcapp-whatsapp-ai only
.\deploy.ps1 -Target app2 # deploy funcapp-sap-integration only
```

Deployment uses `func azure functionapp publish <name> --build remote`.

### Local Storage Emulation (Azurite)

The root `AzuriteConfig` file contains the Azurite instance ID. Use Azurite for local Azure Storage emulation — set `AzureWebJobsStorage` to the Azurite connection string in `local.settings.json`.

## Architecture: Message Flow

```
WhatsApp → Twilio webhook (HTTP) → whatsapp-inbound queue
  → ai_worker (queue trigger) → order-draft queue
  → sap_worker (queue trigger) → sap-result queue
  → sap_result_consumer (queue trigger) → WhatsApp reply via Twilio
```

**Three Azure Storage Queues** act as the backbone:
- `whatsapp-inbound` — raw Twilio webhook payloads (App 1 → App 1)
- `order-draft` — `OrderDraft` JSON blobs (App 1 → App 2, and App 2 back to App 2 after approval)
- `sap-result` — SAP result JSON blobs (App 2 → App 1)

**Azure Table Storage** (`orderdrafts` table) is used for approval state persistence: drafts awaiting human approval are saved here; `pending` partition tracks which approver has which `draft_id` outstanding.

## Key Design Decisions

### Approval Gate (dual enforcement)

Approval logic runs in **both** apps:

1. **App 1 (`domain/rules.py`)**: `should_auto_approve()` — auto-approves if sender is in `APPROVER_WHITELIST` AND `confidence >= AUTO_APPROVE_CONFIDENCE` (default 0.92). Sets `approval_status` to `APPROVED` or `PENDING` on the draft before enqueuing.

2. **App 2 (`domain/sap_gate.py`)**: `decide_sap_action()` — hard gate before any SAP write. Read-only intents (`stock_check`, `order_status`, etc.) always pass. Write intents (`order_create`) must have `approval_status == APPROVED` or are blocked with `requires_approval=True`. Unknown intents are blocked by default.

When an `order-draft` is blocked with `requires_approval=True`, App 2 saves the draft to Table Storage and publishes a `PENDING_APPROVAL` result to the `sap-result` queue. App 1's `sap_result_consumer` then notifies the requester and sends an approval request to `APPROVER_WHATSAPP`. When the approver replies `APPROVE`/`REJECT`, App 1's `ai_worker` re-enqueues the draft to `order-draft` with `approval_status=APPROVED` for App 2 to process.

### SAP Mode Switching

Controlled entirely by the `SAP_MODE` env var in App 2. All three dispatch paths (`MOCK`, `ODATA`, `RFC`) are implemented in `services/sap_service.py`; RFC delegates to `services/rfc_service.py` (requires SAP NW RFC SDK and `pyrfc`, commented out in `requirements.txt`). The `sap_worker` uses a lambda `_MODE()` so the mode is re-read per invocation.

### GPT-4o Fallback

In App 1's `ai_worker`, if `AZURE_OPENAI_ENDPOINT`/`AZURE_OPENAI_API_KEY`/`AZURE_OPENAI_DEPLOYMENT` are all set, it calls GPT-4o with a strict JSON schema prompt for intent + item extraction. Otherwise it falls back to the rule-based `openai_service.extract_order()` (regex parser, no network call). The GPT-4o path supports multimodal input: Twilio media URLs are downloaded with Basic Auth and passed as base64 data URLs (capped at 2 images per request).

### Intent Classification

Intents defined in App 1 (`domain/intents.py`) and mirrored in App 2 (`domain/sap_gate.py`, `workers/sap_worker.py`):

| Intent | Type | SAP Action |
|--------|------|-----------|
| `order_create`, `sales_order_create` | write | `BAPI_SALESORDER_CREATEFROMDAT2` (RFC) or `POST A_SalesOrder` (OData) |
| `stock_check`, `inventory_query`, `inventory_check` | read | `BAPI_MATERIAL_AVAILABILITY` (RFC) or `GET A_MatlStkInAcctMod` (OData) |
| `order_status`, `order_status_query` | read | `BAPI_SALESORDER_GETSTATUS` (RFC) or `GET A_SalesOrder` (OData) |
| `unknown` | — | blocked |

### Data Models

Two `OrderDraft` dataclasses exist — one per app — with slightly different fields:
- **App 1 `domain/models.py`**: lightweight, used internally before queue dispatch
- **App 2 `domain/order_draft.py`**: canonical model with `draft_id`, `correlation_id`, `ApprovalState` enum, `created_at` — always reconstructed via `OrderDraft.from_dict()` on queue receive, which normalises field name variants (`qty`/`quantity`, `rawText`/`raw`)

`ApprovalState` (`domain/approval_state.py` in App 2) is a `str` Enum with states: `PENDING`, `AWAITING_APPROVAL`, `APPROVED`, `REJECTED`, `EXPIRED`, `UNAUTHORIZED`, `INVALID`. `ApprovalState.normalise()` maps any string → enum, defaulting to `PENDING`.

## Configuration Reference

All config is environment variable–based. Both apps read from `local.settings.json` locally and from Azure App Settings in production.

**App 1 key vars** (`apps/funcapp-whatsapp-ai/settings.py`):
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM` — Twilio credentials; `TWILIO_ACCOUNT_SID`/`TOKEN` also used to download protected Twilio media URLs
- `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_DEPLOYMENT` — Azure OpenAI; if any is blank, falls back to regex parser
- `APPROVER_WHITELIST` — comma-separated `whatsapp:+<number>` strings; controls both `is_whitelisted()` and `should_auto_approve()`
- `APPROVER_WHATSAPP` — single number that receives human approval requests
- `AUTO_APPROVE_CONFIDENCE` — float threshold (default `0.92`)
- `TABLE_DRAFT_NAME` — Azure Table name (default `orderdrafts`)

**App 2 key vars** (`apps/funcapp-sap-integration/config/settings.py`):
- `SAP_MODE` — `MOCK` (default) | `ODATA` | `RFC`
- OData: `SAP_BASE_URL`, `SAP_USERNAME`, `SAP_PASSWORD`, `SAP_APIKEY`
- RFC: `SAP_RFC_HOST`, `SAP_RFC_SYSNR`, `SAP_RFC_CLIENT`, `SAP_RFC_USER`, `SAP_RFC_PASSWORD`
- SAP business defaults: `SAP_SALES_ORG`, `SAP_DIST_CHANNEL`, `SAP_DIVISION`, `SAP_DOC_TYPE`, `SAP_PLANT`, `SAP_SOLD_TO_PARTY`, `SAP_SHIP_TO_PARTY`

Both apps share `AzureWebJobsStorage` (same storage account) and `QUEUE_ORDER_DRAFT`/`QUEUE_SAP_RESULT` queue name settings — these must match across both apps.

## OData CSRF Token Handling

For SAP OData POST requests (`create_sales_order_odata`), the code fetches a CSRF token via a `GET` with `X-CSRF-Token: Fetch` header before the POST. The fetch is attempted against the collection URL first, then the service document root. If the token comes back as `"Required"` or `"Fetch"` (sandbox behaviour), it proceeds without one — this is intentional.
