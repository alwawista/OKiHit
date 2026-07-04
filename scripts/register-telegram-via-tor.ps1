param(
    [string]$TorProxy = "socks5://127.0.0.1:9050",
    [int]$TorPort = 9050,
    [switch]$SkipTorStart
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$TorExe = "D:\Tor\tor\tor.exe"
$TorRc = "D:\Tor\data\torrc"
$TorStartScript = "D:\Tor\start-tor.ps1"

function Test-TorListening {
    param([int]$Port)
    return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

function Start-TorBackground {
    if (-not (Test-Path $TorExe)) {
        throw "Tor not found: $TorExe (see VPf08 README or install Tor Expert Bundle to D:\Tor)"
    }
    if (-not (Test-Path $TorRc)) {
        throw "torrc not found: $TorRc"
    }

    Write-Host "Starting Tor in background ($TorRc) ..."
    Stop-Process -Name tor -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    Remove-Item "D:\Tor\data\lock" -Force -ErrorAction SilentlyContinue
    Start-Process -FilePath $TorExe -ArgumentList "-f", $TorRc -WindowStyle Minimized | Out-Null
}

function Wait-TorReady {
    param(
        [int]$Port,
        [int]$MaxWaitSec = 120
    )

    $deadline = (Get-Date).AddSeconds($MaxWaitSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-TorListening -Port $Port) {
            $check = & "$Root\scripts\check-tor.ps1" -SocksPort $Port
            if ($LASTEXITCODE -eq 0) {
                return
            }
        }
        Write-Host "Waiting for Tor bootstrap on port $Port ..."
        Start-Sleep -Seconds 5
    }
    throw "Tor did not become ready on port $Port within ${MaxWaitSec}s. Run D:\Tor\start-tor.ps1 in a separate window and check bridges in D:\Tor\data\torrc"
}

Write-Host "OKiHit: register Telegram webhook via Tor"
Write-Host "Proxy: $TorProxy"
Write-Host "Tor setup: D:\Tor (same as VPf08)"

if (-not (Test-TorListening -Port $TorPort)) {
    if ($SkipTorStart) {
        Write-Host ""
        Write-Host "Tor is not listening on port $TorPort."
        if (Test-Path $TorStartScript) {
            Write-Host "Start manually: D:\Tor\start-tor.ps1"
        }
        exit 1
    }
    Start-TorBackground
    Wait-TorReady -Port $TorPort
} else {
    Write-Host "Tor already listening on port $TorPort"
    & "$Root\scripts\check-tor.ps1" -SocksPort $TorPort
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Tor port is open but circuit not ready. Restart: D:\Tor\start-tor.ps1"
        exit 2
    }
}

Push-Location $Root
try {
    $env:TELEGRAM_PROXY_URL = $TorProxy
    python -m pip install -q "httpx[socks]>=0.27" 2>$null
    python scripts/register_telegram_via_tor.py
} finally {
    Pop-Location
}
