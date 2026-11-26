$ErrorActionPreference = 'Stop'

Write-Host "=== Remove Antigravity Chinese patch & switch to standalone v2.6.6+ proxy ===" -ForegroundColor Yellow

$running = @(Get-Process -Name 'Antigravity', 'agy', 'language_server_windows_x64' -ErrorAction SilentlyContinue)
if ($running.Count -gt 0) {
    Write-Host "ERROR: Antigravity is still running ($($running.Count) processes)." -ForegroundColor Red
    Write-Host "Please close Antigravity completely (including system tray icon), then run this script again." -ForegroundColor Yellow
    exit 1
}

$zhInstall = 'E:\Tools\antigravity-zh-main\install.py'
if (-not (Test-Path -LiteralPath $zhInstall -PathType Leaf)) {
    Write-Host "ERROR: cannot find $zhInstall" -ForegroundColor Red
    exit 1
}

Write-Host "[1/4] Restoring official unpatched app.asar..." -ForegroundColor Cyan
& python $zhInstall --restore
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: install.py --restore failed ($LASTEXITCODE)." -ForegroundColor Red
    exit 1
}

$zhCache = Join-Path $env:USERPROFILE '.antigravity-zh'
if (Test-Path -LiteralPath $zhCache) {
    Remove-Item -LiteralPath $zhCache -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "[2/4] Removed ~/.antigravity-zh dictionary cache." -ForegroundColor Green
} else {
    Write-Host "[2/4] No ~/.antigravity-zh cache found." -ForegroundColor DarkGray
}

$installDir = Join-Path $env:LOCALAPPDATA 'Programs\antigravity'
$oldDbg = Join-Path $installDir 'dbghelp.dll'
if (Test-Path -LiteralPath $oldDbg -PathType Leaf) {
    Remove-Item -LiteralPath $oldDbg -Force
    Write-Host "[3/4] Removed obsolete v2.2 dbghelp.dll from install dir." -ForegroundColor Green
} else {
    Write-Host "[3/4] No obsolete dbghelp.dll in install dir." -ForegroundColor DarkGray
}

Write-Host "[4/4] Checking latest upstream proxy, updating DLLs, calibrating port, and launching..." -ForegroundColor Cyan
$updater = Join-Path $PSScriptRoot 'Update-UpstreamProxy.ps1'
if (Test-Path -LiteralPath $updater -PathType Leaf) {
    & $updater | Out-Null
}
$newCfgTemplate = Join-Path $PSScriptRoot 'antigravity-proxy-setup\extracted\config.json'
$liveCfg = Join-Path $installDir 'config.json'
if ((Test-Path -LiteralPath $newCfgTemplate -PathType Leaf) -and (Test-Path -LiteralPath $liveCfg -PathType Leaf)) {
    Copy-Item -LiteralPath $liveCfg -Destination ($liveCfg + '.v2-bak') -Force
    Copy-Item -LiteralPath $newCfgTemplate -Destination $liveCfg -Force
}
& (Join-Path $PSScriptRoot 'Sync-AntigravityProxy.ps1') -SkipUpdateCheck
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Sync-AntigravityProxy.ps1 failed ($LASTEXITCODE)." -ForegroundColor Red
    exit 1
}

$exe = Join-Path $installDir 'Antigravity.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    Write-Host "ERROR: Antigravity.exe not found at $exe" -ForegroundColor Red
    exit 1
}
Start-Process -FilePath $exe -ArgumentList '--remote-debugging-port=0'
Write-Host "Done! Clean official Antigravity launched with standalone proxy." -ForegroundColor Green
