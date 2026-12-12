from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_user, get_role_level, require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models import Department, DepartmentAdmin, Role, User, UserPermission
from app.schemas.auth import UserCreateRequest, UserOut, UserUpdateRequest
from app.services.audit import log_activity


router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/directory", response_model=List[UserOut])
def get_user_directory(
    role: Optional[str] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Active user directory for Department Admin project/activity assignments."""
    query = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.department), joinedload(User.permissions))
        .filter(User.is_active == True, User.is_deleted == False)
    )
    if role:
        query = query.join(Role).filter(Role.name == role)
    if department_id is not None:
        query = query.filter(User.department_id == department_id)
    users = query.order_by(User.full_name.asc()).all()
    return [UserOut.from_orm_user(u) for u in users]


@router.get("", response_model=List[UserOut])
def list_users(
    role: Optional[str] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(require_roles("super_admin", "department_admin")),
    db: Session = Depends(get_db),
):
    query = (
        db.query(User)
        .filter(User.is_deleted == False)
        .options(
            joinedload(User.role),
            joinedload(User.department),
            joinedload(User.permissions),
        )
    )
    if current_user.role.name == "department_admin":
        # Department Admin can manage/view team members within their own department
        if not current_user.department_id:
            return []
        query = query.filter(User.department_id == current_user.department_id)
    elif department_id is not None:
        query = query.filter(User.department_id == department_id)

    if role:
        query = query.join(Role).filter(Role.name == role)
    if is_active is not None:
        query = query.filter(User.is_active == is_active)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter((User.full_name.ilike(term)) | (User.email.ilike(term)))
    users = query.order_by(User.id.asc()).all()
    return [UserOut.from_orm_user(u) for u in users]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    actor: User = Depends(require_roles("super_admin", "department_admin")),
    db: Session = Depends(get_db),
):
    email_norm = payload.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=400, detail="A user with this email already exists.")

    target_role_name = payload.role.strip().lower()
    target_dept_id = payload.department_id

    actor_level = get_role_level(actor)
    if actor_level == 0 and target_role_name == "employee":
        raise HTTPException(
            status_code=403,
            detail="Level 0 Super Admin cannot create Level 2 Engineers through normal user management. Engineers are created by their Level 1 Department Manager.",
        )

    if actor_level == 1:
        # Department Admin authorized scope: only Level 2 employees within their own department
        if target_role_name != "employee":
            raise HTTPException(
                status_code=403,
                detail="Level 1 Department Managers can only create Level 2 Engineer accounts in their own department.",
            )
        if target_dept_id is not None and target_dept_id != actor.department_id:
            raise HTTPException(
                status_code=403,
                detail="Level 1 Department Managers can only create Level 2 Engineer accounts in their own department.",
            )
        target_dept_id = actor.department_id

    role_obj = db.query(Role).filter(Role.name == target_role_name).first()
    if not role_obj:
        raise HTTPException(status_code=400, detail=f"Invalid role '{payload.role}'.")

    if target_role_name in ("department_admin", "employee") and target_dept_id is None:
        raise HTTPException(status_code=400, detail="Department Admins and Employees must belong to one of the 4 departments.")

    if target_dept_id is not None:
        dept = db.query(Department).filter(Department.id == target_dept_id).first()
        if not dept:
            raise HTTPException(status_code=400, detail="Selected department does not exist.")

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role_obj.id,
        department_id=target_dept_id,
        job_title=payload.job_title,
        phone=payload.phone,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()

    # Initialize explicit default UserPermission row (all oversight flags False by default)
    db.add(UserPermission(user_id=user.id))

    if target_role_name == "department_admin" and target_dept_id is not None:
        db.add(DepartmentAdmin(department_id=target_dept_id, user_id=user.id, is_primary=True))

    log_activity(
        db=db,
        actor_id=actor.id,
        department_id=target_dept_id,
        action="USER_CREATED",
        entity_type="user",
        entity_id=user.id,
        details=f"{actor.full_name} created {target_role_name} user {user.full_name}.",
    )
    db.commit()

    created = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.department), joinedload(User.permissions))
        .filter(User.id == user.id)
        .first()
    )
    return UserOut.from_orm_user(created)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    actor: User = Depends(require_roles("super_admin", "department_admin")),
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

    actor_level = get_role_level(actor)
    if actor_level == 0 and user.role.name == "employee":
        raise HTTPException(
            status_code=403,
            detail="Level 0 Super Admin cannot edit or deactivate Engineers via normal user management.",
        )
    if actor_level == 1:
        if user.department_id != actor.department_id or user.role.name != "employee":
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only manage Engineers in their own department.",
            )
        if payload.role is not None and payload.role.strip().lower() != "employee":
            raise HTTPException(status_code=403, detail="Department Managers cannot elevate user roles.")
        if payload.department_id is not None and payload.department_id != actor.department_id:
            raise HTTPException(status_code=403, detail="Department Managers cannot transfer users to other departments.")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role is not None:
        role_obj = db.query(Role).filter(Role.name == payload.role.strip().lower()).first()
        if not role_obj:
            raise HTTPException(status_code=400, detail=f"Invalid role '{payload.role}'.")
        user.role_id = role_obj.id
    if payload.department_id is not None:
        if payload.department_id == 0:
            user.department_id = None
        else:
            dept = db.query(Department).filter(Department.id == payload.department_id).first()
            if not dept:
                raise HTTPException(status_code=400, detail="Department not found.")
            user.department_id = dept.id
    if payload.job_title is not None:
        user.job_title = payload.job_title.strip() or None
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.is_active is not None:
        if user.id == actor.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
        user.is_active = payload.is_active
    if payload.reset_password is not None:
        user.password_hash = hash_password(payload.reset_password)

    log_activity(
        db=db,
        actor_id=actor.id,
        department_id=user.department_id,
        action="USER_UPDATED",
        entity_type="user",
        entity_id=user.id,
        details=f"{actor.full_name} updated account for {user.full_name} (active={user.is_active}).",
    )
    db.commit()

    updated = (
        db.query(User)
        .options(joinedload(User.role), joinedload(User.department), joinedload(User.permissions))
        .filter(User.id == user.id)
        .first()
    )
    return UserOut.from_orm_user(updated)


@router.post("/{user_id}/toggle-active", response_model=UserOut)
def toggle_user_active(
    user_id: int,
    actor: User = Depends(require_roles("super_admin", "department_admin")),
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
    if user.id == actor.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account.")
    if get_role_level(actor) == 0 and user.role.name == "employee":
        raise HTTPException(status_code=403, detail="Level 0 Super Admin cannot deactivate Engineers via normal user management.")
    if actor.role.name == "department_admin":
        if user.department_id != actor.department_id or user.role.name != "employee":
            raise HTTPException(status_code=403, detail="Can only toggle employees in your own department.")

    user.is_active = not user.is_active
    log_activity(
        db=db,
        actor_id=actor.id,
        department_id=user.department_id,
        action="USER_STATUS_TOGGLED",
        entity_type="user",
        entity_id=user.id,
        details=f"{actor.full_name} set {user.full_name} active={user.is_active}.",
    )
    db.commit()
    db.refresh(user)
    return UserOut.from_orm_user(user)


@router.delete("/{user_id}")
def soft_delete_engineer(
    user_id: int,
    actor: User = Depends(require_roles("department_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    """Soft-delete an engineer while preserving all historical task comments, submissions, documents, and man-hours."""
    if get_role_level(actor) == 0:
        raise HTTPException(
            status_code=403,
            detail="Level 0 Super Admin cannot delete Engineers via normal user management. Department Managers manage their own Engineers.",
        )

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == user_id, User.is_deleted == False)
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == actor.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account.")
    if user.department_id != actor.department_id or user.role.name != "employee":
        raise HTTPException(
            status_code=403,
            detail="Level 1 Department Managers can only delete Level 2 Engineers in their own department.",
        )

    user.is_active = False
    user.is_deleted = True
    user.deleted_at = datetime.now(timezone.utc)
    log_activity(
        db=db,
        actor_id=actor.id,
        department_id=user.department_id,
        action="USER_SOFT_DELETED",
        entity_type="user",
        entity_id=user.id,
        details=f"{actor.full_name} deactivated & soft-deleted engineer {user.full_name} ({user.email}). Historical records preserved.",
    )
    db.commit()
    return {"status": "deleted", "user_id": user.id}
