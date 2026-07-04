param(
    [string]$SshHost = "",
    [string]$RemoteUser = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "_deploy_config.ps1")
$defaults = Import-OkihitDeployConfig -ProjectRoot $Root

if (-not $SshHost) { $SshHost = $defaults.SshHost }
if (-not $RemoteUser) { $RemoteUser = $defaults.RemoteUser }

$KeyPath = Join-Path $env:USERPROFILE ".ssh\id_ed25519"
$PubKeyPath = "$KeyPath.pub"

if (-not (Test-Path $PubKeyPath)) {
    Write-Host "Generating new SSH key..."
    ssh-keygen -t ed25519 -C "$env:USERNAME@$(hostname)" -f $KeyPath
}

$Target = "${RemoteUser}@${SshHost}"

Write-Host "Adding key to $Target (enter server password once)..."
Get-Content $PubKeyPath | ssh $Target "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && echo Key added."

Write-Host "Testing passwordless login..."
ssh -o BatchMode=yes -o ConnectTimeout=10 $Target "echo SSH key OK"

if ($LASTEXITCODE -eq 0) {
    Write-Host "Done. Deploy: .\scripts\deploy-from-local.ps1"
} else {
    Write-Host "Key added, but test failed. If key has passphrase: ssh-add $KeyPath"
}
