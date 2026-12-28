from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.database.session import get_db
from app.models.entities import AIKey, AuditLog, User
from app.security.auth import get_current_user
from app.security.crypto import decrypt_api_key, encrypt_api_key, mask_api_key
from app.services.ai_provider import PROVIDER_PRESETS, ai_provider

settings = get_settings()
router = APIRouter(prefix="/ai-keys", tags=["Multi-API Keys & Failover"])


class AIKeyCreate(BaseModel):
    label: str = Field(..., min_length=2, max_length=120)
    provider: str = Field("groq", min_length=2, max_length=48)
    base_url: str = Field(..., min_length=8, max_length=512)
    api_key: str = Field(..., min_length=6, max_length=512)
    default_model: Optional[str] = Field(None, max_length=160)
    priority: int = Field(10, ge=1, le=999)
    is_active: bool = True
    is_default: bool = False


class AIKeyUpdate(BaseModel):
    label: Optional[str] = Field(None, min_length=2, max_length=120)
    provider: Optional[str] = Field(None, min_length=2, max_length=48)
    base_url: Optional[str] = Field(None, min_length=8, max_length=512)
    api_key: Optional[str] = Field(None, min_length=6, max_length=512)
    default_model: Optional[str] = Field(None, max_length=160)
    priority: Optional[int] = Field(None, ge=1, le=999)
    is_active: Optional[bool] = None
    is_default: Optional[bool] = None


class AIKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    label: str
    provider: str
    base_url: str
    default_model: Optional[str] = None
    key_masked: str
    priority: int
    is_active: bool
    is_default: bool
    last_status: str
    last_error: Optional[str] = None
    last_tested_at: Optional[datetime] = None
    usage_count: int
    last_used_at: Optional[datetime] = None
    created_at: datetime


def _validate_base_url(url: str) -> str:
    clean = url.strip().rstrip("/")
    if not (clean.startswith("https://") or clean.startswith("http://")):
        raise HTTPException(status_code=400, detail="base_url must start with https:// or http://")
    return clean


@router.get("/providers")
def list_provider_presets(current_user: User = Depends(get_current_user)):
    return {"providers": PROVIDER_PRESETS}


@router.get("")
def list_ai_keys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(AIKey).filter(AIKey.user_id == current_user.id).all()
    rows.sort(key=lambda r: (0 if r.is_default else 1, r.priority, r.created_at))
    env_configured = bool(settings.effective_ai_api_key)
    return {
        "keys": [AIKeyResponse.model_validate(r).model_dump(mode="json") for r in rows],
        "env_fallback": {
            "configured": env_configured,
            "provider": settings.AI_PROVIDER,
            "base_url": settings.AI_BASE_URL,
            "key_masked": mask_api_key(settings.effective_ai_api_key) if env_configured else None,
        },
        "total_active": sum(1 for r in rows if r.is_active) + (1 if env_configured else 0),
    }


@router.post("", response_model=AIKeyResponse, status_code=status.HTTP_201_CREATED)
def add_ai_key(
    payload: AIKeyCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base_url = _validate_base_url(payload.base_url)
    raw_key = payload.api_key.strip()
    if payload.is_default:
        db.query(AIKey).filter(AIKey.user_id == current_user.id).update({"is_default": False})

    row = AIKey(
        user_id=current_user.id,
        label=payload.label.strip(),
        provider=payload.provider.strip().lower(),
        base_url=base_url,
        default_model=(payload.default_model or "").strip() or None,
        encrypted_key=encrypt_api_key(raw_key),
        key_masked=mask_api_key(raw_key),
        priority=payload.priority,
        is_active=payload.is_active,
        is_default=payload.is_default,
        last_status="untested",
    )
    db.add(row)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="ai_key_added",
            resource_type="ai_key",
            level="security",
            status="success",
            details={"label": row.label, "provider": row.provider, "key_masked": row.key_masked},
        )
    )
    db.commit()
    db.refresh(row)
    return AIKeyResponse.model_validate(row)


@router.patch("/{key_id}", response_model=AIKeyResponse)
def update_ai_key(
    key_id: str,
    payload: AIKeyUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(AIKey).filter(AIKey.id == key_id, AIKey.user_id == current_user.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="API key not found.")

    if payload.is_default is True:
        db.query(AIKey).filter(AIKey.user_id == current_user.id, AIKey.id != key_id).update({"is_default": False})
        row.is_default = True
    elif payload.is_default is False:
        row.is_default = False

    if payload.label is not None:
        row.label = payload.label.strip()
    if payload.provider is not None:
        row.provider = payload.provider.strip().lower()
    if payload.base_url is not None:
        row.base_url = _validate_base_url(payload.base_url)
    if payload.default_model is not None:
        row.default_model = payload.default_model.strip() or None
    if payload.priority is not None:
        row.priority = payload.priority
    if payload.is_active is not None:
        row.is_active = payload.is_active
    if payload.api_key is not None:
        raw = payload.api_key.strip()
        row.encrypted_key = encrypt_api_key(raw)
        row.key_masked = mask_api_key(raw)
        row.last_status = "untested"
        row.last_error = None

    db.commit()
    db.refresh(row)
    return AIKeyResponse.model_validate(row)


@router.post("/{key_id}/set-default", response_model=AIKeyResponse)
def set_default_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(AIKey).filter(AIKey.id == key_id, AIKey.user_id == current_user.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="API key not found.")
    db.query(AIKey).filter(AIKey.user_id == current_user.id).update({"is_default": False})
    row.is_default = True
    row.is_active = True
    db.commit()
    db.refresh(row)
    return AIKeyResponse.model_validate(row)


@router.post("/{key_id}/test")
async def test_ai_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(AIKey).filter(AIKey.id == key_id, AIKey.user_id == current_user.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="API key not found.")
    try:
        raw_key = decrypt_api_key(row.encrypted_key)
    except ValueError as exc:
        row.last_status = "error"
        row.last_error = str(exc)
        row.last_tested_at = datetime.now(timezone.utc)
        db.commit()
        return {"ok": False, "status": "error", "error": str(exc), "models": []}

    probe = await ai_provider.probe_key(raw_key, row.base_url)
    row.last_status = probe["status"]
    row.last_error = probe.get("error")
    row.last_tested_at = datetime.now(timezone.utc)
    if probe["ok"] and not row.default_model and probe.get("recommended_model"):
        row.default_model = probe["recommended_model"]
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="ai_key_tested",
            resource_type="ai_key",
            resource_id=row.id,
            level="info" if probe["ok"] else "warning",
            status=probe["status"],
            details={"label": row.label, "provider": row.provider, "models_count": len(probe.get("models", []))},
        )
    )
    db.commit()
    db.refresh(row)
    return {
        **probe,
        "key": AIKeyResponse.model_validate(row).model_dump(mode="json"),
    }


@router.delete("/{key_id}")
def delete_ai_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.query(AIKey).filter(AIKey.id == key_id, AIKey.user_id == current_user.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="API key not found.")
    label = row.label
    db.delete(row)
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="ai_key_deleted",
            resource_type="ai_key",
            resource_id=key_id,
            level="security",
            status="success",
            details={"label": label},
        )
    )
    db.commit()
    return {"deleted": key_id}
