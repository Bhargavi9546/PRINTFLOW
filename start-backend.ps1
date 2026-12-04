# Starts the FastAPI backend on http://127.0.0.1:8000
Set-Location "$PSScriptRoot\backend"
if (-not (Test-Path ".venv")) { python -m venv .venv }
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
if (-not (Test-Path ".env")) { Copy-Item .env.example .env }
if (-not (Test-Path "printflow.db")) { python -m app.seed }
python -m uvicorn app.main:app --reload --port 8000
