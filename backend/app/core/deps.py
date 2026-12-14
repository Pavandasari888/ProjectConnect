from typing import Callable, List, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session, joinedload

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import (
    Document,
    DocumentPermission,
    Project,
    ProjectDepartment,
    ProjectMember,
    User,
    UserPermission,
)


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload.get("sub", "0"))
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = (
        db.query(User)
        .options(
            joinedload(User.role),
            joinedload(User.department),
            joinedload(User.permissions),
        )
        .filter(User.id == user_id)
        .first()
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is deactivated.")
    return user


ROLE_LEVEL_MAP = {
    "super_admin": 0,
    "department_admin": 1,
    "employee": 2,
}


def get_role_level(user: User) -> int:
    if user and user.role:
        if getattr(user.role, "role_level", None) is not None:
            return int(user.role.role_level)
        return ROLE_LEVEL_MAP.get(user.role.name, 2)
    return 2


def require_role_level(max_level: int, exact_level: Optional[int] = None) -> Callable:
    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        lvl = get_role_level(current_user)
        if exact_level is not None and lvl != exact_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role level: Level {exact_level}.",
            )
        if lvl > max_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role level <= Level {max_level}.",
            )
        return current_user

    return _dependency


def perm_flag(user: User, flag_name: str) -> bool:
    perms: Optional[UserPermission] = user.permissions
    if not perms:
        return False
    return bool(getattr(perms, flag_name, False))


def require_roles(*allowed_roles: str) -> Callable:
    allowed = set(allowed_roles)

    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        role_name = current_user.role.name if current_user.role else ""
        if role_name not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role(s): {', '.join(sorted(allowed))}.",
            )
        return current_user

    return _dependency


def get_project_or_404(db: Session, project_id: int) -> Project:
    project = db.query(Project).filter(Project.id == project_id, Project.is_deleted == False).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return project


def get_accessible_project_ids(db: Session, user: User) -> Optional[List[int]]:
    """
    Return None if user has explicit portfolio-wide oversight;
    otherwise return the exact list of active (non-deleted) project IDs the user is authorized to see.
    """
    role_name = user.role.name if user.role else ""
    if perm_flag(user, "can_view_all_projects"):
        return None

    active_ids = {
        p[0] for p in db.query(Project.id).filter(Project.is_deleted == False).all()
    }

    member_ids = {
        m[0]
        for m in db.query(ProjectMember.project_id).filter(ProjectMember.user_id == user.id).all()
    } & active_ids

    if role_name == "super_admin":
        # Project Management Department has automatic monitoring access to every active project
        return None

    if role_name == "department_admin":
        dept_ids = set()
        if user.department_id:
            dept_ids = {
                pd[0]
                for pd in db.query(ProjectDepartment.project_id)
                .filter(ProjectDepartment.department_id == user.department_id)
                .all()
            } & active_ids
        return list(dept_ids | member_ids)

    # Employees only see projects they are explicitly assigned to
    return list(member_ids)


def user_can_access_project(db: Session, user: User, project_id: int) -> bool:
    accessible = get_accessible_project_ids(db, user)
    if accessible is None:
        return True
    return project_id in accessible


def assert_project_access(db: Session, user: User, project_id: int) -> Project:
    project = get_project_or_404(db, project_id)
    if not user_can_access_project(db, user, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Your department or user account is not assigned to this project.",
        )
    return project


def assert_involved_dept_admin(
    db: Session,
    user: User,
    project_id: int,
    oversight_flag: Optional[str] = None,
) -> Project:
    project = assert_project_access(db, user, project_id)
    role_name = user.role.name if user.role else ""
    if role_name == "department_admin":
        return project
    if role_name == "super_admin":
        if project.created_by_id == user.id or perm_flag(user, "can_view_all_projects"):
            return project
        if oversight_flag and perm_flag(user, oversight_flag):
            return project
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only an involved Department Admin can perform this action.",
    )


def assert_project_creator(db: Session, user: User, project_id: int) -> Project:
    """Enforce that only the permanent Project Creator (or Project Management) can modify project-wide settings, rename, delete, or change departments."""
    project = assert_project_access(db, user, project_id)
    role_name = user.role.name if user.role else ""
    if project.created_by_id != user.id and role_name != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the permanent Project Creator or Project Management can modify overall project settings, rename, delete, or change departments.",
        )
    return project


