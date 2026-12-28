from typing import Dict, List, Optional
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session
from app.models.entities import Memory


def search_memories(
    db: Session,
    user_id: str,
    query: str = "",
    memory_type: Optional[str] = None,
    limit: int = 20,
) -> List[Memory]:
    q = db.query(Memory).filter(Memory.user_id == user_id)
    if memory_type and memory_type != "all":
        q = q.filter(Memory.memory_type == memory_type)
    if query and query.strip():
        terms = [t.strip() for t in query.strip().split() if len(t.strip()) > 1]
        if terms:
            clauses = []
            for t in terms:
                pattern = f"%{t}%"
                clauses.append(Memory.title.ilike(pattern))
                clauses.append(Memory.content.ilike(pattern))
            q = q.filter(or_(*clauses))
    return q.order_by(desc(Memory.is_pinned), desc(Memory.importance), desc(Memory.updated_at)).limit(limit).all()


def retrieve_relevant_context(db: Session, user_id: str, prompt: str, limit: int = 5) -> List[Memory]:
    """Retrieve pinned preferences + keyword-matching memories for MANU's context window."""
    pinned = (
        db.query(Memory)
        .filter(Memory.user_id == user_id, Memory.is_pinned == True)  # noqa: E712
        .order_by(desc(Memory.importance))
        .limit(3)
        .all()
    )
    seen_ids = {m.id for m in pinned}
    matched = search_memories(db, user_id, query=prompt, limit=limit)
    combined = list(pinned)
    for m in matched:
        if m.id not in seen_ids and len(combined) < limit:
            combined.append(m)
            seen_ids.add(m.id)
    # Increment access counts for retrieved memories
    for m in combined:
        m.access_count = (m.access_count or 0) + 1
    if combined:
        db.commit()
    return combined


def get_memory_stats(db: Session, user_id: str) -> Dict[str, int]:
    all_mem = db.query(Memory).filter(Memory.user_id == user_id).all()
    counts = {
        "total": len(all_mem),
        "short_term": 0,
        "long_term": 0,
        "conversation": 0,
        "preference": 0,
        "pinned": 0,
        "total_chars": 0,
    }
    for m in all_mem:
        if m.memory_type in counts:
            counts[m.memory_type] += 1
        if m.is_pinned:
            counts["pinned"] += 1
        counts["total_chars"] += len(m.content or "") + len(m.title or "")
    return counts
