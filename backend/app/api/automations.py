from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import Automation, User
from app.schemas.schemas import AutomationCreate, AutomationResponse, AutomationUpdate
from app.security.auth import get_current_user
from app.services.scheduler import execute_automation_job, remove_automation_job, schedule_automation

router = APIRouter(prefix="/automations", tags=["Automation Center"])


@router.get("", response_model=List[AutomationResponse])
def list_automations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(Automation)
        .filter(Automation.user_id == current_user.id)
        .order_by(desc(Automation.created_at))
        .all()
    )


@router.post("", response_model=AutomationResponse, status_code=status.HTTP_201_CREATED)
def create_automation(
    payload: AutomationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auto = Automation(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        automation_type=payload.automation_type,
        target_agent=payload.target_agent.upper(),
        action_prompt=payload.action_prompt.strip(),
        schedule_cron=payload.schedule_cron.strip() if payload.schedule_cron else None,
        run_at=payload.run_at,
        is_enabled=payload.is_enabled,
        notify_on_complete=payload.notify_on_complete,
        last_status="pending",
    )
    db.add(auto)
    db.commit()
    db.refresh(auto)
    schedule_automation(auto)
    db.commit()
    db.refresh(auto)
    return auto


@router.patch("/{automation_id}", response_model=AutomationResponse)
def update_automation(
    automation_id: str,
    payload: AutomationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auto = db.query(Automation).filter(Automation.id == automation_id, Automation.user_id == current_user.id).first()
    if not auto:
        raise HTTPException(status_code=404, detail="Automation not found.")
    for field in ("name", "description", "action_prompt", "schedule_cron", "run_at", "is_enabled", "notify_on_complete"):
        val = getattr(payload, field)
        if val is not None:
            setattr(auto, field, val)
    db.commit()
    schedule_automation(auto)
    db.commit()
    db.refresh(auto)
    return auto


@router.post("/{automation_id}/run", response_model=AutomationResponse)
def trigger_automation_now(
    automation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auto = db.query(Automation).filter(Automation.id == automation_id, Automation.user_id == current_user.id).first()
    if not auto:
        raise HTTPException(status_code=404, detail="Automation not found.")
    execute_automation_job(auto.id)
    db.expire_all()
    refreshed = db.query(Automation).filter(Automation.id == automation_id).first()
    return refreshed


@router.delete("/{automation_id}")
def delete_automation(
    automation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auto = db.query(Automation).filter(Automation.id == automation_id, Automation.user_id == current_user.id).first()
    if not auto:
        raise HTTPException(status_code=404, detail="Automation not found.")
    remove_automation_job(auto.id)
    db.delete(auto)
    db.commit()
    return {"deleted": automation_id}
