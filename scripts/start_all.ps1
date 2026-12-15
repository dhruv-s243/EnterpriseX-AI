param(
    [switch]$NoBrowser = $false
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path "$PSScriptRoot\..").Path
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$RunDir = Join-Path $ProjectRoot ".run"
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null

function Test-TcpPort {
    param([string]$HostName, [int]$Port)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        $ok = $iar.AsyncWaitHandle.WaitOne(700, $false)
        if ($ok -and $client.Connected) {
            $client.EndConnect($iar)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  EnterpriseX AI - One-Click Platform Launcher" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

# 1. Ensure backend .venv exists
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    throw "Backend virtual environment not found at $VenvPython. Run pip install -r backend\requirements.txt first."
}

# 2. Ensure .env exists
$EnvFile = Join-Path $ProjectRoot ".env"
$EnvExample = Join-Path $ProjectRoot ".env.example"
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "[OK] Created .env from .env.example" -ForegroundColor Green
}

# 3. Detect Docker/Postgres/Redis/Qdrant/Ollama availability
$UseDocker = $false
if (Get-Command docker -ErrorAction SilentlyContinue) {
    try {
        docker info *> $null
        if ($LASTEXITCODE -eq 0) { $UseDocker = $true }
    } catch { $UseDocker = $false }
}

if ($UseDocker) {
    Write-Host "[INFO] Docker detected. Starting postgres, redis, and qdrant containers..." -ForegroundColor Yellow
    Push-Location $ProjectRoot
    docker compose up -d postgres redis qdrant
    Pop-Location
    Start-Sleep -Seconds 3
}

$PostgresUp = Test-TcpPort -HostName "127.0.0.1" -Port 5432
$QdrantUp = Test-TcpPort -HostName "127.0.0.1" -Port 6333
$RedisUp = Test-TcpPort -HostName "127.0.0.1" -Port 6379
$OllamaUp = Test-TcpPort -HostName "127.0.0.1" -Port 11434

$DbEngine = if ($PostgresUp) { "postgresql" } else { "sqlite" }
$QdrantMode = if ($QdrantUp) { "server" } else { "local" }
$CeleryEager = if ($RedisUp) { "False" } else { "True" }
$LlmProvider = if ($OllamaUp) { "ollama" } else { "deterministic" }

Write-Host "[ENV] DB_ENGINE=$DbEngine | QDRANT_MODE=$QdrantMode | CELERY_EAGER=$CeleryEager | LLM=$LlmProvider" -ForegroundColor Gray

$env:DJANGO_DEBUG = "True"
$env:DB_ENGINE = $DbEngine
$env:QDRANT_MODE = $QdrantMode
$env:CELERY_TASK_ALWAYS_EAGER = $CeleryEager
$env:EMBEDDING_PROVIDER = "hashing"
$env:RERANKER_PROVIDER = "lexical"
$env:LLM_PROVIDER = $LlmProvider

# 4. Run migrations & idempotent seeders
Write-Host "[STEP 1/4] Applying Django migrations and enterprise bootstrap..." -ForegroundColor Cyan
Push-Location $BackendDir
& $VenvPython manage.py migrate --noinput
& $VenvPython manage.py bootstrap_enterprise
& $VenvPython manage.py seed_sap_data
& $VenvPython manage.py seed_knowledge_base

$ModelsDir = Join-Path $ProjectRoot "models\inventory_demand_xgboost"
if (-not (Test-Path $ModelsDir)) {
    Write-Host "[STEP 2/4] Training initial ML models (XGBoost, IsoForest, PyTorch)..." -ForegroundColor Cyan
    & $VenvPython manage.py seed_ml_models
} else {
    Write-Host "[STEP 2/4] ML models already present; skipping retrain." -ForegroundColor Green
}
Pop-Location

# 5. Ensure frontend dependencies exist
if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "[STEP 3/4] Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    npm install
    Pop-Location
}

# 6. Start Backend & Frontend in dedicated console windows and record PIDs
$Pids = @{}

if (Test-TcpPort -HostName "127.0.0.1" -Port 8000) {
    Write-Host "[WARN] Port 8000 is already in use; reusing existing backend." -ForegroundColor Yellow
} else {
    Write-Host "[STEP 3/4] Starting Django Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
    $BackendLog = Join-Path $RunDir "backend.log"
    $BackendErr = Join-Path $RunDir "backend.err.log"
    $BackendProc = Start-Process -FilePath $VenvPython `
        -ArgumentList @("manage.py", "runserver", "127.0.0.1:8000", "--noreload") `
        -WorkingDirectory $BackendDir `
        -RedirectStandardOutput $BackendLog `
        -RedirectStandardError $BackendErr `
        -WindowStyle Hidden `
        -PassThru
    $Pids.backend_pid = $BackendProc.Id
}

if (Test-TcpPort -HostName "127.0.0.1" -Port 5173) {
    Write-Host "[WARN] Port 5173 is already in use; reusing existing frontend." -ForegroundColor Yellow
} else {
    Write-Host "[STEP 4/4] Starting React Vite Frontend on http://127.0.0.1:5173 ..." -ForegroundColor Cyan
    $FrontendLog = Join-Path $RunDir "frontend.log"
    $FrontendErr = Join-Path $RunDir "frontend.err.log"
    $FrontendProc = Start-Process -FilePath "cmd.exe" `
        -ArgumentList @("/c", "npm run dev -- --host 127.0.0.1 --port 5173") `
        -WorkingDirectory $FrontendDir `
        -RedirectStandardOutput $FrontendLog `
        -RedirectStandardError $FrontendErr `
        -WindowStyle Hidden `
        -PassThru
    $Pids.frontend_pid = $FrontendProc.Id
}

$Pids | ConvertTo-Json | Set-Content (Join-Path $RunDir "pids.json") -Encoding UTF8

# 7. Wait for backend & frontend readiness
$Deadline = (Get-Date).AddSeconds(60)
$BackendReady = $false
$FrontendReady = $false
while ((Get-Date) -lt $Deadline) {
    if (-not $BackendReady) {
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/v1/health/" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) { $BackendReady = $true }
        } catch {}
    }
    if (-not $FrontendReady) {
        try {
            $fresp = Invoke-WebRequest -Uri "http://127.0.0.1:5173/" -UseBasicParsing -TimeoutSec 2
            if ($fresp.StatusCode -eq 200) { $FrontendReady = $true }
        } catch {}
    }
    if ($BackendReady -and $FrontendReady) { break }
    Start-Sleep -Milliseconds 800
}

Write-Host ""
if ($BackendReady -and $FrontendReady) {
    Write-Host "[READY] EnterpriseX AI is running!" -ForegroundColor Green
    Write-Host "  Frontend Dashboard : http://127.0.0.1:5173" -ForegroundColor White
    Write-Host "  Backend API & Docs : http://127.0.0.1:8000/api/v1/docs/" -ForegroundColor White
    Write-Host "  Logs               : .run\backend.log & .run\frontend.log" -ForegroundColor Gray
    Write-Host "  Login Credentials  : admin@enterprisex.local / EnterpriseX#Admin123" -ForegroundColor Gray
    Write-Host "                       manager@enterprisex.local / EnterpriseX#User123" -ForegroundColor Gray
    Write-Host "                       engineer@enterprisex.local / EnterpriseX#User123" -ForegroundColor Gray
    Write-Host "  To stop services   : double-click stop_enterprisex.bat" -ForegroundColor Gray
    if (-not $NoBrowser) {
        Start-Process "http://127.0.0.1:5173"
    }
} else {
    Write-Host "[ERROR] Services failed readiness check (BackendReady=$BackendReady, FrontendReady=$FrontendReady)." -ForegroundColor Red
    if (-not $BackendReady -and (Test-Path (Join-Path $RunDir "backend.err.log"))) {
        Get-Content (Join-Path $RunDir "backend.err.log") -Tail 25
    }
    exit 1
}
