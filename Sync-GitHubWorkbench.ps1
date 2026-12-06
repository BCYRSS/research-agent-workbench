param(
    [string]$WorkspaceDir = 'D:\ResearchWorkspace',
    [string]$DshWorkDir   = 'D:\DSH_Workspace',
    [string]$ToolsDir     = 'D:\AGYTools',
    [string]$ProxyDir     = 'E:\AntigravityProxy',
    [int]$ProxyPort       = 7897,
    [string]$Message      = '',
    [switch]$DryRun,
    [switch]$NoPush
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

function Ensure-Dir([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Container)) {
        New-Item -ItemType Directory -Path $path -Force | Out-Null
    }
}

function Copy-CleanFile([string]$src, [string]$dstRel) {
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
        Write-Host "WARN: missing source file, skipping: $src" -ForegroundColor DarkYellow
        return
    }
    $dst = Join-Path $root $dstRel
    Ensure-Dir (Split-Path -Parent $dst)
    Copy-Item -LiteralPath $src -Destination $dst -Force
}

function Sync-DirectoryClean([string]$srcDir, [string]$dstRel, [string[]]$excludeDirs = @(), [string[]]$excludeFiles = @()) {
    if (-not (Test-Path -LiteralPath $srcDir -PathType Container)) {
        Write-Host "WARN: missing source dir, skipping: $srcDir" -ForegroundColor DarkYellow
        return
    }
    $dstDir = Join-Path $root $dstRel
    Ensure-Dir $dstDir
    $rcArgs = @($srcDir, $dstDir, '/MIR', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:1', '/W:1')
    if ($excludeDirs.Count -gt 0) { $rcArgs += @('/XD') + $excludeDirs }
    if ($excludeFiles.Count -gt 0) { $rcArgs += @('/XF') + $excludeFiles }
    & robocopy.exe @rcArgs | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed for $srcDir -> $dstDir (exit $LASTEXITCODE)"
    }
    $global:LASTEXITCODE = 0
}

function Invoke-Git([string[]]$gitArgs) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & git @gitArgs 2>&1 | ForEach-Object { Write-Host "$_" }
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return $code
}

Write-Host "=== 1. Syncing whitelisted configs, skills, scripts & tools ===" -ForegroundColor Cyan

Copy-CleanFile (Join-Path $WorkspaceDir 'AGENTS.md') 'rules\atv\AGENTS.md'
Copy-CleanFile (Join-Path $WorkspaceDir 'logs\session-log.md') 'rules\atv\session-log.md'
Copy-CleanFile (Join-Path $DshWorkDir 'AGENTS.md') 'rules\dsh\AGENTS.md'

$dshRoot = Join-Path $env:USERPROFILE '.dsh\profiles'
Copy-CleanFile (Join-Path $dshRoot 'desktop\cordis.patch.yml') 'configs\dsh\desktop\cordis.patch.yml'
Copy-CleanFile (Join-Path $dshRoot 'desktop\package.json') 'configs\dsh\desktop\package.json'
Copy-CleanFile (Join-Path $dshRoot 'headless\cordis.patch.yml') 'configs\dsh\headless\cordis.patch.yml'
Copy-CleanFile (Join-Path $dshRoot 'headless\package.json') 'configs\dsh\headless\package.json'

Copy-CleanFile (Join-Path $WorkspaceDir 'shared\templates\README.md') 'templates\README.md'
Copy-CleanFile (Join-Path $WorkspaceDir 'shared\templates\markdown\README.md') 'templates\markdown\README.md'
Copy-CleanFile (Join-Path $WorkspaceDir 'shared\templates\ppt\README.md') 'templates\ppt\README.md'
Copy-CleanFile (Join-Path $WorkspaceDir 'shared\templates\drawio\README.md') 'templates\drawio\README.md'
Copy-CleanFile (Join-Path $WorkspaceDir 'shared\templates\markdown\文献研读报告_标准模板.md') 'templates\markdown\文献研读报告_标准模板.md'

Sync-DirectoryClean (Join-Path $WorkspaceDir 'shared\scripts') 'scripts' `
    -excludeDirs @('__pycache__', '_backup', '.git', 'data', 'raw', 'tmp', 'cloud_inbox') `
    -excludeFiles @('*.pyc', '*.bak', '*.tmp', '*.log', '*token*', '*secret*', '*credential*', '*.csv', '*.xlsx', '*.pptx', '*.docx', '*.pdf')

Sync-DirectoryClean (Join-Path $WorkspaceDir 'shared\notes') 'notes' `
    -excludeDirs @('_backup', '.git', 'tmp') `
    -excludeFiles @('*.bak', '*.tmp', '*.log', '*token*', '*secret*', '*credential*')

Sync-DirectoryClean (Join-Path $env:USERPROFILE '.gemini\config\skills') 'skills' `
    -excludeDirs @('__pycache__', '_backup', '.git', 'node_modules') `
    -excludeFiles @('*.pyc', '*.bak', '*.tmp', '*.log', '*token*', '*secret*', '*credential*')

