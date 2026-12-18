# One-command setup on a fresh Windows machine:
#   powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
# Creates .venv, installs requirements and runs the tests. Tesseract (mar + eng) is installed separately.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "1/3 Creating virtual environment (.venv) with Python 3.13"
if (-not (Test-Path ".venv")) { py -3.13 -m venv .venv }
$python = ".\.venv\Scripts\python.exe"

Write-Host "2/3 Installing packages from requirements.txt"
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet -r requirements.txt

Write-Host "3/3 Running the tests"
& $python -m pytest -q
Write-Host "Done. Try: $python run.py --help"
