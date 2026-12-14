from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.security import (
    create_access_token,
    generate_reset_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.services.audit import log_activity


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    user = (
        db.query(User)
        .options(
            joinedload(User.role),
            joinedload(User.department),
            joinedload(User.permissions),
        )
        .filter(User.email == email_norm)
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact your Super Admin.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    log_activity(
        db=db,
        actor_id=user.id,
        department_id=user.department_id,
        action="USER_LOGIN",
        entity_type="user",
        entity_id=user.id,
        details=f"{user.full_name} ({user.role.name}) signed in.",
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(
        subject=str(user.id),
        extra_claims={"role": user.role.name, "email": user.email},
    )
    return TokenResponse(access_token=token, user=UserOut.from_orm_user(user))


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_activity(
        db=db,
        actor_id=current_user.id,
        department_id=current_user.department_id,
        action="USER_LOGOUT",
        entity_type="user",
        entity_id=current_user.id,
        details=f"{current_user.full_name} signed out.",
    )
    db.commit()
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.from_orm_user(current_user)


@router.put("/me", response_model=UserOut)
def update_me(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.job_title is not None:
        current_user.job_title = payload.job_title.strip() or None
    if payload.phone is not None:
        current_user.phone = payload.phone.strip() or None
    if payload.theme_preference is not None:
        pref = payload.theme_preference.strip().lower()
        if pref not in ("light", "dark", "system"):
            raise HTTPException(status_code=400, detail="theme_preference must be 'light', 'dark', or 'system'.")
        current_user.theme_preference = pref

    log_activity(
        db=db,
        actor_id=current_user.id,
        department_id=current_user.department_id,
        action="PROFILE_UPDATED",
        entity_type="user",
        entity_id=current_user.id,
        details=f"{current_user.full_name} updated profile details.",
    )
    db.commit()
    db.refresh(current_user)
    return UserOut.from_orm_user(current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.password_hash = hash_password(payload.new_password)
    log_activity(
        db=db,
        actor_id=current_user.id,
        department_id=current_user.department_id,
        action="PASSWORD_CHANGED",
        entity_type="user",
        entity_id=current_user.id,
        details=f"{current_user.full_name} changed their password.",
    )
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm).first()
    if not user:
        return {"message": "If an account with that email exists, a reset token has been generated."}

    token = generate_reset_token()
    user.reset_token = token
    user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    log_activity(
        db=db,
        actor_id=user.id,
        department_id=user.department_id,
        action="PASSWORD_RESET_REQUESTED",
        entity_type="user",
        entity_id=user.id,
        details=f"Password reset token generated for {user.email}.",
    )
    db.commit()

    resp = {"message": "Password reset instructions generated."}
    if settings.APP_ENV == "development":
        resp["dev_reset_token"] = token
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.reset_token == payload.token).first()
    if not user or not user.reset_token_expires_at:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token.")

    exp = user.reset_token_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Password reset token has expired.")

    user.password_hash = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    log_activity(
        db=db,
        actor_id=user.id,
        department_id=user.department_id,
        action="PASSWORD_RESET_COMPLETED",
        entity_type="user",
        entity_id=user.id,
        details=f"Password reset completed for {user.email}.",
    )
    db.commit()
    return {"message": "Password has been reset. You may now sign in."}
