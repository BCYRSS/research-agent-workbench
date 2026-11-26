@echo off
echo ============================================================
echo   Antigravity Proxy Sync - checking upstream + proxy port...
echo ============================================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Sync-AntigravityProxy.ps1"
echo.
echo ============================================================
echo   Latest log entries:
echo ============================================================
powershell.exe -NoProfile -Command "if (Test-Path -LiteralPath '%~dp0sync.log') { Get-Content -LiteralPath '%~dp0sync.log' -Tail 5 }"
echo.
pause