Sync-DirectoryClean (Join-Path $ToolsDir 'dsh-review') 'tools\dsh-review' `
    -excludeDirs @('__pycache__', '_backup', '.git') `
    -excludeFiles @('*.pyc', '*.bak', '*.tmp', '*.log')

Sync-DirectoryClean (Join-Path $ToolsDir 'drawio-helper') 'tools\drawio-helper' `
    -excludeDirs @('__pycache__', '_backup', '.git') `
    -excludeFiles @('*.pyc', '*.bak', '*.tmp', '*.log')

Sync-DirectoryClean (Join-Path $ToolsDir 'qoder-review') 'tools\qoder-review' `
    -excludeDirs @('__pycache__', '_backup', '.git') `
    -excludeFiles @('*.pyc', '*.bak', '*.tmp', '*.log')

Sync-DirectoryClean $ProxyDir 'tools\AntigravityProxy' `
    -excludeDirs @('antigravity-proxy-setup', '__pycache__', '.git') `
    -excludeFiles @('*.dll', '*.exe', '*.log', '*.bak', '*.tmp')

Write-Host "=== 2. Running fail-closed secret & forbidden-file scan ===" -ForegroundColor Cyan

$forbiddenNameRe = '(?i)(\.env($|\.)|token|secret|credential|auth\.json$|\.pem$|\.key$|\.pfx$|\.p12$)'
$secretPatterns = @(
    'sk-[A-Za-z0-9]{20,}',
    'gho_[A-Za-z0-9]{20,}',
    'ghp_[A-Za-z0-9]{20,}',
    'github_pat_[A-Za-z0-9_]{20,}',
    'AIza[A-Za-z0-9_-]{20,}',
    '-----BEGIN [A-Z ]*PRIVATE KEY-----'
)

$scanDirs = @('rules', 'configs', 'templates', 'scripts', 'notes', 'skills', 'tools') | ForEach-Object { Join-Path $root $_ } | Where-Object { Test-Path $_ }
foreach ($sd in $scanDirs) {
    Get-ChildItem -LiteralPath $sd -Recurse -File | ForEach-Object {
        $f = $_
        if ($f.Name -match $forbiddenNameRe) {
            throw "BLOCKED: forbidden filename staged: $($f.FullName)"
        }
        if ($f.Length -gt 5MB) {
            throw "BLOCKED: unexpected large file (>5MB) staged: $($f.FullName)"
        }
        if ($f.Extension -in @('.md', '.py', '.ps1', '.cmd', '.json', '.yml', '.yaml', '.txt', '.js', '.ts')) {
            $content = Get-Content -LiteralPath $f.FullName -Raw -ErrorAction SilentlyContinue
            if ($content) {
                foreach ($pat in $secretPatterns) {
                    if ($content -match $pat) {
                        throw "BLOCKED: potential secret pattern '$pat' matched in $($f.FullName)"
                    }
                }
            }
        }
    }
}
Write-Host "Security scan passed (0 secrets, 0 forbidden/large files)." -ForegroundColor Green

Write-Host "=== 3. Git status & push ===" -ForegroundColor Cyan
Set-Location $root
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$statusOut = @(& git status --short 2>&1 | ForEach-Object { "$_" } | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
$ErrorActionPreference = $prevEap
if ($statusOut.Count -eq 0) {
    Write-Host "Already up to date. Nothing to commit." -ForegroundColor Green
    exit 0
}
$statusOut | ForEach-Object { Write-Host "  $_" }

if ($DryRun) {
    Write-Host "DryRun enabled: skipping git add/commit/push." -ForegroundColor Yellow
    exit 0
}

try {
    $tcp = New-Object System.Net.Sockets.TcpClient
    $iar = $tcp.BeginConnect('127.0.0.1', $ProxyPort, $null, $null)
    if ($iar.AsyncWaitHandle.WaitOne(400, $false)) {
        $tcp.EndConnect($iar)
        if ($tcp.Connected) {
            $env:HTTPS_PROXY = "http://127.0.0.1:$ProxyPort"
            $env:HTTP_PROXY = "http://127.0.0.1:$ProxyPort"
        }
    }
    $tcp.Close()
} catch { }

if ((Invoke-Git @('add', '-A')) -ne 0) { throw "git add failed" }
if ([string]::IsNullOrWhiteSpace($Message)) {
    $Message = "chore: sync workbench configs & scripts ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))"
}
if ((Invoke-Git @('commit', '-m', $Message)) -ne 0) { throw "git commit failed" }

if ($NoPush) {
    Write-Host "Committed locally (-NoPush set)." -ForegroundColor Yellow
    exit 0
}

if ((Invoke-Git @('push', '-u', 'origin', 'main')) -ne 0) { throw "git push failed" }
Write-Host "Synced & pushed to origin/main!" -ForegroundColor Green
