@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Restore-NoZh-And-Switch.ps1"
if errorlevel 1 (
    echo.
    pause
    exit /b 1
)
timeout /t 3 >nul
