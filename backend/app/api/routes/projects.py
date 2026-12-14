from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.deps import (
    assert_document_view_access,
    assert_involved_dept_admin,
    assert_project_access,
    assert_project_creator,
    get_accessible_project_ids,
    get_current_user,
    get_user_document_access_level,
    require_roles,
    user_can_access_project,
)
from app.core.storage import storage_service
from app.db.session import get_db
from app.models import (
    Activity,
    ActivityLog,
    ChangeRequest,
    Comment,
    CustomerInput,
    Department,
    DepartmentAdmin,
    Document,
    DocumentReview,
    DocumentRevision,
    DocumentStatusHistory,
    MilestoneAttachment,
    MilestoneHistory,
    Notification,
    Project,
    ProjectAssignmentHistory,
    ProjectDepartment,
    ProjectDepartmentInvitation,
    ProjectMember,
    ProjectMilestone,
    ProjectTask,
    ProjectTimeline,
    Role,
    TaskDepartmentParticipation,
    User,
)
from app.schemas.project import (
    CommentCreateRequest,
    CommentOut,
    DeliverableWorkItemOut,
    DepartmentProgressSummaryOut,
    MilestoneAttachmentOut,
    MilestoneHistoryOut,
    MilestoneUpdateRequest,
    ProjectBriefingItemOut,
    ProjectBriefingOut,
    ProjectCreateRequest,
    ProjectDeleteRequest,
    ProjectDepartmentInput,
    ProjectDepartmentOverviewOut,
    ProjectDepartmentUpdateRequest,
    ProjectJourneyEventOut,
    ProjectJourneyOut,
    ProjectMemberInput,
    ProjectMemberOut,
    ProjectMilestoneInput,
    ProjectMilestoneOut,
    ProjectOut,
    ProjectOverviewSummaryOut,
    ProjectParticipateRequest,
    ProjectTimelineInput,
    ProjectTimelineOut,
    ProjectUpdateRequest,
    SalesHandoverRequest,
    VALID_PRIORITIES,
    VALID_PROJECT_STATUSES,
)
from app.services.audit import create_notification, log_activity, notify_project_stakeholders, notify_users
from app.services.completion import (
    COMPLETED_STATUSES,
    IN_PROGRESS_STATUSES,
    compute_weighted_progress,
    derive_project_schedule_status,
    evaluate_timeline_state,
    recalculate_project_completion,
)
from app.services.document_cards import SALES_DEFAULT_CARDS, ensure_project_document_cards


router = APIRouter(prefix="/projects", tags=["Projects"])


def _find_primary_dept_admin_id(db: Session, dept_id: int) -> Optional[int]:
    da = (
        db.query(DepartmentAdmin)
        .filter(DepartmentAdmin.department_id == dept_id, DepartmentAdmin.is_primary == True)
        .first()
    )
    if not da:
        da = db.query(DepartmentAdmin).filter(DepartmentAdmin.department_id == dept_id).first()
    return da.user_id if da else None


def _serialize_milestone(m: ProjectMilestone, dept_lookup: Optional[dict] = None) -> ProjectMilestoneOut:
    today = date.today()
    dept = m.department or (dept_lookup.get(m.department_id) if dept_lookup else None)
    return ProjectMilestoneOut(
        id=m.id,
        project_id=m.project_id,
        department_id=m.department_id,
        department_code=dept.code if dept else "",
        department_name=dept.name if dept else "",
        title=m.title,
        milestone_type=m.milestone_type,
        is_project_timeline=m.is_project_timeline,
        preceding_department=m.preceding_department,
        description=m.description,
        start_date=m.start_date,
        actual_start_date=m.actual_start_date,
        due_date=m.due_date,
        completed_date=m.completed_date,
        completed_at=m.completed_at,
        status=m.status,
        timeline_state=evaluate_timeline_state(m.status, m.due_date, today),
        progress_percent=m.progress_percent,
        weight=m.weight,
        priority=m.priority,
        assigned_engineer_id=m.assigned_engineer_id,
        assigned_engineer_name=m.assigned_engineer.full_name if m.assigned_engineer else None,
        responsible_manager_id=m.responsible_manager_id,
        responsible_manager_name=m.responsible_manager.full_name if m.responsible_manager else None,
        current_work_description=m.current_work_description,
        latest_progress_update=m.latest_progress_update,
        dependencies=m.dependencies,
        blocker_description=m.blocker_description,
        pending_inputs=m.pending_inputs,
        last_updated_by_name=m.last_updated_by.full_name if m.last_updated_by else None,
        updated_at=m.updated_at,
        is_overdue=m.status not in COMPLETED_STATUSES and m.due_date < today,
        attachments=[
            MilestoneAttachmentOut(
                id=att.id,
                file_name=att.file_name,
                file_size=att.file_size,
                notes=att.notes,
                uploaded_by_name=att.uploaded_by.full_name if att.uploaded_by else "",
                created_at=att.created_at,
            )
            for att in sorted(getattr(m, "attachments", []) or [], key=lambda x: x.created_at, reverse=True)
        ],
        history=[
            MilestoneHistoryOut(
                id=h.id,
                previous_status=h.previous_status,
                new_status=h.new_status,
                previous_progress=h.previous_progress,
                new_progress=h.new_progress,
                previous_expected_date=h.previous_expected_date,
                new_expected_date=h.new_expected_date,
                comment=h.comment,
                changed_by_name=h.changed_by.full_name if h.changed_by else "",
                created_at=h.created_at,
            )
            for h in sorted(getattr(m, "history", []) or [], key=lambda x: x.created_at, reverse=True)
        ],
    )


def serialize_project(db: Session, project: Project) -> ProjectOut:
    today = date.today()
    all_depts = db.query(Department).order_by(Department.id.asc()).all()
    dept_lookup = {d.id: d for d in all_depts}
    involved_map = {pd.department_id: pd for pd in project.departments}
    milestones = (
        db.query(ProjectMilestone)
        .options(
            joinedload(ProjectMilestone.department),
            joinedload(ProjectMilestone.assigned_engineer),
            joinedload(ProjectMilestone.responsible_manager),
            joinedload(ProjectMilestone.last_updated_by),
            joinedload(ProjectMilestone.attachments).joinedload(MilestoneAttachment.uploaded_by),
            joinedload(ProjectMilestone.history).joinedload(MilestoneHistory.changed_by),
        )
        .filter(ProjectMilestone.project_id == project.id)
        .order_by(ProjectMilestone.due_date.asc())
        .all()
    )
    docs = db.query(Document).filter(Document.project_id == project.id).all()

    dept_overviews: List[ProjectDepartmentOverviewOut] = []
    for d in all_depts:
        pd = involved_map.get(d.id)
        d_ms = [m for m in milestones if m.department_id == d.id]
        d_docs = [doc for doc in docs if doc.department_id == d.id]
        d_ipds = [m for m in d_ms if m.milestone_type == "IPDS"]
        d_items = [(doc.status, doc.progress_percent, doc.weight) for doc in d_docs] + [
            (m.status, m.progress_percent, m.weight) for m in d_ipds
        ]
        d_prog, _ = compute_weighted_progress(d_items)
        d_completed = sum(1 for st, _, _ in d_items if st in COMPLETED_STATUSES)

        assigned_emps = [
            {
                "user_id": pm.user.id,
                "full_name": pm.user.full_name,
                "job_title": pm.user.job_title,
                "project_role": pm.project_role,
            }
            for pm in project.members
            if pm.user and pm.user.department_id == d.id and pm.user.role and pm.user.role.name == "employee"
        ]

        dept_admin_name = pd.dept_admin.full_name if pd and pd.dept_admin else None
        if not dept_admin_name:
            da = (
                db.query(DepartmentAdmin)
                .options(joinedload(DepartmentAdmin.user))
                .filter(DepartmentAdmin.department_id == d.id, DepartmentAdmin.is_primary == True)
                .first()
            )
            if da and da.user:
                dept_admin_name = da.user.full_name

        dept_overviews.append(
            ProjectDepartmentOverviewOut(
                department_id=d.id,
                code=d.code,
                name=d.name,
                is_involved=pd is not None,
                dept_admin_id=pd.dept_admin_id if pd else None,
                dept_admin_name=dept_admin_name,
                dept_status=pd.dept_status if pd else "Not Assigned",
                start_date=pd.start_date if pd else None,
                end_date=pd.end_date if pd else None,
                assigned_employees=assigned_emps,
                activity_count=len(d_items),
                completed_activities=d_completed,
                milestone_count=len(d_ms),
                document_count=len(d_docs),
                progress_percent=d_prog,
                completed_at=pd.completed_at if pd else None,
                handover_notes=pd.handover_notes if pd else None,
                handover_acknowledged_at=pd.handover_acknowledged_at if pd else None,
            )
        )

    members_out = [
        ProjectMemberOut(
            id=pm.id,
            user_id=pm.user.id,
            full_name=pm.user.full_name,
            email=pm.user.email,
            role=pm.user.role.name if pm.user.role else "",
            department_id=pm.user.department_id,
            department_code=pm.user.department.code if pm.user.department else None,
            department_name=pm.user.department.name if pm.user.department else None,
            project_role=pm.project_role,
            can_upload_docs=pm.can_upload_docs,
            can_view_confidential=pm.can_view_confidential,
        )
        for pm in project.members
        if pm.user
    ]

    overdue_acts = sum(
        1 for doc in docs if doc.status not in COMPLETED_STATUSES and doc.status != "Not Available" and doc.expected_completion_date and doc.expected_completion_date < today
    ) + sum(1 for m in milestones if m.status not in COMPLETED_STATUSES and m.due_date < today)
    pending_inputs = (
        db.query(CustomerInput)
        .filter(
            CustomerInput.project_id == project.id,
            CustomerInput.status.in_(["Requested", "Awaiting Response", "Overdue"]),
        )
        .count()
    )

    next_ms_obj = next((m for m in milestones if m.status not in COMPLETED_STATUSES), None)
    next_ms_out = _serialize_milestone(next_ms_obj, dept_lookup) if next_ms_obj else None

    return ProjectOut(
        id=project.id,
        project_code=project.project_code,
        name=project.name,
        client_name=project.client_name,
        description=project.description,
        category=project.category,
        created_by_id=project.created_by_id,
        created_by_name=project.created_by.full_name if project.created_by else "",
        creator_department_id=project.creator_department_id,
        creator_department_name=project.creator_department.name if project.creator_department else "",
        created_at=project.created_at,
        start_date=project.start_date,
        expected_completion_date=project.expected_completion_date,
        priority=project.priority,
        status=project.status,
        completion_percentage=project.completion_percentage,
        overall_timeline_notes=project.overall_timeline_notes,
        departments=dept_overviews,
        involved_department_codes=[d.code for d in dept_overviews if d.is_involved],
        members=members_out,
        total_activities=len(docs) + sum(1 for m in milestones if m.milestone_type == "IPDS"),
        overdue_activities=overdue_acts,
        pending_inputs=pending_inputs,
        next_milestone=next_ms_out,
    )


def _load_project(db: Session, project_id: int) -> Project:
    return (
        db.query(Project)
        .options(
            joinedload(Project.created_by),
            joinedload(Project.creator_department),
            joinedload(Project.departments).joinedload(ProjectDepartment.department),
            joinedload(Project.departments).joinedload(ProjectDepartment.dept_admin),
            joinedload(Project.members).joinedload(ProjectMember.user).joinedload(User.role),
            joinedload(Project.members).joinedload(ProjectMember.user).joinedload(User.department),
        )
        .filter(Project.id == project_id, Project.is_deleted == False)
        .first()
    )


@router.get("", response_model=List[ProjectOut])
def list_projects(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible_ids = get_accessible_project_ids(db, current_user)
    query = (
        db.query(Project)
        .filter(Project.is_deleted == False)
        .options(
            joinedload(Project.created_by),
            joinedload(Project.creator_department),
            joinedload(Project.departments).joinedload(ProjectDepartment.department),
            joinedload(Project.departments).joinedload(ProjectDepartment.dept_admin),
            joinedload(Project.members).joinedload(ProjectMember.user).joinedload(User.role),
            joinedload(Project.members).joinedload(ProjectMember.user).joinedload(User.department),
        )
    )

    if accessible_ids is not None:
        if not accessible_ids:
            return []
        query = query.filter(Project.id.in_(accessible_ids))

    if status_filter:
        query = query.filter(Project.status == status_filter)
    if priority:
        query = query.filter(Project.priority == priority)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (Project.name.ilike(term))
            | (Project.project_code.ilike(term))
            | (Project.client_name.ilike(term))
        )

    projects = query.order_by(Project.id.desc()).all()
    return [serialize_project(db, p) for p in projects]


