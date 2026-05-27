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
tools/
```

Database table fields and business meanings are documented in
[`docs/database-schema.md`](docs/database-schema.md).

## Quick Start

The backend and frontend run as two local development services:

- Frontend app: <http://127.0.0.1:5173>
- Backend API: <http://127.0.0.1:8000>
- Backend health check: <http://127.0.0.1:8000/health>
- OpenAPI docs: <http://127.0.0.1:8000/docs>

For the simplest local startup, run:

```bash
tools/start-dev.sh
```

The script creates the backend virtual environment if needed, installs missing
backend/frontend dependencies, creates `backend/.env` from `.env.example` if it
does not exist, and starts both services. Press `Ctrl+C` to stop them.

### 1. Configure Backend Environment

Create a local backend environment file from the example:

```bash
cd backend
cp .env.example .env
```

For the current scaffold, most settings can stay empty. Add these values when
you are ready to use the real integrations:

```text
TUSHARE_TOKEN=your_tushare_token
OPENAI_API_KEY=your_openai_api_key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4.1-mini
BARK_DEVICE_KEY=your_bark_device_key
BARK_SERVER_URL=https://api.day.app
BARK_ICON_URL=https://example.com/stock-sentry-robot.png
SMTP_HOST=smtp.example.com
SMTP_USERNAME=name@example.com
SMTP_PASSWORD=your_password
REPORT_EMAIL_TO=name@example.com
```

### 2. Start Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Leave this terminal running.

### 3. Start Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Then open <http://127.0.0.1:5173> in the browser.

## Daily Development

After dependencies have already been installed, use:

```bash
tools/start-dev.sh
```

Or run the two services manually:

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

## User Management

The frontend and HTTP API do not create users. Create users from the backend
tool:

```bash
tools/create-user.sh USERNAME
```

Optional metadata can be provided with environment variables:

```bash
DISPLAY_NAME="Bruce" EMAIL="name@example.com" tools/create-user.sh bruce
```

Set `PASSWORD` if you want a non-interactive command:

```bash
PASSWORD="change-me" tools/create-user.sh bruce
```

## Verification

Backend import and database table creation:

```bash
cd backend
source .venv/bin/activate
python -c "from app.core.database import init_db; init_db(); print('db ok')"
```

Frontend production build:

```bash
cd frontend
npm run build
```

## MVP Scope

- A-share watchlist
- Holdings and manual trade records
- Simple broker strategy records
- Midday, post-market, and event report archives
- Provider abstraction for Tushare and AkShare
- Configurable AI analysis profiles
- Bark and email notification configuration
