# EnterpriseX AI – Complete Phased Development Plan

## Current Environment Snapshot (Inspected)
- **OS**: Windows (PowerShell 5.1)
- **Python**: 3.12.10
- **Node.js**: v26.13.1
- **Docker / PostgreSQL / Redis / Qdrant / Ollama**: Not currently installed on PATH or running as Windows services.
  - `docker-compose.yml` will define PostgreSQL 16, Redis 7, and Qdrant for full containerized parity.
  - Django is configured for **PostgreSQL** (`psycopg[binary]`) as the primary database, with an explicit opt-in `DB_ENGINE=sqlite` setting for local offline development/testing when PostgreSQL is not running yet.

---

## Target Architecture (Modular Monolith)
```text
project3/
├── backend/
│   ├── config/                 # Django settings, URLs, WSGI/ASGI, OpenAPI
│   ├── apps/
│   │   ├── accounts/           # Users, JWT auth, RBAC, permissions
│   │   ├── enterprise/         # Company, Plant, Department, BusinessConfig
│   │   ├── sap_integration/    # Phase 2: OData mock SAP MM/PP/PM/FI/SD
│   │   ├── audit_logs/         # Phase 2: Immutable user, AI, SAP, approval logs
│   │   ├── knowledge_base/     # Phase 3: Document ingestion & RAG APIs
│   │   ├── analytics/          # Phase 5: Production/Inventory KPIs & BI
│   │   ├── predictive_maintenance/ # Phase 5: Health, anomalies, downtime
│   │   ├── ai_agents/          # Phase 4: LangGraph orchestration & history
│   │   └── automation/         # Phase 6: Celery jobs, approvals, alerts
│   ├── ai_engine/              # Independent AI/RAG/ML/LLM package (decoupled from views)
│   │   ├── llm/
│   │   ├── rag/
│   │   ├── embeddings/
│   │   ├── agents/
│   │   └── ml_models/
│   ├── manage.py
│   └── requirements.txt
├── frontend/                   # Phase 7: React + Vite + Tailwind + Recharts
├── datasets/                   # Synthetic enterprise & ML datasets
├── documents/                  # Sample SOPs, manuals, procurement docs
├── models/                     # Persisted & versioned ML artifacts
├── tests/                      # Cross-module & E2E integration tests
├── scripts/                    # Seeders & helper scripts
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Phased Execution Roadmap

### Phase 1: Core Foundation, PostgreSQL, Auth & RBAC (CURRENT)
- Project structure, `.env.example`, `docker-compose.yml` (PostgreSQL, Redis, Qdrant), `README.md`.
- Python virtual environment (`backend/.venv`) with pinned Phase 1 dependencies.
- Django + DRF + SimpleJWT + `drf-spectacular` (OpenAPI/Swagger) + `django-cors-headers` + rate limiting.
- `accounts` app:
  - Custom `User` model (UUID PK, email auth, `ADMIN` / `MANAGER` / `EMPLOYEE` roles, plant/department scope, active status).
  - JWT register, login, refresh, logout (token blacklisting), current user profile, password change.
  - Admin-only user management (list, inspect, update role/department/active status).
  - Reusable RBAC permission classes (`IsAdminRole`, `IsManagerOrAdmin`, `IsEmployeeOrAbove`, object-level ownership).
- `enterprise` app (core foundation):
  - `Company`, `Plant`, `Department`, `BusinessConfig` models & RBAC-protected REST endpoints.
- Unit & integration tests covering auth, JWT lifecycle, RBAC enforcement, rate limiting/validation, and enterprise models.

### Phase 2: Audit Logging & Simulated SAP ERP (MM, PP, PM, FI, SD)
- `audit_logs` app: immutable audit trail for API actions, auth events, SAP transactions, AI runs, and approvals.
- `sap_integration` app:
  - Abstract `BaseSAPConnector` interface + `MockSAPService` implementations (swappable for real SAP S/4HANA OData later).
  - OData-inspired REST endpoints (`d/results`, `$top`, `$skip`, `$filter`, `$orderby`) for MM, PP, PM, FI, SD.
  - Synthetic realistic industrial dataset generator & management command.

### Phase 3: Knowledge Base & Advanced RAG Pipeline
- `knowledge_base` app + `ai_engine/rag/` & `ai_engine/embeddings/`.
- Extractors for PDF, DOCX, TXT, CSV, XLSX; text cleaning; configurable semantic chunking; SHA-256 deduplication; versioning; RBAC access levels.
- Sentence Transformers embeddings + Qdrant storage + BM25 hybrid retrieval + Cross-Encoder reranking + metadata filtering + prompt-injection defense + strict source citations + retrieval evaluation metrics.

### Phase 4: LLM Integration & LangGraph Multi-Agent System
- `ai_engine/llm/` (Ollama local + OpenAI external adapters).
- `ai_engine/agents/` (LangGraph typed `AgentState`, conditional routing, retries, error handling, tracing, strict tool allowlists).
- Specialized agents: SAP, RAG, Analytics, ML, Maintenance, Reporting, Validation.
- `ai_agents` Django app for conversation history, execution traces, and agent registry.

### Phase 5: Machine Learning Engine, Analytics & Predictive Maintenance
- `ai_engine/ml_models/`, `analytics`, `predictive_maintenance`.
- XGBoost inventory demand forecasting, Isolation Forest anomaly detection, production forecasting, predictive maintenance risk scoring.
- Proper preprocessing, train/test split, cross-validation/evaluation metrics, versioning, persistence, feature-importance explainability.

### Phase 6: Celery Automation, Human-in-the-Loop Approvals & End-to-End Workflow
- `automation` app with Celery + Redis workers & Beat schedules, idempotency keys, approval gates for all SAP write actions, PDF/Excel report generation.
- Full 16-step demonstration workflow: *"Analyze yesterday's production loss, identify the responsible machines, check maintenance history and prepare a maintenance work order."*

### Phase 7: React + Vite + Tailwind Enterprise Dashboard
- All 16 dashboard pages wired strictly to live backend APIs (zero hardcoded KPIs), dark/light theme, Recharts visualizations, responsive layout, full E2E verification.
