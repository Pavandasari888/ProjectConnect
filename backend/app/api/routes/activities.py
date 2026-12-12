from datetime import date, datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.deps import (
    assert_involved_dept_admin,
    assert_project_access,
    get_accessible_project_ids,
    get_current_user,
)
from app.db.session import get_db
from app.models import (
    Activity,
    ActivityAssignment,
    ActivityAttachment,
    ActivityHistory,
    Comment,
    DeadlineChangeRequest,
    Department,
    Project,
    TimeEntry,
    User,
)
from app.schemas.project import (
    ActivityAttachmentOut,
    ActivityCreateRequest,
    ActivityHistoryOut,
    ActivityOut,
    ActivityUpdateRequest,
    CommentCreateRequest,
    CommentOut,
    DeadlineChangeCreateRequest,
    DeadlineChangeOut,
    DeadlineChangeReviewRequest,
    VALID_ACTIVITY_STATUSES,
    VALID_PRIORITIES,
)
from app.services.audit import create_notification, log_activity, notify_users
from app.services.completion import recalculate_project_completion
from app.core.storage import storage_service


router = APIRouter(prefix="/activities", tags=["Activities & Timelines"])


def serialize_activity(db: Session, act: Activity) -> ActivityOut:
    today = date.today()
    actual_hours = (
        db.query(func.coalesce(func.sum(TimeEntry.total_hours), 0.0))
        .filter(TimeEntry.activity_id == act.id)
        .scalar()
        or 0.0
    )
    return ActivityOut(
        id=act.id,
        project_id=act.project_id,
        project_code=act.project.project_code if act.project else "",
        project_name=act.project.name if act.project else "",
        department_id=act.department_id,
        department_code=act.department.code if act.department else "",
        department_name=act.department.name if act.department else "",
        parent_activity_id=act.parent_activity_id,
        depends_on_activity_id=act.depends_on_activity_id,
        title=act.title,
        description=act.description,
        priority=act.priority,
        status=act.status,
        weight=act.weight,
        planned_hours=act.planned_hours,
        actual_hours=round(float(actual_hours), 2),
        progress_percent=act.progress_percent,
        start_date=act.start_date,
        due_date=act.due_date,
        is_overdue=act.status != "Completed" and act.due_date < today,
        assignees=[
            {"id": a.user.id, "full_name": a.user.full_name, "email": a.user.email}
            for a in act.assignments
            if a.user
        ],
        completion_notes=act.completion_notes,
        attachments=[
            ActivityAttachmentOut(
                id=att.id,
                file_name=att.file_name,
                file_size=att.file_size,
                notes=att.notes,
                uploaded_by_name=att.uploaded_by.full_name if att.uploaded_by else "",
                created_at=att.created_at,
            )
            for att in sorted(act.attachments, key=lambda x: x.created_at or datetime.min)
        ],
        created_at=act.created_at,
    )


def _load_activity(db: Session, activity_id: int) -> Activity:
    act = (
        db.query(Activity)
        .options(
            joinedload(Activity.project),
            joinedload(Activity.department),
            joinedload(Activity.assignments).joinedload(ActivityAssignment.user),
            joinedload(Activity.attachments).joinedload(ActivityAttachment.uploaded_by),
        )
        .filter(Activity.id == activity_id)
        .first()
    )
    if not act:
        raise HTTPException(status_code=404, detail="Activity not found.")
    return act


