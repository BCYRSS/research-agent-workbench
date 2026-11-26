param(
    [int]$ProxyPort = 0,
    [switch]$Force,
    [switch]$CheckOnly,
    [int]$TimeoutSec = 6
)

$ErrorActionPreference = 'Stop'
$root      = $PSScriptRoot
$setup     = Join-Path $root 'antigravity-proxy-setup'
$extracted = Join-Path $setup 'extracted'
$stateFile = Join-Path $root 'upstream-version.json'
$logFile   = Join-Path $root 'upstream-update.log'
$repo      = 'yuaotian/antigravity-proxy'

function Write-UpdateLog([string]$msg) {
    $line = "{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
    try {
        Add-Content -Path $logFile -Value $line -Encoding UTF8
    } catch { }
}

function Test-LocalPortFast([int]$port) {
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $iar = $tcp.BeginConnect('127.0.0.1', $port, $null, $null)
        $ok = $iar.AsyncWaitHandle.WaitOne(400, $false)
        if ($ok) {
            $tcp.EndConnect($iar)
            $ok = $tcp.Connected
        }
        $tcp.Close()
        return $ok
    } catch {
        return $false
    }
}

function Get-ProxyCandidates {
    $list = New-Object System.Collections.Generic.List[string]
    if ($ProxyPort -gt 0) {
        if (Test-LocalPortFast $ProxyPort) {
            $list.Add("socks5h://127.0.0.1:$ProxyPort")
            $list.Add("http://127.0.0.1:$ProxyPort")
        }
        return $list.ToArray()
    }

    $cfg = Join-Path $env:LOCALAPPDATA 'Programs\antigravity\config.json'
    if (Test-Path -LiteralPath $cfg -PathType Leaf) {
        try {
            $obj = Get-Content -LiteralPath $cfg -Raw | ConvertFrom-Json
            if ($obj -and $obj.proxy -and $obj.proxy.port) {
                $p = [int]$obj.proxy.port
                $t = [string]$obj.proxy.type
                if ($p -gt 0 -and (Test-LocalPortFast $p)) {
                    $scheme = if ($t -eq 'http') { 'http' } else { 'socks5h' }
                    $list.Add("${scheme}://127.0.0.1:$p")
                }
            }
        } catch { }
    }

    $defaults = @(
        @{ port = 7897;  scheme = 'socks5h' },
        @{ port = 7890;  scheme = 'http'    },
        @{ port = 10808; scheme = 'socks5h' },
        @{ port = 10809; scheme = 'http'    },
        @{ port = 1080;  scheme = 'socks5h' },
        @{ port = 2080;  scheme = 'socks5h' },
        @{ port = 12334; scheme = 'socks5h' },
        @{ port = 1089;  scheme = 'socks5h' },
        @{ port = 7688;  scheme = 'http'    }
    )
    foreach ($d in $defaults) {
        if (Test-LocalPortFast $d.port) {
            $url = "$($d.scheme)://127.0.0.1:$($d.port)"
            if (-not $list.Contains($url)) { $list.Add($url) }
        }
    }
    $list.Add('')  # direct fallback
    return $list.ToArray()
}

function Invoke-CurlHeaders([string]$url, [string]$proxyUrl) {
    $args = @('-sI', '--connect-timeout', "$TimeoutSec", '--max-time', "$($TimeoutSec + 3)")
    if (-not [string]::IsNullOrWhiteSpace($proxyUrl)) {
        $args += @('-x', $proxyUrl)
    }
    $args += $url
    $out = & curl.exe @args 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    return ($out -join "`n")
}

