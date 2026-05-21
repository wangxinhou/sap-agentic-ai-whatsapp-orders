# SAP Agentic AI — WhatsApp Order Processing

A production-ready POC that connects **WhatsApp** to **SAP S/4HANA** via an AI agent running on **Azure**. Users send orders, stock queries, or order status requests over WhatsApp in natural language. The AI extracts intent, routes to SAP, and replies — with a human-in-the-loop approval gate for write operations.

> Part of the **SAP Agentic AI Series** — real-world AI use cases built on SAP enterprise systems.

---

## What It Does

```
User (WhatsApp)
      │  "I need 50 units of material TG11"
      ▼
┌─────────────────────────┐        ┌──────────────────────────┐
│   funcapp-whatsapp-ai   │        │  funcapp-sap-integration  │
│                         │        │                           │
│  Twilio Webhook         │        │  SAP Gate                 │
│  → GPT-4o (intent +     │──────▶│  → Mock / OData / RFC     │
│    confidence extract)  │ Queue  │  → Sales Order / Stock    │
│  → Approval workflow    │◀──────│    / Order Status         │
│  → WhatsApp reply       │        │                           │
└─────────────────────────┘        └──────────────────────────┘
         │                                      │
    Azure Queue Storage            Azure Table Storage
    (whatsapp-inbound,             (order drafts +
     order-draft, sap-result)       approval state)
```

### Supported Intents

| User Message | Intent | SAP Action |
|---|---|---|
| "Order 50 units of TG11" | `order_create` | POST A_SalesOrder (OData) or BAPI_SALESORDER_CREATEFROMDAT2 (RFC) |
| "Check stock for material TG11" | `stock_check` | GET A_MatlStkInAcctMod (OData) |
| "What is the status of order 1234567" | `order_status` | GET A_SalesOrder (OData) |

### Approval Flow

```
Low confidence or new sender → PENDING
      │
      ▼
Approver receives WhatsApp: "Reply APPROVE or REJECT"
      │
      ▼
APPROVE → SAP order created → Requester notified
REJECT  → Order cancelled  → Requester notified

High confidence + whitelisted sender → Auto-approved (no human needed)
```

---

## Architecture

### Two Decoupled Azure Function Apps

**`funcapp-whatsapp-ai`** — Channel & AI layer
- Receives inbound WhatsApp via Twilio webhook
- Calls Azure OpenAI GPT-4o for intent + item extraction (text and images)
- Manages human-in-the-loop approval (APPROVE/REJECT over WhatsApp)
- Sends results back to the requester

**`funcapp-sap-integration`** — SAP layer
- Consumes order drafts from queue
- SAP Gate: enforces approval rules before any write
- Routes to SAP via three pluggable modes: `MOCK` / `ODATA` / `RFC`
- Publishes results back to the result queue

### Azure Services Used

| Service | Purpose |
|---|---|
| Azure Functions (Python) | Serverless compute for both apps |
| Azure Queue Storage | Async decoupling between apps |
| Azure Table Storage | Order draft + approval state persistence |
| Azure OpenAI (GPT-4o) | Intent extraction, multimodal (image) support |
| Application Insights | End-to-end logging and tracing |
| Twilio WhatsApp API | WhatsApp message send/receive |

---

## SAP Integration Modes

Switch between modes via the `SAP_MODE` environment variable:

| Mode | Description | Use Case |
|---|---|---|
| `MOCK` | Returns simulated SAP data | Demo, CI/CD, no SAP access needed |
| `ODATA` | SAP S/4HANA OData APIs (REST) | SAP BTP / API Business Hub sandbox or production |
| `RFC` | SAP RFC/BAPI via pyrfc | Direct SAP system access |

OData APIs used:
- `API_SALES_ORDER_SRV` — create and query sales orders
- `API_MATERIAL_STOCK_SRV` — real-time stock levels

---

## Project Structure

