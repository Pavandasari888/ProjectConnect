from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.core.deps import assert_project_access, get_accessible_project_ids, get_current_user
from app.db.session import get_db
from app.models import (
    Activity,
    ActivityLog,
    CustomerInput,
    Notification,
    ProjectDepartment,
    User,
)
from app.services.audit import create_notification


router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    project_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Notification).filter(Notification.user_id == current_user.id)
    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        query = query.filter(Notification.project_id == project_id)
    unread_count = query.filter(Notification.is_read == False).count()
    if unread_only:
        query = query.filter(Notification.is_read == False)
    items = query.order_by(Notification.created_at.desc()).limit(100).all()
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "project_id": n.project_id,
                "event_type": n.event_type,
                "title": n.title,
                "message": n.message,
                "entity_type": n.entity_type,
                "entity_id": n.entity_id,
                "is_read": n.is_read,
                "read_at": n.read_at,
                "created_at": n.created_at,
            }
            for n in items
        ],
    }


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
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
    notif.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": notif.id, "is_read": True}


@router.post("/mark-all-read")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,
    ).update({"is_read": True, "read_at": now})
    db.commit()
    return {"message": "All notifications marked as read."}


@router.post("/scan-deadlines")
def scan_approaching_and_overdue_deadlines(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate notifications for approaching deadlines (<=3 days) and overdue project activities."""
    today = date.today()
    soon = today + timedelta(days=3)
    created = 0

    activities = (
        db.query(Activity)
        .options(joinedload(Activity.assignments))
        .filter(Activity.status != "Completed", Activity.due_date <= soon)
        .all()
    )
    for act in activities:
        is_overdue = act.due_date < today
        ev_type = "ACTIVITY_OVERDUE" if is_overdue else "ACTIVITY_DEADLINE_APPROACHING"
        title = f"{'Overdue Activity' if is_overdue else 'Approaching Deadline'}: {act.title}"
        for assign in act.assignments:
            exists = (
                db.query(Notification)
                .filter(
                    Notification.user_id == assign.user_id,
                    Notification.event_type == ev_type,
                    Notification.entity_type == "activity",
                    Notification.entity_id == act.id,
                )
                .first()
            )
            if not exists:
                create_notification(
                    db=db,
                    user_id=assign.user_id,
                    project_id=act.project_id,
                    event_type=ev_type,
                    title=title,
                    message=f"Activity '{act.title}' is due on {act.due_date} (status: {act.status}).",
                    entity_type="activity",
                    entity_id=act.id,
                )
                created += 1

    inputs = db.query(CustomerInput).filter(
        CustomerInput.status.in_(["Requested", "Awaiting Response", "Overdue"]),
        CustomerInput.required_by_date <= soon,
    ).all()
    for inp in inputs:
        is_overdue = inp.required_by_date < today
        ev_type = "CUSTOMER_INPUT_OVERDUE" if is_overdue else "CUSTOMER_INPUT_DUE_SOON"
        pds = (
            db.query(ProjectDepartment)
            .filter(ProjectDepartment.project_id == inp.project_id, ProjectDepartment.department_id == inp.department_id)
            .all()
        )
        targets = {inp.requested_by_id} | {pd.dept_admin_id for pd in pds if pd.dept_admin_id}
        for uid in targets:
            exists = (
                db.query(Notification)
                .filter(
                    Notification.user_id == uid,
                    Notification.event_type == ev_type,
                    Notification.entity_type == "customer_input",
                    Notification.entity_id == inp.id,
                )
                .first()
            )
            if not exists:
                create_notification(
                    db=db,
                    user_id=uid,
                    project_id=inp.project_id,
                    event_type=ev_type,
                    title="Overdue Customer Input" if is_overdue else "Customer Input Due Soon",
                    message=f"Customer input required by {inp.required_by_date}: {inp.description[:120]}",
                    entity_type="customer_input",
                    entity_id=inp.id,
                )
                created += 1

    db.commit()
    return {"notifications_generated": created}


@router.get("/activity-feed")
def get_activity_feed(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible_ids = get_accessible_project_ids(db, current_user)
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
    if accessible_ids is not None:
        if not accessible_ids:
            return []
        q = q.filter(ActivityLog.project_id.in_(accessible_ids))

    logs = q.order_by(ActivityLog.created_at.desc()).limit(80).all()
    return [
        {
            "id": l.id,
            "project_id": l.project_id,
            "project_code": l.project.project_code if l.project else "SYSTEM",
            "department_name": l.department.name if l.department else None,
            "actor_id": l.actor_id,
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
