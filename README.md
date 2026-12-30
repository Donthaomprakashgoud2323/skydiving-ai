<p align="center">
  <img src="frontend/public/manu-ai-avatar.jpg" alt="MANU AI Mascot" width="220" />
</p>

# MANU AI — Personal AI Operating System

Powered by **MANU (Master Autonomous Neural Unit)** — a full-stack personal AI OS with LangGraph multi-agent orchestration, configurable Groq/OpenAI-compatible inference, MCP tool integrations, CORTEX persistent memory, PULSE automations, SENTINEL approval security, and NOVA voice control.

## Demo Video

[![Watch MANU AI Demo (1:00 HD)](docs/demo/manu-ai-demo-poster.png)](https://raw.githubusercontent.com/Donthaomprakashgoud2323/skydiving-ai/main/docs/demo/manu-ai-demo.mp4)

> **[Download / Play `manu-ai-demo.mp4` (1:00 HD, 1280×720, H.264, 2.7 MB)](docs/demo/manu-ai-demo.mp4)** — full walkthrough of login, Command Center Dashboard, live MANU multi-agent orchestration (NEXUS Python & ORACLE stats), NOVA Voice Assistant, AI Agents, MCP Integrations, CORTEX Memory Center, PULSE Automations, SENTINEL Developer Center, and Settings.

## Screenshots

| Command Center Dashboard | MANU Multi-Agent Chat |
| :---: | :---: |
| ![Command Center Dashboard](docs/demo/02-dashboard.png) | ![MANU Multi-Agent Chat](docs/demo/03-manu-chat.png) |
| **NOVA Voice Assistant** | **10 Specialist AI Agents** |
| ![NOVA Voice Assistant](docs/demo/04-nova-voice.png) | ![10 Specialist AI Agents](docs/demo/05-ai-agents.png) |
| **MCP Integrations & Sandbox** | **CORTEX Memory Center** |
| ![MCP Integrations & Sandbox](docs/demo/06-mcp-integrations.png) | ![CORTEX Memory Center](docs/demo/07-memory-center.png) |
| **SENTINEL Developer Center** | **PULSE Automations** |
| ![SENTINEL Developer Center](docs/demo/09-developer-center.png) | ![PULSE Automations](docs/demo/08-automations.png) |
| **Authentication (JWT & Bcrypt)** | **Settings & AI Provider Config** |
| ![Authentication](docs/demo/01-login.png) | ![Settings](docs/demo/10-settings.png) |

## Specialist Agents

| Agent | Role |
|---|---|
| **MANU** | Central AI orchestrator & sole user-facing interface |
| **ATLAS** | Web research & information gathering |
| **NEXUS** | Programming, debugging & sandboxed Python |
| **ORACLE** | Data analysis, SQL, Excel & Power BI |
| **ECHO** | Email drafting & approval-gated sending |
| **HUNTER** | Job search, vacancy analysis & application prep |
| **CORTEX** | Long-term memory & context retrieval |
| **PULSE** | Reminders, scheduled tasks & cron automation |
| **SENTINEL** | Security, permissions, approvals & audit logs |
| **NOVA** | Speech recognition (STT) & text-to-speech (TTS) |

## Quick Start (Local Development)

### 1. Backend (FastAPI + SQLite + LangGraph)

```bash
cd manu-ai/backend
cp .env.example .env
# Optional: Add GROQ_API_KEY (or AI_API_KEY + AI_BASE_URL) in .env
# Model discovery is automatic when AI_MODEL is left blank.
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

- API Swagger Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/health`

### 2. Frontend (React + TypeScript + Vite + Tailwind CSS)

```bash
cd manu-ai/frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### Default Development Login

- **Email:** `pilot@manu.ai`
- **Password:** `ManuAIOS!2026`

*(Change or disable `SEED_DEFAULT_USER=false` and rotate `SECRET_KEY` before production deployment.)*

## Running Tests

```bash
cd manu-ai/backend
.venv/bin/pytest -v
```

## Production Deployment (Docker Compose)

```bash
cd manu-ai
cp backend/.env.example backend/.env
# Edit backend/.env with SECRET_KEY, GROQ_API_KEY, and optional integration tokens
docker compose up --build -d
```

## Configuring External MCP Integrations

External integrations remain honestly marked **`unconfigured`** until credentials are added in `backend/.env` and verified via **Test & Connect** on the **MCP Integrations** page:

- **GitHub:** `GITHUB_TOKEN`
- **Gmail:** `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`
- **Google Calendar:** `GOOGLE_CALENDAR_CREDENTIALS_PATH`
- **PostgreSQL:** `POSTGRES_MCP_URL`
- **Web Search:** DuckDuckGo Instant Answer API works without a key (or set `SEARCH_API_KEY`)

Built-in **Sandbox Filesystem** and **Custom Python Tools** work immediately out of the box with strict path confinement and AST validation.

## Real-Time Voice Assistant (NOVA)

1. **In MANU Chat (`/chat`):** Click the animated **Microphone** button next to the composer to dictate English commands directly into the input box (edit before sending, or toggle **Auto-send**). Each MANU reply includes **Play / Pause / Resume / Stop** TTS controls with live spoken-word highlighting and an optional **Auto-speak** toggle.
2. **Full-Screen Voice Assistant (`/voice`):** Includes a reactive circular mic orb, live Canvas blue/cyan waveform visualizer, `WS /api/voice/ws` real-time channel, **Continuous Mode** (with a clear **Stop Continuous Mode** button), voice selector, speaking speed (`0.7x–1.5x`), and browser compatibility panel.
3. **Dual Speech-to-Text:**
   - **Browser Live:** Web Speech API (instant interim text; best on Chrome, Edge, or Safari over HTTPS/localhost).
   - **Groq Whisper HD:** In-memory audio upload via `POST /api/voice/transcribe` (auto-discovers `whisper-large-v3-turbo` / `whisper-large-v3` on your configured Groq key; audio is never stored on disk).
4. **Privacy:** Microphone access is requested only when clicked, stops automatically when the tab moves to the background, and displays a visible active indicator with an immediate Stop control.

## Troubleshooting

- **Chat shows Local Orchestration Mode:** Add `GROQ_API_KEY` (or `AI_API_KEY`) to `backend/.env` and restart the backend. Real routing, memory, approvals, and sandbox MCP tools work even without a key.
- **Voice mic button reports unavailable:** Web Speech Recognition requires Chromium/Chrome and microphone permission. You can always test voice-mode TTS using the text box on the Voice page.
- **Backend CORS errors:** Ensure `CORS_ORIGINS` in `backend/.env` includes your frontend URL (default `http://localhost:5173,http://127.0.0.1:5173`).
