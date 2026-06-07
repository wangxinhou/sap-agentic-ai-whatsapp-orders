# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

### Run locally (two terminals required)

```bash
# App 1 — WhatsApp AI layer
cd apps/funcapp-whatsapp-ai
pip install -r requirements.txt
func start

# App 2 — SAP integration layer
cd apps/funcapp-sap-integration
pip install -r requirements.txt
func start
```

### Deploy to Azure

```powershell
.\deploy.ps1                   # both apps
.\deploy.ps1 -Target app1      # funcapp-whatsapp-ai only
.\deploy.ps1 -Target app2      # funcapp-sap-integration only
```

Both apps use `func azure functionapp publish <name> --build remote` under the hood.

### First-time local config

```bash
cp apps/funcapp-whatsapp-ai/local.settings.json.example apps/funcapp-whatsapp-ai/local.settings.json
cp apps/funcapp-sap-integration/local.settings.json.example apps/funcapp-sap-integration/local.settings.json
```

`local.settings.json` files are gitignored; never commit them.

---

## Architecture

Two independent Azure Function Apps communicate exclusively through Azure Queue Storage — they share no direct HTTP calls or imported code.

```
                    WhatsApp (User)
                          │
                          │  POST /api/whatsapp_webhook
                          ▼
          ┌───────────────────────────────────────────┐
          │        funcapp-whatsapp-ai  (App 1)        │
          ├───────────────────────────────────────────┤
          │  whatsapp_webhook                          │
          │    · receives Twilio POST                  │
          │    · enqueues to [whatsapp-inbound]        │
          │                                            │
          │  ai_worker                                 │
          │    · intercepts APPROVE / REJECT replies   │
          │    · calls GPT-4o: intent + confidence     │
          │    · applies auto-approve gate             │
          │    · enqueues to [order-draft]             │
          └──────────────────┬────────────────────────┘
                             │
                    [order-draft] queue
                             │
                             ▼
          ┌───────────────────────────────────────────┐
          │      funcapp-sap-integration  (App 2)      │
          ├───────────────────────────────────────────┤
          │  sap_worker                                │
          │    · SAP Gate: blocks unapproved writes    │
          │    · routes by intent:                     │
          │        order_create  →  MOCK / OData / RFC │
          │        stock_check   →  MOCK / OData / RFC │
          │        order_status  →  MOCK / OData / RFC │
          │    · enqueues to [sap-result]              │
          └──────────────────┬────────────────────────┘
                             │
                     [sap-result] queue
                             │
                             ▼
          ┌───────────────────────────────────────────┐
          │        funcapp-whatsapp-ai  (App 1)        │
          ├───────────────────────────────────────────┤
          │  sap_result_consumer                       │
          │    · formats result message                │
          │    · sends WhatsApp reply via Twilio       │
          └──────────────────┬────────────────────────┘
                             │
                             ▼
                    WhatsApp (User)
```

### Queues (Azure Queue Storage)

| Queue | Producer | Consumer |
|---|---|---|
| `whatsapp-inbound` | `whatsapp_webhook` (App 1) | `ai_worker` (App 1) |
| `order-draft` | `ai_worker` (App 1) | `sap_worker` (App 2) |
| `sap-result` | `sap_worker` (App 2) | `sap_result_consumer` (App 1) |

### Approval flow

`ai_worker` decides `approval_status` before enqueuing to `order-draft`:
- **Read-only intents** (`stock_check`, `order_status`): always `APPROVED`, bypass approval
- **Write intents** (`order_create`): `APPROVED` only if sender is whitelisted AND GPT-4o confidence ≥ `AUTO_APPROVE_CONFIDENCE` (default 0.92); otherwise `PENDING`

`sap_gate.py` in App 2 enforces this: write intents with non-APPROVED status are blocked and re-queued to `sap-result` as `PENDING_APPROVAL`.

When approval is needed: App 2 saves the draft to Azure Table Storage (`orderdrafts`), and App 1's `sap_result_consumer` sends the approver a WhatsApp asking for `APPROVE` or `REJECT`. The approver replies to App 1's webhook, which intercepts it in `ai_worker`, updates the draft, and re-enqueues it to `order-draft`.

### SAP modes (controlled by `SAP_MODE` env var)

| Value | Behaviour |
|---|---|
| `MOCK` (default) | Simulated responses, no SAP needed |
| `ODATA` | SAP S/4HANA REST APIs (`API_SALES_ORDER_SRV`, `API_MATERIAL_STOCK_SRV`) |
| `RFC` | SAP RFC/BAPI via `pyrfc` (`BAPI_SALESORDER_CREATEFROMDAT2`) |

The mode switch happens in `sap_worker.py` — all three share the same handler signature, so switching modes does not change any other code.

### Key settings

**App 1** (`apps/funcapp-whatsapp-ai/settings.py`):
- `APPROVER_WHITELIST` — comma-separated WhatsApp numbers allowed to approve and auto-approve
- `APPROVER_WHATSAPP` — number that receives approval requests
- `AUTO_APPROVE_CONFIDENCE` — float 0.0–1.0, threshold for auto-approval (default `0.92`)
- `AZURE_OPENAI_*` — if not set, falls back to a simple text parser in `openai_service.py`

**App 2** (`apps/funcapp-sap-integration/config/settings.py`):
- `SAP_MODE` — `MOCK` / `ODATA` / `RFC`
- `SAP_BASE_URL`, `SAP_USERNAME`, `SAP_PASSWORD`, `SAP_APIKEY` — OData credentials
- `SAP_RFC_*` — RFC connection parameters
- `SAP_SALES_ORG`, `SAP_DIST_CHANNEL`, `SAP_DIVISION`, `SAP_DOC_TYPE`, `SAP_PLANT`, `SAP_SOLD_TO_PARTY` — SAP business defaults used when AI cannot extract them from user messages
