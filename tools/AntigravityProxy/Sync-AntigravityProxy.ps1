# Sync-AntigravityProxy.ps1
# Standalone proxy launcher sync script (decoupled from Chinese localization).
# Jobs, in order:
#   0. TUN guard: quarantine hijack files when TUN is active.
#   0.8. Pre-deploy version check: ensure local extracted kit matches latest upstream release.
#   1. SELF-HEAL / UPGRADE: deploy missing or outdated DLLs/config from extracted\ to installDir.
#   2. CALIBRATE: detect live proxy port and atomically align config.json.

param(
    [switch]$SkipUpdateCheck
)

$ErrorActionPreference = 'SilentlyContinue'

$tunnelHelper = Join-Path $PSScriptRoot 'AntigravityProxy.Tunnel.ps1'
if (-not (Test-Path -LiteralPath $tunnelHelper -PathType Leaf)) {
    Write-Host "ERROR: missing TUN helper: $tunnelHelper" -ForegroundColor Red
    exit 1
}
. $tunnelHelper

$mutex = New-Object System.Threading.Mutex($false, "AntigravityProxySync")
if (-not $mutex.WaitOne(0)) {
    Write-Host "Another instance of this script is already running. Exiting." -ForegroundColor Yellow
    $mutex.Dispose()
    exit 0
}

