$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    py -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create Python environment." }
}
$inventoryPython = ".\.venv\Scripts\python.exe"
& $inventoryPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "Created .env. Enter your local database credentials and generated Django secret, then run this script again."
    code .env
    exit 0
}
& $inventoryPython manage.py check
if ($LASTEXITCODE -ne 0) { throw "Django check failed. Review .env." }
& $inventoryPython manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { throw "Migration failed. Verify PostgreSQL is running and credentials match." }
& $inventoryPython manage.py runserver 127.0.0.1:8000
