# Installs what the assistant needs. Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
if (-not (Test-Path ".venv")) {
    Write-Host "Making a Python environment..." -ForegroundColor Cyan
    py -3.12 -m venv .venv
    if (-not (Test-Path ".venv\Scripts\python.exe")) { python -m venv .venv }
}
$py = Join-Path $root ".venv\Scripts\python.exe"
Write-Host "Installing the packages (a few minutes)..." -ForegroundColor Cyan
& $py -m pip install --upgrade pip --quiet
& $py -m pip install --quiet -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "a package could not be installed, see above" }
& $py -m playwright install chromium
Write-Host "`nInstalled. Next:" -ForegroundColor Green
Write-Host "  .\.venv\Scripts\python.exe -m assistant setup      # name, AI model, key"
Write-Host "  powershell -ExecutionPolicy Bypass -File scripts\video-setup.ps1   # voices and video skills"
Write-Host "  .\.venv\Scripts\python.exe -m assistant doctor"
Write-Host "  .\.venv\Scripts\python.exe -m assistant gui"
