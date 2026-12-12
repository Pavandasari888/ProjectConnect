from datetime import date, datetime, time
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.core.deps import (
    assert_involved_dept_admin,
    assert_project_access,
    get_accessible_project_ids,
    get_current_user,
    get_user_document_access_level,
    perm_flag,
)
from app.core.storage import storage_service
from app.db.session import get_db
from app.models import (
    ChangeRequest,
    ChangeRequestHistory,
    Comment,
    Department,
    Project,
    ProjectEngineeringChange,
    ProjectTask,
    TaskDepartmentParticipation,
    User,
)
from app.schemas.engineering import (
    ChangeRequestCreateRequest,
    ChangeRequestHistoryOut,
    ChangeRequestOut,
    ChangeRequestTransitionRequest,
    ECR_VALID_STATUSES,
    EngineeringChangeDeptCountOut,
    EngineeringChangeRecordOut,
    EngineeringChangeRegisterOut,
)
from app.schemas.project import CommentCreateRequest, CommentOut, VALID_PRIORITIES
from app.services.audit import log_activity, notify_users


router = APIRouter(prefix="/change-requests", tags=["Admin Engineering Change Management"])


def _assert_ecm_role(user: User) -> None:
    """Engineering Change Management is strictly Admin-only (inaccessible to Employees)."""
    role = user.role.name if user.role else ""
    if role == "department_admin":
        return
    if role == "super_admin" and perm_flag(user, "can_access_ecm"):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Engineering Change Management is restricted to authorized Administrators.",
    )


def serialize_ecr(ecr: ChangeRequest, include_history: bool = False) -> ChangeRequestOut:
    hist_out: List[ChangeRequestHistoryOut] = []
    if include_history:
        hist_out = [
            ChangeRequestHistoryOut(
                id=h.id,
                changed_by_name=h.changed_by.full_name if h.changed_by else "",
                previous_status=h.previous_status,
                new_status=h.new_status,
                notes=h.notes,
                supporting_file_name=h.supporting_file_name,
                created_at=h.created_at,
            )
            for h in sorted(ecr.history, key=lambda x: x.created_at)
        ]

    return ChangeRequestOut(
        id=ecr.id,
        ecr_code=ecr.ecr_code,
        project_id=ecr.project_id,
        project_code=ecr.project.project_code if ecr.project else "",
        project_name=ecr.project.name if ecr.project else "",
        title=ecr.title,
        description=ecr.description,
        reason=ecr.reason,
        requested_by_id=ecr.requested_by_id,
        requested_by_name=ecr.requested_by.full_name if ecr.requested_by else "",
        requesting_department_name=ecr.requesting_department.name if ecr.requesting_department else None,
        responsible_department_id=ecr.responsible_department_id,
        responsible_department_name=ecr.responsible_department.name if ecr.responsible_department else "",
        assigned_admin_id=ecr.assigned_admin_id,
        assigned_admin_name=ecr.assigned_admin.full_name if ecr.assigned_admin else None,
        priority=ecr.priority,
        date_raised=ecr.date_raised,
        target_completion_date=ecr.target_completion_date,
        status=ecr.status,
        impact_assessment=ecr.impact_assessment,
        affected_deliverables=ecr.affected_deliverables,
        implementation_details=ecr.implementation_details,
        related_document_ids=ecr.related_document_ids,
        history=hist_out,
    )


def _load_ecr(db: Session, ecr_id: int) -> ChangeRequest:
    ecr = (
        db.query(ChangeRequest)
        .options(
            joinedload(ChangeRequest.project),
            joinedload(ChangeRequest.requested_by),
            joinedload(ChangeRequest.requesting_department),
            joinedload(ChangeRequest.responsible_department),
            joinedload(ChangeRequest.assigned_admin),
            joinedload(ChangeRequest.history).joinedload(ChangeRequestHistory.changed_by),
        )
        .filter(ChangeRequest.id == ecr_id)
        .first()
    )
    if not ecr:
        raise HTTPException(status_code=404, detail="Engineering change request not found.")
    return ecr


