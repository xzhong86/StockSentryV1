# StockSentry

StockSentry is a personal A-share investment assistant for watchlists, holdings,
broker strategy notes, AI-assisted reports, and alert notifications.

## Stack

- Backend: FastAPI, SQLModel, APScheduler-ready structure
- Database: SQLite for local development, PostgreSQL-compatible models
- Data providers: Tushare first, AkShare fallback
- Frontend: React, TypeScript, Vite, TanStack Query-ready structure
- Notifications: Bark and email adapters

## Layout

```text
backend/
  app/
    api/
    core/
    models/
    providers/
    ai/
    alerts/
    notifications/
    reports/
    scheduler/
frontend/
  src/
    components/
    pages/
    services/
docs/
```

## Local Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload
```

## Local Frontend

```bash
cd frontend
npm install
npm run dev
```

## MVP Scope

- A-share watchlist
- Holdings and manual trade records
- Simple broker strategy records
- Midday, post-market, and event report archives
- Provider abstraction for Tushare and AkShare
- Configurable AI analysis profiles
- Bark and email notification configuration
