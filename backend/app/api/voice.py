import asyncio
import json
import re
import time
from datetime import datetime, timezone
from typing import Optional
import httpx
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import SessionLocal, get_db
from app.models.entities import AuditLog, Conversation, Message, User
from app.orchestrator.manu_graph import ManuOrchestrator
from app.schemas.schemas import MessageResponse
from app.security.auth import decode_access_token, get_current_user
from app.services.ai_provider import ai_provider

settings = get_settings()
router = APIRouter(prefix="/voice", tags=["Voice Assistant (NOVA)"])

ALLOWED_AUDIO_EXTENSIONS = (".webm", ".wav", ".mp3", ".m4a", ".ogg", ".flac", ".mp4")
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB


def _clean_speech_text(md: str) -> str:
    """Convert Markdown response into clean, natural text optimized for speech synthesis."""
    text = re.sub(r"```[\s\S]*?```", " Code block omitted for voice playback. ", md)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^[#>*\-\s]+", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*_~]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


async def _pick_whisper_model() -> Optional[str]:
    if not ai_provider.is_configured():
        return None
    info = await ai_provider.list_models()
    models = info.get("models") or []
    for preferred in ("whisper-large-v3-turbo", "whisper-large-v3", "distil-whisper-large-v3-en"):
        if preferred in models:
            return preferred
    for m in models:
        if "whisper" in m.lower():
            return m
    return None


@router.get("/status")
async def voice_status(current_user: User = Depends(get_current_user)):
    """Report server-side voice capabilities without exposing API keys."""
    whisper_model = await _pick_whisper_model()
    return {
        "server_stt_available": bool(whisper_model),
        "provider": settings.AI_PROVIDER if whisper_model else None,
        "stt_model": whisper_model,
        "max_audio_mb": MAX_AUDIO_BYTES // (1024 * 1024),
        "allowed_formats": list(ALLOWED_AUDIO_EXTENSIONS),
        "websocket_path": "/api/voice/ws",
        "stores_audio": False,
        "privacy_note": "Audio is processed in memory only and never persisted to disk.",
    }


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str = Form("en"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Transcribe spoken audio in memory via configured Groq/OpenAI-compatible Whisper API.

    Privacy: Audio bytes are never written to disk or stored in the database.
    """
    if not ai_provider.is_configured():
        raise HTTPException(
            status_code=503,
            detail="Server-side speech-to-text is not configured. Set GROQ_API_KEY in backend/.env.",
        )

    filename = (file.filename or "recording.webm").lower()
    if not filename.endswith(ALLOWED_AUDIO_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format. Allowed: {', '.join(ALLOWED_AUDIO_EXTENSIONS)}",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio recording is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file exceeds 10 MB limit.")

    whisper_model = await _pick_whisper_model()
    if not whisper_model:
        raise HTTPException(
            status_code=503,
            detail="No Whisper speech-to-text model is available on the configured AI provider.",
        )

    start = time.perf_counter()
    base_url = settings.AI_BASE_URL.rstrip("/")
    api_key = settings.effective_ai_api_key
    content_type = file.content_type or "audio/webm"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": (filename, audio_bytes, content_type)},
                data={
                    "model": whisper_model,
                    "language": language[:5] if language else "en",
                    "response_format": "json",
                },
            )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Speech transcription request failed: {exc}")

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"Transcription provider error (HTTP {resp.status_code}): {resp.text[:300]}",
        )

    data = resp.json()
    transcript = (data.get("text") or "").strip()
    latency_ms = round((time.perf_counter() - start) * 1000, 1)

    db.add(
        AuditLog(
            user_id=current_user.id,
            actor="NOVA",
            action="voice_transcribed",
            resource_type="voice",
            level="info",
            status="success",
            details={
                "model": whisper_model,
                "bytes": len(audio_bytes),
                "chars": len(transcript),
                "latency_ms": latency_ms,
                "stored_audio": False,
            },
        )
    )
    db.commit()

    return {
        "text": transcript,
        "model": whisper_model,
        "provider": settings.AI_PROVIDER,
        "language": language,
        "latency_ms": latency_ms,
        "stored_audio": False,
    }


def _ws_get_user(token: Optional[str], db: Session) -> Optional[User]:
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        uid = payload.get("sub")
        if not uid:
            return None
        user = db.query(User).filter(User.id == uid).first()
        return user if (user and user.is_active) else None
    except Exception:
        return None


@router.websocket("/ws")
async def voice_websocket(websocket: WebSocket):
    """Real-time bidirectional voice command channel for NOVA <-> MANU.

    Authenticate using `?token=<JWT>`.
    """
    token = websocket.query_params.get("token")
    db = SessionLocal()
    user = _ws_get_user(token, db)
    if not user:
        db.close()
        await websocket.close(code=4401, reason="Authentication required")
        return

    await websocket.accept()
    await websocket.send_json(
        {
            "type": "connected",
            "user": user.username,
            "orchestrator": "MANU",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON message."})
                continue

            msg_type = msg.get("type")
            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if msg_type == "command":
                text = (msg.get("text") or "").strip()
                if not text:
                    await websocket.send_json({"type": "error", "message": "Empty voice command."})
                    continue

                conv_id = msg.get("conversation_id")
                agent = (msg.get("agent") or "AUTO").upper()

                await websocket.send_json(
                    {"type": "state", "state": "thinking", "message": "MANU analyzing voice command..."}
                )

                # Resolve or create conversation
                conv = None
                if conv_id:
                    conv = (
                        db.query(Conversation)
                        .filter(Conversation.id == conv_id, Conversation.user_id == user.id)
                        .first()
                    )
                if not conv:
                    conv = Conversation(
                        user_id=user.id,
                        title=text.splitlines()[0][:64] or "Voice Conversation",
                        active_agent=agent,
                    )
                    db.add(conv)
                    db.commit()
                    db.refresh(conv)

                history_rows = (
                    db.query(Message)
                    .filter(Message.conversation_id == conv.id)
                    .order_by(desc(Message.created_at))
                    .limit(10)
                    .all()
                )
                history = [
                    {"role": m.role, "content": m.content}
                    for m in reversed(history_rows)
                    if m.role in ("user", "assistant")
                ]

                user_msg = Message(
                    conversation_id=conv.id,
                    role="user",
                    agent_name="USER",
                    content=text,
                    status="completed",
                )
                db.add(user_msg)
                conv.updated_at = datetime.now(timezone.utc)
                db.commit()

                try:
                    orchestrator = ManuOrchestrator(db)
                    result = await orchestrator.run(
                        user_id=user.id,
                        conversation_id=conv.id,
                        prompt=text,
                        forced_agent=agent,
                        history=history,
                        voice_mode=True,
                    )
                except Exception as exc:
                    await websocket.send_json({"type": "error", "message": str(exc)})
                    await websocket.send_json({"type": "state", "state": "idle"})
                    continue

                selected = result.get("selected_agents") or ["MANU"]
                await websocket.send_json(
                    {
                        "type": "routing",
                        "agents": selected,
                        "requires_approval": bool(result.get("requires_approval")),
                        "approval_id": result.get("approval_id"),
                    }
                )

                for tool_res in result.get("tool_results") or []:
                    await websocket.send_json({"type": "tool", "tool": tool_res})

                final_text = result.get("final_response") or ""
                assistant_msg = Message(
                    conversation_id=conv.id,
                    role="assistant",
                    agent_name="MANU",
                    delegated_agents=selected,
                    content=final_text,
                    tool_calls=result.get("tool_results") or [],
                    tokens_prompt=result.get("tokens_prompt", 0),
                    tokens_completion=result.get("tokens_completion", 0),
                    latency_ms=result.get("latency_ms", 0.0),
                    model_used=result.get("model_used"),
                    status=result.get("status", "completed"),
                    error_message=result.get("error_message"),
                )
                db.add(assistant_msg)
                conv.updated_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(assistant_msg)

                await websocket.send_json(
                    {
                        "type": "response",
                        "conversation_id": conv.id,
                        "message": MessageResponse.model_validate(assistant_msg).model_dump(mode="json"),
                        "speech_text": _clean_speech_text(final_text),
                        "requires_approval": bool(result.get("requires_approval")),
                        "approval_id": result.get("approval_id"),
                    }
                )
            else:
                await websocket.send_json({"type": "error", "message": f"Unknown message type: {msg_type}"})

    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        pass
    finally:
        db.close()
