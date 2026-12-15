# EnterpriseX AI Local Bootstrap & Seed Script (Windows PowerShell)
param(
    [switch]$UseSqliteFallback = $false
)

$ErrorActionPreference = "Stop"
if ($UseSqliteFallback) {
    $env:DB_ENGINE = "sqlite"
    $env:DJANGO_DEBUG = "True"
}
if (-not $env:QDRANT_MODE) { $env:QDRANT_MODE = "local" }
if (-not $env:EMBEDDING_PROVIDER) { $env:EMBEDDING_PROVIDER = "hashing" }
if (-not $env:RERANKER_PROVIDER) { $env:RERANKER_PROVIDER = "lexical" }

Push-Location "$PSScriptRoot\..\backend"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_enterprise
.\.venv\Scripts\python.exe manage.py seed_sap_data
.\.venv\Scripts\python.exe manage.py seed_knowledge_base
.\.venv\Scripts\python.exe manage.py seed_ml_models
Pop-Location
Write-Host "EnterpriseX AI bootstrap & seeding complete." -ForegroundColor Green