function Get-LatestTag {
    $releaseUrl = "https://github.com/$repo/releases/latest"
    $apiUrl     = "https://api.github.com/repos/$repo/releases/latest"

    foreach ($px in (Get-ProxyCandidates)) {
        $hdr = Invoke-CurlHeaders -url $releaseUrl -proxyUrl $px
        if ($hdr) {
            $m = [regex]::Match($hdr, '(?im)^location:\s*https?://github\.com/[^/\s]+/[^/\s]+/releases/tag/([^\r\n\s/?#]+)')
            if ($m.Success) {
                return @{ Tag = $m.Groups[1].Value.Trim(); Proxy = $px }
            }
        }
        $apiArgs = @('-sL', '--connect-timeout', "$TimeoutSec", '--max-time', "$($TimeoutSec + 4)", '-H', 'User-Agent: AntigravityProxyUpdater')
        if (-not [string]::IsNullOrWhiteSpace($px)) { $apiArgs += @('-x', $px) }
        $apiArgs += $apiUrl
        $json = & curl.exe @apiArgs 2>$null
        if ($LASTEXITCODE -eq 0 -and $json) {
            try {
                $rel = ($json -join "`n") | ConvertFrom-Json
                if ($rel -and $rel.tag_name) {
                    return @{ Tag = [string]$rel.tag_name; Proxy = $px }
                }
            } catch { }
        }
    }
    return $null
}

$state = $null
if (Test-Path -LiteralPath $stateFile -PathType Leaf) {
    try { $state = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json } catch { }
}
$currentTag = if ($state -and $state.tag) { [string]$state.tag } else { 'unknown' }

Write-Host "--- Stage 0.8: checking latest upstream proxy release ($repo) ---" -ForegroundColor Yellow
$latest = Get-LatestTag
if ($null -eq $latest -or [string]::IsNullOrWhiteSpace($latest.Tag)) {
    Write-UpdateLog "OFFLINE: unable to check upstream latest release; keeping local $currentTag"
    Write-Host "WARN: unable to reach GitHub (offline or proxy not running yet). Keeping cached version: $currentTag" -ForegroundColor DarkYellow
    exit 2
}

$latestTag = $latest.Tag
$activeProxy = $latest.Proxy
$proxyLabel = if ([string]::IsNullOrWhiteSpace($activeProxy)) { 'direct' } else { $activeProxy }
$hasKit = (Test-Path -LiteralPath (Join-Path $extracted 'version.dll') -PathType Leaf) -and
          (Test-Path -LiteralPath (Join-Path $extracted 'config.json') -PathType Leaf)

if (-not $Force -and $currentTag -eq $latestTag -and $hasKit) {
    Write-UpdateLog "OK: already latest ($latestTag) via $proxyLabel"
    Write-Host "Upstream OK: local kit is already latest ($latestTag)." -ForegroundColor Green
    exit 0
}

Write-Host "Upstream update found: $currentTag -> $latestTag (via $proxyLabel)" -ForegroundColor Cyan
if ($CheckOnly) {
    exit 0
}

$zipName  = "antigravity-proxy-$latestTag-ide-win-x64.zip"
$zipUrl   = "https://github.com/$repo/releases/download/$latestTag/$zipName"
$sumsUrl  = "https://github.com/$repo/releases/download/$latestTag/SHA256SUMS.txt"

$tmp = Join-Path $env:TEMP ("agp-upstream-" + ($latestTag -replace '[^\w\.-]', '_') + "-" + [guid]::NewGuid().ToString('N').Substring(0, 6))
New-Item -ItemType Directory -Path $tmp -Force | Out-Null

