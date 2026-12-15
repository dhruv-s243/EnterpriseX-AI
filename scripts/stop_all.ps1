$ErrorActionPreference = "SilentlyContinue"
$ProjectRoot = (Resolve-Path "$PSScriptRoot\..").Path
$PidFile = Join-Path $ProjectRoot ".run\pids.json"

function Stop-ProcessTree {
    param([int]$RootPid)
    if ($RootPid -le 0) { return }
    Get-CimInstance Win32_Process -Filter "ParentProcessId = $RootPid" | ForEach-Object {
        Stop-ProcessTree -RootPid $_.ProcessId
    }
    Stop-Process -Id $RootPid -Force -ErrorAction SilentlyContinue
}

if (Test-Path $PidFile) {
    $Pids = Get-Content $PidFile -Raw | ConvertFrom-Json
    if ($Pids.backend_pid) {
        Stop-ProcessTree -RootPid ([int]$Pids.backend_pid)
        Write-Host "[STOP] Stopped backend launcher tree (PID $($Pids.backend_pid))" -ForegroundColor Yellow
    }
    if ($Pids.frontend_pid) {
        Stop-ProcessTree -RootPid ([int]$Pids.frontend_pid)
        Write-Host "[STOP] Stopped frontend launcher tree (PID $($Pids.frontend_pid))" -ForegroundColor Yellow
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
} else {
    Write-Host "[INFO] No active PID file found in .run\pids.json" -ForegroundColor Gray
}

# Also clean up any listeners on 8000 / 5173 launched from this workspace
foreach ($port in @(8000, 5173)) {
    Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
        $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
        if ($p -and ($p.ProcessName -match "python|node")) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            Write-Host "[STOP] Freed port $port (PID $($p.Id))" -ForegroundColor Yellow
        }
    }
}

Write-Host "[DONE] EnterpriseX AI services stopped." -ForegroundColor Green
