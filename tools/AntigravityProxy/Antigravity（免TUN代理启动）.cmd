@echo off
rem Standalone Antigravity non-TUN proxy launcher (no Chinese patch injection).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Sync-AntigravityProxy.ps1"
if errorlevel 1 (
    echo.
    echo [WARN] Proxy sync/update reported an error. Antigravity will NOT be launched.
    pause
    exit /b 1
)

set "AGDIR=%LOCALAPPDATA%\Programs\antigravity"
if not exist "%AGDIR%\Antigravity.exe" (
    for /f "delims=" %%d in ('dir /b /ad /o-d "%LOCALAPPDATA%\Programs\antigravity*" 2^>nul') do (
        set "AGDIR=%LOCALAPPDATA%\Programs\%%d"
        goto :launch
    )
)
:launch
start "" "%AGDIR%\Antigravity.exe" --remote-debugging-port=0
