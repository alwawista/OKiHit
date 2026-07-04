function Import-OkihitDeployConfig {
    param([string]$ProjectRoot)

    $localConfig = Join-Path $ProjectRoot "deploy\local.config.ps1"
    if (Test-Path $localConfig) {
        . $localConfig
    }

    $resolved = @{
        SshHost    = $script:OKIHIT_DEPLOY_HOST
        RemoteUser = if ($script:OKIHIT_REMOTE_USER) { $script:OKIHIT_REMOTE_USER } else { "root" }
        RemotePath = if ($script:OKIHIT_REMOTE_PATH) { $script:OKIHIT_REMOTE_PATH } else { "/opt/okihit" }
    }

    if (-not $resolved.SshHost) {
        throw @"
Deploy host is not configured.
Copy deploy\local.config.ps1.example to deploy\local.config.ps1 and set OKIHIT_DEPLOY_HOST,
or pass -SshHost to the script.
"@
    }

    return $resolved
}
