@echo off
title EnterpriseX AI - One-Click Launcher
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_all.ps1"
if errorlevel 1 (
    echo.
    echo [ERROR] EnterpriseX AI failed to start. Check the messages above.
    pause
    exit /b 1
)
exit /b 0
