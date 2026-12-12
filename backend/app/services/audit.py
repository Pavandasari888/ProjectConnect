from typing import Iterable, Optional
from sqlalchemy.orm import Session

from app.models import ActivityLog, Notification, Project, ProjectDepartment, ProjectEngineeringChange, ProjectMember


def log_activity(
    db: Session,
    actor_id: int,
    action: str,
    entity_type: str,
    entity_id: Optional[int] = None,
    project_id: Optional[int] = None,
    department_id: Optional[int] = None,
    details: str = "",
) -> ActivityLog:
    entry = ActivityLog(
        project_id=project_id,
        department_id=department_id,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
    )
    db.add(entry)
    return entry


def create_notification(
    db: Session,
    user_id: int,
    event_type: str,
    title: str,
    message: str,
    project_id: Optional[int] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        project_id=project_id,
        event_type=event_type,
        title=title,
        message=message,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    db.add(notif)
    return notif


def notify_users(
    db: Session,
    user_ids: Iterable[int],
    event_type: str,
    title: str,
    message: str,
    exclude_user_id: Optional[int] = None,
    project_id: Optional[int] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
) -> None:
    seen = set()
    for uid in user_ids:
        if uid is None or uid == exclude_user_id or uid in seen:
            continue
        seen.add(uid)
        create_notification(
            db=db,
            user_id=uid,
            event_type=event_type,
            title=title,
            message=message,
            project_id=project_id,
            entity_type=entity_type,
            entity_id=entity_id,
        )


def notify_project_stakeholders(
    db: Session,
    project_id: int,
    event_type: str,
    title: str,
    message: str,
    exclude_user_id: Optional[int] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
) -> None:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        return
    member_ids = [m.user_id for m in db.query(ProjectMember).filter(ProjectMember.project_id == project_id).all()]
    admin_ids = [
        pd.dept_admin_id
        for pd in db.query(ProjectDepartment).filter(ProjectDepartment.project_id == project_id).all()
        if pd.dept_admin_id
    ]
    targets = set(member_ids) | set(admin_ids) | {project.created_by_id}
    notify_users(
        db=db,
        user_ids=targets,
        event_type=event_type,
        title=title,
        message=message,
        exclude_user_id=exclude_user_id,
        project_id=project_id,
        entity_type=entity_type,
        entity_id=entity_id,
    )


def record_engineering_change(
    db: Session,
    *,
    project_id: int,
    department_id: int,
    document_id: Optional[int],
    revision_id: Optional[int],
    task_id: Optional[int],
    change_type: str,
    document_name: str,
    revision_number: Optional[str],
    comment: str,
    changed_by_id: int,
    event_key: Optional[str] = None,
) -> ProjectEngineeringChange:
    """Record a project engineering change idempotently (deduplicated by event_key)."""
    if event_key:
        existing = (
            db.query(ProjectEngineeringChange)
            .filter(ProjectEngineeringChange.event_key == event_key)
            .first()
        )
        if existing:
            return existing

    entry = ProjectEngineeringChange(
        project_id=project_id,
        department_id=department_id,
        document_id=document_id,
        revision_id=revision_id,
        task_id=task_id,
        change_type=change_type,
        document_name=document_name,
        revision_number=revision_number,
        comment=comment,
        changed_by_id=changed_by_id,
        event_key=event_key,
    )
    db.add(entry)
    return entry
