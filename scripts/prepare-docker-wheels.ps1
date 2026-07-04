$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Req = Join-Path $Root "requirements.txt"
$Out = Join-Path $Root "docker\wheels"

New-Item -ItemType Directory -Force -Path $Out | Out-Null

Write-Host "Downloading wheels for Python 3.12 into $Out ..."
python -m pip install --upgrade pip
$WheelArgs = @(
    "-d", $Out
    "--only-binary=:all:"
    "--python-version", "3.12"
    "--platform", "manylinux2014_x86_64"
    "--implementation", "cp"
    "--abi", "cp312"
)

python -m pip download -r $Req @WheelArgs

# uvicorn[standard] pulls uvloop on Linux only; Windows pip skips it due to env markers.
python -m pip download uvloop @WheelArgs

Write-Host "Done. Rebuild: docker compose build --no-cache api"