@router.get("/register", response_model=EngineeringChangeRegisterOut)
def get_engineering_change_register(
    project_id: Optional[int] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    change_type: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    document_id: Optional[int] = Query(default=None),
    task_id: Optional[int] = Query(default=None),
    changed_by_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Department-wise Project Change Register accessible to all authorized project users (respecting document permissions)."""
    accessible_ids = get_accessible_project_ids(db, current_user)
    base_query = (
        db.query(ProjectEngineeringChange)
        .join(Project, ProjectEngineeringChange.project_id == Project.id)
        .filter(Project.is_deleted == False)
        .options(
            joinedload(ProjectEngineeringChange.project),
            joinedload(ProjectEngineeringChange.department),
            joinedload(ProjectEngineeringChange.document),
            joinedload(ProjectEngineeringChange.task)
            .joinedload(ProjectTask.participations)
            .joinedload(TaskDepartmentParticipation.department),
            joinedload(ProjectEngineeringChange.changed_by),
        )
    )

    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        base_query = base_query.filter(ProjectEngineeringChange.project_id == project_id)
    elif accessible_ids is not None:
        if not accessible_ids:
            all_depts = db.query(Department).order_by(Department.id.asc()).all()
            return EngineeringChangeRegisterOut(
                department_counts=[
                    EngineeringChangeDeptCountOut(
                        department_id=d.id,
                        department_code=d.code,
                        department_name=d.name,
                        change_count=0,
                    )
                    for d in all_depts
                ],
                records=[],
            )
        base_query = base_query.filter(ProjectEngineeringChange.project_id.in_(accessible_ids))

    # Compute department card counts across all accessible changes for the selected project scope
    all_scoped = base_query.order_by(ProjectEngineeringChange.created_at.desc(), ProjectEngineeringChange.id.desc()).all()
    all_depts = db.query(Department).order_by(Department.id.asc()).all()
    counts_by_dept: dict[int, int] = {d.id: 0 for d in all_depts}
    for rec in all_scoped:
        counts_by_dept[rec.department_id] = counts_by_dept.get(rec.department_id, 0) + 1

    filtered = all_scoped
    if department_id is not None:
        filtered = [r for r in filtered if r.department_id == department_id]
    if change_type:
        filtered = [r for r in filtered if r.change_type == change_type]
    if date_from is not None:
        start_dt = datetime.combine(date_from, time.min)
        filtered = [r for r in filtered if r.created_at.replace(tzinfo=None) >= start_dt]
    if date_to is not None:
        end_dt = datetime.combine(date_to, time.max)
        filtered = [r for r in filtered if r.created_at.replace(tzinfo=None) <= end_dt]
    if document_id is not None:
        filtered = [r for r in filtered if r.document_id == document_id]
    if task_id is not None:
        filtered = [r for r in filtered if r.task_id == task_id]
    if changed_by_id is not None:
        filtered = [r for r in filtered if r.changed_by_id == changed_by_id]
    if search and search.strip():
        q = search.strip().lower()
        filtered = [
            r
            for r in filtered
            if q in r.document_name.lower()
            or q in r.comment.lower()
            or (r.project and (q in r.project.name.lower() or q in r.project.project_code.lower()))
            or (r.task and (q in r.task.task_code.lower() or q in r.task.title.lower()))
            or (r.changed_by and q in r.changed_by.full_name.lower())
        ]

    records_out: List[EngineeringChangeRecordOut] = []
    for r in filtered:
        can_access_doc = False
        if r.document is not None:
            can_access_doc = get_user_document_access_level(db, current_user, r.document) != "No Access"
        task_depts: List[str] = []
        if r.task and r.task.participations:
            task_depts = [p.department.name for p in r.task.participations if p.department]
        records_out.append(
            EngineeringChangeRecordOut(
                id=r.id,
                project_id=r.project_id,
                project_code=r.project.project_code if r.project else "",
                project_name=r.project.name if r.project else "",
                department_id=r.department_id,
                department_code=r.department.code if r.department else "",
                department_name=r.department.name if r.department else "",
                document_id=r.document_id if can_access_doc else None,
                document_name=r.document_name,
                can_access_document=can_access_doc,
                revision_id=r.revision_id if can_access_doc else None,
                revision_number=r.revision_number,
                change_type=r.change_type,
                comment=r.comment,
                changed_by_id=r.changed_by_id,
                changed_by_name=r.changed_by.full_name if r.changed_by else "",
                task_id=r.task_id,
                task_code=r.task.task_code if r.task else None,
                task_title=r.task.title if r.task else None,
                task_status=r.task.status if r.task else None,
                task_departments=task_depts,
                created_at=r.created_at,
            )
        )

    return EngineeringChangeRegisterOut(
        department_counts=[
            EngineeringChangeDeptCountOut(
                department_id=d.id,
                department_code=d.code,
                department_name=d.name,
                change_count=counts_by_dept.get(d.id, 0),
            )
            for d in all_depts
        ],
        records=records_out,
    )


@router.get("", response_model=List[ChangeRequestOut])
def list_change_requests(
    project_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    accessible_ids = get_accessible_project_ids(db, current_user)
    query = db.query(ChangeRequest).options(
        joinedload(ChangeRequest.project),
        joinedload(ChangeRequest.requested_by),
        joinedload(ChangeRequest.requesting_department),
        joinedload(ChangeRequest.responsible_department),
        joinedload(ChangeRequest.assigned_admin),
    )

    if project_id is not None:
        assert_involved_dept_admin(db, current_user, project_id, oversight_flag="can_access_ecm")
        query = query.filter(ChangeRequest.project_id == project_id)
    elif accessible_ids is not None:
        if not accessible_ids:
            return []
        query = query.filter(ChangeRequest.project_id.in_(accessible_ids))

    if status_filter:
        query = query.filter(ChangeRequest.status == status_filter)
    if priority:
        query = query.filter(ChangeRequest.priority == priority)

    items = query.order_by(ChangeRequest.id.desc()).all()
    return [serialize_ecr(e, include_history=False) for e in items]


@router.post("", response_model=ChangeRequestOut, status_code=status.HTTP_201_CREATED)
def create_change_request(
    payload: ChangeRequestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    project = assert_involved_dept_admin(db, current_user, payload.project_id, oversight_flag="can_access_ecm")

    if payload.priority not in VALID_PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid priority.")
    if not db.query(Department).filter(Department.id == payload.responsible_department_id).first():
        raise HTTPException(status_code=400, detail="Responsible department not found.")

    if payload.ecr_code and payload.ecr_code.strip():
        ecr_code = payload.ecr_code.strip().upper()
        if db.query(ChangeRequest).filter(ChangeRequest.ecr_code == ecr_code).first():
            raise HTTPException(status_code=400, detail=f"ECR code '{ecr_code}' already exists.")
    else:
        next_num = (db.query(ChangeRequest).count() or 0) + 1
        ecr_code = f"ECR-{next_num:03d}"
        while db.query(ChangeRequest).filter(ChangeRequest.ecr_code == ecr_code).first():
            next_num += 1
            ecr_code = f"ECR-{next_num:03d}"

    ecr = ChangeRequest(
        ecr_code=ecr_code,
        project_id=payload.project_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        reason=payload.reason.strip(),
        requested_by_id=current_user.id,
        requesting_department_id=current_user.department_id,
        responsible_department_id=payload.responsible_department_id,
        assigned_admin_id=payload.assigned_admin_id or current_user.id,
        priority=payload.priority,
        date_raised=date.today(),
        target_completion_date=payload.target_completion_date,
        status="Change Requested",
        impact_assessment=payload.impact_assessment,
        affected_deliverables=payload.affected_deliverables,
        related_document_ids=payload.related_document_ids,
    )
    db.add(ecr)
    db.flush()

    db.add(
        ChangeRequestHistory(
            change_request_id=ecr.id,
            changed_by_id=current_user.id,
            previous_status=None,
            new_status="Change Requested",
            notes=f"Change request created by {current_user.full_name}.",
        )
    )

    if ecr.assigned_admin_id and ecr.assigned_admin_id != current_user.id:
        notify_users(
            db=db,
            user_ids=[ecr.assigned_admin_id],
            event_type="ECR_CREATED",
            title=f"New ECR: {ecr.ecr_code}",
            message=f"{current_user.full_name} raised {ecr.ecr_code} on {project.project_code}: {ecr.title}",
            exclude_user_id=current_user.id,
            project_id=payload.project_id,
            entity_type="change_request",
            entity_id=ecr.id,
        )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=payload.project_id,
        department_id=current_user.department_id,
        action="ECR_CREATED",
        entity_type="change_request",
        entity_id=ecr.id,
        details=f"Admin raised {ecr.ecr_code}: {ecr.title}.",
    )
    db.commit()
    return serialize_ecr(_load_ecr(db, ecr.id), include_history=True)


@router.get("/{ecr_id}", response_model=ChangeRequestOut)
def get_change_request(
    ecr_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    ecr = _load_ecr(db, ecr_id)
    assert_involved_dept_admin(db, current_user, ecr.project_id, oversight_flag="can_access_ecm")
    return serialize_ecr(ecr, include_history=True)


@router.post("/{ecr_id}/transition", response_model=ChangeRequestOut)
def transition_change_request(
    ecr_id: int,
    payload: ChangeRequestTransitionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    ecr = _load_ecr(db, ecr_id)
    assert_involved_dept_admin(db, current_user, ecr.project_id, oversight_flag="can_access_ecm")

    if payload.new_status not in ECR_VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid change status '{payload.new_status}'.")

    prev_status = ecr.status
    ecr.status = payload.new_status
    if payload.responsible_department_id is not None:
        ecr.responsible_department_id = payload.responsible_department_id
    if payload.assigned_admin_id is not None:
        ecr.assigned_admin_id = payload.assigned_admin_id
    if payload.target_completion_date is not None:
        ecr.target_completion_date = payload.target_completion_date
    if payload.impact_assessment is not None:
        ecr.impact_assessment = payload.impact_assessment
    if payload.affected_deliverables is not None:
        ecr.affected_deliverables = payload.affected_deliverables
    if payload.implementation_details is not None:
        ecr.implementation_details = payload.implementation_details

    db.add(
        ChangeRequestHistory(
            change_request_id=ecr.id,
            changed_by_id=current_user.id,
            previous_status=prev_status,
            new_status=payload.new_status,
            notes=payload.notes,
        )
    )

    notify_users(
        db=db,
        user_ids=[ecr.requested_by_id, ecr.assigned_admin_id],
        event_type="ECR_STATUS_CHANGED",
        title=f"{ecr.ecr_code} → {payload.new_status}",
        message=f"{current_user.full_name} moved {ecr.ecr_code} from {prev_status} to {payload.new_status}.",
        exclude_user_id=current_user.id,
        project_id=ecr.project_id,
        entity_type="change_request",
        entity_id=ecr.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=ecr.project_id,
        department_id=current_user.department_id,
        action="ECR_TRANSITIONED",
        entity_type="change_request",
        entity_id=ecr.id,
        details=f"{ecr.ecr_code} transitioned {prev_status} -> {payload.new_status}.",
    )
    db.commit()
    return serialize_ecr(_load_ecr(db, ecr.id), include_history=True)


@router.post("/{ecr_id}/supporting-file", response_model=ChangeRequestOut)
def upload_ecr_supporting_file(
    ecr_id: int,
    notes: str = Form(default="Uploaded supporting attachment"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    ecr = _load_ecr(db, ecr_id)
    assert_involved_dept_admin(db, current_user, ecr.project_id, oversight_flag="can_access_ecm")

    stored = storage_service.save_upload(file, f"projects/{ecr.project_id}/ecr")
    db.add(
        ChangeRequestHistory(
            change_request_id=ecr.id,
            changed_by_id=current_user.id,
            previous_status=ecr.status,
            new_status=ecr.status,
            notes=notes,
            supporting_file_name=stored.original_filename,
            supporting_file_path=stored.storage_key,
        )
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=ecr.project_id,
        department_id=current_user.department_id,
        action="ECR_ATTACHMENT_UPLOADED",
        entity_type="change_request",
        entity_id=ecr.id,
        details=f"Attached '{stored.original_filename}' to {ecr.ecr_code}.",
    )
    db.commit()
    return serialize_ecr(_load_ecr(db, ecr.id), include_history=True)


@router.get("/{ecr_id}/history/{history_id}/download")
def download_ecr_attachment(
    ecr_id: int,
    history_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    ecr = _load_ecr(db, ecr_id)
    assert_involved_dept_admin(db, current_user, ecr.project_id, oversight_flag="can_access_ecm")

    hist = (
        db.query(ChangeRequestHistory)
        .filter(ChangeRequestHistory.id == history_id, ChangeRequestHistory.change_request_id == ecr_id)
        .first()
    )
    if not hist or not hist.supporting_file_path:
        raise HTTPException(status_code=404, detail="Supporting attachment not found.")
    path = storage_service.resolve_path(hist.supporting_file_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Attachment file missing from storage.")
    return FileResponse(path=str(path), filename=hist.supporting_file_name or "attachment.bin")


@router.get("/{ecr_id}/comments", response_model=List[CommentOut])
def list_ecr_comments(
    ecr_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    ecr = _load_ecr(db, ecr_id)
    assert_involved_dept_admin(db, current_user, ecr.project_id, oversight_flag="can_access_ecm")
    comments = (
        db.query(Comment)
        .options(joinedload(Comment.author).joinedload(User.role), joinedload(Comment.department))
        .filter(Comment.entity_type == "change_request", Comment.entity_id == ecr_id)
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


@router.post("/{ecr_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_ecr_comment(
    ecr_id: int,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_ecm_role(current_user)
    ecr = _load_ecr(db, ecr_id)
    assert_involved_dept_admin(db, current_user, ecr.project_id, oversight_flag="can_access_ecm")
    c = Comment(
        entity_type="change_request",
        entity_id=ecr_id,
        project_id=ecr.project_id,
        department_id=current_user.department_id,
        author_id=current_user.id,
        body=payload.body.strip(),
    )
    db.add(c)
    db.flush()
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=ecr.project_id,
        department_id=current_user.department_id,
        action="ECR_COMMENT_ADDED",
        entity_type="change_request",
        entity_id=ecr_id,
        details=f"{current_user.full_name} commented on {ecr.ecr_code}.",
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