```
├── apps/
│   ├── funcapp-whatsapp-ai/          # App 1: Channel + AI
│   │   ├── ingestion/
│   │   │   └── whatsapp_webhook.py   # Twilio inbound webhook
│   │   ├── workers/
│   │   │   ├── ai_worker.py          # GPT-4o intent extraction + approval
│   │   │   └── sap_result_consumer.py # Result → WhatsApp reply
│   │   ├── domain/
│   │   │   └── rules.py              # Auto-approve / whitelist logic
│   │   └── services/
│   │       ├── twilio_service.py
│   │       ├── queue_service.py
│   │       └── table_service.py
│   │
│   └── funcapp-sap-integration/      # App 2: SAP layer
│       ├── workers/
│       │   └── sap_worker.py         # Routes to SAP by intent
│       ├── services/
│       │   ├── sap_service.py        # Mock / OData / RFC implementations
│       │   └── rfc_service.py        # pyrfc BAPI calls
│       └── domain/
│           ├── sap_gate.py           # Approval enforcement
│           └── order_draft.py        # Draft model
│
├── deploy.ps1                        # One-command Azure deployment
└── .gitignore                        # Excludes all secrets (local.settings.json)
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- [Azure Functions Core Tools v4](https://learn.microsoft.com/en-us/azure/azure-functions/functions-run-local)
- Azure subscription with: Function Apps, Storage Account, Azure OpenAI
- Twilio account with WhatsApp sandbox enabled
- SAP S/4HANA sandbox (optional — use `SAP_MODE=MOCK` to run without SAP)

### Local Setup

```bash
# Clone
git clone https://github.com/wangxinhou/sap-agentic-ai-whatsapp-orders.git
cd sap-agentic-ai-whatsapp-orders

# Configure App 1
cp apps/funcapp-whatsapp-ai/local.settings.json.example \
   apps/funcapp-whatsapp-ai/local.settings.json
# Edit and fill in your values

# Configure App 2
cp apps/funcapp-sap-integration/local.settings.json.example \
   apps/funcapp-sap-integration/local.settings.json
# Edit and fill in your values

# Start App 1
cd apps/funcapp-whatsapp-ai
pip install -r requirements.txt
func start

# Start App 2 (new terminal)
cd apps/funcapp-sap-integration
pip install -r requirements.txt
func start
```

Point your Twilio WhatsApp sandbox webhook to:
```
https://<your-function-url>/api/whatsapp_webhook
```

### Deploy to Azure

```powershell
.\deploy.ps1          # deploys both apps
.\deploy.ps1 -Target app1   # deploys funcapp-whatsapp-ai only
.\deploy.ps1 -Target app2   # deploys funcapp-sap-integration only
```

---

## Configuration Reference

See [`apps/funcapp-whatsapp-ai/local.settings.json.example`](apps/funcapp-whatsapp-ai/local.settings.json.example) and [`apps/funcapp-sap-integration/local.settings.json.example`](apps/funcapp-sap-integration/local.settings.json.example) for all required environment variables.

Key settings:

| Variable | Description |
|---|---|
| `APPROVER_WHITELIST` | Comma-separated WhatsApp numbers that can approve orders |
| `APPROVER_WHATSAPP` | Number that receives approval requests |
| `AUTO_APPROVE_CONFIDENCE` | Confidence threshold for auto-approval (0.0–1.0, default 0.92) |
| `SAP_MODE` | `MOCK` / `ODATA` / `RFC` |

---

## Extending This POC

This project is designed as a foundation. Natural next steps:

### More SAP Modules
- **MM (Procurement)** — purchase requisitions, vendor management
- **PP (Production Planning)** — production orders, MRP queries
- **FI (Finance)** — invoice queries, payment status
- **EWM (Warehouse)** — stock transfers, goods receipt

### More Channels
- Microsoft Teams
- Email (via Azure Communication Services)
- LINE, Telegram
- SAP Fiori / BTP web app

### Agentic AI Upgrades
- **Multi-agent orchestration** — specialist agents per SAP module, coordinated by an orchestrator
- **Memory** — customer/user context across sessions (Azure Cosmos DB)
- **Proactive notifications** — agent monitors SAP events and pushes alerts
- **MCP Server** — expose SAP capabilities as a Model Context Protocol server for any AI client

### Enterprise Hardening
- Azure Key Vault for secrets
- Azure API Management for SAP OData gateway
- Microsoft Entra ID authentication
- End-to-end audit trail in Azure Monitor

---

## SAP Agentic AI Series

| Repo | Description | Status |
|---|---|---|
| **sap-agentic-ai-whatsapp-orders** | WhatsApp → SAP S/4HANA order processing | 
| sap-agentic-ai-procurement | Autonomous procurement & replenishment agent | 
| sap-agentic-ai-customer-service | Multi-channel customer service agent | 
| sap-agentic-ai-store-operations | Store operations intelligence & automation | 

---

## Author

**Adrian Wang** — SAP Enterprise Architect  
Exploring practical Agentic AI use cases on SAP enterprise systems.

- [LinkedIn](https://www.linkedin.com/in/adrianwangxinhou)
- [SAP Community](https://community.sap.com)
- [GitHub](https://github.com/wangxinhou)

---

## License

MIT
