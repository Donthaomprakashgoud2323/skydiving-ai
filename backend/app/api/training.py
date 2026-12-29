import io
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.registry import AGENT_MAP
from app.database.session import get_db
from app.memory.service import retrieve_relevant_context
from app.models.entities import (
    Agent,
    AuditLog,
    Conversation,
    MCPServer,
    Memory,
    Message,
    TrainingExample,
    User,
)
from app.security.auth import get_current_user
from app.services.ai_provider import AIProviderError, ai_provider

router = APIRouter(prefix="/training", tags=["Training Data & Live Model Runner"])


def get_present_time_context() -> str:
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc + timedelta(hours=5, minutes=30)
    return (
        f"Current date/time (UTC): {now_utc.strftime('%A, %B %d, %Y %H:%M UTC')}\n"
        f"Current date/time (IST): {now_ist.strftime('%A, %B %d, %Y %I:%M %p IST')}"
    )


class TrainingExampleCreate(BaseModel):
    agent_code: str = Field("MANU", max_length=32)
    user_prompt: str = Field(..., min_length=2, max_length=4000)
    ideal_response: str = Field(..., min_length=2, max_length=8000)
    category: str = Field("knowledge", max_length=64)
    rating: int = Field(5, ge=1, le=5)
    is_active: bool = True
    source: str = Field("manual", max_length=32)


class TrainingExampleUpdate(BaseModel):
    agent_code: Optional[str] = None
    user_prompt: Optional[str] = None
    ideal_response: Optional[str] = None
    category: Optional[str] = None
    rating: Optional[int] = Field(None, ge=1, le=5)
    is_active: Optional[bool] = None


class TrainingExampleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_code: str
    user_prompt: str
    ideal_response: str
    category: str
    rating: int
    is_active: bool
    source: str
    created_at: datetime
    updated_at: datetime


class KnowledgeIngestRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=4, max_length=20000)
    tags: List[str] = []
    pin: bool = True
    also_create_training_pair: bool = True


class DirectModelRunRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=8000)
    agent_code: str = Field("MANU", max_length=32)
    model: Optional[str] = None
    temperature: float = Field(0.35, ge=0.0, le=1.5)
    include_present_data: bool = True
    include_memories: bool = True
    include_training_examples: bool = True