@router.get("", response_model=List[ActivityOut])
def list_activities(
    project_id: Optional[int] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    assigned_to_me: bool = Query(default=False),
    overdue_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible_ids = get_accessible_project_ids(db, current_user)
    query = db.query(Activity).options(
        joinedload(Activity.project),
        joinedload(Activity.department),
        joinedload(Activity.assignments).joinedload(ActivityAssignment.user),
        joinedload(Activity.attachments).joinedload(ActivityAttachment.uploaded_by),
    )

    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        query = query.filter(Activity.project_id == project_id)
    elif accessible_ids is not None:
        if not accessible_ids:
            return []
        query = query.filter(Activity.project_id.in_(accessible_ids))

    if department_id is not None:
        query = query.filter(Activity.department_id == department_id)
    if status_filter:
        query = query.filter(Activity.status == status_filter)
    if assigned_to_me:
        query = query.join(ActivityAssignment).filter(ActivityAssignment.user_id == current_user.id)
    if overdue_only:
        query = query.filter(Activity.status != "Completed", Activity.due_date < date.today())

    items = query.order_by(Activity.due_date.asc(), Activity.id.asc()).all()
    return [serialize_activity(db, a) for a in items]


@router.post("", response_model=ActivityOut, status_code=status.HTTP_201_CREATED)
def create_activity(
    payload: ActivityCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Only Department Admins create/assign official activities
    assert_involved_dept_admin(db, current_user, payload.project_id)

    if payload.priority not in VALID_PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid priority.")
    if payload.status not in VALID_ACTIVITY_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status.")
    if not db.query(Department).filter(Department.id == payload.department_id).first():
        raise HTTPException(status_code=400, detail="Department not found.")

    progress = payload.progress_percent
    if payload.status == "Completed":
        progress = 100
    elif payload.status == "Not Started":
        progress = 0

    act = Activity(
        project_id=payload.project_id,
        department_id=payload.department_id,
        parent_activity_id=payload.parent_activity_id,
        depends_on_activity_id=payload.depends_on_activity_id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        status=payload.status,
        weight=payload.weight,
        planned_hours=payload.planned_hours,
        progress_percent=progress,
        start_date=payload.start_date,
        due_date=payload.due_date,
        created_by_id=current_user.id,
    )
    db.add(act)
    db.flush()

    assigned_ids = []
    for uid in set(payload.assignee_ids):
        if db.query(User).filter(User.id == uid, User.is_active == True).first():
            db.add(ActivityAssignment(activity_id=act.id, user_id=uid))
            assigned_ids.append(uid)

    db.flush()
    recalculate_project_completion(db, payload.project_id)
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=payload.project_id,
        department_id=payload.department_id,
        action="ACTIVITY_CREATED",
        entity_type="activity",
        entity_id=act.id,
        details=f"{current_user.full_name} created activity '{act.title}' (due {act.due_date}).",
    )
    notify_users(
        db=db,
        user_ids=assigned_ids,
        event_type="ACTIVITY_ASSIGNED",
        title=f"New Activity Assigned: {act.title}",
        message=f"{current_user.full_name} assigned you '{act.title}' (due {act.due_date}).",
        exclude_user_id=current_user.id,
        project_id=payload.project_id,
        entity_type="activity",
        entity_id=act.id,
    )
    db.commit()
    return serialize_activity(db, _load_activity(db, act.id))


@router.patch("/{activity_id}", response_model=ActivityOut)
def update_activity(
    activity_id: int,
    payload: ActivityUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = _load_activity(db, activity_id)
    assert_project_access(db, current_user, act.project_id)

    role_name = current_user.role.name
    is_admin = role_name == "department_admin"
    is_assigned = any(a.user_id == current_user.id for a in act.assignments)

    if not is_admin:
        # Employees can only update activities assigned to them; cannot modify official deadlines, weights, or assignees
        if not is_assigned:
            raise HTTPException(status_code=403, detail="You can only update activities assigned to you.")
        if (
            payload.due_date is not None
            or payload.start_date is not None
            or payload.assignee_ids is not None
            or payload.weight is not None
            or payload.planned_hours is not None
        ):
            raise HTTPException(
                status_code=403,
                detail="Employees cannot modify official deadlines or assignments. Submit a deadline-change request to your Department Admin.",
            )

    clean_comment = payload.change_comment.strip() if payload.change_comment else None
    changed_fields = []

    def _track(field_name: str, old_val, new_val):
        old_str = "" if old_val is None else str(old_val)
        new_str = "" if new_val is None else str(new_val)
        if old_str != new_str:
            db.add(
                ActivityHistory(
                    activity_id=act.id,
                    changed_by_id=current_user.id,
                    field_name=field_name,
                    old_value=old_str or None,
                    new_value=new_str or None,
                    comment=clean_comment,
                )
            )
            changed_fields.append(f"{field_name}: '{old_str}' -> '{new_str}'")

    if payload.title is not None:
        new_title = payload.title.strip()
        if new_title:
            _track("title", act.title, new_title)
            act.title = new_title
    if payload.description is not None:
        _track("description", act.description, payload.description)
        act.description = payload.description
    if payload.priority is not None and is_admin:
        if payload.priority not in VALID_PRIORITIES:
            raise HTTPException(status_code=400, detail="Invalid priority.")
        _track("priority", act.priority, payload.priority)
        act.priority = payload.priority
    if payload.weight is not None and is_admin:
        _track("weight", act.weight, payload.weight)
        act.weight = payload.weight
    if payload.planned_hours is not None and is_admin:
        _track("planned_hours", act.planned_hours, payload.planned_hours)
        act.planned_hours = payload.planned_hours
    if payload.start_date is not None and is_admin:
        _track("start_date", act.start_date, payload.start_date)
        act.start_date = payload.start_date
    if payload.due_date is not None and is_admin:
        _track("due_date", act.due_date, payload.due_date)
        act.due_date = payload.due_date
    if payload.depends_on_activity_id is not None and is_admin:
        dep_val = payload.depends_on_activity_id or None
        _track("depends_on_activity_id", act.depends_on_activity_id, dep_val)
        act.depends_on_activity_id = dep_val
    if payload.completion_notes is not None:
        _track("completion_notes", act.completion_notes, payload.completion_notes)
        act.completion_notes = payload.completion_notes

    if payload.progress_percent is not None:
        _track("progress_percent", act.progress_percent, payload.progress_percent)
        act.progress_percent = payload.progress_percent
    if payload.status is not None:
        if payload.status not in VALID_ACTIVITY_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid status.")
        _track("status", act.status, payload.status)
        act.status = payload.status
        if act.status == "Completed":
            if act.progress_percent != 100:
                _track("progress_percent", act.progress_percent, 100)
            act.progress_percent = 100
            act.completed_at = datetime.now(timezone.utc)
        elif act.status == "Not Started":
            if act.progress_percent != 0:
                _track("progress_percent", act.progress_percent, 0)
            act.progress_percent = 0

    if payload.assignee_ids is not None and is_admin:
        old_names = ", ".join(sorted(a.user.full_name for a in act.assignments if a.user))
        db.query(ActivityAssignment).filter(ActivityAssignment.activity_id == act.id).delete()
        new_users = []
        for uid in set(payload.assignee_ids):
            u = db.query(User).filter(User.id == uid, User.is_active == True).first()
            if u:
                db.add(ActivityAssignment(activity_id=act.id, user_id=uid))
                new_users.append(u.full_name)
        new_names = ", ".join(sorted(new_users))
        _track("assignees", old_names, new_names)

    if clean_comment and not changed_fields:
        db.add(
            ActivityHistory(
                activity_id=act.id,
                changed_by_id=current_user.id,
                field_name="comment",
                old_value=None,
                new_value=clean_comment,
                comment=clean_comment,
            )
        )
        changed_fields.append(f"comment: {clean_comment}")

    db.flush()
    recalculate_project_completion(db, act.project_id)
    summary_changes = "; ".join(changed_fields) if changed_fields else f"{act.status} ({act.progress_percent}%)"
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=act.project_id,
        department_id=act.department_id,
        action="ACTIVITY_UPDATED",
        entity_type="activity",
        entity_id=act.id,
        details=f"{current_user.full_name} updated '{act.title}': {summary_changes}",
    )
    db.commit()
    return serialize_activity(db, _load_activity(db, act.id))


@router.get("/{activity_id}/history", response_model=List[ActivityHistoryOut])
def get_activity_history(
    activity_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = _load_activity(db, activity_id)
    assert_project_access(db, current_user, act.project_id)
    rows = (
        db.query(ActivityHistory)
        .options(joinedload(ActivityHistory.changed_by))
        .filter(ActivityHistory.activity_id == activity_id)
        .order_by(ActivityHistory.created_at.desc(), ActivityHistory.id.desc())
        .all()
    )
    return [
        ActivityHistoryOut(
            id=r.id,
            field_name=r.field_name,
            old_value=r.old_value,
            new_value=r.new_value,
            comment=r.comment,
            changed_by_name=r.changed_by.full_name if r.changed_by else "",
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/{activity_id}/attachments", response_model=ActivityAttachmentOut, status_code=status.HTTP_201_CREATED)
def upload_activity_attachment(
    activity_id: int,
    file: UploadFile = File(...),
    notes: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = _load_activity(db, activity_id)
    assert_project_access(db, current_user, act.project_id)
    is_admin = current_user.role.name == "department_admin"
    is_assigned = any(a.user_id == current_user.id for a in act.assignments)
    if not (is_admin or is_assigned):
        raise HTTPException(status_code=403, detail="Only Department Admins or assigned employees can upload attachments to this activity.")

    stored = storage_service.save_upload(file, f"projects/{act.project_id}/activities/{act.id}")
    att = ActivityAttachment(
        activity_id=act.id,
        uploaded_by_id=current_user.id,
        file_name=stored.original_filename,
        file_path=stored.storage_key,
        file_size=stored.file_size,
        mime_type=stored.mime_type,
        notes=notes.strip() if notes and notes.strip() else None,
    )
    db.add(att)
    db.flush()
    db.add(
        ActivityHistory(
            activity_id=act.id,
            changed_by_id=current_user.id,
            field_name="attachment",
            old_value=None,
            new_value=stored.original_filename,
            comment=att.notes,
        )
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=act.project_id,
        department_id=act.department_id,
        action="ACTIVITY_ATTACHMENT_UPLOADED",
        entity_type="activity",
        entity_id=act.id,
        details=f"{current_user.full_name} attached '{stored.original_filename}' to activity '{act.title}'.",
    )
    db.commit()
    return ActivityAttachmentOut(
        id=att.id,
        file_name=att.file_name,
        file_size=att.file_size,
        notes=att.notes,
        uploaded_by_name=current_user.full_name,
        created_at=att.created_at,
    )


@router.get("/{activity_id}/attachments/{attachment_id}/download")
def download_activity_attachment(
    activity_id: int,
    attachment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = _load_activity(db, activity_id)
    assert_project_access(db, current_user, act.project_id)
    att = (
        db.query(ActivityAttachment)
        .filter(ActivityAttachment.id == attachment_id, ActivityAttachment.activity_id == activity_id)
        .first()
    )
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    file_path = storage_service.resolve_path(att.file_path)
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored attachment file not found.")
    return FileResponse(
        path=str(file_path),
        filename=att.file_name,
        media_type=att.mime_type or "application/octet-stream",
    )


@router.get("/deadline-requests", response_model=List[DeadlineChangeOut])
def list_deadline_requests(
    project_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible_ids = get_accessible_project_ids(db, current_user)
    q = db.query(DeadlineChangeRequest).options(
        joinedload(DeadlineChangeRequest.activity),
        joinedload(DeadlineChangeRequest.requested_by),
        joinedload(DeadlineChangeRequest.reviewed_by),
    )
    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        q = q.filter(DeadlineChangeRequest.project_id == project_id)
    elif accessible_ids is not None:
        if not accessible_ids:
            return []
        q = q.filter(DeadlineChangeRequest.project_id.in_(accessible_ids))

    rows = q.order_by(DeadlineChangeRequest.created_at.desc()).all()
    return [
        DeadlineChangeOut(
            id=r.id,
            project_id=r.project_id,
            activity_id=r.activity_id,
            activity_title=r.activity.title if r.activity else "",
            requested_by_id=r.requested_by_id,
            requested_by_name=r.requested_by.full_name if r.requested_by else "",
            current_due_date=r.current_due_date,
            requested_due_date=r.requested_due_date,
            reason=r.reason,
            status=r.status,
            reviewed_by_name=r.reviewed_by.full_name if r.reviewed_by else None,
            review_notes=r.review_notes,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/deadline-requests", response_model=DeadlineChangeOut, status_code=status.HTTP_201_CREATED)
def request_deadline_change(
    payload: DeadlineChangeCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = _load_activity(db, payload.activity_id)
    assert_project_access(db, current_user, act.project_id)

    req = DeadlineChangeRequest(
        project_id=act.project_id,
        activity_id=act.id,
        requested_by_id=current_user.id,
        current_due_date=act.due_date,
        requested_due_date=payload.requested_due_date,
        reason=payload.reason.strip(),
        status="Pending",
    )
    db.add(req)
    db.flush()

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=act.project_id,
        department_id=act.department_id,
        action="DEADLINE_CHANGE_REQUESTED",
        entity_type="deadline_change",
        entity_id=req.id,
        details=f"{current_user.full_name} requested deadline extension on '{act.title}' to {payload.requested_due_date}.",
    )
    db.commit()
    return DeadlineChangeOut(
        id=req.id,
        project_id=req.project_id,
        activity_id=req.activity_id,
        activity_title=act.title,
        requested_by_id=req.requested_by_id,
        requested_by_name=current_user.full_name,
        current_due_date=req.current_due_date,
        requested_due_date=req.requested_due_date,
        reason=req.reason,
        status=req.status,
        created_at=req.created_at,
    )


@router.post("/deadline-requests/{req_id}/review", response_model=DeadlineChangeOut)
def review_deadline_change(
    req_id: int,
    payload: DeadlineChangeReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = (
        db.query(DeadlineChangeRequest)
        .options(joinedload(DeadlineChangeRequest.activity), joinedload(DeadlineChangeRequest.requested_by))
        .filter(DeadlineChangeRequest.id == req_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Deadline change request not found.")
    assert_involved_dept_admin(db, current_user, req.project_id)
    if payload.status not in ("Approved", "Rejected"):
        raise HTTPException(status_code=400, detail="Decision must be Approved or Rejected.")

    req.status = payload.status
    req.reviewed_by_id = current_user.id
    req.review_notes = payload.review_notes
    if payload.status == "Approved" and req.activity:
        req.activity.due_date = req.requested_due_date

    create_notification(
        db=db,
        user_id=req.requested_by_id,
        project_id=req.project_id,
        event_type="DEADLINE_CHANGE_REVIEWED",
        title=f"Deadline Request {payload.status}",
        message=f"Your extension request for '{req.activity.title if req.activity else ''}' was {payload.status}.",
        entity_type="activity",
        entity_id=req.activity_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=req.project_id,
        action="DEADLINE_CHANGE_REVIEWED",
        entity_type="deadline_change",
        entity_id=req.id,
        details=f"{current_user.full_name} {payload.status.lower()} deadline request #{req.id}.",
    )
    db.commit()
    return DeadlineChangeOut(
        id=req.id,
        project_id=req.project_id,
        activity_id=req.activity_id,
        activity_title=req.activity.title if req.activity else "",
        requested_by_id=req.requested_by_id,
        requested_by_name=req.requested_by.full_name if req.requested_by else "",
        current_due_date=req.current_due_date,
        requested_due_date=req.requested_due_date,
        reason=req.reason,
        status=req.status,
        reviewed_by_name=current_user.full_name,
        review_notes=req.review_notes,
        created_at=req.created_at,
    )


@router.get("/{activity_id}/comments", response_model=List[CommentOut])
def list_activity_comments(
    activity_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = _load_activity(db, activity_id)
    assert_project_access(db, current_user, act.project_id)
    comments = (
        db.query(Comment)
        .options(joinedload(Comment.author).joinedload(User.role), joinedload(Comment.department))
        .filter(Comment.entity_type == "activity", Comment.entity_id == activity_id)
        .order_by(Comment.created_at.asc())
        .all()
    )
    return [
        CommentOut(
            id=c.id,
            entity_type=c.entity_type,
            entity_id=c.entity_id,
            project_id=c.project_id,
            department_name=c.department.name if c.department else None,
            author_id=c.author_id,
            author_name=c.author.full_name if c.author else "",
            author_role=c.author.role.name if c.author and c.author.role else "",
            body=c.body,
            created_at=c.created_at,
        )
        for c in comments
    ]


@router.post("/{activity_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_activity_comment(
    activity_id: int,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = _load_activity(db, activity_id)
    assert_project_access(db, current_user, act.project_id)
    c = Comment(
        entity_type="activity",
        entity_id=activity_id,
        project_id=act.project_id,
        department_id=current_user.department_id,
        author_id=current_user.id,
        body=payload.body.strip(),
    )
    db.add(c)
    db.flush()
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=act.project_id,
        department_id=act.department_id,
        action="ACTIVITY_COMMENT_ADDED",
        entity_type="activity",
        entity_id=activity_id,
        details=f"{current_user.full_name} commented on '{act.title}'.",
    )
    db.commit()
    return CommentOut(
        id=c.id,
        entity_type=c.entity_type,
        entity_id=c.entity_id,
        project_id=c.project_id,
        department_name=current_user.department.name if current_user.department else None,
        author_id=current_user.id,
        author_name=current_user.full_name,
        author_role=current_user.role.name if current_user.role else "",
        body=c.body,
        created_at=c.created_at,
    )
