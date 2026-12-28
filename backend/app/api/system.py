import io
import platform
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional
import psutil
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.mcp.executor import execute_mcp_tool
from app.models.entities import (
    Agent,
    AgentTask,
    AppSetting,
    AuditLog,
    Automation,
    Conversation,
    MCPServer,
    Memory,
    Message,
    Notification,
    PendingApproval,
    ToolExecution,
    User,
)
from app.schemas.schemas import (
    ApprovalDecisionRequest,
    ApprovalResponse,
    AuditLogResponse,
    NotificationResponse,
    SettingUpdateRequest,
)
from app.security.auth import get_current_user
from app.services.ai_provider import ai_provider

settings = get_settings()
router = APIRouter(tags=["System, Health & Settings"])
_START_TIME = time.monotonic()


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    db_ok = True
    try:
        db.execute(func.count(Agent.id)).scalar()
    except Exception:
        db_ok = False
    return {
        "status": "healthy" if db_ok else "degraded",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": "connected" if db_ok else "error",
        "ai_provider": settings.AI_PROVIDER,
        "ai_configured": ai_provider.is_configured(),
        "uptime_seconds": round(time.monotonic() - _START_TIME, 1),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/metrics")
def system_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    total_prompt = db.query(func.coalesce(func.sum(Message.tokens_prompt), 0)).scalar() or 0
    total_comp = db.query(func.coalesce(func.sum(Message.tokens_completion), 0)).scalar() or 0
    return {
        "system": {
            "cpu_percent": psutil.cpu_percent(interval=0.05),
            "memory_percent": mem.percent,
            "memory_used_mb": round(mem.used / (1024 * 1024), 1),
            "memory_total_mb": round(mem.total / (1024 * 1024), 1),
            "disk_percent": disk.percent,
            "python_version": platform.python_version(),
            "uptime_seconds": round(time.monotonic() - _START_TIME, 1),
        },
        "usage": {
            "tokens_prompt": int(total_prompt),
            "tokens_completion": int(total_comp),
            "tokens_total": int(total_prompt + total_comp),
            "conversations": db.query(Conversation).filter(Conversation.user_id == current_user.id).count(),
            "messages": db.query(Message).count(),
            "tasks_total": db.query(AgentTask).filter(AgentTask.user_id == current_user.id).count(),
            "tool_executions": db.query(ToolExecution).count(),
            "memories": db.query(Memory).filter(Memory.user_id == current_user.id).count(),
            "automations": db.query(Automation).filter(Automation.user_id == current_user.id).count(),
        },
    }


@router.get("/dashboard")
def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    agents = db.query(Agent).all()
    agents.sort(key=lambda a: (0 if a.is_orchestrator else 1, a.code))
    recent_tasks = (
        db.query(AgentTask)
        .filter(AgentTask.user_id == current_user.id)
        .order_by(desc(AgentTask.created_at))
        .limit(8)
        .all()
    )
    recent_logs = (
        db.query(AuditLog)
        .order_by(desc(AuditLog.created_at))
        .limit(10)
        .all()
    )
    pending_approvals = (
        db.query(PendingApproval)
        .filter(PendingApproval.user_id == current_user.id, PendingApproval.status == "pending")
        .order_by(desc(PendingApproval.created_at))
        .all()
    )
    mcp_servers = db.query(MCPServer).all()
    total_prompt = db.query(func.coalesce(func.sum(Message.tokens_prompt), 0)).scalar() or 0
    total_comp = db.query(func.coalesce(func.sum(Message.tokens_completion), 0)).scalar() or 0
    unread_notif = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.is_read == False)  # noqa: E712
        .count()
    )
    mem = psutil.virtual_memory()

    return {
        "user": {
            "username": current_user.username,
            "email": current_user.email,
            "role": current_user.role,
        },
        "ai": ai_provider.get_config(db=db, user_id=current_user.id),
        "agents_summary": {
            "total": len(agents),
            "online": sum(1 for a in agents if a.is_enabled and a.status in ("online", "busy")),
            "offline": sum(1 for a in agents if not a.is_enabled or a.status == "offline"),
            "list": [
                {
                    "code": a.code,
                    "name": a.name,
                    "role_title": a.role_title,
                    "status": a.status,
                    "is_enabled": a.is_enabled,
                    "accent_color": a.accent_color,
                    "tasks_completed": a.tasks_completed,
                    "tasks_failed": a.tasks_failed,
                    "current_task": a.current_task,
                }
                for a in agents
            ],
        },
        "mcp_summary": {
            "total": len(mcp_servers),
            "connected": sum(1 for s in mcp_servers if s.status == "connected"),
            "unconfigured": sum(1 for s in mcp_servers if s.status == "unconfigured"),
        },
        "stats": {
            "tokens_prompt": int(total_prompt),
            "tokens_completion": int(total_comp),
            "tokens_total": int(total_prompt + total_comp),
            "memories_count": db.query(Memory).filter(Memory.user_id == current_user.id).count(),
            "automations_active": db.query(Automation)
            .filter(Automation.user_id == current_user.id, Automation.is_enabled == True)  # noqa: E712
            .count(),
            "pending_approvals": len(pending_approvals),
            "unread_notifications": unread_notif,
        },
        "system_health": {
            "status": "healthy",
            "cpu_percent": psutil.cpu_percent(interval=0.05),
            "memory_percent": mem.percent,
            "uptime_seconds": round(time.monotonic() - _START_TIME, 1),
        },
        "recent_tasks": [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "progress": t.progress,
                "delegated_by": t.delegated_by,
                "latency_ms": t.latency_ms,
                "created_at": t.created_at.isoformat(),
            }
            for t in recent_tasks
        ],
        "recent_activity": [
            {
                "id": l.id,
                "actor": l.actor,
                "action": l.action,
                "level": l.level,
                "status": l.status,
                "details": l.details,
                "created_at": l.created_at.isoformat(),
            }
            for l in recent_logs
        ],
        "pending_approvals": [
            ApprovalResponse.model_validate(a).model_dump(mode="json") for a in pending_approvals
        ],
    }