@router.get("/next-code")
def get_next_project_code(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the next unused PRJ-YYYY-NNN code across all active and archived projects."""
    year = date.today().year
    prefix = f"PRJ-{year}-"
    existing_codes = {
        row[0].upper()
        for row in db.query(Project.project_code).all()
        if row[0]
    }
    seq = 1
    while f"{prefix}{seq:03d}" in existing_codes:
        seq += 1
    return {"next_code": f"{prefix}{seq:03d}"}


class DepartmentInvitationCreateRequest(BaseModel):
    department_id: int
    notes: Optional[str] = None


class DepartmentInvitationRespondRequest(BaseModel):
    decision: str  # Approved | Rejected
    notes: Optional[str] = None


@router.get("/department-invitations/mine")
def list_my_department_invitations(
    status_filter: Optional[str] = Query(default="Pending", alias="status"),
    current_user: User = Depends(require_roles("department_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    """List department participation invitations for the current manager's department (without granting project access prematurely)."""
    q = db.query(ProjectDepartmentInvitation).options(
        joinedload(ProjectDepartmentInvitation.project),
        joinedload(ProjectDepartmentInvitation.department),
        joinedload(ProjectDepartmentInvitation.invited_by),
        joinedload(ProjectDepartmentInvitation.reviewed_by),
    )
    if current_user.role.name == "department_admin":
        if not current_user.department_id:
            return []
        q = q.filter(ProjectDepartmentInvitation.department_id == current_user.department_id)
    if status_filter:
        q = q.filter(ProjectDepartmentInvitation.status == status_filter)
    rows = q.order_by(ProjectDepartmentInvitation.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "project_code": r.project.project_code if r.project else "",
            "project_name": r.project.name if r.project else "",
            "client_name": r.project.client_name if r.project else "",
            "department_id": r.department_id,
            "department_name": r.department.name if r.department else "",
            "invited_by_name": r.invited_by.full_name if r.invited_by else "",
            "status": r.status,
            "notes": r.notes,
            "reviewed_by_name": r.reviewed_by.full_name if r.reviewed_by else None,
            "reviewed_at": r.reviewed_at,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/{project_id}/department-invitations")
def list_project_department_invitations(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectDepartmentInvitation)
        .options(
            joinedload(ProjectDepartmentInvitation.department),
            joinedload(ProjectDepartmentInvitation.invited_by),
            joinedload(ProjectDepartmentInvitation.reviewed_by),
        )
        .filter(ProjectDepartmentInvitation.project_id == project_id)
        .order_by(ProjectDepartmentInvitation.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "department_id": r.department_id,
            "department_name": r.department.name if r.department else "",
            "invited_by_name": r.invited_by.full_name if r.invited_by else "",
            "status": r.status,
            "notes": r.notes,
            "reviewed_by_name": r.reviewed_by.full_name if r.reviewed_by else None,
            "reviewed_at": r.reviewed_at,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{project_id}/department-invitations", status_code=status.HTTP_201_CREATED)
def invite_department_to_project(
    project_id: int,
    payload: DepartmentInvitationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Invite another department to join a project (requires approval from that department's manager)."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    dept = db.query(Department).filter(Department.id == payload.department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")

    if db.query(ProjectDepartment).filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == dept.id).first():
        raise HTTPException(status_code=400, detail=f"{dept.name} is already an active participant in this project.")

    existing_pending = (
        db.query(ProjectDepartmentInvitation)
        .filter(
            ProjectDepartmentInvitation.project_id == project_id,
            ProjectDepartmentInvitation.department_id == dept.id,
            ProjectDepartmentInvitation.status == "Pending",
        )
        .first()
    )
    if existing_pending:
        raise HTTPException(status_code=400, detail=f"A pending invitation for {dept.name} already exists.")

    inv = ProjectDepartmentInvitation(
        project_id=project_id,
        department_id=dept.id,
        invited_by_id=current_user.id,
        status="Pending",
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(inv)
    db.flush()

    mgr_id = _find_primary_dept_admin_id(db, dept.id)
    if mgr_id:
        create_notification(
            db=db,
            user_id=mgr_id,
            project_id=project_id,
            event_type="DEPARTMENT_INVITATION",
            title=f"Department Invitation: {project.project_code}",
            message=f"{current_user.full_name} invited {dept.name} to join '{project.name}' ({project.project_code}). Please review and approve/reject.",
            entity_type="project",
            entity_id=project_id,
        )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=dept.id,
        action="DEPARTMENT_INVITED_TO_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} invited {dept.name} to join {project.project_code}.",
    )
    db.commit()
    return {"id": inv.id, "status": inv.status, "department_name": dept.name}


@router.post("/{project_id}/department-invitations/{invitation_id}/respond")
def respond_to_department_invitation(
    project_id: int,
    invitation_id: int,
    payload: DepartmentInvitationRespondRequest,
    current_user: User = Depends(require_roles("department_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    """Approve or reject a pending department invitation. Only approved departments gain project access."""
    inv = (
        db.query(ProjectDepartmentInvitation)
        .options(joinedload(ProjectDepartmentInvitation.department), joinedload(ProjectDepartmentInvitation.project))
        .filter(ProjectDepartmentInvitation.id == invitation_id, ProjectDepartmentInvitation.project_id == project_id)
        .first()
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Department invitation not found.")
    if inv.status != "Pending":
        raise HTTPException(status_code=400, detail=f"Invitation has already been {inv.status}.")

    if current_user.role.name == "department_admin" and current_user.department_id != inv.department_id:
        raise HTTPException(status_code=403, detail="Only the invited department's Manager can approve or reject this invitation.")

    decision = payload.decision.strip()
    if decision not in ("Approved", "Rejected"):
        raise HTTPException(status_code=400, detail="Decision must be 'Approved' or 'Rejected'.")

    inv.status = decision
    inv.reviewed_by_id = current_user.id
    inv.reviewed_at = datetime.now(timezone.utc)
    if payload.notes:
        inv.notes = payload.notes.strip()

    project = inv.project
    dept_name = inv.department.name if inv.department else f"Department #{inv.department_id}"

    if decision == "Approved":
        already = (
            db.query(ProjectDepartment)
            .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == inv.department_id)
            .first()
        )
        if not already:
            admin_uid = current_user.id if current_user.role.name == "department_admin" else _find_primary_dept_admin_id(db, inv.department_id)
            db.add(
                ProjectDepartment(
                    project_id=project_id,
                    department_id=inv.department_id,
                    dept_admin_id=admin_uid,
                    dept_status="Active",
                    start_date=project.start_date if project else date.today(),
                    end_date=project.expected_completion_date if project else date.today(),
                    added_by_id=inv.invited_by_id,
                )
            )
        create_notification(
            db=db,
            user_id=inv.invited_by_id,
            project_id=project_id,
            event_type="DEPARTMENT_INVITATION_APPROVED",
            title=f"Invitation Approved: {dept_name}",
            message=f"{current_user.full_name} approved {dept_name} participation in {project.project_code if project else ''}.",
            entity_type="project",
            entity_id=project_id,
        )
        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=project_id,
            department_id=inv.department_id,
            action="DEPARTMENT_ADDED_TO_PROJECT",
            entity_type="project",
            entity_id=project_id,
            details=f"{current_user.full_name} approved {dept_name} invitation to {project.project_code if project else ''}.",
        )
    else:
        create_notification(
            db=db,
            user_id=inv.invited_by_id,
            project_id=project_id,
            event_type="DEPARTMENT_INVITATION_REJECTED",
            title=f"Invitation Rejected: {dept_name}",
            message=f"{current_user.full_name} declined {dept_name} invitation for {project.project_code if project else ''}.",
            entity_type="project",
            entity_id=project_id,
        )
        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=project_id,
            department_id=inv.department_id,
            action="DEPARTMENT_INVITATION_REJECTED",
            entity_type="project",
            entity_id=project_id,
            details=f"{current_user.full_name} rejected {dept_name} invitation for {project.project_code if project else ''}.",
        )

    db.commit()
    return {"id": inv.id, "status": inv.status, "department_name": dept_name}


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    current_user: User = Depends(require_roles("super_admin", "department_admin")),
    db: Session = Depends(get_db),
):
    if current_user.role.name == "department_admin" and not current_user.department_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Department Admin must belong to a department to create projects.",
        )

    code = payload.project_code.strip().upper()
    existing_proj = db.query(Project).filter(Project.project_code == code).first()
    if existing_proj:
        if existing_proj.is_deleted:
            raise HTTPException(
                status_code=400,
                detail=f"Project ID '{code}' was previously used by a deleted/archived project and cannot be reused. Please choose a different Project ID.",
            )
        raise HTTPException(
            status_code=400,
            detail=f"Project ID '{code}' already exists (it may belong to another department). Please choose a unique Project ID.",
        )
    if payload.priority not in VALID_PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid project priority.")
    if payload.status not in VALID_PROJECT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid project status.")
    if payload.expected_completion_date < payload.start_date:
        raise HTTPException(status_code=400, detail="Expected completion date cannot precede start date.")

    if current_user.department_id:
        creator_dept_id = current_user.department_id
    elif payload.departments:
        creator_dept_id = payload.departments[0].department_id
    else:
        sales_d = db.query(Department).filter(Department.code == "SALES").first()
        creator_dept_id = sales_d.id if sales_d else 1

    project = Project(
        project_code=code,
        name=payload.name.strip(),
        client_name=payload.client_name.strip(),
        description=payload.description,
        category=payload.category.strip(),
        created_by_id=current_user.id,
        creator_department_id=creator_dept_id,
        start_date=payload.start_date,
        expected_completion_date=payload.expected_completion_date,
        priority=payload.priority,
        status=payload.status,
        completion_percentage=0.0,
        overall_timeline_notes=payload.overall_timeline_notes,
    )
    db.add(project)
    db.flush()

    # Ensure creator's department is formally involved (for Dept Admin) + any selected departments
    dept_inputs = {d.department_id: d for d in payload.departments}
    if current_user.department_id and current_user.department_id not in dept_inputs:
        dept_inputs[current_user.department_id] = ProjectDepartmentInput(
            department_id=current_user.department_id,
            dept_admin_id=current_user.id,
            start_date=payload.start_date,
            end_date=payload.expected_completion_date,
        )

    involved_admin_ids = set()
    dept_name_by_id = {}
    for did, dinp in dept_inputs.items():
        dept = db.query(Department).filter(Department.id == did).first()
        if not dept:
            continue
        dept_name_by_id[did] = dept.name
        admin_uid = dinp.dept_admin_id or _find_primary_dept_admin_id(db, did)
        db.add(
            ProjectDepartment(
                project_id=project.id,
                department_id=did,
                dept_admin_id=admin_uid,
                dept_status="Active",
                start_date=dinp.start_date or payload.start_date,
                end_date=dinp.end_date or payload.expected_completion_date,
                added_by_id=current_user.id,
            )
        )
        if admin_uid:
            involved_admin_ids.add(admin_uid)

    # Assign creator and selected employees
    assigned_member_ids = set()
    for m in payload.members:
        u = db.query(User).filter(User.id == m.user_id, User.is_active == True).first()
        if not u:
            continue
        if u.department_id and u.department_id not in dept_name_by_id:
            # Auto-ignore or require department? Only assign if user belongs to involved dept
            continue
        db.add(
            ProjectMember(
                project_id=project.id,
                user_id=u.id,
                project_role=m.project_role,
                can_upload_docs=m.can_upload_docs,
                can_view_confidential=m.can_view_confidential,
                assigned_by_id=current_user.id,
            )
        )
        assigned_member_ids.add(u.id)

    # Initial timelines & milestones if supplied
    for tl in payload.timelines:
        if tl.department_id in dept_name_by_id:
            days = max(1, (tl.end_date - tl.start_date).days + 1)
            db.add(
                ProjectTimeline(
                    project_id=project.id,
                    department_id=tl.department_id,
                    phase_name=tl.phase_name.strip(),
                    start_date=tl.start_date,
                    end_date=tl.end_date,
                    planned_days=days,
                    status=tl.status,
                    created_by_id=current_user.id,
                )
            )

    for ms in payload.milestones:
        if ms.department_id in dept_name_by_id:
            db.add(
                ProjectMilestone(
                    project_id=project.id,
                    department_id=ms.department_id,
                    title=ms.title.strip(),
                    description=ms.description,
                    due_date=ms.due_date,
                    status="Pending",
                    created_by_id=current_user.id,
                )
            )

    creator_dept = db.query(Department).filter(Department.id == current_user.department_id).first()
    creator_dept_name = creator_dept.name if creator_dept else ""
    assigned_depts_str = ", ".join(dept_name_by_id.values())

    # Automatically generate 6 empty Sales document cards and 5 empty Design document cards
    ensure_project_document_cards(db, project, current_user.id)

    # Notify every involved Department Admin and assigned Employee with full project details
    all_notify_targets = (involved_admin_ids | assigned_member_ids) - {current_user.id}
    for uid in all_notify_targets:
        target_user = db.query(User).options(joinedload(User.department)).filter(User.id == uid).first()
        target_dept_name = target_user.department.name if target_user and target_user.department else "Assigned"
        create_notification(
            db=db,
            user_id=uid,
            project_id=project.id,
            event_type="PROJECT_CREATED",
            title=f"New Project Created: {project.project_code}",
            message=(
                f"Project ID: {project.project_code} | Project: {project.name} | "
                f"Customer: {project.client_name} | Created By: {current_user.full_name} ({creator_dept_name}) | "
                f"Created: {date.today()} | Start: {project.start_date} | Target: {project.expected_completion_date} | "
                f"Assigned Departments: {assigned_depts_str} | Your Department: {target_dept_name}"
            ),
            entity_type="project",
            entity_id=project.id,
        )

    # Notify ALL other Department Managers so they can review & decide whether to join
    all_dept_admins = (
        db.query(User)
        .join(Role, User.role_id == Role.id)
        .options(joinedload(User.department))
        .filter(Role.name == "department_admin", User.is_active == True)
        .all()
    )
    notified_other_mgrs = 0
    for mgr in all_dept_admins:
        if mgr.id == current_user.id or mgr.id in all_notify_targets:
            continue
        mgr_dept = mgr.department.name if mgr.department else "Department"
        create_notification(
            db=db,
            user_id=mgr.id,
            project_id=project.id,
            event_type="PROJECT_CREATED_OPPORTUNITY",
            title=f"New Project Notification: {project.project_code} — {project.name}",
            message=(
                f"Project ID: {project.project_code} | Project: {project.name} | "
                f"Customer: {project.client_name} | Created By: {current_user.full_name} ({creator_dept_name}) | "
                f"Created: {date.today()} | Start: {project.start_date} | Target: {project.expected_completion_date} | "
                f"Currently Assigned Departments: {assigned_depts_str}. "
                f"Review invitation to add {mgr_dept} if participation is required."
            ),
            entity_type="project_invitation",
            entity_id=project.id,
        )
        notified_other_mgrs += 1

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project.id,
        department_id=current_user.department_id,
        action="PROJECT_CREATED",
        entity_type="project",
        entity_id=project.id,
        details=f"{current_user.full_name} ({creator_dept_name}) created {project.project_code}: {project.name} involving {assigned_depts_str}.",
    )
    if notified_other_mgrs > 0:
        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=project.id,
            department_id=current_user.department_id,
            action="PROJECT_MANAGERS_NOTIFIED",
            entity_type="project",
            entity_id=project.id,
            details=f"Project creation notification dispatched to {notified_other_mgrs} other Department Manager(s).",
        )
    db.commit()
    return serialize_project(db, _load_project(db, project.id))


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    payload: ProjectDeleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete a project after explicit name confirmation while preserving audit & historical records."""
    project = assert_project_creator(db, current_user, project_id)
    if payload.confirm_project_name.strip() != project.name.strip():
        raise HTTPException(
            status_code=400,
            detail=f"Confirmation failed. Type the exact project name '{project.name}' to delete.",
        )

    project.is_deleted = True
    project.deleted_at = datetime.now(timezone.utc)
    project.deleted_by_id = current_user.id
    project.deletion_reason = payload.reason.strip() if payload.reason and payload.reason.strip() else "Deleted by manager"

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project.id,
        department_id=current_user.department_id,
        action="PROJECT_DELETED",
        entity_type="project",
        entity_id=project.id,
        details=f"{current_user.full_name} deleted project '{project.name}' ({project.project_code}). Reason: {project.deletion_reason}",
    )
    db.commit()
    return {"status": "deleted", "project_id": project.id, "project_code": project.project_code}


@router.patch("/{project_id}/departments/{department_id}", response_model=ProjectOut)
def update_project_department(
    project_id: int,
    department_id: int,
    payload: ProjectDepartmentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_involved_dept_admin(db, current_user, project_id)
    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == department_id)
        .first()
    )
    if not pd:
        raise HTTPException(status_code=404, detail="Department is not assigned to this project.")

    if payload.dept_admin_id is not None:
        pd.dept_admin_id = payload.dept_admin_id or None
    if payload.dept_status is not None:
        pd.dept_status = payload.dept_status
    if payload.start_date is not None:
        pd.start_date = payload.start_date
    if payload.end_date is not None:
        pd.end_date = payload.end_date

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=department_id,
        action="DEPARTMENT_UPDATED_ON_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} updated department settings on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.delete("/{project_id}/departments/{department_id}", response_model=ProjectOut)
def remove_department_from_project(
    project_id: int,
    department_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a department & its members from active project access while preserving all historical records."""
    project = assert_project_creator(db, current_user, project_id)
    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == department_id)
        .first()
    )
    if not pd:
        raise HTTPException(status_code=404, detail="Department is not assigned to this project.")

    dept = db.query(Department).filter(Department.id == department_id).first()
    dept_name = dept.name if dept else f"Department #{department_id}"

    # Remove department membership & revoke active project access for its users
    dept_user_ids = [u[0] for u in db.query(User.id).filter(User.department_id == department_id).all()]
    if dept_user_ids:
        db.query(ProjectMember).filter(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id.in_(dept_user_ids),
        ).delete(synchronize_session=False)
    db.delete(pd)

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=department_id,
        action="DEPARTMENT_REMOVED_FROM_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} removed {dept_name} from {project.project_code}. Historical records preserved.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.delete("/{project_id}/members/{user_id}", response_model=ProjectOut)
def remove_project_member(
    project_id: int,
    user_id: int,
    reason: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove an engineer/member from project participation while preserving historical records."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    if not pm:
        raise HTTPException(status_code=404, detail="Project member not found.")
    target = db.query(User).filter(User.id == user_id).first()
    if current_user.role.name == "department_admin" and target and target.department_id != current_user.department_id:
        raise HTTPException(
            status_code=403,
            detail="Department Managers can only remove engineers belonging to their own department.",
        )
    db.delete(pm)
    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=target.department_id if target else current_user.department_id,
            action_type="Removed",
            engineer_id=user_id,
            changed_by_id=current_user.id,
            reason=reason.strip() if reason else None,
        )
    )
    if target:
        create_notification(
            db=db,
            user_id=target.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Removed from {project.project_code}",
            message=f"Your active assignment on '{project.name}' ({project.project_code}) was removed by {current_user.full_name}.",
            entity_type="project",
            entity_id=project_id,
        )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=target.department_id if target else current_user.department_id,
        action="MEMBER_REMOVED_FROM_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} removed {target.full_name if target else user_id} from {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    return serialize_project(db, _load_project(db, project_id))


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_project_creator(db, current_user, project_id)

    if payload.project_code is not None:
        new_code = payload.project_code.strip().upper()
        if new_code != project.project_code:
            if db.query(Project).filter(Project.project_code == new_code, Project.id != project.id).first():
                raise HTTPException(status_code=400, detail=f"Project code '{new_code}' is already in use.")
            project.project_code = new_code
    if payload.name is not None:
        project.name = payload.name.strip()
    if payload.client_name is not None:
        project.client_name = payload.client_name.strip()
    if payload.description is not None:
        project.description = payload.description
    if payload.category is not None:
        project.category = payload.category.strip()
    if payload.start_date is not None:
        project.start_date = payload.start_date
    if payload.expected_completion_date is not None:
        project.expected_completion_date = payload.expected_completion_date
    if project.expected_completion_date < project.start_date:
        raise HTTPException(status_code=400, detail="Expected completion date cannot precede start date.")
    if payload.priority is not None:
        if payload.priority not in VALID_PRIORITIES:
            raise HTTPException(status_code=400, detail="Invalid priority.")
        project.priority = payload.priority
    if payload.status is not None:
        if payload.status not in VALID_PROJECT_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid status.")
        project.status = payload.status
    if payload.overall_timeline_notes is not None:
        project.overall_timeline_notes = payload.overall_timeline_notes

    recalculate_project_completion(db, project.id)
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project.id,
        department_id=current_user.department_id,
        action="PROJECT_UPDATED",
        entity_type="project",
        entity_id=project.id,
        details=f"{current_user.full_name} updated {project.project_code} (status: {project.status}).",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project.id))


@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    payload: ProjectDeleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete a project after explicit name confirmation while preserving audit & historical records."""
    project = assert_project_creator(db, current_user, project_id)
    if payload.confirm_project_name.strip() != project.name.strip():
        raise HTTPException(
            status_code=400,
            detail=f"Confirmation failed. Type the exact project name '{project.name}' to delete.",
        )

    project.is_deleted = True
    project.deleted_at = datetime.now(timezone.utc)
    project.deleted_by_id = current_user.id
    project.deletion_reason = payload.reason.strip() if payload.reason and payload.reason.strip() else "Deleted by manager"

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project.id,
        department_id=current_user.department_id,
        action="PROJECT_DELETED",
        entity_type="project",
        entity_id=project.id,
        details=f"{current_user.full_name} deleted project '{project.name}' ({project.project_code}). Reason: {project.deletion_reason}",
    )
    db.commit()
    return {"status": "deleted", "project_id": project.id, "project_code": project.project_code}


@router.patch("/{project_id}/departments/{department_id}", response_model=ProjectOut)
def update_project_department(
    project_id: int,
    department_id: int,
    payload: ProjectDepartmentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_involved_dept_admin(db, current_user, project_id)
    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == department_id)
        .first()
    )
    if not pd:
        raise HTTPException(status_code=404, detail="Department is not assigned to this project.")

    if payload.dept_admin_id is not None:
        pd.dept_admin_id = payload.dept_admin_id or None
    if payload.dept_status is not None:
        pd.dept_status = payload.dept_status
    if payload.start_date is not None:
        pd.start_date = payload.start_date
    if payload.end_date is not None:
        pd.end_date = payload.end_date

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=department_id,
        action="DEPARTMENT_UPDATED_ON_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} updated department settings on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.delete("/{project_id}/departments/{department_id}", response_model=ProjectOut)
def remove_department_from_project(
    project_id: int,
    department_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a department & its members from active project access while preserving all historical records."""
    project = assert_project_creator(db, current_user, project_id)
    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == department_id)
        .first()
    )
    if not pd:
        raise HTTPException(status_code=404, detail="Department is not assigned to this project.")

    dept = db.query(Department).filter(Department.id == department_id).first()
    dept_name = dept.name if dept else f"Department #{department_id}"

    # Remove department membership & revoke active project access for its users
    dept_user_ids = [u[0] for u in db.query(User.id).filter(User.department_id == department_id).all()]
    if dept_user_ids:
        db.query(ProjectMember).filter(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id.in_(dept_user_ids),
        ).delete(synchronize_session=False)
    db.delete(pd)

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=department_id,
        action="DEPARTMENT_REMOVED_FROM_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} removed {dept_name} from {project.project_code}. Historical records preserved.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.delete("/{project_id}/members/{user_id}", response_model=ProjectOut)
def remove_project_member(
    project_id: int,
    user_id: int,
    reason: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove an engineer/member from project participation while preserving historical records."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == user_id)
        .first()
    )
    if not pm:
        raise HTTPException(status_code=404, detail="Project member not found.")
    target = db.query(User).filter(User.id == user_id).first()
    if current_user.role.name == "department_admin" and target and target.department_id != current_user.department_id:
        raise HTTPException(
            status_code=403,
            detail="Department Managers can only remove engineers belonging to their own department.",
        )
    db.delete(pm)
    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=target.department_id if target else current_user.department_id,
            action_type="Removed",
            engineer_id=user_id,
            changed_by_id=current_user.id,
            reason=reason.strip() if reason else None,
        )
    )
    if target:
        create_notification(
            db=db,
            user_id=target.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Removed from {project.project_code}",
            message=f"Your active assignment on '{project.name}' ({project.project_code}) was removed by {current_user.full_name}.",
            entity_type="project",
            entity_id=project_id,
        )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=target.department_id if target else current_user.department_id,
        action="MEMBER_REMOVED_FROM_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} removed {target.full_name if target else user_id} from {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{project_id}/departments", response_model=ProjectOut)
def add_department_to_project(
    project_id: int,
    payload: ProjectDepartmentInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_project_creator(db, current_user, project_id)
    dept = db.query(Department).filter(Department.id == payload.department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")

    existing = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == dept.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail=f"{dept.name} is already assigned to this project.")

    admin_uid = payload.dept_admin_id or _find_primary_dept_admin_id(db, dept.id)
    db.add(
        ProjectDepartment(
            project_id=project_id,
            department_id=dept.id,
            dept_admin_id=admin_uid,
            dept_status="Active",
            start_date=payload.start_date or project.start_date,
            end_date=payload.end_date or project.expected_completion_date,
            added_by_id=current_user.id,
        )
    )

    if admin_uid:
        create_notification(
            db=db,
            user_id=admin_uid,
            project_id=project_id,
            event_type="DEPARTMENT_ASSIGNED",
            title=f"Department Assigned: {project.project_code}",
            message=f"{dept.name} has been added to project '{project.name}' ({project.project_code}) by {current_user.full_name}.",
            entity_type="project",
            entity_id=project_id,
        )

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=dept.id,
        action="DEPARTMENT_ADDED_TO_PROJECT",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} added {dept.name} department to {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{project_id}/members", response_model=ProjectOut)
def assign_project_member(
    project_id: int,
    payload: ProjectMemberInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_involved_dept_admin(db, current_user, project_id)
    target = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="Employee not found or inactive.")
    if current_user.role.name == "department_admin" and target.department_id != current_user.department_id:
        raise HTTPException(
            status_code=403,
            detail="Department Managers can only assign engineers from their own department.",
        )

    if target.department_id:
        pd = (
            db.query(ProjectDepartment)
            .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == target.department_id)
            .first()
        )
        if not pd:
            raise HTTPException(
                status_code=400,
                detail=f"{target.full_name}'s department ({target.department.name if target.department else ''}) must be added to this project first.",
            )

    existing = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == target.id)
        .first()
    )
    if existing:
        existing.project_role = payload.project_role
        existing.can_upload_docs = payload.can_upload_docs
        existing.can_view_confidential = payload.can_view_confidential
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=target.id,
                project_role=payload.project_role,
                can_upload_docs=payload.can_upload_docs,
                can_view_confidential=payload.can_view_confidential,
                assigned_by_id=current_user.id,
            )
        )
        db.add(
            ProjectAssignmentHistory(
                project_id=project_id,
                department_id=target.department_id,
                action_type="Added",
                engineer_id=target.id,
                changed_by_id=current_user.id,
                reason=f"Assigned as {payload.project_role}",
            )
        )
        create_notification(
            db=db,
            user_id=target.id,
            project_id=project_id,
            event_type="EMPLOYEE_ASSIGNED",
            title=f"Assigned to {project.project_code}",
            message=f"You have been assigned to '{project.name}' ({project.project_code}) as {payload.project_role}.",
            entity_type="project",
            entity_id=project_id,
        )

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=target.department_id,
        action="PROJECT_MEMBER_ASSIGNED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} assigned {target.full_name} ({payload.project_role}) to {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


class BatchProjectMembersRequest(BaseModel):
    user_ids: List[int] = []
    project_role: str = "Team Member"
    can_upload_docs: bool = True
    can_view_confidential: bool = False
    reason: Optional[str] = None


@router.post("/{project_id}/members/batch", response_model=ProjectOut)
def assign_project_members_batch(
    project_id: int,
    payload: BatchProjectMembersRequest,
    current_user: User = Depends(require_roles("department_admin")),
    db: Session = Depends(get_db),
):
    """Add multiple engineers from the manager's own department to an ongoing project in one operation."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if not current_user.department_id:
        raise HTTPException(status_code=403, detail="Manager must belong to a department.")
    if not payload.user_ids:
        raise HTTPException(status_code=400, detail="Select at least one engineer to add.")

    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == current_user.department_id)
        .first()
    )
    if not pd:
        raise HTTPException(status_code=400, detail="Your department is not active in this project.")

    unique_ids = list(dict.fromkeys(payload.user_ids))
    added_names: List[str] = []
    for uid_val in unique_ids:
        target = (
            db.query(User)
            .filter(User.id == uid_val, User.is_active == True, User.is_deleted == False)
            .first()
        )
        if not target:
            raise HTTPException(status_code=404, detail=f"Engineer #{uid_val} not found or inactive.")
        if target.department_id != current_user.department_id:
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only assign engineers belonging to their own department.",
            )
        existing = (
            db.query(ProjectMember)
            .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == target.id)
            .first()
        )
        if not existing:
            db.add(
                ProjectMember(
                    project_id=project_id,
                    user_id=target.id,
                    project_role=payload.project_role,
                    can_upload_docs=payload.can_upload_docs,
                    can_view_confidential=payload.can_view_confidential,
                    assigned_by_id=current_user.id,
                )
            )
            db.add(
                ProjectAssignmentHistory(
                    project_id=project_id,
                    department_id=current_user.department_id,
                    action_type="Added",
                    engineer_id=target.id,
                    changed_by_id=current_user.id,
                    reason=payload.reason.strip() if payload.reason else f"Assigned as {payload.project_role}",
                )
            )
            create_notification(
                db=db,
                user_id=target.id,
                project_id=project_id,
                event_type="EMPLOYEE_ASSIGNED",
                title=f"Assigned to {project.project_code}",
                message=f"You have been assigned to '{project.name}' ({project.project_code}) as {payload.project_role}.",
                entity_type="project",
                entity_id=project_id,
            )
            added_names.append(target.full_name)

    if added_names:
        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=project_id,
            department_id=current_user.department_id,
            action="PROJECT_MEMBER_ASSIGNED",
            entity_type="project",
            entity_id=project_id,
            details=f"{current_user.full_name} added {', '.join(added_names)} to {project.project_code}.",
        )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/{project_id}/timelines", response_model=List[ProjectTimelineOut])