_ACCESS_RANK = {"No Access": 0, "View": 1, "Download": 2, "Edit": 3, "Manage": 4}


def _effective_perm_level(perm: DocumentPermission) -> str:
    if not perm.can_view or perm.access_level == "No Access":
        return "No Access"
    if perm.access_level in _ACCESS_RANK:
        return perm.access_level
    if perm.can_edit:
        return "Edit"
    return "Download" if perm.can_download else "View"


def get_user_document_access_level(db: Session, user: User, doc: Document) -> str:
    if not user_can_access_project(db, user, doc.project_id):
        return "No Access"

    role_name = user.role.name if user.role else ""
    if role_name == "super_admin":
        if perm_flag(user, "can_view_confidential_docs"):
            return "Manage"
        return "View"

    # Owning department access
    if user.department_id == doc.department_id:
        if role_name == "department_admin":
            return "Manage"
        member = (
            db.query(ProjectMember)
            .filter(ProjectMember.project_id == doc.project_id, ProjectMember.user_id == user.id)
            .first()
        )
        if doc.is_confidential and doc.created_by_id != user.id:
            if not (member and member.can_view_confidential):
                # Check explicit user permission for confidential doc within own dept
                user_perm = (
                    db.query(DocumentPermission)
                    .filter(DocumentPermission.document_id == doc.id, DocumentPermission.user_id == user.id)
                    .first()
                )
                return _effective_perm_level(user_perm) if user_perm else "No Access"
        return "Edit" if (member and member.can_upload_docs) or doc.created_by_id == user.id else "Download"

    # Cross-department users require explicit DocumentPermission granted by owning Department Admin
    user_perm = (
        db.query(DocumentPermission)
        .filter(DocumentPermission.document_id == doc.id, DocumentPermission.user_id == user.id)
        .first()
    )
    if user_perm:
        return _effective_perm_level(user_perm)

    if user.department_id:
        dept_perm = (
            db.query(DocumentPermission)
            .filter(
                DocumentPermission.document_id == doc.id,
                DocumentPermission.department_id == user.department_id,
                DocumentPermission.target_role_level.is_(None),
                DocumentPermission.user_id.is_(None),
            )
            .first()
        )
        if dept_perm:
            return _effective_perm_level(dept_perm)

    return "No Access"


def assert_document_view_access(db: Session, user: User, doc: Document) -> None:
    assert_project_access(db, user, doc.project_id)
    if get_user_document_access_level(db, user, doc) == "No Access":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. The owning department has not granted you permission to view this document.",
        )


def assert_document_download_access(db: Session, user: User, doc: Document) -> None:
    assert_project_access(db, user, doc.project_id)
    level = get_user_document_access_level(db, user, doc)
    if _ACCESS_RANK.get(level, 0) < _ACCESS_RANK["Download"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Download permission denied. Contact the owning department's Admin.",
        )


def assert_document_manage_access(db: Session, user: User, doc: Document) -> None:
    assert_project_access(db, user, doc.project_id)
    role_name = user.role.name if user.role else ""
    if role_name == "department_admin" and user.department_id == doc.department_id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only the owning department's Department Admin can manage permissions for this document.",
    )


def assert_document_write_access(db: Session, user: User, project_id: int, department_id: int, doc: Optional[Document] = None) -> None:
    assert_project_access(db, user, project_id)
    role_name = user.role.name if user.role else ""

    if role_name == "super_admin":
        if perm_flag(user, "can_view_confidential_docs") and perm_flag(user, "can_view_all_projects"):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super Admin cannot modify department documents without explicit project oversight permission.",
        )

    if doc is not None:
        level = get_user_document_access_level(db, user, doc)
        if _ACCESS_RANK.get(level, 0) >= _ACCESS_RANK["Edit"]:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have edit permission for this document.",
        )

    if user.department_id != department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only upload or modify documents belonging to your own department.",
        )

    if role_name == "department_admin":
        return

    member = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user.id)
        .first()
    )
    if member and member.can_upload_docs:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have document upload/edit permission in this project.",
    )
