from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.core.deps import (
    assert_project_access,
    get_accessible_project_ids,
    get_current_user,
    get_role_level,
    perm_flag,
    require_role_level,
    user_can_access_project,
)
from app.core.storage import storage_service
from app.db.session import get_db
from app.models import (
    Department,
    DepartmentAdmin,
    Project,
    ProjectDepartment,
    ProjectMember,
    ProjectTask,
    TaskAttachment,
    TaskComment,
    TaskDepartmentParticipation,
    TaskEngineerAssignment,
    TaskStatusHistory,
    TaskSubmission,
    User,
)
from app.schemas.task import (
    TaskAssignEngineersRequest,
    TaskAttachmentOut,
    TaskCloseRequest,
    TaskCommentCreateRequest,
    TaskCommentOut,
    TaskCreateRequest,
    TaskDepartmentParticipationOut,
    TaskDetailOut,
    TaskEngineerOut,
    TaskOut,
    TaskReassignCreatorRequest,
    TaskRequestChangesRequest,
    TaskStatusHistoryOut,
    TaskStatusUpdateRequest,
    TaskSubmissionOut,
    TaskSubmitRequest,
)
from app.services.audit import log_activity, notify_users


router = APIRouter(prefix="/tasks", tags=["Project Tasks & Tickets"])