def list_project_timelines(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectTimeline)
        .options(joinedload(ProjectTimeline.department), joinedload(ProjectTimeline.created_by))
        .filter(ProjectTimeline.project_id == project_id)
        .order_by(ProjectTimeline.start_date.asc(), ProjectTimeline.id.asc())
        .all()
    )
    return [
        ProjectTimelineOut(
            id=r.id,
            project_id=r.project_id,
            department_id=r.department_id,
            department_code=r.department.code if r.department else "",
            department_name=r.department.name if r.department else "",
            phase_name=r.phase_name,
            start_date=r.start_date,
            end_date=r.end_date,
            planned_days=r.planned_days,
            status=r.status,
            created_by_name=r.created_by.full_name if r.created_by else "",
        )
        for r in rows
    ]


@router.post("/{project_id}/timelines", response_model=ProjectTimelineOut, status_code=status.HTTP_201_CREATED)
def create_project_timeline(
    project_id: int,
    payload: ProjectTimelineInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="Phase end date cannot precede start date.")
    dept = db.query(Department).filter(Department.id == payload.department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")

    days = max(1, (payload.end_date - payload.start_date).days + 1)
    tl = ProjectTimeline(
        project_id=project_id,
        department_id=dept.id,
        phase_name=payload.phase_name.strip(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        planned_days=days,
        status=payload.status,
        created_by_id=current_user.id,
    )
    db.add(tl)
    db.flush()

    notify_users(
        db=db,
        user_ids=[m.user_id for m in project.members],
        event_type="TIMELINE_UPDATED",
        title=f"Timeline Updated: {project.project_code}",
        message=f"{current_user.full_name} added {dept.name} timeline phase '{tl.phase_name}' ({tl.start_date} – {tl.end_date}).",
        exclude_user_id=current_user.id,
        project_id=project_id,
        entity_type="timeline",
        entity_id=tl.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=dept.id,
        action="TIMELINE_PHASE_CREATED",
        entity_type="timeline",
        entity_id=tl.id,
        details=f"Added {dept.name} timeline '{tl.phase_name}' ({tl.planned_days} days).",
    )
    db.commit()
    return ProjectTimelineOut(
        id=tl.id,
        project_id=tl.project_id,
        department_id=tl.department_id,
        department_code=dept.code,
        department_name=dept.name,
        phase_name=tl.phase_name,
        start_date=tl.start_date,
        end_date=tl.end_date,
        planned_days=tl.planned_days,
        status=tl.status,
        created_by_name=current_user.full_name,
    )


@router.patch("/{project_id}/timelines/{timeline_id}", response_model=ProjectTimelineOut)
def update_project_timeline(
    project_id: int,
    timeline_id: int,
    payload: ProjectTimelineInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_involved_dept_admin(db, current_user, project_id)
    tl = (
        db.query(ProjectTimeline)
        .options(joinedload(ProjectTimeline.department), joinedload(ProjectTimeline.created_by))
        .filter(ProjectTimeline.id == timeline_id, ProjectTimeline.project_id == project_id)
        .first()
    )
    if not tl:
        raise HTTPException(status_code=404, detail="Timeline phase not found.")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot precede start date.")

    tl.phase_name = payload.phase_name.strip()
    tl.start_date = payload.start_date
    tl.end_date = payload.end_date
    tl.planned_days = max(1, (payload.end_date - payload.start_date).days + 1)
    tl.status = payload.status
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=tl.department_id,
        action="TIMELINE_PHASE_UPDATED",
        entity_type="timeline",
        entity_id=tl.id,
        details=f"Updated timeline '{tl.phase_name}' ({tl.start_date} to {tl.end_date}, {tl.status}).",
    )
    db.commit()
    return ProjectTimelineOut(
        id=tl.id,
        project_id=tl.project_id,
        department_id=tl.department_id,
        department_code=tl.department.code if tl.department else "",
        department_name=tl.department.name if tl.department else "",
        phase_name=tl.phase_name,
        start_date=tl.start_date,
        end_date=tl.end_date,
        planned_days=tl.planned_days,
        status=tl.status,
        created_by_name=tl.created_by.full_name if tl.created_by else "",
    )


def _load_milestone(db: Session, project_id: int, milestone_id: int) -> ProjectMilestone:
    ms = (
        db.query(ProjectMilestone)
        .options(
            joinedload(ProjectMilestone.department),
            joinedload(ProjectMilestone.assigned_engineer),
            joinedload(ProjectMilestone.responsible_manager),
            joinedload(ProjectMilestone.last_updated_by),
            joinedload(ProjectMilestone.attachments).joinedload(MilestoneAttachment.uploaded_by),
            joinedload(ProjectMilestone.history).joinedload(MilestoneHistory.changed_by),
        )
        .filter(ProjectMilestone.id == milestone_id, ProjectMilestone.project_id == project_id)
        .first()
    )
    if not ms:
        raise HTTPException(status_code=404, detail="Milestone not found.")
    return ms


@router.get("/{project_id}/milestones", response_model=List[ProjectMilestoneOut])
def list_project_milestones(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectMilestone)
        .options(
            joinedload(ProjectMilestone.department),
            joinedload(ProjectMilestone.assigned_engineer),
            joinedload(ProjectMilestone.responsible_manager),
            joinedload(ProjectMilestone.last_updated_by),
            joinedload(ProjectMilestone.attachments).joinedload(MilestoneAttachment.uploaded_by),
            joinedload(ProjectMilestone.history).joinedload(MilestoneHistory.changed_by),
        )
        .filter(ProjectMilestone.project_id == project_id)
        .order_by(ProjectMilestone.due_date.asc(), ProjectMilestone.id.asc())
        .all()
    )
    role_name = current_user.role.name if current_user.role else ""
    visible = []
    for m in rows:
        if m.is_project_timeline or m.milestone_type == "IPDS":
            visible.append(m)
        elif role_name == "super_admin":
            visible.append(m)
        elif current_user.department_id == m.department_id:
            visible.append(m)
    return [_serialize_milestone(m) for m in visible]


@router.post("/{project_id}/milestones", response_model=ProjectMilestoneOut, status_code=status.HTTP_201_CREATED)
def create_project_milestone(
    project_id: int,
    payload: ProjectMilestoneInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_involved_dept_admin(db, current_user, project_id)
    role_name = current_user.role.name if current_user.role else ""
    if role_name == "department_admin" and payload.department_id != current_user.department_id:
        raise HTTPException(
            status_code=403,
            detail="Department Managers can only create milestones for their own department.",
        )
    dept = db.query(Department).filter(Department.id == payload.department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    include_in_timeline = bool(payload.is_project_timeline) and (project.created_by_id == current_user.id)
    ms = ProjectMilestone(
        project_id=project_id,
        department_id=dept.id,
        title=payload.title.strip(),
        description=payload.description,
        due_date=payload.due_date,
        is_project_timeline=include_in_timeline,
        status="Pending",
        created_by_id=current_user.id,
    )
    db.add(ms)
    db.flush()
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=dept.id,
        action="MILESTONE_CREATED",
        entity_type="milestone",
        entity_id=ms.id,
        details=f"Added {dept.name} milestone '{ms.title}' (due {ms.due_date}).",
    )
    db.commit()
    return _serialize_milestone(_load_milestone(db, project_id, ms.id))


@router.post("/{project_id}/milestones/{milestone_id}/promote-timeline", response_model=ProjectMilestoneOut)
def toggle_milestone_project_timeline(
    project_id: int,
    milestone_id: int,
    include: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly include or exclude a milestone in the project-wide timeline (Project Creator only)."""
    assert_project_creator(db, current_user, project_id)
    ms = _load_milestone(db, project_id, milestone_id)
    ms.is_project_timeline = include
    db.commit()
    return _serialize_milestone(_load_milestone(db, project_id, milestone_id))


@router.patch("/{project_id}/milestones/{milestone_id}", response_model=ProjectMilestoneOut)
def update_project_milestone(
    project_id: int,
    milestone_id: int,
    payload: MilestoneUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    ms = _load_milestone(db, project_id, milestone_id)
    role_name = current_user.role.name if current_user.role else ""
    if role_name == "super_admin" or current_user.department_id != ms.department_id:
        raise HTTPException(
            status_code=403,
            detail="Only members of the owning department can update this milestone.",
        )
    is_admin = role_name == "department_admin"
    if (payload.weight is not None or payload.responsible_manager_id is not None) and not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Only Department Managers can configure milestone weights or responsible managers.",
        )

    prev_status = ms.status
    prev_progress = ms.progress_percent
    prev_due = ms.due_date

    if payload.title is not None and is_admin:
        ms.title = payload.title.strip()
    if payload.is_project_timeline is not None:
        proj = db.query(Project).filter(Project.id == project_id).first()
        if proj and proj.created_by_id == current_user.id:
            ms.is_project_timeline = payload.is_project_timeline
    if payload.assigned_engineer_id is not None:
        ms.assigned_engineer_id = payload.assigned_engineer_id or None
    if payload.responsible_manager_id is not None and is_admin:
        ms.responsible_manager_id = payload.responsible_manager_id or None
    if payload.weight is not None and is_admin:
        ms.weight = payload.weight
    if payload.priority is not None:
        ms.priority = payload.priority
    if payload.start_date is not None:
        ms.start_date = payload.start_date
    if payload.due_date is not None:
        ms.due_date = payload.due_date
    if payload.actual_start_date is not None:
        ms.actual_start_date = payload.actual_start_date
    if payload.current_work_description is not None:
        ms.current_work_description = payload.current_work_description.strip() or None
    if payload.latest_progress_update is not None:
        ms.latest_progress_update = payload.latest_progress_update.strip() or None
    elif payload.comment and payload.comment.strip():
        ms.latest_progress_update = payload.comment.strip()
    if payload.dependencies is not None:
        ms.dependencies = payload.dependencies.strip() or None
    if payload.blocker_description is not None:
        ms.blocker_description = payload.blocker_description.strip() or None
    if payload.pending_inputs is not None:
        ms.pending_inputs = payload.pending_inputs.strip() or None

    if payload.progress_percent is not None:
        ms.progress_percent = payload.progress_percent
    if payload.status is not None:
        ms.status = payload.status
        if payload.status == "In Progress" and not ms.actual_start_date:
            ms.actual_start_date = date.today()
        elif payload.status in ("Completed", "Approved"):
            ms.progress_percent = 100
            ms.completed_date = ms.completed_date or date.today()
            ms.completed_at = ms.completed_at or datetime.now(timezone.utc)
        elif payload.status == "Not Started":
            ms.progress_percent = 0

    ms.last_updated_by_id = current_user.id

    clean_comment = (payload.comment or payload.latest_progress_update or "").strip() or None
    if ms.status != prev_status or ms.progress_percent != prev_progress or ms.due_date != prev_due or clean_comment:
        db.add(
            MilestoneHistory(
                milestone_id=ms.id,
                changed_by_id=current_user.id,
                previous_status=prev_status,
                new_status=ms.status,
                previous_progress=prev_progress,
                new_progress=ms.progress_percent,
                previous_expected_date=prev_due,
                new_expected_date=ms.due_date,
                comment=clean_comment or f"Updated {ms.title} -> {ms.status} ({ms.progress_percent}%)",
            )
        )
        action_name = "IPDS_UPDATED" if ms.milestone_type == "IPDS" else "MILESTONE_UPDATED"
        if ms.milestone_type == "IPDS" and ms.status in ("Completed", "Approved") and prev_status not in ("Completed", "Approved"):
            action_name = "IPDS_COMPLETED"
        elif ms.milestone_type == "IPDS" and ms.status == "In Progress" and prev_status == "Not Started":
            action_name = "IPDS_STARTED"

        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=project_id,
            department_id=ms.department_id,
            action=action_name,
            entity_type="milestone",
            entity_id=ms.id,
            details=f"{current_user.full_name} updated '{ms.title}' -> {ms.status} ({ms.progress_percent}%). {clean_comment or ''}".strip(),
        )
        notify_project_stakeholders(
            db=db,
            project_id=project_id,
            event_type="IPDS_MILESTONE_UPDATED" if ms.milestone_type == "IPDS" else "MILESTONE_UPDATED",
            title=f"{ms.title}: {ms.status} ({ms.progress_percent}%)",
            message=f"{current_user.full_name} updated '{ms.title}' -> {ms.status} ({ms.progress_percent}%). {clean_comment or ''}".strip(),
            exclude_user_id=current_user.id,
            entity_type="milestone",
            entity_id=ms.id,
        )

    recalculate_project_completion(db, project_id)
    db.commit()
    return _serialize_milestone(_load_milestone(db, project_id, milestone_id))


@router.post("/{project_id}/milestones/{milestone_id}/attachments", response_model=MilestoneAttachmentOut, status_code=status.HTTP_201_CREATED)
def upload_milestone_attachment(
    project_id: int,
    milestone_id: int,
    file: UploadFile = File(...),
    notes: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    ms = _load_milestone(db, project_id, milestone_id)
    if current_user.role.name == "super_admin" or current_user.department_id != ms.department_id:
        raise HTTPException(status_code=403, detail="Only owning department members can attach files to this milestone.")

    stored = storage_service.save_upload(file, f"projects/{project_id}/milestones/{milestone_id}")
    att = MilestoneAttachment(
        milestone_id=ms.id,
        uploaded_by_id=current_user.id,
        file_name=stored.original_filename,
        file_path=stored.storage_key,
        file_size=stored.file_size,
        mime_type=stored.mime_type,
        notes=notes.strip() if notes and notes.strip() else None,
    )
    db.add(att)
    db.flush()
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=ms.department_id,
        action="MILESTONE_ATTACHMENT_UPLOADED",
        entity_type="milestone",
        entity_id=ms.id,
        details=f"{current_user.full_name} attached '{stored.original_filename}' to '{ms.title}'.",
    )
    db.commit()
    return MilestoneAttachmentOut(
        id=att.id,
        file_name=att.file_name,
        file_size=att.file_size,
        notes=att.notes,
        uploaded_by_name=current_user.full_name,
        created_at=att.created_at,
    )


@router.get("/{project_id}/milestones/{milestone_id}/attachments/{attachment_id}/download")
def download_milestone_attachment(
    project_id: int,
    milestone_id: int,
    attachment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    att = (
        db.query(MilestoneAttachment)
        .join(ProjectMilestone, MilestoneAttachment.milestone_id == ProjectMilestone.id)
        .filter(
            MilestoneAttachment.id == attachment_id,
            MilestoneAttachment.milestone_id == milestone_id,
            ProjectMilestone.project_id == project_id,
        )
        .first()
    )
    if not att:
        raise HTTPException(status_code=404, detail="Milestone attachment not found.")
    file_path = storage_service.resolve_path(att.file_path)
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored attachment file not found.")
    return FileResponse(
        path=str(file_path),
        filename=att.file_name,
        media_type=att.mime_type or "application/octet-stream",
    )


@router.patch("/{project_id}/milestones/{milestone_id}/complete", response_model=ProjectMilestoneOut)
def complete_milestone(
    project_id: int,
    milestone_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_involved_dept_admin(db, current_user, project_id)
    ms = _load_milestone(db, project_id, milestone_id)
    prev_status = ms.status
    prev_progress = ms.progress_percent
    ms.status = "Completed"
    ms.progress_percent = 100
    ms.completed_date = date.today()
    ms.completed_at = datetime.now(timezone.utc)
    ms.last_updated_by_id = current_user.id
    db.add(
        MilestoneHistory(
            milestone_id=ms.id,
            changed_by_id=current_user.id,
            previous_status=prev_status,
            new_status="Completed",
            previous_progress=prev_progress,
            new_progress=100,
            previous_expected_date=ms.due_date,
            new_expected_date=ms.due_date,
            comment="Milestone marked completed by Department Manager.",
        )
    )
    recalculate_project_completion(db, project_id)
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=ms.department_id,
        action="IPDS_COMPLETED" if ms.milestone_type == "IPDS" else "MILESTONE_COMPLETED",
        entity_type="milestone",
        entity_id=ms.id,
        details=f"Milestone '{ms.title}' marked completed.",
    )
    db.commit()
    return _serialize_milestone(_load_milestone(db, project_id, milestone_id))


@router.get("/{project_id}/comments", response_model=List[CommentOut])
def list_project_comments(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    comments = (
        db.query(Comment)
        .options(joinedload(Comment.author).joinedload(User.role), joinedload(Comment.department))
        .filter(Comment.entity_type == "project", Comment.entity_id == project_id)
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


@router.post("/{project_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def post_project_comment(
    project_id: int,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    dept_id = payload.department_id or current_user.department_id
    c = Comment(
        entity_type="project",
        entity_id=project_id,
        project_id=project_id,
        department_id=dept_id,
        author_id=current_user.id,
        body=payload.body.strip(),
    )
    db.add(c)
    db.flush()
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=dept_id,
        action="PROJECT_COMMENT_POSTED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} posted a project message: {c.body[:100]}",
    )
    db.commit()
    dept = db.query(Department).filter(Department.id == dept_id).first() if dept_id else None
    return CommentOut(
        id=c.id,
        entity_type=c.entity_type,
        entity_id=c.entity_id,
        project_id=c.project_id,
        department_name=dept.name if dept else None,
        author_id=current_user.id,
        author_name=current_user.full_name,
        author_role=current_user.role.name if current_user.role else "",
        body=c.body,
        created_at=c.created_at,
    )


@router.get("/{project_id}/activity")
def get_project_activity(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    logs = (
        db.query(ActivityLog)
        .options(
            joinedload(ActivityLog.actor).joinedload(User.role),
            joinedload(ActivityLog.department),
        )
        .filter(
            ActivityLog.project_id == project_id,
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
            ]),
        )
        .order_by(ActivityLog.created_at.desc())
        .limit(80)
        .all()
    )
    return [
        {
            "id": l.id,
            "project_id": l.project_id,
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


@router.get("/{project_id}/invitation-preview")
def get_project_invitation_preview(
    project_id: int,
    current_user: User = Depends(require_roles("department_admin")),
    db: Session = Depends(get_db),
):
    """
    Allow a notified Department Manager to inspect high-level project header info
    before formally adding their department. Does NOT expose documents, activities, or comments.
    """
    project = _load_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    has_access = user_can_access_project(db, current_user, project_id)
    has_notif = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.project_id == project_id)
        .first()
        is not None
    )
    if not has_access and not has_notif:
        raise HTTPException(status_code=403, detail="No project invitation found for your account.")

    dept_employees = []
    if current_user.department_id:
        emps = (
            db.query(User)
            .join(Role, User.role_id == Role.id)
            .filter(
                User.department_id == current_user.department_id,
                User.is_active == True,
                Role.name == "employee",
            )
            .order_by(User.full_name.asc())
            .all()
        )
        dept_employees = [{"id": e.id, "full_name": e.full_name, "job_title": e.job_title} for e in emps]

    return {
        "project_id": project.id,
        "project_code": project.project_code,
        "name": project.name,
        "client_name": project.client_name,
        "description": project.description,
        "created_by_name": project.created_by.full_name if project.created_by else "",
        "creator_department_name": project.creator_department.name if project.creator_department else "",
        "created_at": project.created_at,
        "start_date": project.start_date,
        "expected_completion_date": project.expected_completion_date,
        "assigned_departments": [
            pd.department.name for pd in project.departments if pd.department
        ],
        "already_participating": any(
            pd.department_id == current_user.department_id for pd in project.departments
        ),
        "my_department_name": current_user.department.name if current_user.department else "",
        "my_department_employees": dept_employees,
    }


@router.post("/{project_id}/participate", response_model=ProjectOut)
def participate_in_project(
    project_id: int,
    payload: ProjectParticipateRequest,
    current_user: User = Depends(require_roles("department_admin")),
    db: Session = Depends(get_db),
):
    """
    Allow a notified Department Manager to formally add their department to a project
    and assign engineers from their own department.
    """
    if not current_user.department_id:
        raise HTTPException(status_code=400, detail="Your account is not linked to a department.")

    project = _load_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    has_access = user_can_access_project(db, current_user, project_id)
    has_notif = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.project_id == project_id)
        .first()
        is not None
    )
    if not has_access and not has_notif:
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to join this project.",
        )

    dept = db.query(Department).filter(Department.id == current_user.department_id).first()
    existing_pd = (
        db.query(ProjectDepartment)
        .filter(
            ProjectDepartment.project_id == project_id,
            ProjectDepartment.department_id == current_user.department_id,
        )
        .first()
    )
    if not existing_pd:
        db.add(
            ProjectDepartment(
                project_id=project_id,
                department_id=current_user.department_id,
                dept_admin_id=current_user.id,
                dept_status="Active",
                start_date=project.start_date,
                end_date=project.expected_completion_date,
                added_by_id=current_user.id,
            )
        )
        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=project_id,
            department_id=current_user.department_id,
            action="DEPARTMENT_PARTICIPATION_JOINED",
            entity_type="project",
            entity_id=project_id,
            details=f"{current_user.full_name} formally added {dept.name if dept else 'department'} to {project.project_code}.",
        )

    assigned_names = []
    for uid in set(payload.employee_ids):
        emp = (
            db.query(User)
            .filter(
                User.id == uid,
                User.department_id == current_user.department_id,
                User.is_active == True,
            )
            .first()
        )
        if not emp:
            raise HTTPException(
                status_code=400,
                detail=f"User #{uid} is not an active member of your department.",
            )
        exists_mem = (
            db.query(ProjectMember)
            .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == emp.id)
            .first()
        )
        if not exists_mem:
            db.add(
                ProjectMember(
                    project_id=project_id,
                    user_id=emp.id,
                    project_role=f"{dept.name if dept else ''} Engineer",
                    can_upload_docs=True,
                    assigned_by_id=current_user.id,
                )
            )
            assigned_names.append(emp.full_name)
            create_notification(
                db=db,
                user_id=emp.id,
                project_id=project_id,
                event_type="EMPLOYEE_ASSIGNED",
                title=f"Assigned to {project.project_code}",
                message=(
                    f"{current_user.full_name} ({dept.name if dept else ''}) assigned you to "
                    f"'{project.name}' ({project.project_code})."
                ),
                entity_type="project",
                entity_id=project_id,
            )

    if assigned_names:
        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=project_id,
            department_id=current_user.department_id,
            action="PROJECT_MEMBER_ASSIGNED",
            entity_type="project",
            entity_id=project_id,
            details=f"{current_user.full_name} assigned {', '.join(assigned_names)} to {project.project_code}.",
        )

    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{project_id}/sales-handover", response_model=ProjectOut)
def complete_sales_and_handover_to_design(
    project_id: int,
    payload: SalesHandoverRequest,
    current_user: User = Depends(require_roles("department_admin")),
    db: Session = Depends(get_db),
):
    """
    Complete Sales department stage, create/update explicit IPDS milestone,
    and trigger Sales-to-Design handover notifications without closing the project.
    """
    assert_project_access(db, current_user, project_id)
    if not current_user.department or current_user.department.code != "SALES":
        raise HTTPException(
            status_code=403,
            detail="Only the Sales Department Manager can confirm Sales completion and initiate IPDS handover.",
        )

    project = _load_project(db, project_id)
    sales_dept = db.query(Department).filter(Department.code == "SALES").first()
    design_dept = db.query(Department).filter(Department.code == "DESIGN").first()

    sales_pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == sales_dept.id)
        .first()
    )
    if not sales_pd:
        raise HTTPException(status_code=400, detail="Sales department is not assigned to this project.")

    # Verify all 6 Sales document cards have either a file OR an explanatory comment / non-empty status
    sales_docs = (
        db.query(Document)
        .options(joinedload(Document.revisions))
        .filter(Document.project_id == project_id, Document.department_id == sales_dept.id)
        .all()
    )
    required_categories = {c[2] for c in SALES_DEFAULT_CARDS}
    for doc in sales_docs:
        if doc.category not in required_categories:
            continue
        has_file = len(doc.revisions) > 0
        has_comment = (
            db.query(Comment)
            .filter(Comment.entity_type == "document", Comment.entity_id == doc.id)
            .count()
            > 0
        )
        if not has_file and doc.status == "Not Started":
            raise HTTPException(
                status_code=400,
                detail=f"Sales deliverable '{doc.title}' is still 'Not Started'. Upload a file or set its status (e.g., Not Available / Pending / Delayed) with an explanatory comment before handover.",
            )
        if not has_file and doc.status in ("Not Available", "Pending", "Delayed") and not has_comment:
            raise HTTPException(
                status_code=400,
                detail=f"Sales deliverable '{doc.title}' is marked '{doc.status}' without an explanatory comment.",
            )

    now = datetime.now(timezone.utc)
    today = date.today()
    sales_pd.dept_status = "Completed"
    sales_pd.completed_at = now
    sales_pd.completed_by_id = current_user.id
    sales_pd.handover_notes = payload.handover_comment.strip()

    # Ensure Design's IPDS milestone exists (Not Started) — Sales completion NEVER auto-starts or completes IPDS!
    ipds_ms = (
        db.query(ProjectMilestone)
        .filter(ProjectMilestone.project_id == project_id, ProjectMilestone.milestone_type == "IPDS")
        .first()
    )
    if not ipds_ms and design_dept:
        ipds_ms = ProjectMilestone(
            project_id=project_id,
            department_id=design_dept.id,
            title="IPDS — Initial Project Design Specification",
            milestone_type="IPDS",
            preceding_department="Sales",
            description="Review Sales handover documents & customer inputs, complete IPDS kick-off before detailed Design engineering.",
            start_date=project.start_date,
            due_date=project.expected_completion_date,
            status="Not Started",
            progress_percent=0,
            weight=1.0,
            priority=project.priority or "Medium",
            created_by_id=current_user.id,
        )
        db.add(ipds_ms)
        db.flush()

    # Update Design stage status to Pending Handover if not started yet
    design_pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == design_dept.id)
        .first()
        if design_dept
        else None
    )
    if design_pd and design_pd.dept_status in ("Planning", "Not Assigned"):
        design_pd.dept_status = "Pending Handover"

    # Notify Design Manager, all other participating managers, and assigned project members
    notify_targets = set()
    if design_dept:
        design_admin_id = (design_pd.dept_admin_id if design_pd else None) or _find_primary_dept_admin_id(db, design_dept.id)
        if design_admin_id:
            notify_targets.add(design_admin_id)
    for pd in project.departments:
        if pd.dept_admin_id:
            notify_targets.add(pd.dept_admin_id)
    for pm in project.members:
        notify_targets.add(pm.user_id)

    notify_users(
        db=db,
        user_ids=notify_targets,
        event_type="SALES_HANDOVER_IPDS",
        title=f"Sales Handover to Design: {project.project_code}",
        message=(
            f"{current_user.full_name} confirmed Sales completion for '{project.name}' ({project.project_code}) "
            f"and handed over to Design to initiate IPDS. Handover notes: {payload.handover_comment.strip()}"
        ),
        exclude_user_id=current_user.id,
        project_id=project_id,
        entity_type="milestone",
        entity_id=ipds_ms.id if ipds_ms else project_id,
    )

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=sales_dept.id,
        action="SALES_COMPLETION_CONFIRMED",
        entity_type="project",
        entity_id=project_id,
        details=f"Sales stage marked Completed by {current_user.full_name}. Handover notes: {payload.handover_comment.strip()}",
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=design_dept.id if design_dept else sales_dept.id,
        action="SALES_TO_DESIGN_HANDOVER",
        entity_type="project",
        entity_id=project_id,
        details="Sales handed project over to Design. Awaiting Design Manager acknowledgement to initiate IPDS.",
    )
    recalculate_project_completion(db, project_id)
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{project_id}/design-acknowledge-handover", response_model=ProjectOut)
def acknowledge_design_handover(
    project_id: int,
    current_user: User = Depends(require_roles("department_admin")),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    if not current_user.department or current_user.department.code != "DESIGN":
        raise HTTPException(status_code=403, detail="Only the Design Manager can acknowledge Design handover.")

    project = _load_project(db, project_id)
    design_pd = (
        db.query(ProjectDepartment)
        .filter(
            ProjectDepartment.project_id == project_id,
            ProjectDepartment.department_id == current_user.department_id,
        )
        .first()
    )
    if not design_pd:
        raise HTTPException(status_code=400, detail="Design department is not assigned to this project.")

    design_pd.handover_acknowledged_at = datetime.now(timezone.utc)
    design_pd.handover_acknowledged_by_id = current_user.id
    design_pd.dept_status = "Active"

    # Initiate Design's IPDS milestone when Design Manager acknowledges handover
    ipds_ms = (
        db.query(ProjectMilestone)
        .filter(ProjectMilestone.project_id == project_id, ProjectMilestone.milestone_type == "IPDS")
        .first()
    )
    if not ipds_ms:
        ipds_ms = ProjectMilestone(
            project_id=project_id,
            department_id=current_user.department_id,
            title="IPDS — Initial Project Design Specification",
            milestone_type="IPDS",
            preceding_department="Sales",
            description="Design IPDS stage initiated after Sales handover acknowledgement.",
            start_date=project.start_date,
            actual_start_date=date.today(),
            due_date=project.expected_completion_date,
            status="In Progress",
            progress_percent=10,
            weight=1.0,
            priority=project.priority or "Medium",
            responsible_manager_id=current_user.id,
            last_updated_by_id=current_user.id,
            created_by_id=current_user.id,
        )
        db.add(ipds_ms)
        db.flush()
    elif ipds_ms.status == "Not Started":
        ipds_ms.status = "In Progress"
        ipds_ms.actual_start_date = ipds_ms.actual_start_date or date.today()
        ipds_ms.progress_percent = max(ipds_ms.progress_percent, 10)
        ipds_ms.responsible_manager_id = ipds_ms.responsible_manager_id or current_user.id
        ipds_ms.last_updated_by_id = current_user.id
        ipds_ms.latest_progress_update = f"Design Manager {current_user.full_name} acknowledged handover and initiated IPDS."
        db.add(
            MilestoneHistory(
                milestone_id=ipds_ms.id,
                changed_by_id=current_user.id,
                previous_status="Not Started",
                new_status="In Progress",
                previous_progress=0,
                new_progress=ipds_ms.progress_percent,
                previous_expected_date=ipds_ms.due_date,
                new_expected_date=ipds_ms.due_date,
                comment="Design Manager acknowledged Sales handover and started IPDS.",
            )
        )

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=current_user.department_id,
        action="DESIGN_HANDOVER_RECEIVED",
        entity_type="project",
        entity_id=project_id,
        details=f"Design Manager {current_user.full_name} acknowledged handover from Sales and started IPDS.",
    )
    notify_project_stakeholders(
        db=db,
        project_id=project_id,
        event_type="DESIGN_HANDOVER_ACKNOWLEDGED",
        title=f"Design Started IPDS: {project.project_code}",
        message=f"Design Manager {current_user.full_name} acknowledged Sales handover and initiated IPDS for {project.project_code}.",
        exclude_user_id=current_user.id,
        entity_type="milestone",
        entity_id=ipds_ms.id,
    )
    recalculate_project_completion(db, project_id)
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/{project_id}/complete", response_model=ProjectOut)
def confirm_project_completion(
    project_id: int,
    current_user: User = Depends(require_roles("department_admin")),
    db: Session = Depends(get_db),
):
    """Explicit manager confirmation to close/complete the project after all deliverables are finished."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    docs = db.query(Document).filter(Document.project_id == project_id).all()
    ipds_ms = (
        db.query(ProjectMilestone)
        .filter(ProjectMilestone.project_id == project_id, ProjectMilestone.milestone_type == "IPDS")
        .all()
    )
    incomplete = [
        d.title for d in docs if d.status not in COMPLETED_STATUSES and d.status != "Not Available"
    ] + [
        m.title for m in ipds_ms if m.status not in COMPLETED_STATUSES and m.status != "Not Available"
    ]
    if incomplete:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot mark project Completed while deliverables remain unfinished: {', '.join(incomplete[:5])}.",
        )
    project.status = "Completed"
    project.completion_percentage = 100.0
    for pd in project.departments:
        pd.dept_status = "Completed"
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=current_user.department_id,
        action="PROJECT_COMPLETED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} confirmed project '{project.name}' ({project.project_code}) Completed.",
    )
    notify_project_stakeholders(
        db=db,
        project_id=project_id,
        event_type="PROJECT_COMPLETED",
        title=f"Project Completed: {project.project_code}",
        message=f"{current_user.full_name} confirmed final completion of {project.project_code} — {project.name}.",
        exclude_user_id=current_user.id,
        entity_type="project",
        entity_id=project_id,
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))