try {
    $zipPath  = Join-Path $tmp $zipName
    $sumsPath = Join-Path $tmp 'SHA256SUMS.txt'

    $dlArgs = @('-sSL', '--retry', '2', '--connect-timeout', "$TimeoutSec", '--max-time', '180')
    if (-not [string]::IsNullOrWhiteSpace($activeProxy)) { $dlArgs += @('-x', $activeProxy) }

    & curl.exe @($dlArgs + @('-o', $zipPath, $zipUrl))
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $zipPath -PathType Leaf)) {
        Write-UpdateLog "WARN: failed to download $zipName"
        Write-Host "WARN: download failed for $zipName. Keeping local $currentTag." -ForegroundColor DarkYellow
        exit 2
    }

    $actualHash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    & curl.exe @($dlArgs + @('-o', $sumsPath, $sumsUrl)) 2>$null
    if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $sumsPath -PathType Leaf)) {
        $sumLine = Get-Content -LiteralPath $sumsPath | Where-Object { $_ -match ([regex]::Escape($zipName)) } | Select-Object -First 1
        if ($sumLine -and $sumLine -match '^([a-fA-F0-9]{64})\s+') {
            $expectedHash = $matches[1].ToLowerInvariant()
            if ($actualHash -ne $expectedHash) {
                Write-UpdateLog "ERROR: SHA256 mismatch for $zipName (expected $expectedHash, got $actualHash)"
                Write-Host "ERROR: SHA256 mismatch for $zipName! Aborting update." -ForegroundColor Red
                exit 1
            }
            Write-Host "SHA256 verified: $actualHash" -ForegroundColor Green
        }
    }

    $unz = Join-Path $tmp 'unz'
    Expand-Archive -LiteralPath $zipPath -DestinationPath $unz -Force

    $ideDir = Join-Path $unz 'ide'
    if (-not (Test-Path -LiteralPath $ideDir -PathType Container)) {
        $verFile = Get-ChildItem -LiteralPath $unz -Recurse -Filter 'version.dll' -File | Select-Object -First 1
        if ($null -eq $verFile) {
            Write-UpdateLog "ERROR: version.dll not found inside $zipName"
            Write-Host "ERROR: version.dll not found inside $zipName." -ForegroundColor Red
            exit 1
        }
        $ideDir = $verFile.Directory.FullName
    }

    if (Test-Path -LiteralPath $extracted -PathType Container) {
        $bak = Join-Path $setup ("extracted.bak-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
        Copy-Item -LiteralPath $extracted -Destination $bak -Recurse -Force
        Write-UpdateLog "BACKUP: old extracted kit saved to $(Split-Path $bak -Leaf)"
    } else {
        New-Item -ItemType Directory -Path $extracted -Force | Out-Null
    }

    # Keep extracted\ aligned with desktop/ide payload: if upstream dropped dbghelp.dll, remove stale copy.
    $ideDlls = @(Get-ChildItem -LiteralPath $ideDir -Filter '*.dll' -File)
    if ($ideDlls.Count -eq 0) {
        Write-UpdateLog "ERROR: no DLL files found in $ideDir"
        Write-Host "ERROR: no DLL files found in $ideDir." -ForegroundColor Red
        exit 1
    }
    $ideDllNames = @($ideDlls | ForEach-Object { $_.Name })
    Get-ChildItem -LiteralPath $extracted -Filter '*.dll' -File -ErrorAction SilentlyContinue | ForEach-Object {
        if ($ideDllNames -notcontains $_.Name) {
            Remove-Item -LiteralPath $_.FullName -Force
            Write-UpdateLog "PRUNED: removed obsolete $($_.Name) from extracted backup"
        }
    }

    foreach ($dll in $ideDlls) {
        Copy-Item -LiteralPath $dll.FullName -Destination (Join-Path $extracted $dll.Name) -Force
    }
    $ideCfg = Join-Path $ideDir 'config.json'
    if (Test-Path -LiteralPath $ideCfg -PathType Leaf) {
        Copy-Item -LiteralPath $ideCfg -Destination (Join-Path $extracted 'config.json') -Force
    }
    foreach ($docName in @('config-web.html', '使用说明.md')) {
        $docSrc = Join-Path $unz $docName
        if (Test-Path -LiteralPath $docSrc -PathType Leaf) {
            Copy-Item -LiteralPath $docSrc -Destination (Join-Path $extracted $docName) -Force
        }
    }

    $outObj = [ordered]@{
        tag       = $latestTag
        updatedAt = (Get-Date -Format 's')
        sha256    = $actualHash
        source    = $zipName
    }
    $outJson = $outObj | ConvertTo-Json
    [System.IO.File]::WriteAllText($stateFile, $outJson, (New-Object System.Text.UTF8Encoding($false)))

    Write-UpdateLog "UPDATED: $currentTag -> $latestTag ($zipName)"
    Write-Host "Upstream kit updated: $currentTag -> $latestTag" -ForegroundColor Green
    exit 0
} finally {
    if (Test-Path -LiteralPath $tmp) {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
