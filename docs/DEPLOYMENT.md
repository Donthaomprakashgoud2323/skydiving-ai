# SKYDIVING AI — Deployment Guide

## 1. Local Development

### Prerequisites
- Python 3.12+
- Node.js 22+ & npm
- Optional: Docker & Docker Compose

### Backend Setup
```bash
cd skydiving-ai/backend
cp .env.example .env
# Add GROQ_API_KEY (or any OpenAI-compatible AI_API_KEY + AI_BASE_URL)
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/health`

### Frontend Setup
```bash
cd skydiving-ai/frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Default dev account:
- Email: `pilot@skydiving.ai`
- Password: `SkydivingOS!2026`

*(Or run both together with `./scripts/dev.sh`.)*

---

## 2. Database Migrations (Alembic)

SQLite tables are auto-created on startup for convenience, and Alembic is configured for production schema migrations (PostgreSQL or SQLite):

```bash
cd skydiving-ai/backend
source .venv/bin/activate
alembic upgrade head
```

Generate a new migration after editing `app/models/entities.py`:

```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

---

## 3. Production Deployment (Docker Compose + PostgreSQL)

1. Copy and edit environment configuration:
   ```bash
   cd skydiving-ai
   cp backend/.env.example backend/.env
   ```
   Set:
   - `APP_ENV=production`
   - `DEBUG=false`
   - `SECRET_KEY=<long-random-hex-secret>`
   - `SEED_DEFAULT_USER=false`
   - `GROQ_API_KEY=<your-groq-key>`
   - `POSTGRES_PASSWORD=<strong-db-password>`
   - `CORS_ORIGINS=https://your-domain.com`

2. Launch containers:
   ```bash
   docker compose up --build -d
   ```

3. Put a reverse proxy (Caddy / Nginx / Cloudflare) with **HTTPS (TLS)** in front of your app. **HTTPS is required in production for browser microphone access (`getUserMedia`) and `wss://` WebSockets.**

---

## 4. Production Checklist
- Rotate `SECRET_KEY` and any API keys that were shared in chat/logs.
- Disable `SEED_DEFAULT_USER=false` once your owner account is created.
- Restrict `CORS_ORIGINS` strictly to your production domain.
- Use a read-only PostgreSQL user for `POSTGRES_MCP_URL`.
- Back up PostgreSQL and `/data/sandbox` volumes regularly.