def _load_task(db: Session, task_id: int) -> ProjectTask:
    task = (
        db.query(ProjectTask)
        .options(
            joinedload(ProjectTask.project),
            joinedload(ProjectTask.created_by),
            joinedload(ProjectTask.original_creator),
            joinedload(ProjectTask.closed_by),
            joinedload(ProjectTask.participations).joinedload(TaskDepartmentParticipation.department),
            joinedload(ProjectTask.participations).joinedload(TaskDepartmentParticipation.dept_manager),
            joinedload(ProjectTask.participations)
            .joinedload(TaskDepartmentParticipation.assignments)
            .joinedload(TaskEngineerAssignment.user),
            joinedload(ProjectTask.comments).joinedload(TaskComment.author),
            joinedload(ProjectTask.comments).joinedload(TaskComment.department),
            joinedload(ProjectTask.comments).joinedload(TaskComment.attachments).joinedload(TaskAttachment.uploaded_by),
            joinedload(ProjectTask.attachments).joinedload(TaskAttachment.uploaded_by),
            joinedload(ProjectTask.attachments).joinedload(TaskAttachment.department),
            joinedload(ProjectTask.submissions).joinedload(TaskSubmission.department),
            joinedload(ProjectTask.submissions).joinedload(TaskSubmission.submitted_by),
            joinedload(ProjectTask.history).joinedload(TaskStatusHistory.department),
            joinedload(ProjectTask.history).joinedload(TaskStatusHistory.changed_by),
        )
        .filter(ProjectTask.id == task_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    return task


def _user_can_access_task(db: Session, user: User, task: ProjectTask) -> bool:
    if not user_can_access_project(db, user, task.project_id):
        return False

    lvl = get_role_level(user)
    if lvl == 0:
        return perm_flag(user, "can_view_all_projects")

    if task.created_by_id == user.id or task.original_creator_id == user.id:
        return True

    part_dept_ids = {p.department_id for p in task.participations}
    if lvl == 1:
        return user.department_id in part_dept_ids

    # Level 2 Engineer: must belong to a participating department AND be assigned by their manager
    if user.department_id not in part_dept_ids:
        return False
    for p in task.participations:
        if p.department_id == user.department_id:
            if any(a.user_id == user.id for a in p.assignments):
                return True
    return False


def _assert_task_access(db: Session, user: User, task: ProjectTask) -> None:
    assert_project_access(db, user, task.project_id)
    if not _user_can_access_task(db, user, task):
        raise HTTPException(
            status_code=403,
            detail="Access denied. Only the task creator, participating department managers, and assigned engineers can view this task.",
        )


def _find_primary_dept_admin(db: Session, dept_id: int) -> Optional[int]:
    da = (
        db.query(DepartmentAdmin)
        .filter(DepartmentAdmin.department_id == dept_id, DepartmentAdmin.is_primary == True)
        .first()
    )
    if not da:
        da = db.query(DepartmentAdmin).filter(DepartmentAdmin.department_id == dept_id).first()
    return da.user_id if da else None


def _recalculate_task_status(task: ProjectTask) -> None:
    if task.status in ("Closed", "Cancelled", "On Hold"):
        return
    parts = task.participations
    if not parts:
        return
    statuses = [p.status for p in parts]
    if all(s == "Submitted" for s in statuses):
        task.status = "Under Review"
    elif any(s == "Changes Requested" for s in statuses):
        task.status = "Changes Requested"
    elif any(s == "Submitted" for s in statuses):
        task.status = "Awaiting Department Submissions"
    elif any(s in ("Acknowledged", "In Progress") for s in statuses):
        task.status = "In Progress"
    else:
        task.status = "Pending Department Response"


def _serialize_task(task: ProjectTask, include_details: bool = False):
    sorted_comments = sorted(task.comments, key=lambda c: c.created_at)
    latest_comment = sorted_comments[-1].body if sorted_comments else None

    parts_out = [
        TaskDepartmentParticipationOut(
            id=p.id,
            department_id=p.department_id,
            department_code=p.department.code if p.department else "",
            department_name=p.department.name if p.department else "",
            dept_manager_id=p.dept_manager_id,
            dept_manager_name=p.dept_manager.full_name if p.dept_manager else None,
            status=p.status,
            acknowledged_at=p.acknowledged_at,
            submitted_at=p.submitted_at,
            submission_comment=p.submission_comment,
            changes_requested_reason=p.changes_requested_reason,
            assigned_engineers=[
                TaskEngineerOut(
                    user_id=a.user.id,
                    full_name=a.user.full_name,
                    email=a.user.email,
                )
                for a in p.assignments
                if a.user
            ],
        )
        for p in sorted(task.participations, key=lambda x: x.department_id)
    ]

    base = dict(
        id=task.id,
        task_code=task.task_code,
        project_id=task.project_id,
        project_code=task.project.project_code if task.project else "",
        project_name=task.project.name if task.project else "",
        created_by_id=task.created_by_id,
        created_by_name=task.created_by.full_name if task.created_by else "",
        original_creator_id=task.original_creator_id,
        original_creator_name=task.original_creator.full_name if task.original_creator else "",
        title=task.title,
        description=task.description,
        status=task.status,
        priority=task.priority,
        target_completion_date=task.target_completion_date,
        closed_by_name=task.closed_by.full_name if task.closed_by else None,
        closed_at=task.closed_at,
        closure_comment=task.closure_comment,
        source_client_input_id=task.source_client_input_id,
        latest_comment=latest_comment,
        participations=parts_out,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )

    if not include_details:
        return TaskOut(**base)

    def _att_out(att: TaskAttachment) -> TaskAttachmentOut:
        return TaskAttachmentOut(
            id=att.id,
            file_name=att.file_name,
            file_size=att.file_size,
            mime_type=att.mime_type,
            department_name=att.department.name if att.department else None,
            uploaded_by_name=att.uploaded_by.full_name if att.uploaded_by else "",
            notes=att.notes,
            created_at=att.created_at,
        )

    return TaskDetailOut(
        **base,
        comments=[
            TaskCommentOut(
                id=c.id,
                author_id=c.author_id,
                author_name=c.author.full_name if c.author else "",
                department_name=c.department.name if c.department else None,
                body=c.body,
                comment_type=c.comment_type,
                attachments=[_att_out(a) for a in c.attachments],
                created_at=c.created_at,
            )
            for c in sorted_comments
        ],
        attachments=[_att_out(a) for a in sorted(task.attachments, key=lambda x: x.created_at, reverse=True)],
        submissions=[
            TaskSubmissionOut(
                id=s.id,
                department_id=s.department_id,
                department_name=s.department.name if s.department else "",
                submitted_by_name=s.submitted_by.full_name if s.submitted_by else "",
                comment=s.comment,
                status_snapshot=s.status_snapshot,
                is_latest=s.is_latest,
                created_at=s.created_at,
            )
            for s in sorted(task.submissions, key=lambda x: x.created_at, reverse=True)
        ],
        history=[
            TaskStatusHistoryOut(
                id=h.id,
                department_name=h.department.name if h.department else None,
                changed_by_name=h.changed_by.full_name if h.changed_by else "",
                previous_status=h.previous_status,
                new_status=h.new_status,
                comment=h.comment,
                created_at=h.created_at,
            )
            for h in sorted(task.history, key=lambda x: x.created_at, reverse=True)
        ],
    )


def _task_participant_user_ids(task: ProjectTask) -> set[int]:
    ids = {task.created_by_id, task.original_creator_id}
    for p in task.participations:
        if p.dept_manager_id:
            ids.add(p.dept_manager_id)
        for a in p.assignments:
            ids.add(a.user_id)
    return ids


@router.get("", response_model=List[TaskOut])
def list_tasks(
    project_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible_ids = get_accessible_project_ids(db, current_user)
    query = (
        db.query(ProjectTask)
        .join(Project, ProjectTask.project_id == Project.id)
        .filter(Project.is_deleted == False)
        .options(
            joinedload(ProjectTask.project),
            joinedload(ProjectTask.created_by),
            joinedload(ProjectTask.original_creator),
            joinedload(ProjectTask.closed_by),
            joinedload(ProjectTask.participations).joinedload(TaskDepartmentParticipation.department),
            joinedload(ProjectTask.participations).joinedload(TaskDepartmentParticipation.dept_manager),
            joinedload(ProjectTask.participations)
            .joinedload(TaskDepartmentParticipation.assignments)
            .joinedload(TaskEngineerAssignment.user),
            joinedload(ProjectTask.comments),
        )
    )
    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        query = query.filter(ProjectTask.project_id == project_id)
    elif accessible_ids is not None:
        if not accessible_ids:
            return []
        query = query.filter(ProjectTask.project_id.in_(accessible_ids))

    if status_filter:
        query = query.filter(ProjectTask.status == status_filter)

    tasks = query.order_by(ProjectTask.updated_at.desc(), ProjectTask.id.desc()).all()
    visible = [t for t in tasks if _user_can_access_task(db, current_user, t)]
    return [_serialize_task(t, include_details=False) for t in visible]


@router.post("", response_model=TaskDetailOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreateRequest,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    """Create a cross-department Task inside an authorized project (Level 1 Managers only)."""
    project = assert_project_access(db, current_user, payload.project_id)
    dept_ids = list(dict.fromkeys(payload.department_ids))
    if not dept_ids:
        raise HTTPException(status_code=400, detail="Select at least one participating department.")

    involved_pds = {
        pd.department_id: pd
        for pd in db.query(ProjectDepartment).filter(ProjectDepartment.project_id == project.id).all()
    }
    for did in dept_ids:
        if did not in involved_pds:
            raise HTTPException(
                status_code=400,
                detail=f"Department #{did} is not participating in project {project.project_code}.",
            )

    existing_count = db.query(ProjectTask).count()
    task_code = f"TSK-{datetime.now().year}-{existing_count + 1:03d}"
    while db.query(ProjectTask).filter(ProjectTask.task_code == task_code).first():
        existing_count += 1
        task_code = f"TSK-{datetime.now().year}-{existing_count + 1:03d}"

    task = ProjectTask(
        task_code=task_code,
        project_id=project.id,
        created_by_id=current_user.id,
        original_creator_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        status="Pending Department Response",
        priority=payload.priority,
        target_completion_date=payload.target_completion_date,
    )
    db.add(task)
    db.flush()

    db.add(
        TaskComment(
            task_id=task.id,
            department_id=current_user.department_id,
            author_id=current_user.id,
            body=payload.description.strip(),
            comment_type="comment",
        )
    )
    db.add(
        TaskStatusHistory(
            task_id=task.id,
            changed_by_id=current_user.id,
            previous_status=None,
            new_status="Pending Department Response",
            comment=f"Task created by {current_user.full_name}",
        )
    )

    notify_targets = set()
    for did in dept_ids:
        pd = involved_pds[did]
        mgr_id = pd.dept_admin_id or _find_primary_dept_admin(db, did)
        db.add(
            TaskDepartmentParticipation(
                task_id=task.id,
                department_id=did,
                dept_manager_id=mgr_id,
                status="Request Received",
            )
        )
        if mgr_id:
            notify_targets.add(mgr_id)

    notify_users(
        db=db,
        user_ids=notify_targets,
        event_type="TASK_CREATED",
        title=f"New Task Request: {task.task_code} ({project.project_code})",
        message=f"{current_user.full_name} created task '{task.title}'. Please acknowledge and assign an engineer from your department.",
        exclude_user_id=current_user.id,
        project_id=project.id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project.id,
        department_id=current_user.department_id,
        action="TASK_CREATED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} created cross-department task '{task.title}' ({task.task_code}).",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.get("/{task_id}", response_model=TaskDetailOut)
def get_task_detail(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    return _serialize_task(task, include_details=True)


@router.post("/{task_id}/acknowledge", response_model=TaskDetailOut)
def acknowledge_task(
    task_id: int,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    part = next((p for p in task.participations if p.department_id == current_user.department_id), None)
    if not part:
        raise HTTPException(status_code=403, detail="Your department is not participating in this task.")

    prev_p_status = part.status
    part.status = "Acknowledged"
    part.acknowledged_at = part.acknowledged_at or datetime.now(timezone.utc)
    part.dept_manager_id = part.dept_manager_id or current_user.id
    _recalculate_task_status(task)

    db.add(
        TaskStatusHistory(
            task_id=task.id,
            department_id=current_user.department_id,
            changed_by_id=current_user.id,
            previous_status=prev_p_status,
            new_status="Acknowledged",
            comment=f"{part.department.name if part.department else 'Department'} acknowledged task request.",
        )
    )
    notify_users(
        db=db,
        user_ids={task.created_by_id},
        event_type="TASK_ACKNOWLEDGED",
        title=f"Task Acknowledged: {task.task_code}",
        message=f"{current_user.full_name} acknowledged task '{task.title}'.",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=current_user.department_id,
        action="TASK_ACKNOWLEDGED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} acknowledged '{task.title}'.",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.post("/{task_id}/assign", response_model=TaskDetailOut)
def assign_department_engineers(
    task_id: int,
    payload: TaskAssignEngineersRequest,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    """Assign engineers from the manager's OWN participating department only."""
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    part = next((p for p in task.participations if p.department_id == current_user.department_id), None)
    if not part:
        raise HTTPException(status_code=403, detail="Your department is not participating in this task.")

    eng_ids = list(dict.fromkeys(payload.engineer_ids))
    project_member_ids = {
        m[0] for m in db.query(ProjectMember.user_id).filter(ProjectMember.project_id == task.project_id).all()
    }
    valid_users: List[User] = []
    for uid in eng_ids:
        u = (
            db.query(User)
            .options(joinedload(User.role))
            .filter(User.id == uid, User.is_active == True, User.is_deleted == False)
            .first()
        )
        if not u:
            raise HTTPException(status_code=400, detail=f"User #{uid} not found or inactive.")
        if u.department_id != part.department_id:
            raise HTTPException(
                status_code=403,
                detail=f"You can only assign engineers from your own department ({part.department.name if part.department else ''}).",
            )
        if uid not in project_member_ids:
            raise HTTPException(
                status_code=400,
                detail=f"{u.full_name} is not assigned to project {task.project.project_code if task.project else ''}.",
            )
        valid_users.append(u)

    db.query(TaskEngineerAssignment).filter(TaskEngineerAssignment.participation_id == part.id).delete()
    for u in valid_users:
        db.add(
            TaskEngineerAssignment(
                task_id=task.id,
                participation_id=part.id,
                user_id=u.id,
                assigned_by_id=current_user.id,
            )
        )

    if part.status == "Request Received":
        part.status = "Acknowledged"
        part.acknowledged_at = part.acknowledged_at or datetime.now(timezone.utc)
    if valid_users and part.status == "Acknowledged":
        part.status = "In Progress"
    _recalculate_task_status(task)

    notify_users(
        db=db,
        user_ids=[u.id for u in valid_users],
        event_type="TASK_ENGINEER_ASSIGNED",
        title=f"Assigned to Task: {task.task_code}",
        message=f"{current_user.full_name} assigned you to task '{task.title}'.",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=current_user.department_id,
        action="TASK_ENGINEERS_ASSIGNED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} assigned {', '.join(u.full_name for u in valid_users) or 'no engineers'} on '{task.title}'.",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.post("/{task_id}/comments", response_model=TaskDetailOut)
def add_task_comment(
    task_id: int,
    payload: TaskCommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)

    c = TaskComment(
        task_id=task.id,
        department_id=current_user.department_id,
        author_id=current_user.id,
        body=payload.body.strip(),
        comment_type="comment",
    )
    db.add(c)

    part = next((p for p in task.participations if p.department_id == current_user.department_id), None)
    if part and part.status in ("Request Received", "Acknowledged"):
        part.status = "In Progress"
        part.acknowledged_at = part.acknowledged_at or datetime.now(timezone.utc)
        _recalculate_task_status(task)

    notify_users(
        db=db,
        user_ids=_task_participant_user_ids(task),
        event_type="TASK_COMMENT",
        title=f"New Comment on {task.task_code}",
        message=f"{current_user.full_name}: {payload.body.strip()[:140]}",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=current_user.department_id,
        action="TASK_COMMENT_ADDED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} commented on '{task.title}'.",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.post("/{task_id}/attachments", response_model=TaskDetailOut, status_code=status.HTTP_201_CREATED)
def upload_task_attachment(
    task_id: int,
    file: UploadFile = File(...),
    notes: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    stored = storage_service.save_upload(file, f"projects/{task.project_id}/tasks/{task.id}")

    comment_obj = None
    if notes and notes.strip():
        comment_obj = TaskComment(
            task_id=task.id,
            department_id=current_user.department_id,
            author_id=current_user.id,
            body=f"Uploaded attachment '{stored.original_filename}': {notes.strip()}",
            comment_type="comment",
        )
        db.add(comment_obj)
        db.flush()

    db.add(
        TaskAttachment(
            task_id=task.id,
            comment_id=comment_obj.id if comment_obj else None,
            department_id=current_user.department_id,
            uploaded_by_id=current_user.id,
            file_name=stored.original_filename,
            file_path=stored.storage_key,
            file_size=stored.file_size,
            mime_type=stored.mime_type,
            notes=notes.strip() if notes and notes.strip() else None,
        )
    )
    notify_users(
        db=db,
        user_ids=_task_participant_user_ids(task),
        event_type="TASK_ATTACHMENT",
        title=f"File Attached to {task.task_code}",
        message=f"{current_user.full_name} attached '{stored.original_filename}' to '{task.title}'.",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=current_user.department_id,
        action="TASK_ATTACHMENT_UPLOADED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} attached '{stored.original_filename}' to '{task.title}'.",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.get("/{task_id}/attachments/{attachment_id}/download")
def download_task_attachment(
    task_id: int,
    attachment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    att = (
        db.query(TaskAttachment)
        .filter(TaskAttachment.id == attachment_id, TaskAttachment.task_id == task_id)
        .first()
    )
    if not att:
        raise HTTPException(status_code=404, detail="Task attachment not found.")
    file_path = storage_service.resolve_path(att.file_path)
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored file not found.")
    return FileResponse(path=str(file_path), filename=att.file_name, media_type=att.mime_type or "application/octet-stream")


@router.post("/{task_id}/submit", response_model=TaskDetailOut)
def submit_department_task_work(
    task_id: int,
    payload: TaskSubmitRequest,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    """Participating Level 1 Department Manager explicitly confirms and submits their department's contribution."""
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    part = next((p for p in task.participations if p.department_id == current_user.department_id), None)
    if not part:
        raise HTTPException(status_code=403, detail="Your department is not participating in this task.")
    if task.status == "Closed":
        raise HTTPException(status_code=400, detail="Task is already closed.")

    prev_status = part.status
    clean_comment = payload.comment.strip()
    db.query(TaskSubmission).filter(TaskSubmission.participation_id == part.id).update({"is_latest": False})
    db.add(
        TaskSubmission(
            task_id=task.id,
            participation_id=part.id,
            department_id=part.department_id,
            submitted_by_id=current_user.id,
            comment=clean_comment,
            status_snapshot="Submitted",
            is_latest=True,
        )
    )
    part.status = "Submitted"
    part.submitted_at = datetime.now(timezone.utc)
    part.submission_comment = clean_comment
    part.changes_requested_reason = None
    _recalculate_task_status(task)

    db.add(
        TaskComment(
            task_id=task.id,
            department_id=part.department_id,
            author_id=current_user.id,
            body=f"[Department Submission] {clean_comment}",
            comment_type="submission",
        )
    )
    db.add(
        TaskStatusHistory(
            task_id=task.id,
            department_id=part.department_id,
            changed_by_id=current_user.id,
            previous_status=prev_status,
            new_status="Submitted",
            comment=clean_comment,
        )
    )
    ready = task.status == "Under Review"
    notify_users(
        db=db,
        user_ids={task.created_by_id},
        event_type="TASK_READY_FOR_REVIEW" if ready else "TASK_DEPARTMENT_SUBMITTED",
        title=f"{'Task Ready for Closure Review' if ready else 'Department Submitted'}: {task.task_code}",
        message=f"{part.department.name if part.department else 'Department'} submitted work for '{task.title}': {clean_comment}",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=part.department_id,
        action="TASK_DEPARTMENT_SUBMITTED",
        entity_type="task",
        entity_id=task.id,
        details=f"{part.department.name if part.department else ''} submitted '{task.title}'.",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.post("/{task_id}/request-changes", response_model=TaskDetailOut)
def request_task_changes(
    task_id: int,
    payload: TaskRequestChangesRequest,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    """Only the Task Creator can request changes and reopen a department's submission."""
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    if current_user.id != task.created_by_id:
        raise HTTPException(status_code=403, detail="Only the task creator can request changes.")
    if task.status == "Closed":
        raise HTTPException(status_code=400, detail="Cannot request changes on a closed task.")

    part = next((p for p in task.participations if p.department_id == payload.department_id), None)
    if not part:
        raise HTTPException(status_code=404, detail="Target department is not participating in this task.")

    prev_status = part.status
    clean_reason = payload.reason.strip()
    part.status = "Changes Requested"
    part.changes_requested_reason = clean_reason
    task.status = "Changes Requested"

    db.add(
        TaskComment(
            task_id=task.id,
            department_id=current_user.department_id,
            author_id=current_user.id,
            body=f"[Changes Requested — {part.department.name if part.department else ''}] {clean_reason}",
            comment_type="changes_requested",
        )
    )
    db.add(
        TaskStatusHistory(
            task_id=task.id,
            department_id=part.department_id,
            changed_by_id=current_user.id,
            previous_status=prev_status,
            new_status="Changes Requested",
            comment=clean_reason,
        )
    )

    targets = {a.user_id for a in part.assignments}
    if part.dept_manager_id:
        targets.add(part.dept_manager_id)
    notify_users(
        db=db,
        user_ids=targets,
        event_type="TASK_CHANGES_REQUESTED",
        title=f"Changes Requested: {task.task_code}",
        message=f"{current_user.full_name} requested changes from {part.department.name if part.department else 'Department'}: {clean_reason}",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=part.department_id,
        action="TASK_CHANGES_REQUESTED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} requested changes from {part.department.name if part.department else ''} on '{task.title}': {clean_reason}",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.post("/{task_id}/close", response_model=TaskDetailOut)
def close_task(
    task_id: int,
    payload: TaskCloseRequest,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    """Strictly ONLY the current task creator can close the task, and only after all participating departments submitted."""
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    if current_user.id != task.created_by_id:
        raise HTTPException(
            status_code=403,
            detail="Only the manager who created this task can close it.",
        )

    pending_depts = [
        p.department.name if p.department else f"Dept #{p.department_id}"
        for p in task.participations
        if p.status != "Submitted"
    ]
    if pending_depts:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot close task while participating departments have not submitted: {', '.join(pending_depts)}.",
        )

    prev_status = task.status
    clean_comment = payload.closure_comment.strip()
    task.status = "Closed"
    task.closed_by_id = current_user.id
    task.closed_at = datetime.now(timezone.utc)
    task.closure_comment = clean_comment

    db.add(
        TaskComment(
            task_id=task.id,
            department_id=current_user.department_id,
            author_id=current_user.id,
            body=f"[Task Closed] {clean_comment}",
            comment_type="closure",
        )
    )
    db.add(
        TaskStatusHistory(
            task_id=task.id,
            changed_by_id=current_user.id,
            previous_status=prev_status,
            new_status="Closed",
            comment=clean_comment,
        )
    )
    notify_users(
        db=db,
        user_ids=_task_participant_user_ids(task),
        event_type="TASK_CLOSED",
        title=f"Task Closed: {task.task_code}",
        message=f"{current_user.full_name} closed task '{task.title}': {clean_comment}",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=current_user.department_id,
        action="TASK_CLOSED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} closed task '{task.title}' ({task.task_code}).",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.post("/{task_id}/reassign-creator", response_model=TaskDetailOut)
def reassign_task_creator(
    task_id: int,
    payload: TaskReassignCreatorRequest,
    current_user: User = Depends(require_role_level(1)),
    db: Session = Depends(get_db),
):
    """Controlled audited reassignment if the original creator is inactive/deleted (or by Level 0 Super Admin)."""
    task = _load_task(db, task_id)
    assert_project_access(db, current_user, task.project_id)
    lvl = get_role_level(current_user)
    creator_active = task.created_by and task.created_by.is_active and not task.created_by.is_deleted
    if lvl != 0 and creator_active:
        raise HTTPException(
            status_code=403,
            detail="Controlled creator reassignment by another manager is only allowed when the current task creator is inactive.",
        )

    new_mgr = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == payload.new_creator_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_mgr or get_role_level(new_mgr) != 1:
        raise HTTPException(status_code=400, detail="New task owner must be an active Level 1 Department Manager.")

    old_name = task.created_by.full_name if task.created_by else str(task.created_by_id)
    task.created_by_id = new_mgr.id
    db.add(
        TaskComment(
            task_id=task.id,
            department_id=current_user.department_id,
            author_id=current_user.id,
            body=f"[Controlled Reassignment] Ownership transferred from {old_name} to {new_mgr.full_name}. Reason: {payload.reason.strip()}",
            comment_type="reassignment",
        )
    )
    db.add(
        TaskStatusHistory(
            task_id=task.id,
            changed_by_id=current_user.id,
            previous_status=task.status,
            new_status=task.status,
            comment=f"Creator reassigned to {new_mgr.full_name}: {payload.reason.strip()}",
        )
    )
    notify_users(
        db=db,
        user_ids={new_mgr.id} | _task_participant_user_ids(task),
        event_type="TASK_REASSIGNED",
        title=f"Task Owner Reassigned: {task.task_code}",
        message=f"{new_mgr.full_name} is now the responsible owner of '{task.title}'. Reason: {payload.reason.strip()}",
        exclude_user_id=current_user.id,
        project_id=task.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=task.project_id,
        department_id=current_user.department_id,
        action="TASK_CREATOR_REASSIGNED",
        entity_type="task",
        entity_id=task.id,
        details=f"{current_user.full_name} reassigned task '{task.title}' ownership from {old_name} to {new_mgr.full_name}.",
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)


@router.patch("/{task_id}/status", response_model=TaskDetailOut)
def update_task_hold_or_cancel(
    task_id: int,
    payload: TaskStatusUpdateRequest,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    task = _load_task(db, task_id)
    _assert_task_access(db, current_user, task)
    if current_user.id != task.created_by_id:
        raise HTTPException(status_code=403, detail="Only the task creator can put a task On Hold, Cancel, or Resume it.")
    if payload.status not in ("On Hold", "Cancelled", "In Progress"):
        raise HTTPException(status_code=400, detail="Allowed statuses: On Hold, Cancelled, In Progress.")

    prev = task.status
    task.status = payload.status
    if payload.status == "In Progress":
        _recalculate_task_status(task)
    db.add(
        TaskStatusHistory(
            task_id=task.id,
            changed_by_id=current_user.id,
            previous_status=prev,
            new_status=task.status,
            comment=payload.comment,
        )
    )
    db.commit()
    return _serialize_task(_load_task(db, task.id), include_details=True)
