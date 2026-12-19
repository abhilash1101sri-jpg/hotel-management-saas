# Development setup

## Prerequisites

- Node.js 20.19+, 22.12+, or 24+, npm
- Python 3.12+
- PostgreSQL 15+ only when database work is introduced

## Frontend

In PowerShell, run `Set-Location frontend`, then `npm ci`, `npm start`, `npm run build`, or `npm test -- --watch=false`. The development server uses `http://localhost:4200`.

`frontend/src/environments/environment.example.ts` documents a public API base URL shape for later integration. It is not imported by the starter page and must never contain secrets.

## Backend

In PowerShell, run `Set-Location backend`, create a virtual environment with `py -m venv .venv`, install dependencies with `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"`, and copy `.env.example` to `.env`. Start the service with `.\.venv\Scripts\python.exe -m uvicorn hotel_management.main:app --app-dir src --reload`.

Run `.\.venv\Scripts\python.exe -m pytest` and `.\.venv\Scripts\python.exe -m ruff check .` from `backend/`. Configure `DATABASE_URL` only when database access or Alembic migrations are needed. Do not commit `.env` or credentials.

## Change boundaries

Frontend and backend dependencies, builds, and tests are separate. Do not add Docker, container orchestration, or Kubernetes. Introduce schema changes through Alembic; do not use SQLAlchemy `create_all()` in production.
