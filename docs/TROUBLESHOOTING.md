# SKYDIVING AI — Troubleshooting Guide

## AI Provider / Chat Issues
- **Chat shows "Local Orchestration Mode":**
  `GROQ_API_KEY` (or `AI_API_KEY`) is missing or the backend was not restarted after editing `backend/.env`. Verify `/api/health` shows `"ai_configured": true`.
- **HTTP 401 from Groq API:**
  Your API key is invalid or revoked. Generate a fresh key in the Groq Console and update `backend/.env`.
- **Model not found / deprecated:**
  Leave `AI_MODEL=` blank in `backend/.env` so SKYDIVING AI dynamically discovers active models from `/models`.

## Voice & Microphone Issues
- **"Microphone permission was denied":**
  Click the lock/site-info icon in your browser address bar, set Microphone to **Allow**, and reload.
- **Browser Speech Recognition unavailable (e.g., Firefox / some mobile browsers):**
  Switch the **STT Engine** dropdown on the **Voice Assistant** page to **Groq Whisper HD**, which works in any browser with `MediaRecorder` support and uses `POST /api/voice/transcribe`.
- **Mic won't work on a remote HTTP URL:**
  Browsers only allow `getUserMedia` on `localhost` or **`https://`**. Enable TLS in production.
- **WebSocket shows "REST Mode" instead of "WS Live":**
  Ensure your reverse proxy forwards `Upgrade: websocket` and `Connection: upgrade` headers for `/api/voice/ws`. Voice commands still work transparently via REST fallback.
- **Mic stops when switching tabs:**
  This is intentional privacy behavior (`visibilitychange` stops all tracks when the tab moves to background).

## MCP Integrations
- **GitHub / Gmail / Google Calendar / PostgreSQL show `unconfigured`:**
  This is honest status reporting—no integration is marked connected until its real credentials exist in `backend/.env` and **Test & Connect** succeeds.
- **Sandbox path denied:**
  Filesystem tools are intentionally restricted to `SANDBOX_DIR` (`skydiving-ai/data/sandbox`).

## Database & Startup
- **Port 8000 or 5173 already in use:**
  Stop existing uvicorn/vite processes or pass a different `--port`.
- **SQLite lock errors:**
  WAL mode is enabled automatically; for multi-instance production deployments switch `DATABASE_URL` to PostgreSQL.
