import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from app.database.session import SessionLocal
from app.models.entities import AuditLog, Automation, Notification

logger = logging.getLogger("skydiving.scheduler")
scheduler = BackgroundScheduler(timezone="UTC")


def execute_automation_job(automation_id: str) -> None:
    """Execute a scheduled automation/reminder and record history & notification."""
    db = SessionLocal()
    try:
        auto = db.query(Automation).filter(Automation.id == automation_id).first()
        if not auto or not auto.is_enabled:
            return

        now = datetime.now(timezone.utc)
        output_text = f"[{auto.target_agent}] Automation '{auto.name}' triggered: {auto.action_prompt}"

        history = list(auto.run_history or [])
        history.insert(
            0,
            {
                "timestamp": now.isoformat(),
                "status": "success",
                "agent": auto.target_agent,
                "output": output_text,
            },
        )
        auto.run_history = history[:30]
        auto.last_run_at = now
        auto.last_status = "success"
        auto.last_output = output_text
        auto.run_count = (auto.run_count or 0) + 1

        if auto.automation_type == "reminder":
            # One-shot reminder marks itself disabled after firing
            auto.is_enabled = False
            auto.next_run_at = None

        if auto.notify_on_complete:
            db.add(
                Notification(
                    user_id=auto.user_id,
                    title=f"PULSE Automation: {auto.name}",
                    message=output_text,
                    level="info",
                    source=auto.target_agent,
                    metadata_json={"automation_id": auto.id},
                )
            )

        db.add(
            AuditLog(
                user_id=auto.user_id,
                actor="PULSE",
                action="automation_executed",
                resource_type="automation",
                resource_id=auto.id,
                level="info",
                status="success",
                details={"name": auto.name, "type": auto.automation_type},
            )
        )
        db.commit()
    except Exception as exc:
        logger.exception("Automation %s failed: %s", automation_id, exc)
        db.rollback()
    finally:
        db.close()


def schedule_automation(auto: Automation) -> None:
    """Register or update an automation in APScheduler."""
    job_id = f"auto_{auto.id}"
    try:
        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)
    except Exception:
        pass

    if not auto.is_enabled:
        return

    try:
        if auto.schedule_cron and auto.schedule_cron.strip():
            parts = auto.schedule_cron.strip().split()
            if len(parts) == 5:
                trigger = CronTrigger.from_crontab(auto.schedule_cron.strip(), timezone="UTC")
                job = scheduler.add_job(
                    execute_automation_job,
                    trigger=trigger,
                    id=job_id,
                    args=[auto.id],
                    replace_existing=True,
                )
                auto.next_run_at = job.next_run_time
        elif auto.run_at:
            run_dt = auto.run_at
            if run_dt.tzinfo is None:
                run_dt = run_dt.replace(tzinfo=timezone.utc)
            if run_dt > datetime.now(timezone.utc):
                job = scheduler.add_job(
                    execute_automation_job,
                    trigger=DateTrigger(run_date=run_dt),
                    id=job_id,
                    args=[auto.id],
                    replace_existing=True,
                )
                auto.next_run_at = job.next_run_time
    except Exception as exc:
        logger.warning("Could not schedule automation %s: %s", auto.id, exc)


def remove_automation_job(automation_id: str) -> None:
    job_id = f"auto_{automation_id}"
    try:
        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)
    except Exception:
        pass


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.start()
    db = SessionLocal()
    try:
        enabled = db.query(Automation).filter(Automation.is_enabled == True).all()  # noqa: E712
        for auto in enabled:
            schedule_automation(auto)
        db.commit()
    finally:
        db.close()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