class ReplaceProjectMemberRequest(BaseModel):
    old_user_id: int
    new_user_id: int
    reason: Optional[str] = None
    project_role: str = "Team Member"


@router.post("/{project_id}/members/replace", response_model=ProjectOut)
def replace_project_member(
    project_id: int,
    payload: ReplaceProjectMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an engineer on an ongoing project while preserving all historical contributions."""
    project = assert_involved_dept_admin(db, current_user, project_id)
    if payload.old_user_id == payload.new_user_id:
        raise HTTPException(status_code=400, detail="Replacement engineer must be a different user.")

    old_pm = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == payload.old_user_id)
        .first()
    )
    if not old_pm:
        raise HTTPException(status_code=404, detail="Existing project member not found.")

    old_user = db.query(User).filter(User.id == payload.old_user_id).first()
    new_user = (
        db.query(User)
        .options(joinedload(User.department))
        .filter(User.id == payload.new_user_id, User.is_active == True, User.is_deleted == False)
        .first()
    )
    if not new_user:
        raise HTTPException(status_code=404, detail="Replacement engineer not found or inactive.")

    if current_user.role.name == "department_admin":
        if (old_user and old_user.department_id != current_user.department_id) or (
            new_user.department_id != current_user.department_id
        ):
            raise HTTPException(
                status_code=403,
                detail="Department Managers can only replace engineers within their own department.",
            )

    can_upload = old_pm.can_upload_docs
    can_conf = old_pm.can_view_confidential
    role_label = payload.project_role or old_pm.project_role
    db.delete(old_pm)

    existing_new = (
        db.query(ProjectMember)
        .filter(ProjectMember.project_id == project_id, ProjectMember.user_id == new_user.id)
        .first()
    )
    if existing_new:
        existing_new.project_role = role_label
        existing_new.can_upload_docs = can_upload
        existing_new.can_view_confidential = can_conf
    else:
        db.add(
            ProjectMember(
                project_id=project_id,
                user_id=new_user.id,
                project_role=role_label,
                can_upload_docs=can_upload,
                can_view_confidential=can_conf,
                assigned_by_id=current_user.id,
            )
        )

    db.add(
        ProjectAssignmentHistory(
            project_id=project_id,
            department_id=new_user.department_id,
            action_type="Replaced",
            engineer_id=new_user.id,
            replaced_engineer_id=payload.old_user_id,
            changed_by_id=current_user.id,
            reason=payload.reason.strip() if payload.reason else None,
        )
    )

    if old_user:
        create_notification(
            db=db,
            user_id=old_user.id,
            project_id=project_id,
            event_type="MEMBER_REMOVED",
            title=f"Assignment Ended: {project.project_code}",
            message=f"You were replaced by {new_user.full_name} on '{project.name}' ({project.project_code}). Historical records remain preserved.",
            entity_type="project",
            entity_id=project_id,
        )
    create_notification(
        db=db,
        user_id=new_user.id,
        project_id=project_id,
        event_type="EMPLOYEE_ASSIGNED",
        title=f"Assigned to {project.project_code}",
        message=f"You have been assigned to '{project.name}' ({project.project_code}) replacing {old_user.full_name if old_user else 'previous engineer'}.",
        entity_type="project",
        entity_id=project_id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=new_user.department_id,
        action="PROJECT_MEMBER_REPLACED",
        entity_type="project",
        entity_id=project_id,
        details=f"{current_user.full_name} replaced {old_user.full_name if old_user else payload.old_user_id} with {new_user.full_name} on {project.project_code}.",
    )
    db.commit()
    return serialize_project(db, _load_project(db, project_id))


@router.get("/{project_id}/assignment-history")
def get_project_assignment_history(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, project_id)
    rows = (
        db.query(ProjectAssignmentHistory)
        .options(
            joinedload(ProjectAssignmentHistory.department),
            joinedload(ProjectAssignmentHistory.engineer),
            joinedload(ProjectAssignmentHistory.replaced_engineer),
            joinedload(ProjectAssignmentHistory.changed_by),
        )
        .filter(ProjectAssignmentHistory.project_id == project_id)
        .order_by(ProjectAssignmentHistory.created_at.desc(), ProjectAssignmentHistory.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "action_type": r.action_type,
            "department_name": r.department.name if r.department else None,
            "engineer_id": r.engineer_id,
            "engineer_name": r.engineer.full_name if r.engineer else "",
            "replaced_engineer_id": r.replaced_engineer_id,
            "replaced_engineer_name": r.replaced_engineer.full_name if r.replaced_engineer else None,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "",
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/{project_id}/overview-summary", response_model=ProjectOverviewSummaryOut)
def get_project_overview_summary(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Central Project Status Overview:
    - Project summary & weighted progress
    - All 4 departments' status, metrics, and expandable deliverable work items
    - Dynamic 4-part Project Briefing (Completed, In Progress, Pending & Blocked, Upcoming)
    """
    assert_project_access(db, current_user, project_id)
    project = _load_project(db, project_id)
    today = date.today()
    all_depts = db.query(Department).order_by(Department.id.asc()).all()
    involved_map = {pd.department_id: pd for pd in project.departments}

    docs = (
        db.query(Document)
        .options(
            joinedload(Document.department),
            joinedload(Document.assigned_engineer),
            joinedload(Document.responsible_manager),
            joinedload(Document.last_updated_by),
            joinedload(Document.waiting_for_department),
        )
        .filter(Document.project_id == project_id)
        .order_by(Document.card_order.asc(), Document.id.asc())
        .all()
    )
    milestones = (
        db.query(ProjectMilestone)
        .options(
            joinedload(ProjectMilestone.department),
            joinedload(ProjectMilestone.assigned_engineer),
            joinedload(ProjectMilestone.responsible_manager),
            joinedload(ProjectMilestone.last_updated_by),
        )
        .filter(ProjectMilestone.project_id == project_id)
        .order_by(ProjectMilestone.due_date.asc(), ProjectMilestone.id.asc())
        .all()
    )
    customer_inputs = (
        db.query(CustomerInput)
        .options(joinedload(CustomerInput.department))
        .filter(CustomerInput.project_id == project_id)
        .all()
    )

    def _can_view_doc(doc: Document) -> bool:
        try:
            assert_document_view_access(db, current_user, doc)
            return True
        except HTTPException:
            return False

    dept_summaries: List[DepartmentProgressSummaryOut] = []
    all_weighted_items = []
    all_schedule_items = []
    brief_completed: List[ProjectBriefingItemOut] = []
    brief_in_progress: List[ProjectBriefingItemOut] = []
    brief_pending_blocked: List[ProjectBriefingItemOut] = []
    brief_upcoming: List[ProjectBriefingItemOut] = []

    for d in all_depts:
        pd = involved_map.get(d.id)
        d_docs = [doc for doc in docs if doc.department_id == d.id and _can_view_doc(doc)]
        d_ipds = [m for m in milestones if m.department_id == d.id and m.milestone_type == "IPDS"]

        deliverables: List[DeliverableWorkItemOut] = []

        # Put IPDS milestone first inside Design deliverables
        for m in d_ipds:
            t_state = evaluate_timeline_state(m.status, m.due_date, today)
            resp_name = (
                (m.assigned_engineer.full_name if m.assigned_engineer else None)
                or (m.responsible_manager.full_name if m.responsible_manager else None)
                or (pd.dept_admin.full_name if pd and pd.dept_admin else None)
            )
            deliverables.append(
                DeliverableWorkItemOut(
                    id=m.id,
                    item_type="milestone",
                    document_number="IPDS",
                    title=m.title,
                    department_id=d.id,
                    department_code=d.code,
                    department_name=d.name,
                    responsible_person=resp_name,
                    responsible_manager=m.responsible_manager.full_name if m.responsible_manager else (pd.dept_admin.full_name if pd and pd.dept_admin else None),
                    status=m.status,
                    timeline_state=t_state,
                    progress_percent=m.progress_percent,
                    weight=m.weight,
                    priority=m.priority,
                    current_work_description=m.current_work_description or m.description,
                    planned_start_date=m.start_date,
                    actual_start_date=m.actual_start_date,
                    expected_completion_date=m.due_date,
                    actual_completion_date=m.completed_date,
                    dependency=m.dependencies or m.pending_inputs,
                    blocker=m.blocker_description,
                    latest_update=m.latest_progress_update,
                    last_updated_by=m.last_updated_by.full_name if m.last_updated_by else None,
                    last_updated_at=m.updated_at,
                    is_confidential=False,
                    link=f"/projects/{project_id}",
                )
            )

        for doc in d_docs:
            t_state = evaluate_timeline_state(doc.status, doc.expected_completion_date, today)
            dep_text = doc.dependencies
            if not dep_text and doc.missing_input_reason:
                wait_name = doc.waiting_for_department.name if doc.waiting_for_department else "Sales"
                dep_text = f"Waiting on {wait_name}: {doc.missing_input_reason}"
            resp_name = (
                (doc.assigned_engineer.full_name if doc.assigned_engineer else None)
                or (doc.responsible_manager.full_name if doc.responsible_manager else None)
                or doc.current_uploaded_by_name if hasattr(doc, "current_uploaded_by_name") else None
            )
            if not resp_name and doc.last_updated_by:
                resp_name = doc.last_updated_by.full_name
            deliverables.append(
                DeliverableWorkItemOut(
                    id=doc.id,
                    item_type="document",
                    document_number=doc.document_number,
                    title=doc.title,
                    department_id=d.id,
                    department_code=d.code,
                    department_name=d.name,
                    responsible_person=resp_name,
                    responsible_manager=doc.responsible_manager.full_name if doc.responsible_manager else (pd.dept_admin.full_name if pd and pd.dept_admin else None),
                    status=doc.status,
                    timeline_state=t_state,
                    progress_percent=doc.progress_percent,
                    weight=doc.weight,
                    priority=doc.priority,
                    current_work_description=doc.current_work_description or doc.description,
                    planned_start_date=doc.planned_start_date,
                    actual_start_date=doc.actual_start_date,
                    expected_completion_date=doc.expected_completion_date,
                    actual_completion_date=doc.actual_completion_date,
                    dependency=dep_text,
                    blocker=doc.blocker_description or doc.missing_input_reason,
                    latest_update=doc.latest_progress_update,
                    last_updated_by=doc.last_updated_by.full_name if doc.last_updated_by else None,
                    last_updated_at=doc.updated_at,
                    is_confidential=doc.is_confidential,
                    link=f"/documents/{doc.id}",
                )
            )

        d_tuples = [(x.status, x.progress_percent, x.weight) for x in deliverables]
        d_prog, _ = compute_weighted_progress(d_tuples)
        all_weighted_items.extend(d_tuples)
        all_schedule_items.extend((x.status, x.progress_percent, x.weight, x.expected_completion_date) for x in deliverables)

        comp_cnt = sum(1 for x in deliverables if x.status in COMPLETED_STATUSES)
        in_prog_cnt = sum(1 for x in deliverables if x.status in IN_PROGRESS_STATUSES)
        delayed_cnt = sum(1 for x in deliverables if x.timeline_state == "Overdue")
        pend_cnt = sum(
            1
            for x in deliverables
            if x.status not in COMPLETED_STATUSES and x.status != "Not Available" and x.status not in IN_PROGRESS_STATUSES
        )

        # Latest update text for department
        latest_item = max(
            (x for x in deliverables if x.latest_update or x.last_updated_at),
            key=lambda x: x.last_updated_at or project.created_at,
            default=None,
        )
        latest_dept_update = None
        if pd and pd.handover_notes and pd.dept_status == "Completed":
            latest_dept_update = f"Handover completed: {pd.handover_notes}"
        elif latest_item and latest_item.latest_update:
            latest_dept_update = f"{latest_item.title}: {latest_item.latest_update}"
        elif not pd:
            latest_dept_update = f"Not yet assigned to project"
        elif deliverables:
            latest_dept_update = f"{comp_cnt}/{len(deliverables)} deliverables completed"
        else:
            latest_dept_update = f"Stage: {pd.dept_status}"

        dept_admin_name = pd.dept_admin.full_name if pd and pd.dept_admin else None
        if not dept_admin_name:
            da = (
                db.query(DepartmentAdmin)
                .options(joinedload(DepartmentAdmin.user))
                .filter(DepartmentAdmin.department_id == d.id, DepartmentAdmin.is_primary == True)
                .first()
            )
            if da and da.user:
                dept_admin_name = da.user.full_name

        eng_names = [
            pm.user.full_name
            for pm in project.members
            if pm.user and pm.user.department_id == d.id and pm.user.role and pm.user.role.name == "employee"
        ]

        dept_stage = "Not Started"
        if pd:
            if pd.dept_status == "Completed":
                dept_stage = "Completed"
            elif delayed_cnt > 0:
                dept_stage = "Delayed"
            elif in_prog_cnt > 0 or comp_cnt > 0:
                dept_stage = "In Progress"
            elif pd.dept_status in ("Pending Handover", "Active"):
                dept_stage = pd.dept_status

        dept_summaries.append(
            DepartmentProgressSummaryOut(
                department_id=d.id,
                code=d.code,
                name=d.name,
                is_involved=pd is not None,
                dept_manager=dept_admin_name,
                assigned_engineers=eng_names,
                total_deliverables=len(deliverables),
                completed_deliverables=comp_cnt,
                in_progress_deliverables=in_prog_cnt,
                pending_deliverables=pend_cnt,
                delayed_deliverables=delayed_cnt,
                progress_percent=d_prog,
                current_stage=dept_stage,
                latest_update=latest_dept_update,
                deliverables=deliverables,
            )
        )

        # Populate Briefing items from real deliverables
        for x in deliverables:
            if x.status == "Not Available":
                continue
            b_item = ProjectBriefingItemOut(
                title=x.title,
                department_name=d.name,
                responsible_person=x.responsible_person,
                status=x.status,
                timeline_state=x.timeline_state,
                expected_date=x.expected_completion_date,
                reason_or_note=x.blocker or x.dependency or x.latest_update or x.current_work_description,
                link=x.link,
            )
            if x.status in COMPLETED_STATUSES:
                brief_completed.append(b_item)
            elif x.timeline_state == "Overdue" or x.status in ("Pending Input", "On Hold", "Delayed") or x.blocker:
                brief_pending_blocked.append(b_item)
            elif x.status in IN_PROGRESS_STATUSES:
                brief_in_progress.append(b_item)
            elif x.timeline_state == "Upcoming":
                brief_upcoming.append(b_item)
            else:
                brief_pending_blocked.append(b_item)

    # Add Completed/Upcoming Standard Milestones & Customer Inputs to Briefing
    for pd in project.departments:
        if pd.dept_status == "Completed" and pd.department:
            brief_completed.append(
                ProjectBriefingItemOut(
                    title=f"{pd.department.name} Stage Handover Completed",
                    department_name=pd.department.name,
                    responsible_person=pd.dept_admin.full_name if pd.dept_admin else None,
                    status="Completed",
                    timeline_state="Completed",
                    expected_date=pd.completed_at.date() if pd.completed_at else None,
                    reason_or_note=pd.handover_notes,
                    link=f"/projects/{project_id}",
                )
            )
    for m in milestones:
        if m.milestone_type != "IPDS":
            b_ms = ProjectBriefingItemOut(
                title=m.title,
                department_name=m.department.name if m.department else "",
                responsible_person=m.assigned_engineer.full_name if m.assigned_engineer else None,
                status=m.status,
                timeline_state=evaluate_timeline_state(m.status, m.due_date, today),
                expected_date=m.due_date,
                reason_or_note=m.description,
                link=f"/projects/{project_id}",
            )
            if m.status in COMPLETED_STATUSES:
                brief_completed.append(b_ms)
            else:
                brief_upcoming.append(b_ms)
    for ci in customer_inputs:
        if ci.status in ("Requested", "Awaiting Response", "Overdue"):
            brief_pending_blocked.append(
                ProjectBriefingItemOut(
                    title=f"Customer Input: {ci.description[:80]}",
                    department_name=ci.department.name if ci.department else "Sales",
                    responsible_person=ci.client_contact_name,
                    status=ci.status,
                    timeline_state="Overdue" if ci.required_by_date < today else "Pending",
                    expected_date=ci.required_by_date,
                    reason_or_note=ci.follow_up_remarks or "Awaiting customer response",
                    link="/customer-inputs",
                )
            )

    overall_pct, calc_method = compute_weighted_progress(all_weighted_items)
    overall_status = derive_project_schedule_status(project, all_schedule_items, overall_pct)

    current_stage = project.creator_department.name if project.creator_department else "Sales"
    dept_by_code = {pd.department.code: pd for pd in project.departments if pd.department}
    for code in ("SALES", "DESIGN", "DEV", "VAL"):
        pd = dept_by_code.get(code)
        if pd and pd.dept_status != "Completed":
            current_stage = pd.department.name
            break
    else:
        if project.status == "Completed":
            current_stage = "Completed"

    return ProjectOverviewSummaryOut(
        project_id=project.id,
        project_code=project.project_code,
        name=project.name,
        client_name=project.client_name,
        creator_name=project.created_by.full_name if project.created_by else "",
        project_manager=project.created_by.full_name if project.created_by else None,
        start_date=project.start_date,
        expected_completion_date=project.expected_completion_date,
        current_stage=current_stage,
        overall_progress_percent=overall_pct,
        overall_status=overall_status,
        calculation_method=calc_method,
        last_updated_at=project.updated_at,
        involved_departments=[pd.department.name for pd in project.departments if pd.department],
        departments=dept_summaries,
        briefing=ProjectBriefingOut(
            completed=brief_completed,
            in_progress=brief_in_progress,
            pending_and_blocked=brief_pending_blocked,
            upcoming=brief_upcoming,
        ),
    )


@router.get("/{project_id}/journey", response_model=ProjectJourneyOut)
def get_project_journey(
    project_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generate the complete chronological project journey (Amazon-style tracking timeline)
    directly from database records (projects, departments, documents, revisions, activities, milestones).
    """
    project = _load_project(db, project_id)
    assert_project_access(db, current_user, project_id)

    events: List[ProjectJourneyEventOut] = []

    # 1. Project Creation
    events.append(
        ProjectJourneyEventOut(
            id=f"proj-{project.id}",
            title=f"Project Created — {project.project_code}",
            stage_type="project",
            department_name=project.creator_department.name if project.creator_department else "Sales",
            responsible_person=project.created_by.full_name if project.created_by else "",
            timestamp=project.created_at,
            status="Completed",
            comment=f"Customer: {project.client_name} | Window: {project.start_date} to {project.expected_completion_date}",
            link=f"/projects/{project.id}",
        )
    )

    # 2. Department additions & handovers
    for pd in project.departments:
        dname = pd.department.name if pd.department else ""
        admin_name = pd.dept_admin.full_name if pd.dept_admin else "Department Manager"
        events.append(
            ProjectJourneyEventOut(
                id=f"dept-join-{pd.id}",
                title=f"{dname} Department Added",
                stage_type="department",
                department_name=dname,
                responsible_person=admin_name,
                timestamp=pd.created_at,
                status="Completed" if pd.dept_status == "Completed" else "Active",
                comment=f"Department status: {pd.dept_status}",
                link=f"/projects/{project.id}",
            )
        )
        if pd.completed_at:
            events.append(
                ProjectJourneyEventOut(
                    id=f"dept-done-{pd.id}",
                    title=f"{dname} Completion Confirmed",
                    stage_type="handover",
                    department_name=dname,
                    responsible_person=admin_name,
                    timestamp=pd.completed_at,
                    status="Completed",
                    comment=pd.handover_notes,
                    link=f"/projects/{project.id}",
                )
            )
        if pd.handover_acknowledged_at:
            events.append(
                ProjectJourneyEventOut(
                    id=f"dept-ack-{pd.id}",
                    title=f"{dname} Handover Received",
                    stage_type="handover",
                    department_name=dname,
                    responsible_person=admin_name,
                    timestamp=pd.handover_acknowledged_at,
                    status="Completed",
                    comment=f"{dname} accepted handover responsibility.",
                    link=f"/projects/{project.id}",
                )
            )

    # 3. Major Deliverable Submissions Only (Program Backup, HMI Backup, DQ, IQ, OQ, Detailed P&ID)
    # Ordinary revisions, reviews, engineer assignments, and task comments stay in Engineering Changes, Tasks, and Audit History.
    MAJOR_DELIVERABLE_TITLES = {
        "Program Backup",
        "HMI Backup",
        "DQ – Design Qualification",
        "IQ – Installation Qualification",
        "OQ – Operational Qualification",
        "Detailed P&ID",
    }
    docs = (
        db.query(Document)
        .options(
            joinedload(Document.department),
            joinedload(Document.created_by),
            joinedload(Document.last_updated_by),
        )
        .filter(Document.project_id == project_id, Document.title.in_(list(MAJOR_DELIVERABLE_TITLES)))
        .all()
    )
    for doc in docs:
        if get_user_document_access_level(db, current_user, doc) == "No Access":
            continue
        if doc.status not in ("Submitted", "Under Review", "Approved", "Completed"):
            continue
        dname = doc.department.name if doc.department else ""
        events.append(
            ProjectJourneyEventOut(
                id=f"doc-major-{doc.id}",
                title=f"{doc.title} Submitted",
                stage_type="milestone",
                department_name=dname,
                responsible_person=(doc.last_updated_by.full_name if doc.last_updated_by else (doc.created_by.full_name if doc.created_by else "")),
                timestamp=doc.updated_at,
                status="Completed" if doc.status in ("Approved", "Completed") else "Active",
                comment=f"Major deliverable status: {doc.status}",
                link=f"/documents/{doc.id}",
            )
        )

    # 4. Milestones (including IPDS)
    milestones = (
        db.query(ProjectMilestone)
        .options(joinedload(ProjectMilestone.department), joinedload(ProjectMilestone.created_by))
        .filter(ProjectMilestone.project_id == project_id)
        .all()
    )
    ipds_reached = False
    ipds_ts = None
    for ms in milestones:
        is_ipds = ms.milestone_type == "IPDS"
        if not is_ipds and not ms.is_project_timeline:
            continue
        if is_ipds and ms.status == "Completed":
            ipds_reached = True
            ipds_ts = ms.completed_at or ms.updated_at
        events.append(
            ProjectJourneyEventOut(
                id=f"ms-{ms.id}",
                title=f"{'IPDS Milestone Reached' if is_ipds else ms.title}",
                stage_type="handover" if is_ipds else "milestone",
                department_name=ms.department.name if ms.department else None,
                responsible_person=ms.created_by.full_name if ms.created_by else "",
                timestamp=ms.completed_at or ms.created_at,
                status="Handover" if is_ipds else ("Completed" if ms.status == "Completed" else "Pending"),
                comment=ms.description,
                link=f"/projects/{project.id}",
            )
        )

    # 5. Major Lifecycle / Handover / IPDS / Project Closure Events Only
    notif_logs = (
        db.query(ActivityLog)
        .options(joinedload(ActivityLog.actor), joinedload(ActivityLog.department))
        .filter(
            ActivityLog.project_id == project_id,
            ActivityLog.action.in_([
                "SALES_TO_DESIGN_HANDOVER",
                "IPDS_STARTED",
                "IPDS_COMPLETED",
                "PROJECT_COMPLETED",
            ]),
        )
        .all()
    )
    for l in notif_logs:
        events.append(
            ProjectJourneyEventOut(
                id=f"log-{l.id}",
                title=l.action.replace("_", " ").title(),
                stage_type="handover" if "HANDOVER" in l.action else "project",
                department_name=l.department.name if l.department else None,
                responsible_person=l.actor.full_name if l.actor else "",
                timestamp=l.created_at,
                status="Completed",
                comment=l.details,
                link=f"/projects/{project.id}",
            )
        )

    events.sort(key=lambda e: e.timestamp)

    # Determine currently responsible department
    stage_order = ["SALES", "DESIGN", "DEV", "VAL"]
    dept_by_code = {
        pd.department.code: pd for pd in project.departments if pd.department
    }
    current_resp = project.creator_department.name if project.creator_department else "Sales"
    for code in stage_order:
        pd = dept_by_code.get(code)
        if pd and pd.dept_status != "Completed":
            current_resp = pd.department.name
            break
    else:
        if project.status == "Completed":
            current_resp = "Project Completed"

    return ProjectJourneyOut(
        project_id=project.id,
        project_code=project.project_code,
        current_responsible_department=current_resp,
        ipds_reached=ipds_reached,
        ipds_timestamp=ipds_ts,
        events=events,
    )