@router.get("/present-context")
def present_context(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return real present-time, system, memory, training, and AI key readiness snapshot."""
    ai_cfg = ai_provider.get_config(db=db, user_id=current_user.id)
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc + timedelta(hours=5, minutes=30)
    return {
        "utc": now_utc.isoformat(),
        "ist": now_ist.strftime("%Y-%m-%d %H:%M:%S IST"),
        "date_label": now_utc.strftime("%A, %B %d, %Y"),
        "ai": ai_cfg,
        "agents_online": db.query(Agent).filter(Agent.is_enabled == True).count(),  # noqa: E712
        "mcp_connected": db.query(MCPServer).filter(MCPServer.status == "connected").count(),
        "memories_count": db.query(Memory).filter(Memory.user_id == current_user.id).count(),
        "training_examples_active": db.query(TrainingExample)
        .filter(TrainingExample.user_id == current_user.id, TrainingExample.is_active == True)  # noqa: E712
        .count(),
        "training_note": (
            "API-hosted models (Groq/OpenAI-compatible) do not update neural weights directly over chat APIs. "
            "SKYDIVING AI trains behavior immediately via CORTEX RAG knowledge grounding + active few-shot "
            "training pairs, and exports standard JSONL datasets for external fine-tuning."
        ),
    }


@router.get("/examples", response_model=List[TrainingExampleResponse])
def list_training_examples(
    agent_code: Optional[str] = Query(None),
    only_active: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(TrainingExample).filter(TrainingExample.user_id == current_user.id)
    if agent_code:
        q = q.filter(TrainingExample.agent_code == agent_code.upper())
    if only_active:
        q = q.filter(TrainingExample.is_active == True)  # noqa: E712
    return q.order_by(desc(TrainingExample.rating), desc(TrainingExample.updated_at)).limit(200).all()


@router.post("/examples", response_model=TrainingExampleResponse, status_code=status.HTTP_201_CREATED)
def create_training_example(
    payload: TrainingExampleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = TrainingExample(
        user_id=current_user.id,
        agent_code=payload.agent_code.upper(),
        user_prompt=payload.user_prompt.strip(),
        ideal_response=payload.ideal_response.strip(),
        category=payload.category.strip(),
        rating=payload.rating,
        is_active=payload.is_active,
        source=payload.source,
    )
    db.add(row)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="training_example_added",
            resource_type="training",
            level="info",
            status="success",
            details={"agent": row.agent_code, "category": row.category},
        )
    )
    db.commit()
    db.refresh(row)
    return row


@router.patch("/examples/{example_id}", response_model=TrainingExampleResponse)
def update_training_example(
    example_id: str,
    payload: TrainingExampleUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(TrainingExample)
        .filter(TrainingExample.id == example_id, TrainingExample.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Training example not found.")
    for field in ("agent_code", "user_prompt", "ideal_response", "category", "rating", "is_active"):
        val = getattr(payload, field)
        if val is not None:
            setattr(row, field, val.upper() if field == "agent_code" else val)
    db.commit()
    db.refresh(row)
    return row


@router.delete("/examples/{example_id}")
def delete_training_example(
    example_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(TrainingExample)
        .filter(TrainingExample.id == example_id, TrainingExample.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Training example not found.")
    db.delete(row)
    db.commit()
    return {"deleted": example_id}


@router.post("/ingest", status_code=status.HTTP_201_CREATED)
def ingest_present_data(
    payload: KnowledgeIngestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Ingest updated present-day facts into CORTEX memory (immediate RAG grounding) + optional training pair."""
    tags = list(dict.fromkeys([t.strip().lower() for t in payload.tags if t.strip()] + ["present-data", "training"]))
    mem = Memory(
        user_id=current_user.id,
        memory_type="long_term",
        title=payload.title.strip(),
        content=payload.content.strip(),
        tags=tags,
        source_agent="CORTEX",
        importance=5 if payload.pin else 4,
        is_pinned=payload.pin,
    )
    db.add(mem)
    db.flush()

    example_id = None
    if payload.also_create_training_pair:
        ex = TrainingExample(
            user_id=current_user.id,
            agent_code="MANU",
            user_prompt=f"What do you know about {payload.title.strip()}?",
            ideal_response=payload.content.strip()[:4000],
            category="present-data",
            rating=5,
            is_active=True,
            source="ingest",
        )
        db.add(ex)
        db.flush()
        example_id = ex.id

    db.add(
        AuditLog(
            user_id=current_user.id,
            actor="CORTEX",
            action="present_data_ingested",
            resource_type="training",
            resource_id=mem.id,
            level="info",
            status="success",
            details={"title": mem.title, "pinned": mem.is_pinned, "chars": len(mem.content)},
        )
    )
    db.commit()
    return {
        "memory_id": mem.id,
        "training_example_id": example_id,
        "title": mem.title,
        "tags": tags,
        "status": "ingested",
    }


@router.get("/export-jsonl")
def export_jsonl_dataset(
    include_chat_history: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export curated training examples + chat turns as an OpenAI/Groq/Unsloth-compatible JSONL dataset."""
    lines: List[str] = []

    examples = (
        db.query(TrainingExample)
        .filter(TrainingExample.user_id == current_user.id, TrainingExample.is_active == True)  # noqa: E712
        .order_by(desc(TrainingExample.rating), desc(TrainingExample.updated_at))
        .all()
    )
    for ex in examples:
        agent_info = AGENT_MAP.get(ex.agent_code, AGENT_MAP["MANU"])
        record = {
            "messages": [
                {"role": "system", "content": agent_info["system_prompt"]},
                {"role": "user", "content": ex.user_prompt},
                {"role": "assistant", "content": ex.ideal_response},
            ],
            "metadata": {
                "source": ex.source,
                "agent": ex.agent_code,
                "category": ex.category,
                "rating": ex.rating,
            },
        }
        lines.append(json.dumps(record, ensure_ascii=False))

    if include_chat_history:
        convs = (
            db.query(Conversation)
            .filter(Conversation.user_id == current_user.id)
            .order_by(desc(Conversation.updated_at))
            .limit(30)
            .all()
        )
        for conv in convs:
            msgs = (
                db.query(Message)
                .filter(Message.conversation_id == conv.id, Message.status == "completed")
                .order_by(Message.created_at)
                .all()
            )
            for i in range(len(msgs) - 1):
                if msgs[i].role == "user" and msgs[i + 1].role == "assistant":
                    record = {
                        "messages": [
                            {"role": "system", "content": AGENT_MAP["MANU"]["system_prompt"]},
                            {"role": "user", "content": msgs[i].content},
                            {"role": "assistant", "content": msgs[i + 1].content},
                        ],
                        "metadata": {"source": "chat_history", "conversation_id": conv.id},
                    }
                    lines.append(json.dumps(record, ensure_ascii=False))

    payload = "\n".join(lines) + ("\n" if lines else "")
    buf = io.BytesIO(payload.encode("utf-8"))
    return StreamingResponse(
        buf,
        media_type="application/jsonl",
        headers={"Content-Disposition": 'attachment; filename="manu-training-dataset.jsonl"'},
    )


@router.post("/run-model")
async def run_model_with_data(
    payload: DirectModelRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run the configured AI key pool directly with present-time, CORTEX memories, and active training examples."""
    if not ai_provider.is_configured(db=db, user_id=current_user.id):
        raise HTTPException(
            status_code=503,
            detail="No active AI API key configured. Add a key in Settings or backend/.env.",
        )

    code = payload.agent_code.upper()
    info = AGENT_MAP.get(code, AGENT_MAP["MANU"])
    sections = [info["system_prompt"]]

    if payload.include_present_data:
        sections.append(get_present_time_context())

    memories_used: List[str] = []
    if payload.include_memories:
        mems = retrieve_relevant_context(db, current_user.id, payload.prompt, limit=5)
        if mems:
            memories_used = [m.title for m in mems]
            sections.append(
                "CORTEX Up-to-Date Memories:\n"
                + "\n".join(f"- [{m.memory_type}] {m.title}: {m.content}" for m in mems)
            )

    examples_used = 0
    if payload.include_training_examples:
        exs = (
            db.query(TrainingExample)
            .filter(TrainingExample.user_id == current_user.id, TrainingExample.is_active == True)  # noqa: E712
            .order_by(desc(TrainingExample.rating), desc(TrainingExample.updated_at))
            .limit(4)
            .all()
        )
        if exs:
            examples_used = len(exs)
            sections.append(
                "Curated Training Examples (follow this style and factual data):\n"
                + "\n".join(f"Q: {e.user_prompt}\nA: {e.ideal_response}" for e in exs)
            )

    messages = [
        {"role": "system", "content": "\n\n".join(sections)},
        {"role": "user", "content": payload.prompt},
    ]

    try:
        content, meta = await ai_provider.chat_completion(
            messages=messages,
            model=payload.model,
            temperature=payload.temperature,
            db=db,
            user_id=current_user.id,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=code,
            action="direct_model_run",
            resource_type="ai_model",
            level="info",
            status="success",
            details={
                "model": meta.get("model"),
                "key_label": meta.get("key_label"),
                "failover_used": meta.get("failover_used"),
                "memories_used": len(memories_used),
                "examples_used": examples_used,
            },
        )
    )
    db.commit()

    return {
        "output": content,
        "agent": code,
        "context_used": {
            "present_data_included": payload.include_present_data,
            "memories_used": memories_used,
            "training_examples_used": examples_used,
        },
        "meta": meta,
    }
