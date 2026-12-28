from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import Agent, AgentTask, AuditLog, User
from app.schemas.schemas import AgentResponse, AgentTaskResponse, AgentUpdateRequest
from app.security.auth import get_current_user

router = APIRouter(tags=["Agents & Tasks"])


@router.get("/agents", response_model=List[AgentResponse])
def list_agents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agents = db.query(Agent).all()
    # Keep MANU first
    agents.sort(key=lambda a: (0 if a.is_orchestrator else 1, a.code))
    return agents


@router.get("/agents/{code}", response_model=AgentResponse)
def get_agent(
    code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.code == code.upper()).first()
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{code}' not found.")
    return agent


@router.patch("/agents/{code}", response_model=AgentResponse)
def update_agent(
    code: str,
    payload: AgentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.code == code.upper()).first()
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{code}' not found.")
    if payload.is_enabled is not None:
        if agent.is_orchestrator and not payload.is_enabled:
            raise HTTPException(status_code=400, detail="MANU (central orchestrator) cannot be disabled.")
        agent.is_enabled = payload.is_enabled
        agent.status = "online" if payload.is_enabled else "offline"
    if payload.config is not None:
        merged = dict(agent.config or {})
        merged.update(payload.config)
        agent.config = merged
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="agent_updated",
            resource_type="agent",
            resource_id=agent.code,
            level="info",
            status="success",
            details={"is_enabled": agent.is_enabled},
        )
    )
    db.commit()
    db.refresh(agent)
    return agent


@router.get("/agents/{code}/tasks", response_model=List[AgentTaskResponse])
def get_agent_tasks(
    code: str,
    limit: int = Query(25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.code == code.upper()).first()
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{code}' not found.")
    return (
        db.query(AgentTask)
        .filter(AgentTask.agent_id == agent.id)
        .order_by(desc(AgentTask.created_at))
        .limit(limit)
        .all()
    )


@router.get("/tasks", response_model=List[AgentTaskResponse])
def list_tasks(
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(40, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AgentTask).filter(AgentTask.user_id == current_user.id)
    if status_filter:
        q = q.filter(AgentTask.status == status_filter)
    return q.order_by(desc(AgentTask.created_at)).limit(limit).all()
