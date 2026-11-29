param(
    [string]$HostAlias = $(if ($env:QODER_SSH_HOST) { $env:QODER_SSH_HOST } else { 'my-cloud-ecs' }),
    [string]$RemoteRepoDir = '/root/workspace/journal-tracker',
    [string]$EnvFile = '/etc/journal-tracker.env',
    [string]$LocalDir = 'D:\ResearchWorkspace\cloud_inbox'
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $LocalDir -PathType Container)) {
    New-Item -ItemType Directory -Path $LocalDir -Force | Out-Null
}

$archiveDir = Join-Path $LocalDir 'issues'
New-Item -ItemType Directory -Path $archiveDir -Force | Out-Null

Write-Host "=== Pulling latest digest & monthly archives from $HostAlias ===" -ForegroundColor Cyan

# Pull monthly Markdown archives over passwordless SSH/SCP
& scp -o BatchMode=yes "${HostAlias}:${RemoteRepoDir}/archive/*.md" "$archiveDir\"
if ($LASTEXITCODE -ne 0) {
    throw "scp archive failed with exit code $LASTEXITCODE"
}

# Pull digest_latest.md from active tokenized hub directory
$remoteScript = @"
source $EnvFile
cat "`${JOURNAL_HUB_ROOT}/hub-`${JOURNAL_HUB_TOKEN}/digest_latest.md"
"@
$digestMd = $remoteScript | & ssh -o BatchMode=yes $HostAlias "tr -d '\r' | bash -s"
if ($LASTEXITCODE -ne 0) {
    throw "ssh digest fetch failed with exit code $LASTEXITCODE"
}
$digestMdPath = Join-Path $LocalDir 'digest_latest.md'
[System.IO.File]::WriteAllText($digestMdPath, ($digestMd -join "`n"), [System.Text.UTF8Encoding]::new($false))

Write-Host "Pulled to: $LocalDir" -ForegroundColor Green
Get-ChildItem -LiteralPath $archiveDir -Filter '*.md' | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize
