from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.deps import require_roles
from app.db.session import get_db
from app.models import ActivityLog, SystemSetting, User, UserPermission
from app.schemas.auth import UserOut, UserPermissionUpdateRequest
from app.services.audit import log_activity


router = APIRouter(prefix="/system", tags=["Super Admin System"])


class SettingUpdateRequest(BaseModel):
    value: str
    description: str | None = None


@router.get("/access-control", response_model=List[UserOut])
def list_access_control(
    _: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    users = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.department), joinedload(User.permissions))
        .order_by(User.id.asc())
        .all()
    )
    return [UserOut.from_orm_user(u) for u in users]


@router.put("/access-control/{user_id}", response_model=UserOut)
def update_user_permissions(
    user_id: int,
    payload: UserPermissionUpdateRequest,
    super_admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    user = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.department), joinedload(User.permissions))
        .filter(User.id == user_id)
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    perms = user.permissions
    if not perms:
        perms = UserPermission(user_id=user.id)
        db.add(perms)
        db.flush()

    for field in (
        "can_view_all_projects",
        "can_view_confidential_docs",
        "can_access_ecm",
        "can_view_all_manhours",
        "can_view_all_reports",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(perms, field, val)

    log_activity(
        db=db,
        actor_id=super_admin.id,
        action="ACCESS_PERMISSIONS_UPDATED",
        entity_type="user_permission",
        entity_id=user.id,
        details=f"Super Admin updated oversight permissions for {user.full_name}.",
    )
    db.commit()

    refreshed = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.department), joinedload(User.permissions))
        .filter(User.id == user.id)
        .first()
    )
    return UserOut.from_orm_user(refreshed)


@router.get("/settings")
def list_system_settings(
    _: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    items = db.query(SystemSetting).order_by(SystemSetting.key.asc()).all()
    return [
        {
            "id": s.id,
            "key": s.key,
            "value": s.value,
            "description": s.description,
            "updated_at": s.updated_at,
        }
        for s in items
    ]


@router.put("/settings/{key}")
def upsert_system_setting(
    key: str,
    payload: SettingUpdateRequest,
    super_admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    clean_key = key.strip().lower()
    setting = db.query(SystemSetting).filter(SystemSetting.key == clean_key).first()
    if not setting:
        setting = SystemSetting(
            key=clean_key,
            value=payload.value,
            description=payload.description,
            updated_by_id=super_admin.id,
        )
        db.add(setting)
    else:
        setting.value = payload.value
        if payload.description is not None:
            setting.description = payload.description
        setting.updated_by_id = super_admin.id

    log_activity(
        db=db,
        actor_id=super_admin.id,
        action="SYSTEM_SETTING_UPDATED",
        entity_type="system_setting",
        details=f"Super Admin updated setting '{clean_key}'.",
    )
    db.commit()
    return {"key": setting.key, "value": setting.value, "description": setting.description}


@router.get("/audit-logs")
def get_system_audit_logs(
    action: str | None = Query(default=None),
    limit: int = Query(default=100, le=300),
    _: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    q = db.query(ActivityLog).options(
        joinedload(ActivityLog.actor).joinedload(User.role),
        joinedload(ActivityLog.department),
        joinedload(ActivityLog.project),
    ).filter(
        ~ActivityLog.action.in_([
            "LOGIN",
            "LOGOUT",
            "AUTH_LOGIN",
            "AUTH_LOGOUT",
            "USER_LOGIN",
            "USER_LOGOUT",
            "LOGIN_FAILED",
            "SESSION_START",
            "SESSION_END",
        ])
    )
    if action:
        q = q.filter(ActivityLog.action.ilike(f"%{action.strip()}%"))
    logs = q.order_by(ActivityLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "project_code": l.project.project_code if l.project else "SYSTEM",
            "department_name": l.department.name if l.department else None,
            "actor_name": l.actor.full_name if l.actor else "",
            "actor_role": l.actor.role.name if l.actor and l.actor.role else "",
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in logs
    ]
