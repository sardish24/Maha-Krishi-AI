# One-command setup on a fresh Windows machine:
#   powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
# Creates .venv, installs requirements, restores the database from the dump and runs the tests.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "1/4 Creating virtual environment (.venv) with Python 3.12"
if (-not (Test-Path ".venv")) { py -3.12 -m venv .venv }
$python = ".\.venv\Scripts\python.exe"

Write-Host "2/4 Installing packages from requirements.txt"
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet -r requirements.txt

Write-Host "3/4 Restoring the database from db\dump\agriculture.sql.gz"
if (Test-Path "db\agriculture.sqlite") { Write-Host "   database already exists - skipped" }
else { & $python run.py restore }
& $python run.py status

Write-Host "4/4 Running the tests"
& $python -m pytest -q
Write-Host "Done. Try: $python run.py query Q01"