try {
    $installDir = Join-Path $env:LOCALAPPDATA 'Programs\antigravity'
    if (-not (Test-Path $installDir)) {
        $found = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs') -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like 'antigravity*' } |
            Sort-Object LastWriteTime -Descending |
            Select-Object -First 1
        if ($found) { $installDir = $found.FullName }
    }
    $configPath = Join-Path $installDir 'config.json'
    $backupDir  = Join-Path $PSScriptRoot 'antigravity-proxy-setup\extracted'
    $logFile    = Join-Path $PSScriptRoot 'sync.log'

    $candidates = @(
        @{ name = "Clash Verge";  port = 7897;  type = "socks5" },
        @{ name = "Clash/Mihomo"; port = 7890;  type = "http"   },
        @{ name = "v2rayN";       port = 10808; type = "socks5" },
        @{ name = "v2rayN HTTP";  port = 10809; type = "http"   },
        @{ name = "Shadowsocks";  port = 1080;  type = "socks5" },
        @{ name = "NekoBox";      port = 2080;  type = "socks5" },
        @{ name = "Hiddify";      port = 12334; type = "socks5" },
        @{ name = "Qv2ray";       port = 1089;  type = "socks5" },
        @{ name = "Mesl";         port = 7688;  type = "http"   }
    )

    $retryRounds = 3
    $retryWait   = 5

    function Write-Log([string]$msg) {
        $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
        try {
            Add-Content -Path $logFile -Value $line -Encoding UTF8 -ErrorAction Stop
            $f = Get-Item $logFile -ErrorAction Stop
            if ($f.Length -gt 262144) {
                $tail = Get-Content $logFile -Tail 200 -ErrorAction Stop
                Set-Content -Path $logFile -Value $tail -Encoding UTF8 -ErrorAction Stop
            }
        } catch {
            if (-not $script:logWarned) {
                Write-Host "WARN: cannot write sync.log ($logFile): $($_.Exception.Message)" -ForegroundColor DarkYellow
                $script:logWarned = $true
            }
        }
    }

    function Test-PortFast([int]$port) {
        try {
            $tcp = New-Object System.Net.Sockets.TcpClient
            $iar = $tcp.BeginConnect("127.0.0.1", $port, $null, $null)
            $ok = $iar.AsyncWaitHandle.WaitOne(1500, $false)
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

    function Test-HttpDotNet([int]$port, [int]$timeoutMs = 4000) {
        try {
            $req = [System.Net.HttpWebRequest]::Create("http://www.gstatic.com/generate_204")
            $req.Proxy = New-Object System.Net.WebProxy("http://127.0.0.1:$port")
            $req.Method = "GET"
            $req.Timeout = $timeoutMs
            $req.ReadWriteTimeout = $timeoutMs
            $resp = $req.GetResponse()
            $ok = ([int]$resp.StatusCode -eq 204)
            $resp.Close()
            return $ok
        } catch {
            return $false
        }
    }

    function Test-Socks5DotNet([int]$port, [int]$timeoutMs = 4000) {
        $tcp = $null
        try {
            $tcp = New-Object System.Net.Sockets.TcpClient
            $iar = $tcp.BeginConnect("127.0.0.1", $port, $null, $null)
            if (-not $iar.AsyncWaitHandle.WaitOne($timeoutMs, $false)) { $tcp.Close(); return $false }
            $tcp.EndConnect($iar)
            $stream = $tcp.GetStream()
            $tcp.ReceiveTimeout = $timeoutMs
            $tcp.SendTimeout = $timeoutMs
            $greet = New-Object byte[] 3
            $greet[0] = 5; $greet[1] = 1; $greet[2] = 0
            $stream.Write($greet, 0, 3)
            $hdr = New-Object byte[] 2
            $got = 0
            while ($got -lt 2) {
                $k = $stream.Read($hdr, $got, 2 - $got)
                if ($k -le 0) { break }
                $got += $k
            }
            if ($got -lt 2 -or $hdr[0] -ne 5 -or $hdr[1] -ne 0) { $tcp.Close(); return $false }
            $hostB = [System.Text.Encoding]::ASCII.GetBytes("www.gstatic.com")
            $req = New-Object System.Collections.Generic.List[byte]
            $req.AddRange([byte[]](5, 1, 0, 3))
            $req.Add([byte]$hostB.Length)
            $req.AddRange($hostB)
            $req.AddRange([byte[]](0, 80))
            $payload = $req.ToArray()
            $stream.Write($payload, 0, $payload.Length)
            $rsp = New-Object byte[] 4
            $got = 0
            while ($got -lt 4) {
                $k = $stream.Read($rsp, $got, 4 - $got)
                if ($k -le 0) { break }
                $got += $k
            }
            if ($got -lt 2 -or $rsp[1] -ne 0) { $tcp.Close(); return $false }
            $toSkip = 0
            if ($got -ge 4) {
                if ($rsp[3] -eq 1) { $toSkip = 4 }
                elseif ($rsp[3] -eq 4) { $toSkip = 16 }
                elseif ($rsp[3] -eq 3) {
                    $lenB = New-Object byte[] 1
                    $null = $stream.Read($lenB, 0, 1)
                    $toSkip = [int]$lenB[0]
                }
            }
            while ($toSkip -gt 0) {
                $skipBuf = New-Object byte[] $toSkip
                $r = 0
                while ($r -lt $toSkip) {
                    $k = $stream.Read($skipBuf, $r, $toSkip - $r)
                    if ($k -le 0) { break }
                    $r += $k
                }
                $toSkip = 0
            }
            $http = "GET http://www.gstatic.com/generate_204 HTTP/1.1`r`nHost: www.gstatic.com`r`nUser-Agent: Mozilla/5.0`r`nConnection: close`r`n`r`n"
            $hb = [System.Text.Encoding]::ASCII.GetBytes($http)
            $stream.Write($hb, 0, $hb.Length)
            $respHdr = ""
            $buf = New-Object byte[] 4096
            while ($true) {
                $k = $stream.Read($buf, 0, 4096)
                if ($k -le 0) { break }
                $respHdr += [System.Text.Encoding]::ASCII.GetString($buf, 0, $k)
                if ($respHdr -match "204") { break }
                if ($respHdr -match "HTTP/1\.[01] \d{3}") { break }
            }
            $tcp.Close()
            return ($respHdr -match "HTTP/1\.[01] 204")
        } catch {
            if ($null -ne $tcp) { try { $tcp.Close() } catch { } }
            return $false
        }
    }

    function Test-Candidate([int]$port, [string]$type, [int]$timeoutSec = 5) {
        if (-not (Test-PortFast $port)) {
            Write-Host "  [$port/$type] port not listening" -ForegroundColor DarkGray
            return $false
        }
        Write-Host "  [$port/$type] port is listening, testing Google..." -ForegroundColor Cyan
        $scheme = $type
        if ($type -eq "socks5") { $scheme = "socks5h" }
        $proxyUrl = ("{0}://127.0.0.1:{1}" -f $scheme, $port)
        $code = & curl.exe -x $proxyUrl -s -o NUL -w "%{http_code}" --connect-timeout $timeoutSec "http://www.gstatic.com/generate_204" 2>$null
        if ($code -eq "204") {
            Write-Host "  [$port/$type] Google OK (204)" -ForegroundColor Green
            return $true
        }
        if ([string]::IsNullOrEmpty($code)) {
            Write-Host "  [$port/$type] curl gave no result, using .NET probe..." -ForegroundColor DarkYellow
            $ok = $false
            if ($type -eq "http") { $ok = Test-HttpDotNet -port $port -timeoutMs ($timeoutSec * 1000) }
            if ($type -eq "socks5") { $ok = Test-Socks5DotNet -port $port -timeoutMs ($timeoutSec * 1000) }
            if ($ok) {
                Write-Host "  [$port/$type] Google OK (204, .NET probe)" -ForegroundColor Green
                return $true
            }
            Write-Host "  [$port/$type] Google FAILED (.NET probe)" -ForegroundColor Red
            return $false
        }
        Write-Host "  [$port/$type] Google FAILED (code=$code)" -ForegroundColor Red
        return $false
    }

    function ConvertFrom-JsonSafe([string]$text) {
        if ([string]::IsNullOrWhiteSpace($text)) { return $null }
        try { return ($text | ConvertFrom-Json) } catch { return $null }
    }

    function Get-JsonObjectSpan([string]$text, [string]$key) {
        $m = [regex]::Match($text, '"' + [regex]::Escape($key) + '"\s*:\s*\{')
        if (-not $m.Success) { return $null }
        $open = $m.Index + $m.Length - 1
        $depth = 0
        $inStr = $false
        for ($i = $open; $i -lt $text.Length; $i++) {
            $ch = $text[$i].ToString()
            if ($inStr) {
                if ($ch -eq '\') { $i++ }
                elseif ($ch -eq '"') { $inStr = $false }
                continue
            }
            if ($ch -eq '"') { $inStr = $true; continue }
            if ($ch -eq '{') { $depth++ }
            elseif ($ch -eq '}') {
                $depth--
                if ($depth -eq 0) { return @{ Start = $open; End = $i } }
            }
        }
        return $null
    }

    function Update-ConfigFile([string]$path, [string]$text) {
        $tmp = "$path.tmp"
        [System.IO.File]::WriteAllText($tmp, $text, (New-Object System.Text.UTF8Encoding($false)))
        try {
            [System.IO.File]::Replace($tmp, $path, $null)
        } catch {
            Move-Item -LiteralPath $tmp -Destination $path -Force
        }
    }

    function Read-ProxyEndpoint([string]$path) {
        try {
            $bytes = [System.IO.File]::ReadAllBytes($path)
            $text = [System.Text.Encoding]::UTF8.GetString($bytes)
        } catch {
            return $null
        }
        $hadBom = $false
        if ($text.Length -gt 0 -and [int][char]$text[0] -eq 0xFEFF) {
            $text = $text.Substring(1)
            $hadBom = $true
        }
        $obj = ConvertFrom-JsonSafe $text
        if ($null -eq $obj -or $null -eq $obj.proxy) { return $null }
        $p = 0
        $t = ''
        if ($null -ne $obj.proxy.port) { $p = [int]$obj.proxy.port }
        if ($null -ne $obj.proxy.type) { $t = [string]$obj.proxy.type }
        if ($p -le 0 -or [string]::IsNullOrEmpty($t)) { return $null }
        return @{ Raw = $text; Port = $p; Type = $t; HadBom = $hadBom }
    }

    Write-Host "=== Antigravity Standalone Proxy Sync v4.0 ===" -ForegroundColor Yellow
    Write-Host ""

    if (-not (Test-Path $installDir)) {
        Write-Log "ERROR: Antigravity install dir not found: $installDir"
        Write-Host "ERROR: Antigravity install dir not found: $installDir" -ForegroundColor Red
        exit 1
    }

    $kitFiles = @('version.dll', 'dbghelp.dll', 'config.json')

    # --- stage 0.5: TUN coexistence guard ---
    $tunnelStatus = Get-TunnelModeStatus
    if ($tunnelStatus.Enabled) {
        Write-Host "--- TUN mode detected: disabling the DLL hijack for this launch ---" -ForegroundColor Yellow
        Write-Host ("Evidence: {0}" -f ($tunnelStatus.Evidence -join ', ')) -ForegroundColor DarkGray
        $kitOnDisk = @($kitFiles | Where-Object { Test-Path (Join-Path $installDir $_) })
        $quarantinedOnDisk = @($kitFiles | Where-Object { Test-Path (Join-Path $installDir ("$_.tun-disabled")) })
        $runningAg = @(Get-Process -Name 'Antigravity', 'agy', 'language_server_windows_x64' -ErrorAction SilentlyContinue | Where-Object {
            $_.Path -and $_.Path.StartsWith($installDir, [System.StringComparison]::OrdinalIgnoreCase)
        })
        if ($runningAg.Count -gt 0 -and ($kitOnDisk.Count -gt 0 -or $quarantinedOnDisk.Count -gt 0)) {
            $runningNames = @($runningAg | Select-Object -ExpandProperty ProcessName -Unique) -join ', '
            Write-Log "ERROR: TUN is active but Antigravity processes are still running ($runningNames)."
            Write-Host "ERROR: Antigravity is still running ($runningNames). Close it first." -ForegroundColor Red
            exit 1
        }
        $disabled = Disable-HijackKitForTunnel -InstallDir $installDir
        if ($disabled.Failed.Count -gt 0) {
            Write-Log "ERROR: could not quarantine hijack files: $($disabled.Failed -join ', ')"
            Write-Host "ERROR: could not disable DLL hijack: $($disabled.Failed -join ', ')" -ForegroundColor Red
            exit 1
        }
        $disabledNames = @($disabled.Moved + $disabled.AlreadyDisabled)
        if ($disabledNames.Count -gt 0) {
            Write-Log "TUN-MODE: hijack kit disabled ($($disabledNames -join ', '))"
            Write-Host ("TUN-MODE: DLL hijack disabled ({0}). Calibration skipped." -f ($disabledNames -join ', ')) -ForegroundColor Green
        } else {
            Write-Log "TUN-MODE: no hijack files present; clean launch"
            Write-Host "TUN-MODE: no DLL hijack files present. Calibration skipped." -ForegroundColor Green
        }
        exit 0
    }

    $restored = Restore-HijackKitAfterTunnel -InstallDir $installDir
    if ($restored.Failed.Count -gt 0) {
        Write-Log "ERROR: could not restore TUN-disabled files: $($restored.Failed -join ', ')"
        Write-Host "ERROR: could not restore TUN-disabled files: $($restored.Failed -join ', ')" -ForegroundColor Red
        exit 1
    }
    if ($restored.Restored.Count -gt 0) {
        Write-Log "RESTORED: TUN-disabled files restored: $($restored.Restored -join ', ')"
        Write-Host ("RESTORED after TUN was disabled: {0}" -f ($restored.Restored -join ', ')) -ForegroundColor Green
    }

    # --- stage 0.8: pre-deploy upstream version check ---
    $updaterScript = Join-Path $PSScriptRoot 'Update-UpstreamProxy.ps1'
    if (-not $SkipUpdateCheck -and (Test-Path -LiteralPath $updaterScript -PathType Leaf)) {
        & $updaterScript
        $updCode = $LASTEXITCODE
        if ($updCode -eq 1) {
            Write-Log "WARN: upstream update check hit a verification error ($updCode); continuing carefully with existing local kit."
            Write-Host "WARN: upstream update failed verification; using existing local kit." -ForegroundColor DarkYellow
        }
        Write-Host ""
    }

    # --- stage 1: self-heal AND upgrade out-of-date DLLs before launch ---
    Write-Host "--- Stage 1: checking hijack kit & version hash in install dir ---" -ForegroundColor Yellow
    $backupDlls = @(Get-ChildItem -LiteralPath $backupDir -Filter '*.dll' -File -ErrorAction SilentlyContinue | ForEach-Object { $_.Name })
    if ($backupDlls.Count -eq 0 -or -not (Test-Path -LiteralPath (Join-Path $backupDir 'config.json') -PathType Leaf)) {
        Write-Log "ERROR: backup kit incomplete in $backupDir"
        Write-Host "ERROR: backup kit incomplete in $backupDir" -ForegroundColor Red
        exit 1
    }

    $toDeploy = New-Object System.Collections.Generic.List[string]
    foreach ($dllName in $backupDlls) {
        $src = Join-Path $backupDir $dllName
        $dst = Join-Path $installDir $dllName
        if (-not (Test-Path -LiteralPath $dst -PathType Leaf)) {
            $toDeploy.Add($dllName)
        } else {
            $hSrc = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash
            $hDst = (Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash
            if ($hSrc -ne $hDst) {
                $toDeploy.Add($dllName)
            }
        }
    }
    if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) {
        $toDeploy.Add('config.json')
    }

    # Prune obsolete dbghelp.dll in installDir if current upstream desktop kit no longer uses it
    $staleDbg = Join-Path $installDir 'dbghelp.dll'
    if (($backupDlls -notcontains 'dbghelp.dll') -and (Test-Path -LiteralPath $staleDbg -PathType Leaf)) {
        try {
            Remove-Item -LiteralPath $staleDbg -Force -ErrorAction Stop
            Write-Log "PRUNED: removed obsolete dbghelp.dll from $installDir"
            Write-Host "Removed obsolete dbghelp.dll (not used by latest upstream desktop kit)." -ForegroundColor Cyan
        } catch {
            Write-Log "WARN: could not remove obsolete dbghelp.dll (likely locked by running Antigravity)"
            Write-Host "WARN: obsolete dbghelp.dll is locked; close Antigravity to clean it up." -ForegroundColor DarkYellow
        }
    }

    $redeployed = $false
    if ($toDeploy.Count -eq 0) {
        Write-Host ("Kit OK: {0} + config.json match latest local backup." -f ($backupDlls -join ' + ')) -ForegroundColor Green
    } else {
        Write-Host ("Deploying/updating in install dir: {0}" -f ($toDeploy -join ', ')) -ForegroundColor Cyan
        $copyFailed = New-Object System.Collections.Generic.List[string]
        foreach ($f in $toDeploy) {
            $src = Join-Path $backupDir $f
            $dst = Join-Path $installDir $f
            try {
                Copy-Item -LiteralPath $src -Destination $dst -Force -ErrorAction Stop
                $hSrc = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash
                $hDst = (Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash
                if ($hSrc -ne $hDst) { $copyFailed.Add($f) }
            } catch {
                $copyFailed.Add($f)
            }
        }
        if ($copyFailed.Count -gt 0) {
            Write-Log "ERROR: deploy/update FAILED for: $($copyFailed -join ', ') - locked by running Antigravity or access denied."
            Write-Host ("ERROR: failed to deploy/update: {0}" -f ($copyFailed -join ', ')) -ForegroundColor Red
            Write-Host "Close Antigravity completely (including tray icon), then run this again." -ForegroundColor Red
            exit 1
        }
        $redeployed = $true
        Write-Log ("REDEPLOYED: {0} updated in install dir from latest backup." -f ($toDeploy -join ', '))
        Write-Host ("DEPLOYED latest kit: {0}" -f ($toDeploy -join ', ')) -ForegroundColor Green
    }
    Write-Host ""

    # --- stage 2: calibrate config.json to the live proxy app ---
    Write-Host "--- Stage 2: detecting active proxy ---" -ForegroundColor Yellow

    if (-not (Test-Path $configPath)) {
        Write-Log "ERROR: config.json missing at $configPath"
        Write-Host "ERROR: config.json missing!" -ForegroundColor Red
        exit 1
    }

    $winner = $null
    for ($round = 1; $round -le $retryRounds; $round++) {
        if ($round -gt 1) {
            Write-Host "Retry ${round}/${retryRounds} (waiting ${retryWait}s for proxy to start)..." -ForegroundColor Yellow
            Start-Sleep -Seconds $retryWait
        }
        Write-Host "Round ${round} - Testing $($candidates.Count) candidates..." -ForegroundColor Yellow
        foreach ($c in $candidates) {
            if (Test-Candidate -port $c.port -type $c.type) { $winner = $c; break }
        }
        if ($null -ne $winner) { break }
        Write-Host ""
    }

    if ($null -eq $winner) {
        Write-Host "No default candidate matched. Scanning all local listening ports..." -ForegroundColor Yellow
        $skipPorts = @($candidates | ForEach-Object { [int]$_.port })
        $knownNonProxy = @(135, 139, 445, 1433, 1521, 3306, 3389, 5432, 6379, 27017, 9200)
        $ports = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty LocalPort -Unique |
            Where-Object { $_ -ge 1024 -and ($skipPorts -notcontains [int]$_) -and ($knownNonProxy -notcontains [int]$_) } |
            Sort-Object
        foreach ($p in $ports) {
            $p = [int]$p
            foreach ($t in @("http", "socks5")) {
                if (Test-Candidate -port $p -type $t -timeoutSec 1) {
                    $winner = @{ name = "Custom $p"; port = $p; type = $t }
                    break
                }
            }
            if ($null -ne $winner) { break }
        }
    }

    Write-Host ""

    $cfg = Read-ProxyEndpoint $configPath
    if ($null -eq $cfg) {
        $backupCfg = Join-Path $backupDir 'config.json'
        if (Test-Path $backupCfg) {
            Write-Log "WARN: config.json unreadable/corrupt - restoring from backup."
            Write-Host "config.json looked corrupt - restoring from backup..." -ForegroundColor Yellow
            Copy-Item -LiteralPath $backupCfg -Destination $configPath -Force
            $cfg = Read-ProxyEndpoint $configPath
        }
        if ($null -eq $cfg) {
            Write-Log "ERROR: config.json unreadable/corrupt and backup could not fix it."
            Write-Host "ERROR: config.json corrupt: $configPath" -ForegroundColor Red
            exit 1
        }
        Write-Log "RECOVERED: corrupt config.json replaced from backup."
    }

    $raw = $cfg.Raw
    $curPort = $cfg.Port
    $curType = $cfg.Type

    if ($null -eq $winner) {
        $candList = ($candidates | ForEach-Object { "$($_.name):$($_.port)" }) -join ', '
        Write-Log "NO-PROXY: none of the candidates can reach Google. Config unchanged ($curType/$curPort)."
        Write-Host "RESULT: NO-PROXY" -ForegroundColor Red
        Write-Host "None of the proxy candidates ($candList) can reach Google." -ForegroundColor Red
        exit 0
    }

    if ($curPort -eq $winner.port -and $curType -eq $winner.type) {
        if ($cfg.HadBom) {
            Update-ConfigFile -path $configPath -text $raw
            Write-Log "CLEANED: stripped stray UTF-8 BOM from config.json."
        }
        Write-Log ("OK: {0} ({1}://127.0.0.1:{2}) matches config." -f $winner.name, $winner.type, $winner.port)
        Write-Host "RESULT: OK" -ForegroundColor Green
        Write-Host "$($winner.name) ($($winner.type)://127.0.0.1:$($winner.port)) matches config." -ForegroundColor Green
        exit 0
    }

    $span = Get-JsonObjectSpan $raw 'proxy'
    if ($null -eq $span) {
        Write-Log "ERROR: cannot locate 'proxy' object in config.json."
        Write-Host "ERROR: no 'proxy' object found in config.json." -ForegroundColor Red
        exit 1
    }
    $head = $raw.Substring(0, $span.Start)
    $body = $raw.Substring($span.Start, $span.End - $span.Start + 1)
    $tail = $raw.Substring($span.End + 1)
    $rePort = New-Object System.Text.RegularExpressions.Regex('("port"\s*:\s*)\d+')
    $reType = New-Object System.Text.RegularExpressions.Regex('("type"\s*:\s*)"[^"]*"')
    $body = $rePort.Replace($body, ('${1}' + $winner.port), 1)
    $body = $reType.Replace($body, ('${1}"' + $winner.type + '"'), 1)
    $newRaw = $head + $body + $tail

    $origBytes = [System.IO.File]::ReadAllBytes($configPath)
    Update-ConfigFile -path $configPath -text $newRaw

    $check = Read-ProxyEndpoint $configPath
    if ($null -eq $check -or $check.Port -ne $winner.port -or $check.Type -ne $winner.type) {
        try { [System.IO.File]::WriteAllBytes($configPath, $origBytes) } catch { }
        Write-Log "ERROR: post-write verification FAILED; original config.json restored."
        Write-Host "ERROR: post-write verification FAILED; original file restored." -ForegroundColor Red
        exit 1
    }
    Write-Log ("SWITCHED: {0}/{1} -> {2} {3}://127.0.0.1:{4}" -f $curType, $curPort, $winner.name, $winner.type, $winner.port)
    Write-Host "RESULT: SWITCHED" -ForegroundColor Green
    Write-Host "$curType/$curPort -> $($winner.name) $($winner.type)://127.0.0.1:$($winner.port)" -ForegroundColor Green
} finally {
    try { $mutex.ReleaseMutex() | Out-Null } catch { }
    $mutex.Dispose()
}
