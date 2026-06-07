# CLAUDE.zh.md

本文件为 Claude Code (claude.ai/code) 提供在此代码库中工作的指引（中文版）。

## 常用命令

### 本地运行（需要两个终端）

```bash
# App 1 — WhatsApp AI 层
cd apps/funcapp-whatsapp-ai
pip install -r requirements.txt
func start

# App 2 — SAP 集成层
cd apps/funcapp-sap-integration
pip install -r requirements.txt
func start
```

### 部署到 Azure

```powershell
.\deploy.ps1                   # 部署两个 app
.\deploy.ps1 -Target app1      # 仅部署 funcapp-whatsapp-ai
.\deploy.ps1 -Target app2      # 仅部署 funcapp-sap-integration
```

底层调用：`func azure functionapp publish <name> --build remote`

### 首次本地配置

```bash
cp apps/funcapp-whatsapp-ai/local.settings.json.example apps/funcapp-whatsapp-ai/local.settings.json
cp apps/funcapp-sap-integration/local.settings.json.example apps/funcapp-sap-integration/local.settings.json
```

`local.settings.json` 已在 `.gitignore` 中，禁止提交。

---

## 架构

两个独立的 Azure Function App 之间仅通过 Azure Queue Storage 通信，没有直接 HTTP 调用或共享代码。

```
                    WhatsApp（用户）
                          │
                          │  POST /api/whatsapp_webhook
                          ▼
          ┌───────────────────────────────────────────┐
          │        funcapp-whatsapp-ai  (App 1)        │
          ├───────────────────────────────────────────┤
          │  whatsapp_webhook                          │
          │    · 接收 Twilio POST 请求                 │
          │    · 入队 [whatsapp-inbound]               │
          │                                            │
          │  ai_worker                                 │
          │    · 拦截审批人的 APPROVE / REJECT 回复    │
          │    · 调用 GPT-4o：提取意图 + 置信度        │
          │    · 执行自动审批门控                      │
          │    · 入队 [order-draft]                    │
          └──────────────────┬────────────────────────┘
                             │
                    [order-draft] 队列
                             │
                             ▼
          ┌───────────────────────────────────────────┐
          │      funcapp-sap-integration  (App 2)      │
          ├───────────────────────────────────────────┤
          │  sap_worker                                │
          │    · SAP Gate：拦截未审批的写操作          │
          │    · 按意图路由：                          │
          │        order_create  →  MOCK / OData / RFC │
          │        stock_check   →  MOCK / OData / RFC │
          │        order_status  →  MOCK / OData / RFC │
          │    · 入队 [sap-result]                     │
          └──────────────────┬────────────────────────┘
                             │
                    [sap-result] 队列
                             │
                             ▼
          ┌───────────────────────────────────────────┐
          │        funcapp-whatsapp-ai  (App 1)        │
          ├───────────────────────────────────────────┤
          │  sap_result_consumer                       │
          │    · 格式化结果消息                        │
          │    · 通过 Twilio 发送 WhatsApp 回复        │
          └──────────────────┬────────────────────────┘
                             │
                             ▼
                    WhatsApp（用户）
```

### 队列（Azure Queue Storage）

| 队列 | 生产者 | 消费者 |
|---|---|---|
| `whatsapp-inbound` | `whatsapp_webhook`（App 1） | `ai_worker`（App 1） |
| `order-draft` | `ai_worker`（App 1） | `sap_worker`（App 2） |
| `sap-result` | `sap_worker`（App 2） | `sap_result_consumer`（App 1） |

### 审批流程

`ai_worker` 在入队 `order-draft` 前决定 `approval_status`：
- **只读意图**（`stock_check`、`order_status`）：始终为 `APPROVED`，跳过审批
- **写操作意图**（`order_create`）：仅当发送方在白名单内且 GPT-4o 置信度 ≥ `AUTO_APPROVE_CONFIDENCE`（默认 0.92）时为 `APPROVED`，否则为 `PENDING`

App 2 的 `sap_gate.py` 强制执行此规则：非 APPROVED 状态的写意图会被拦截，结果以 `PENDING_APPROVAL` 状态入队 `sap-result`。

需要人工审批时：App 2 将草稿保存到 Azure Table Storage（`orderdrafts`），App 1 的 `sap_result_consumer` 向审批人发送 WhatsApp 请求其回复 `APPROVE` 或 `REJECT`。审批人回复后，App 1 的 webhook 在 `ai_worker` 中拦截，更新草稿状态并重新入队 `order-draft`。

### SAP 模式（由 `SAP_MODE` 环境变量控制）

| 值 | 说明 |
|---|---|
| `MOCK`（默认） | 返回模拟数据，无需连接 SAP |
| `ODATA` | 调用 SAP S/4HANA REST API（`API_SALES_ORDER_SRV`、`API_MATERIAL_STOCK_SRV`） |
| `RFC` | 通过 `pyrfc` 调用 SAP RFC/BAPI（`BAPI_SALESORDER_CREATEFROMDAT2`） |

模式切换在 `sap_worker.py` 中完成，三种模式共享相同的处理函数签名，切换模式无需修改其他代码。

### 关键配置项

**App 1**（`apps/funcapp-whatsapp-ai/settings.py`）：
- `APPROVER_WHITELIST` — 逗号分隔的 WhatsApp 号码，允许审批及自动审批
- `APPROVER_WHATSAPP` — 接收审批请求的号码
- `AUTO_APPROVE_CONFIDENCE` — 自动审批置信度阈值，0.0–1.0（默认 `0.92`）
- `AZURE_OPENAI_*` — 若未配置，退回使用 `openai_service.py` 中的简单文本解析器

**App 2**（`apps/funcapp-sap-integration/config/settings.py`）：
- `SAP_MODE` — `MOCK` / `ODATA` / `RFC`
- `SAP_BASE_URL`、`SAP_USERNAME`、`SAP_PASSWORD`、`SAP_APIKEY` — OData 连接凭证
- `SAP_RFC_*` — RFC 连接参数
- `SAP_SALES_ORG`、`SAP_DIST_CHANNEL`、`SAP_DIVISION`、`SAP_DOC_TYPE`、`SAP_PLANT`、`SAP_SOLD_TO_PARTY` — SAP 业务默认值，当 AI 无法从用户消息中提取时使用
