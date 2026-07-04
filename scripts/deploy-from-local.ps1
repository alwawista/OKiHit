param(
    [string]$SshHost = "",
    [string]$RemoteUser = "",
    [string]$RemotePath = "",
    [switch]$UploadEnv
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "_deploy_config.ps1")
$defaults = Import-OkihitDeployConfig -ProjectRoot $Root

if (-not $SshHost) { $SshHost = $defaults.SshHost }
if (-not $RemoteUser) { $RemoteUser = $defaults.RemoteUser }
if (-not $RemotePath) { $RemotePath = $defaults.RemotePath }

$Target = "${RemoteUser}@${SshHost}"
$Archive = Join-Path $env:TEMP "okihit-deploy.tar"

Write-Host "Deploying OKiHit to ${Target}:${RemotePath} ..."

Push-Location $Root
try {
    if (Test-Path $Archive) { Remove-Item $Archive -Force }

    tar -cf $Archive `
        --exclude=.env `
        --exclude=deploy/local.config.ps1 `
        --exclude=__pycache__ `
        --exclude=.venv `
        --exclude=venv `
        --exclude=storage/songs/*.mp3 `
        --exclude=docker/wheels/*.whl `
        .

    function Invoke-SshStep([string]$Label, [scriptblock]$Step) {
        & $Step
        if ($LASTEXITCODE -ne 0) {
            throw "$Label failed (exit $LASTEXITCODE). Check SSH: ssh $SshHost"
        }
    }

    Invoke-SshStep "ssh mkdir" { ssh $Target "mkdir -p '$RemotePath'" }
    Invoke-SshStep "scp archive" { scp $Archive "${Target}:/tmp/okihit-deploy.tar" }
    Invoke-SshStep "ssh extract" { ssh $Target "tar -xf /tmp/okihit-deploy.tar -C '$RemotePath' && rm /tmp/okihit-deploy.tar" }

    if ($UploadEnv) {
        Write-Host "Uploading .env (overwrites remote) ..."
        Invoke-SshStep "scp .env" { scp "$Root\.env" "${Target}:${RemotePath}/.env" }
    } else {
        Write-Host "Keeping remote .env (use -UploadEnv to overwrite from local)."
    }

    $remoteCmd = @"
cd '$RemotePath'
sed -i 's/\r$//' scripts/deploy-vps.sh scripts/bootstrap-vps.sh 2>/dev/null || true
chmod +x scripts/deploy-vps.sh scripts/bootstrap-vps.sh 2>/dev/null || true
if ! command -v docker >/dev/null 2>&1; then
  echo '==> First deploy: running bootstrap-vps.sh'
  export APP_DOMAIN=`$(grep -E '^APP_DOMAIN=' .env 2>/dev/null | cut -d= -f2- | tr -d '\r\"' || echo example.com)
  bash scripts/bootstrap-vps.sh
fi
./scripts/deploy-vps.sh
"@
    Invoke-SshStep "deploy-vps.sh" { ssh $Target $remoteCmd }
} catch {
    Write-Host "Deploy FAILED: $_" -ForegroundColor Red
    exit 1
} finally {
    Pop-Location
    if (Test-Path $Archive) { Remove-Item $Archive -Force }
}

Write-Host "Deploy finished. Check /health on your APP_BASE_URL host."
