from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.memory.service import get_memory_stats, search_memories
from app.models.entities import AuditLog, Memory, User
from app.schemas.schemas import MemoryCreate, MemoryResponse, MemoryUpdate
from app.security.auth import get_current_user

router = APIRouter(prefix="/memories", tags=["Memory Center"])


@router.get("", response_model=List[MemoryResponse])
def list_memories(
    q: str = Query("", alias="search"),
    memory_type: Optional[str] = Query(None, alias="type"),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return search_memories(db, current_user.id, query=q, memory_type=memory_type, limit=limit)


@router.get("/stats")
def memory_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_memory_stats(db, current_user.id)


@router.post("", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def create_memory(
    payload: MemoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mem = Memory(
        user_id=current_user.id,
        memory_type=payload.memory_type,
        title=payload.title.strip(),
        content=payload.content.strip(),
        tags=[t.strip().lower() for t in payload.tags if t.strip()],
        source_agent="CORTEX",
        importance=payload.importance,
        is_pinned=payload.is_pinned,
    )
    db.add(mem)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor="CORTEX",
            action="memory_created",
            resource_type="memory",
            level="info",
            status="success",
            details={"title": mem.title, "type": mem.memory_type},
        )
    )
    db.commit()
    db.refresh(mem)
    return mem


@router.patch("/{memory_id}", response_model=MemoryResponse)
def update_memory(
    memory_id: str,
    payload: MemoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mem = db.query(Memory).filter(Memory.id == memory_id, Memory.user_id == current_user.id).first()
    if not mem:
        raise HTTPException(status_code=404, detail="Memory not found.")
    if payload.memory_type is not None:
        mem.memory_type = payload.memory_type
    if payload.title is not None:
        mem.title = payload.title.strip()
    if payload.content is not None:
        mem.content = payload.content.strip()
    if payload.tags is not None:
        mem.tags = [t.strip().lower() for t in payload.tags if t.strip()]
    if payload.importance is not None:
        mem.importance = payload.importance
    if payload.is_pinned is not None:
        mem.is_pinned = payload.is_pinned
    db.commit()
    db.refresh(mem)
    return mem


@router.delete("/{memory_id}")
def delete_memory(
    memory_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mem = db.query(Memory).filter(Memory.id == memory_id, Memory.user_id == current_user.id).first()
    if not mem:
        raise HTTPException(status_code=404, detail="Memory not found.")
    title = mem.title
    db.delete(mem)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="memory_deleted",
            resource_type="memory",
            resource_id=memory_id,
            level="info",
            status="success",
            details={"title": title},
        )
    )
    db.commit()
    return {"deleted": memory_id}
