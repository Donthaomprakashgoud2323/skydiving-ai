from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import AuditLog, User
from app.schemas.schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    UserUpdateRequest,
)
from app.security.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    user = User(
        email=email,
        username=payload.username.strip(),
        hashed_password=hash_password(payload.password),
        role="member",
        is_active=True,
        preferences={
            "theme": "dark-cyan",
            "voice_enabled": True,
            "voice_rate": 1.0,
            "auto_save_memory": True,
            "require_approval_sensitive": True,
        },
    )
    db.add(user)
    db.flush()
    db.add(
        AuditLog(
            user_id=user.id,
            actor=user.username,
            action="user_registered",
            resource_type="user",
            resource_id=user.id,
            level="info",
            status="success",
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, role=user.role)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        db.add(
            AuditLog(
                actor="SENTINEL",
                action="login_failed",
                resource_type="auth",
                level="security",
                status="failed",
                details={"email": email},
                ip_address=request.client.host if request.client else None,
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is disabled.",
        )
    token = create_access_token(user.id, role=user.role)
    db.add(
        AuditLog(
            user_id=user.id,
            actor=user.username,
            action="login_succeeded",
            resource_type="auth",
            resource_id=user.id,
            level="info",
            status="success",
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.username is not None:
        current_user.username = payload.username.strip()
    if payload.preferences is not None:
        merged = dict(current_user.preferences or {})
        merged.update(payload.preferences)
        current_user.preferences = merged
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.add(
        AuditLog(
            user_id=current_user.id,
            actor=current_user.username,
            action="user_logout",
            resource_type="auth",
            level="info",
            status="success",
        )
    )
    db.commit()
    return {"message": "Logged out successfully."}
