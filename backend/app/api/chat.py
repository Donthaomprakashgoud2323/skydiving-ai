import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.models.entities import Conversation, Message, User
from app.orchestrator.manu_graph import ManuOrchestrator
from app.schemas.schemas import (
    ChatRequest,
    ConversationCreate,
    ConversationResponse,
    ConversationUpdate,
    MessageResponse,
)
from app.security.auth import get_current_user
from app.security.sandbox import resolve_sandbox_path

settings = get_settings()
router = APIRouter(tags=["Chat & Conversations"])


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/conversations", response_model=List[ConversationResponse])
def list_conversations(
    search: Optional[str] = Query(None),
    include_archived: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Conversation).filter(Conversation.user_id == current_user.id)
    if not include_archived:
        q = q.filter(Conversation.is_archived == False)  # noqa: E712
    if search and search.strip():
        q = q.filter(Conversation.title.ilike(f"%{search.strip()}%"))
    return q.order_by(desc(Conversation.updated_at)).limit(100).all()


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = Conversation(
        user_id=current_user.id,
        title=(payload.title or "New Conversation").strip()[:255],
        active_agent=(payload.active_agent or "AUTO").upper(),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if payload.title is not None:
        conv.title = payload.title.strip()[:255]
    if payload.active_agent is not None:
        conv.active_agent = payload.active_agent.upper()
    if payload.is_archived is not None:
        conv.is_archived = payload.is_archived
    db.commit()
    db.refresh(conv)
    return conv


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"deleted": conversation_id}


@router.get("/conversations/{conversation_id}/messages", response_model=List[MessageResponse])
def get_messages(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
        .all()
    )


def _get_or_create_conversation(
    db: Session, user: User, conversation_id: Optional[str], initial_prompt: str, agent: Optional[str]
) -> Conversation:
    if conversation_id:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == conversation_id, Conversation.user_id == user.id)
            .first()
        )
        if conv:
            return conv
    title = initial_prompt.strip().splitlines()[0][:64]
    conv = Conversation(
        user_id=user.id,
        title=title or "New Conversation",
        active_agent=(agent or "AUTO").upper(),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.post("/chat")
async def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_or_create_conversation(db, current_user, payload.conversation_id, payload.message, payload.agent)
    history_rows = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(desc(Message.created_at))
        .limit(10)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(history_rows) if m.role in ("user", "assistant")]

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        agent_name="USER",
        content=payload.message,
        attachments=payload.attachments or [],
        status="completed",
    )
    db.add(user_msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)

    orchestrator = ManuOrchestrator(db)
    result = await orchestrator.run(
        user_id=current_user.id,
        conversation_id=conv.id,
        prompt=payload.message,
        forced_agent=payload.agent,
        model=payload.model,
        history=history,
        attachments=payload.attachments,
        voice_mode=payload.voice_mode,
    )

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        agent_name="MANU",
        delegated_agents=result.get("selected_agents") or ["MANU"],
        content=result.get("final_response") or "",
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

    return {
        "conversation": ConversationResponse.model_validate(conv),
        "user_message": MessageResponse.model_validate(user_msg),
        "assistant_message": MessageResponse.model_validate(assistant_msg),
        "requires_approval": bool(result.get("requires_approval")),
        "approval_id": result.get("approval_id"),
    }


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = _get_or_create_conversation(db, current_user, payload.conversation_id, payload.message, payload.agent)
    history_rows = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(desc(Message.created_at))
        .limit(10)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(history_rows) if m.role in ("user", "assistant")]

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        agent_name="USER",
        content=payload.message,
        attachments=payload.attachments or [],
        status="completed",
    )
    db.add(user_msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)

    async def event_generator() -> AsyncIterator[str]:
        yield _sse("meta", {"conversation_id": conv.id, "title": conv.title, "user_message_id": user_msg.id})
        yield _sse("status", {"stage": "routing", "message": "MANU analyzing command and selecting specialist agent(s)..."})

        orchestrator = ManuOrchestrator(db)
        try:
            result = await orchestrator.run(
                user_id=current_user.id,
                conversation_id=conv.id,
                prompt=payload.message,
                forced_agent=payload.agent,
                model=payload.model,
                history=history,
                attachments=payload.attachments,
                voice_mode=payload.voice_mode,
            )
        except Exception as exc:
            yield _sse("error", {"message": str(exc)})
            return

        selected = result.get("selected_agents") or ["MANU"]
        yield _sse(
            "routing",
            {
                "agents": selected,
                "capabilities": result.get("capabilities") or [],
                "requires_approval": bool(result.get("requires_approval")),
                "approval_id": result.get("approval_id"),
                "memories_count": len(result.get("memories_used") or []),
            },
        )

        for tool_res in result.get("tool_results") or []:
            yield _sse("tool", tool_res)

        full_text = result.get("final_response") or ""
        # Stream chunks cleanly for responsive real-time rendering
        chunk_size = 24
        for i in range(0, len(full_text), chunk_size):
            yield _sse("token", {"delta": full_text[i : i + chunk_size]})
            await asyncio.sleep(0.012)

        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            agent_name="MANU",
            delegated_agents=selected,
            content=full_text,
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

        yield _sse(
            "done",
            {
                "message": MessageResponse.model_validate(assistant_msg).model_dump(mode="json"),
                "requires_approval": bool(result.get("requires_approval")),
                "approval_id": result.get("approval_id"),
            },
        )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    safe_name = Path(file.filename).name.replace("..", "_")
    rel_path = f"uploads/{safe_name}"
    target = resolve_sandbox_path(rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read()
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB upload limit.")

    target.write_bytes(data)
    preview = ""
    if file.content_type and ("text" in file.content_type or safe_name.endswith((".py", ".js", ".ts", ".json", ".md", ".csv", ".sql"))):
        preview = data.decode("utf-8", errors="replace")[:500]
    return {
        "filename": safe_name,
        "sandbox_path": rel_path,
        "size_bytes": len(data),
        "content_type": file.content_type,
        "preview": preview,
    }