@router.get("/models")
async def list_ai_models(
    refresh: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await ai_provider.list_models(force_refresh=refresh, db=db, user_id=current_user.id)


@router.get("/notifications", response_model=List[NotificationResponse])
def list_notifications(
    limit: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(desc(Notification.created_at))
        .limit(limit)
        .all()
    )


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"id": notification_id, "is_read": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read == False  # noqa: E712
    ).update({"is_read": True})
    db.commit()
    return {"status": "ok"}


@router.get("/approvals", response_model=List[ApprovalResponse])
def list_approvals(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(PendingApproval).filter(PendingApproval.user_id == current_user.id)
    if status_filter:
        q = q.filter(PendingApproval.status == status_filter)
    return q.order_by(desc(PendingApproval.created_at)).limit(50).all()


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    approval = (
        db.query(PendingApproval)
        .filter(PendingApproval.id == approval_id, PendingApproval.user_id == current_user.id)
        .first()
    )
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if approval.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval already decided ({approval.status}).")

    approval.status = payload.decision
    approval.decision_note = payload.note or ""
    approval.decided_at = datetime.now(timezone.utc)

    execution_outcome = None
    # If an approved MCP tool call, execute it now with bypass_approval=True
    if payload.decision == "approved" and approval.action_type == "tool_call":
        pl = approval.payload or {}
        srv = db.query(MCPServer).filter(MCPServer.id == pl.get("server_id")).first()
        if srv and pl.get("tool_name"):
            exec_res = await execute_mcp_tool(
                db=db,
                server=srv,
                tool_name=pl["tool_name"],
                args=pl.get("args") or {},
                agent_code=approval.agent_code,
                user_id=current_user.id,
                bypass_approval=True,
            )
            execution_outcome = {
                "execution_id": exec_res.id,
                "status": exec_res.status,
                "output": exec_res.output_result,
                "error": exec_res.error_message,
            }

    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action=f"approval_{payload.decision}",
            resource_type="approval",
            resource_id=approval.id,
            level="security",
            status=payload.decision,
            details={"action_type": approval.action_type, "note": approval.decision_note},
        )
    )
    db.add(
        Notification(
            user_id=current_user.id,
            title=f"Approval {payload.decision.title()}: {approval.title}",
            message=execution_outcome["status"] if execution_outcome else f"Decision recorded by {current_user.username}.",
            level="success" if payload.decision == "approved" else "warning",
            source="SENTINEL",
        )
    )
    db.commit()
    db.refresh(approval)
    return {
        "approval": ApprovalResponse.model_validate(approval),
        "execution_outcome": execution_outcome,
    }


@router.get("/audit-logs", response_model=List[AuditLogResponse])
def list_audit_logs(
    level: Optional[str] = Query(None),
    limit: int = Query(80, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if level:
        q = q.filter(AuditLog.level == level)
    return q.order_by(desc(AuditLog.created_at)).limit(limit).all()


@router.get("/settings")
def get_settings_map(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(AppSetting).filter(AppSetting.user_id == current_user.id).all()
    result = {r.key: {"category": r.category, "value": r.value, "updated_at": r.updated_at.isoformat()} for r in rows}
    result["env_status"] = {
        "ai_provider": settings.AI_PROVIDER,
        "ai_base_url": settings.AI_BASE_URL,
        "ai_key_configured": ai_provider.is_configured(),
        "ai_model_env": settings.AI_MODEL or None,
        "github_configured": bool(settings.GITHUB_TOKEN.strip()),
        "gmail_configured": bool(settings.GMAIL_CLIENT_ID and settings.GMAIL_CLIENT_SECRET and settings.GMAIL_REFRESH_TOKEN),
        "gcal_configured": bool(settings.GOOGLE_CALENDAR_CREDENTIALS_PATH),
        "postgres_configured": bool(settings.POSTGRES_MCP_URL),
        "database_backend": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
    }
    return result


@router.put("/settings/{key}")
def upsert_setting(
    key: str,
    payload: SettingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(AppSetting)
        .filter(AppSetting.user_id == current_user.id, AppSetting.key == key)
        .first()
    )
    if not row:
        row = AppSetting(
            user_id=current_user.id,
            category=payload.category,
            key=key,
            value=payload.value,
            is_secret=False,
        )
        db.add(row)
    else:
        row.category = payload.category
        row.value = payload.value
    db.commit()
    db.refresh(row)
    return {"key": row.key, "category": row.category, "value": row.value}


@router.get("/export/project")
def export_project_zip(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stream a clean, runnable ZIP archive of SKYDIVING AI without secrets or caches."""
    project_root = Path(__file__).resolve().parents[3]
    excluded_dirs = {".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "dist", ".git"}
    excluded_files = {".env"}
    excluded_suffixes = (".db", ".db-wal", ".db-shm", ".pyc", ".pyo", ".zip")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(project_root.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(project_root)
            if any(part in excluded_dirs for part in rel.parts):
                continue
            if path.name in excluded_files:
                continue
            if path.name.endswith(excluded_suffixes):
                continue
            # Keep .env.example safely
            zf.write(path, arcname=str(Path("skydiving-ai") / rel))

    buf.seek(0)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="project_exported_zip",
            resource_type="system",
            level="info",
            status="success",
            details={"excluded_secrets": True},
        )
    )
    db.commit()
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="skydiving-ai.zip"'},
    )

