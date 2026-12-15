# EnterpriseX AI – Intelligent Enterprise Automation & AI Platform

EnterpriseX AI is a modular, enterprise-grade AI automation platform built with Django, Django REST Framework, PostgreSQL, LangGraph, Qdrant, Celery/Redis, ML pipelines, simulated SAP S/4HANA OData services, and React.

> **Current Implementation Status**: **All 7 Phases Complete** (Django + DRF + PostgreSQL + JWT RBAC + Audit Logs + Simulated SAP S/4HANA + Qdrant Hybrid RAG + LangGraph Multi-Agent System + XGBoost/IsolationForest/PyTorch ML + Celery Automation + React/Vite/Tailwind Dashboard). See [DEVELOPMENT_PLAN.md](./DEVELOPMENT_PLAN.md) for architecture details.

---

## One-Click Launch (Windows)
Double-click **`start_enterprisex.bat`** in the project root (or run `.\start_enterprisex.bat` in PowerShell) to automatically detect local/Docker services, run migrations & seeders, start both Django (`8000`) and Vite (`5173`), and open the dashboard in your browser.
Double-click **`stop_enterprisex.bat`** to stop all running EnterpriseX AI services cleanly.

---

## Local Setup (Windows PowerShell)

### 1. Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
- Primary database mode in `.env` is `DB_ENGINE=postgresql`.
- Start PostgreSQL (plus Redis & Qdrant for upcoming phases) using Docker Compose:
  ```powershell
  docker compose up -d postgres
  ```
- If PostgreSQL/Docker is not yet installed on your laptop during early local testing, set `DB_ENGINE=sqlite` in `.env` as a temporary local fallback.

### 2. Activate Virtual Environment & Run Migrations
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py makemigrations
python manage.py migrate
python manage.py bootstrap_enterprise
python manage.py seed_sap_data
python manage.py seed_knowledge_base
python manage.py seed_ml_models
```

### 4. Run Backend Development Server & API Docs
```powershell
python manage.py runserver 8000
```
- Health Check: `http://127.0.0.1:8000/api/v1/health/`
- OpenAPI Swagger UI: `http://127.0.0.1:8000/api/v1/docs/`

### 5. Run React Frontend Dashboard (16 Pages)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173` and sign in with the bootstrapped accounts (`admin@enterprisex.local`, `manager@enterprisex.local`, `engineer@enterprisex.local`).

### 6. Run Automated Backend Tests
```powershell
cd backend
.\.venv\Scripts\pytest.exe -q
```

---

## Phase 1 Implemented Endpoints
- `GET  /api/v1/health/` – Service & database health check
- `GET  /api/v1/docs/` – Swagger UI OpenAPI documentation
- `POST /api/v1/auth/register/` – Self-registration (enforces `EMPLOYEE` role)
- `POST /api/v1/auth/login/` – JWT access + refresh login with role claims
- `POST /api/v1/auth/refresh/` – Rotating JWT refresh
- `POST /api/v1/auth/logout/` – Refresh token blacklisting
- `GET/PATCH /api/v1/auth/me/` – Current user profile
- `POST /api/v1/auth/change-password/` – Password change
- `GET  /api/v1/auth/roles/` – Role capabilities summary
- `CRUD /api/v1/accounts/users/` – Admin-only user & RBAC management (+ `activate`/`deactivate`)
- `CRUD /api/v1/enterprise/{companies,plants,departments,configs}/` – Organization structure with RBAC

## Phase 2 Implemented Endpoints (Audit Logs & Simulated SAP ERP)
- `GET  /api/v1/audit/{activities,sap-transactions,agent-executions,approvals,automations}/` – Immutable audit logs (Manager/Admin)
- `CRUD /api/v1/sap/connections/` + `POST /test/` – SAP connection configs (Admin)
- `GET  /api/v1/sap/mm/{materials,inventory,inventory/low-stock,vendors,purchase-requisitions,purchase-orders,goods-receipts}/`
- `GET  /api/v1/sap/pp/production-orders/`
- `GET  /api/v1/sap/pm/{equipment,maintenance-history,breakdowns,notifications,work-orders}/`
- `POST /api/v1/sap/pm/work-orders/draft/` & `POST /api/v1/sap/pm/work-orders/{id}/approve/` (human-approved SAP write)
- `GET  /api/v1/sap/fi/{invoices,expenses,transactions}/`
- `GET  /api/v1/sap/sd/{customers,sales-orders,deliveries}/`
- `GET  /api/v1/sap/odata/<EntitySet>/` – Simulated SAP S/4HANA OData v2 (`$filter`, `$orderby`, `$top`, `$skip`)

## Phase 3 Implemented Endpoints (Knowledge Base & Advanced RAG)
- `GET/POST/DELETE /api/v1/knowledge/documents/` – Multi-format upload (PDF, DOCX, TXT, CSV, XLSX), deduplication, versioning, RBAC
- `GET  /api/v1/knowledge/documents/{id}/versions/` – Document version lineage
- `POST /api/v1/knowledge/search/` – Hybrid retrieval (Qdrant dense + BM25 + RRF + Cross-Encoder reranking) with citations
- `POST /api/v1/knowledge/evaluate/` – Retrieval evaluation (`Precision@K`, `Recall@K`, `MRR`, `NDCG@K`)

## Phase 4 Implemented Endpoints (LLM & LangGraph Multi-Agent System)
- `POST /api/v1/agents/copilot/execute/` – Run LangGraph multi-agent orchestration (IntentRouter, SAPAgent, RAGAgent, MLAgent, AnalyticsAgent, MaintenanceAgent, ValidationAgent, ReportingAgent)
- `GET/PATCH /api/v1/agents/registry/` – Specialized agent registry
- `GET  /api/v1/agents/tools/` – Allowlisted tools & RBAC permissions
- `GET  /api/v1/agents/conversations/` – User-scoped conversation history
- `GET  /api/v1/agents/executions/` – Agent execution runs & traces

## Phase 5 Implemented Endpoints (ML Engine, Analytics & Predictive Maintenance)
- `GET  /api/v1/analytics/kpis/` – Live enterprise dashboard KPIs (computed from DB)
- `GET  /api/v1/analytics/{production,inventory}/` – Production loss & inventory analytics
- `GET  /api/v1/analytics/models/` & `POST /api/v1/analytics/models/train/` – ML model registry & XGBoost/Forecasting training
- `POST /api/v1/analytics/forecast/{inventory,production}/` – Demand & production output forecasts
- `GET  /api/v1/maintenance/health/` – Equipment health scores, anomaly status & failure risk
- `GET/POST /api/v1/maintenance/telemetry/` – Sensor telemetry ingestion with real-time Isolation Forest scoring
- `GET  /api/v1/maintenance/alerts/` + `POST /{id}/acknowledge/` & `/resolve/`
- `POST /api/v1/maintenance/models/train/` & `POST /api/v1/maintenance/predict/` – Isolation Forest + PyTorch training & explainable predictions

## Phase 6 Implemented Endpoints (Automation, Approvals, Notifications & Reports)
- `GET/POST /api/v1/automation/workflows/` + `POST /{id}/trigger/` – Idempotent scheduled/manual workflows
- `GET  /api/v1/automation/executions/` – Automation execution history
- `GET  /api/v1/automation/approvals/` + `POST /{id}/decide/` – Manager/Admin human-in-the-loop approval gate
- `GET  /api/v1/automation/notifications/` + `POST /{id}/read/` – Operational & approval notifications
- `GET  /api/v1/automation/reports/` + `GET /{id}/download/` – Generated PDF & Excel report downloads
