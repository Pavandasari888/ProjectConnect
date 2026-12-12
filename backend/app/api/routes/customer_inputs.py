from datetime import date, datetime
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
)
from app.core.storage import storage_service
from app.db.session import get_db
from app.models import (
    CustomerInput,
    ProjectDepartment,
    ProjectMember,
    ProjectTask,
    TaskComment,
    TaskDepartmentParticipation,
    TaskStatusHistory,
    User,
)
from app.schemas.engineering import (
    CUSTOMER_INPUT_STATUSES,
    CustomerInputConvertToTaskRequest,
    CustomerInputCreateRequest,
    CustomerInputOut,
    CustomerInputStatusRequest,
)
from app.services.audit import log_activity, notify_users


router = APIRouter(prefix="/customer-inputs", tags=["Client Inputs"])


def _effective_status(item: CustomerInput) -> str:
    if item.status in ("Requested", "Awaiting Response") and item.required_by_date < date.today():
        return "Overdue"
    return item.status


def _assert_client_input_dept_access(user: User, item: CustomerInput) -> None:
    """Client Inputs are strictly private to the originating department."""
    lvl = get_role_level(user)
    if lvl == 0:
        if perm_flag(user, "can_view_all_projects"):
            return
        raise HTTPException(status_code=403, detail="Client Inputs are private to the originating department.")
    if user.department_id != item.department_id:
        raise HTTPException(
            status_code=403,
            detail="Access denied. Client Inputs are private to the originating department until shared via a Task.",
        )


def _dept_project_user_ids(db: Session, project_id: int, department_id: int) -> set[int]:
    """Return user IDs of members & dept admin belonging to department_id on this project."""
    member_ids = {
        m.user_id
        for m in db.query(ProjectMember)
        .join(User, ProjectMember.user_id == User.id)
        .filter(
            ProjectMember.project_id == project_id,
            User.department_id == department_id,
            User.is_active == True,
            User.is_deleted == False,
        )
        .all()
    }
    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == department_id)
        .first()
    )
    if pd and pd.dept_admin_id:
        member_ids.add(pd.dept_admin_id)
    return member_ids


def serialize_input(item: CustomerInput) -> CustomerInputOut:
    task = item.converted_task
    task_depts: List[str] = []
    if task and task.participations:
        task_depts = [p.department.name for p in task.participations if p.department]
    return CustomerInputOut(
        id=item.id,
        project_id=item.project_id,
        project_code=item.project.project_code if item.project else "",
        project_name=item.project.name if item.project else "",
        department_id=item.department_id,
        department_name=item.department.name if item.department else "",
        title=item.title,
        description=item.description,
        requested_by_id=item.requested_by_id,
        requested_by_name=item.requested_by.full_name if item.requested_by else "",
        client_contact_name=item.client_contact_name,
        requested_date=item.requested_date,
        required_by_date=item.required_by_date,
        status=_effective_status(item),
        follow_up_remarks=item.follow_up_remarks,
        response_text=item.response_text,
        response_file_name=item.response_file_name,
        converted_task_id=item.converted_task_id,
        converted_task_code=task.task_code if task else None,
        converted_task_title=task.title if task else None,
        converted_task_status=task.status if task else None,
        converted_task_departments=task_depts,
    )


def _load_input(db: Session, input_id: int) -> CustomerInput:
    item = (
        db.query(CustomerInput)
        .options(
            joinedload(CustomerInput.project),
            joinedload(CustomerInput.department),
            joinedload(CustomerInput.requested_by),
            joinedload(CustomerInput.converted_task)
            .joinedload(ProjectTask.participations)
            .joinedload(TaskDepartmentParticipation.department),
        )
        .filter(CustomerInput.id == input_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Client input record not found.")
    return item


@router.get("", response_model=List[CustomerInputOut])
def list_customer_inputs(
    project_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible_ids = get_accessible_project_ids(db, current_user)
    query = db.query(CustomerInput).options(
        joinedload(CustomerInput.project),
        joinedload(CustomerInput.department),
        joinedload(CustomerInput.requested_by),
        joinedload(CustomerInput.converted_task)
        .joinedload(ProjectTask.participations)
        .joinedload(TaskDepartmentParticipation.department),
    )

    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        query = query.filter(CustomerInput.project_id == project_id)
    elif accessible_ids is not None:
        if not accessible_ids:
            return []
        query = query.filter(CustomerInput.project_id.in_(accessible_ids))

    # Strict department-private visibility
    lvl = get_role_level(current_user)
    if lvl == 0:
        if not perm_flag(current_user, "can_view_all_projects"):
            return []
    else:
        if not current_user.department_id:
            return []
        query = query.filter(CustomerInput.department_id == current_user.department_id)

    items = [serialize_input(i) for i in query.order_by(CustomerInput.required_by_date.asc(), CustomerInput.id.desc()).all()]
    if status_filter:
        items = [i for i in items if i.status == status_filter]
    return items


@router.post("", response_model=CustomerInputOut, status_code=status.HTTP_201_CREATED)
def create_customer_input(
    payload: CustomerInputCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = assert_project_access(db, current_user, payload.project_id)
    if get_role_level(current_user) == 0:
        raise HTTPException(status_code=403, detail="Super Admin cannot create department Client Input records.")
    if not current_user.department_id:
        raise HTTPException(status_code=400, detail="User must belong to a department to record Client Inputs.")
    if payload.department_id is not None and payload.department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="You can only record Client Inputs for your own department.")

    dept_id = current_user.department_id
    contact_name = (payload.client_contact_name or project.client_name).strip()

    item = CustomerInput(
        project_id=payload.project_id,
        department_id=dept_id,
        title=payload.title.strip() if payload.title else None,
        description=payload.description.strip(),
        requested_by_id=current_user.id,
        client_contact_name=contact_name,
        requested_date=date.today(),
        required_by_date=payload.required_by_date,
        status="Awaiting Response",
        follow_up_remarks=payload.follow_up_remarks,
    )
    db.add(item)
    db.flush()

    dept_targets = _dept_project_user_ids(db, payload.project_id, dept_id)
    notify_users(
        db=db,
        user_ids=dept_targets,
        event_type="CLIENT_INPUT_CREATED",
        title=f"New Department Client Input ({project.project_code})",
        message=f"{current_user.full_name} recorded a private Client Input: {item.title or item.description[:100]}",
        exclude_user_id=current_user.id,
        project_id=payload.project_id,
        entity_type="customer_input",
        entity_id=item.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=payload.project_id,
        department_id=dept_id,
        action="CUSTOMER_INPUT_REQUESTED",
        entity_type="customer_input",
        entity_id=item.id,
        details=f"Recorded department-private Client Input: {item.title or item.description[:100]}",
    )
    db.commit()
    return serialize_input(_load_input(db, item.id))


@router.post("/{input_id}/convert-to-task", response_model=CustomerInputOut, status_code=status.HTTP_201_CREATED)
def convert_client_input_to_task(
    input_id: int,
    payload: CustomerInputConvertToTaskRequest,
    current_user: User = Depends(require_role_level(1, exact_level=1)),
    db: Session = Depends(get_db),
):
    """Convert a department-private Client Input into a cross-department Task (respective Dept Manager only)."""
    item = _load_input(db, input_id)
    assert_project_access(db, current_user, item.project_id)
    if current_user.department_id != item.department_id:
        raise HTTPException(
            status_code=403,
            detail="Only the respective Department Manager of the originating department can convert this Client Input into a Task.",
        )
    if item.converted_task_id is not None:
        raise HTTPException(status_code=400, detail="This Client Input has already been converted into a Task.")

    dept_ids = list(dict.fromkeys(payload.department_ids))
    involved_pds = {
        pd.department_id: pd
        for pd in db.query(ProjectDepartment).filter(ProjectDepartment.project_id == item.project_id).all()
    }
    for did in dept_ids:
        if did not in involved_pds:
            raise HTTPException(
                status_code=400,
                detail=f"Department #{did} is not participating in this project.",
            )

    existing_count = db.query(ProjectTask).count()
    task_code = f"TSK-{datetime.now().year}-{existing_count + 1:03d}"
    while db.query(ProjectTask).filter(ProjectTask.task_code == task_code).first():
        existing_count += 1
        task_code = f"TSK-{datetime.now().year}-{existing_count + 1:03d}"

    task = ProjectTask(
        task_code=task_code,
        project_id=item.project_id,
        created_by_id=current_user.id,
        original_creator_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        status="Pending Department Response",
        priority=payload.priority,
        target_completion_date=payload.target_completion_date,
        source_client_input_id=item.id,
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
            comment=f"Converted from Client Input #{item.id} by {current_user.full_name}",
        )
    )

    notify_targets: set[int] = set()
    for did in dept_ids:
        pd = involved_pds[did]
        mgr_id = pd.dept_admin_id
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

    item.converted_task_id = task.id

    notify_users(
        db=db,
        user_ids=notify_targets,
        event_type="TASK_CREATED",
        title=f"New Task Request: {task.task_code} ({item.project.project_code if item.project else ''})",
        message=f"{current_user.full_name} created task '{task.title}' from a {item.department.name if item.department else ''} Client Input.",
        exclude_user_id=current_user.id,
        project_id=item.project_id,
        entity_type="task",
        entity_id=task.id,
    )
    dept_targets = _dept_project_user_ids(db, item.project_id, item.department_id)
    notify_users(
        db=db,
        user_ids=dept_targets,
        event_type="CLIENT_INPUT_CONVERTED",
        title=f"Client Input Converted to {task.task_code}",
        message=f"{current_user.full_name} converted Client Input #{item.id} into cross-department task {task.task_code}.",
        exclude_user_id=current_user.id,
        project_id=item.project_id,
        entity_type="customer_input",
        entity_id=item.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=item.project_id,
        department_id=item.department_id,
        action="CLIENT_INPUT_CONVERTED_TO_TASK",
        entity_type="customer_input",
        entity_id=item.id,
        details=f"Converted Client Input #{item.id} into cross-department task {task.task_code} ({task.title}).",
    )
    db.commit()
    return serialize_input(_load_input(db, item.id))


@router.post("/{input_id}/respond", response_model=CustomerInputOut)
def record_customer_response(
    input_id: int,
    response_text: str = Form(...),
    file: Optional[UploadFile] = File(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = _load_input(db, input_id)
    assert_project_access(db, current_user, item.project_id)
    _assert_client_input_dept_access(current_user, item)

    item.response_text = response_text.strip()
    if file is not None and file.filename:
        stored = storage_service.save_upload(file, f"projects/{item.project_id}/customer_inputs")
        item.response_file_name = stored.original_filename
        item.response_file_path = stored.storage_key

    item.status = "Received"

    dept_targets = _dept_project_user_ids(db, item.project_id, item.department_id)
    notify_users(
        db=db,
        user_ids=dept_targets,
        event_type="CUSTOMER_INPUT_RECEIVED",
        title=f"Client Input Updated ({item.project.project_code if item.project else ''})",
        message=f"{current_user.full_name} recorded client response for input #{item.id}.",
        exclude_user_id=current_user.id,
        project_id=item.project_id,
        entity_type="customer_input",
        entity_id=item.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=item.project_id,
        department_id=item.department_id,
        action="CUSTOMER_INPUT_RECEIVED",
        entity_type="customer_input",
        entity_id=item.id,
        details=f"{current_user.full_name} recorded client response for input #{item.id}.",
    )
    db.commit()
    return serialize_input(_load_input(db, item.id))


@router.post("/{input_id}/status", response_model=CustomerInputOut)
def update_customer_input_status(
    input_id: int,
    payload: CustomerInputStatusRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = _load_input(db, input_id)
    assert_project_access(db, current_user, item.project_id)
    _assert_client_input_dept_access(current_user, item)
    if payload.status not in CUSTOMER_INPUT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid client input status.")

    item.status = payload.status
    if payload.follow_up_remarks is not None:
        item.follow_up_remarks = payload.follow_up_remarks

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=item.project_id,
        department_id=item.department_id,
        action="CUSTOMER_INPUT_STATUS_UPDATED",
        entity_type="customer_input",
        entity_id=item.id,
        details=f"Client input #{item.id} marked as {item.status}.",
    )
    db.commit()
    return serialize_input(_load_input(db, item.id))


@router.get("/{input_id}/download")
def download_customer_input_file(
    input_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = _load_input(db, input_id)
    assert_project_access(db, current_user, item.project_id)
    _assert_client_input_dept_access(current_user, item)
    if not item.response_file_path:
        raise HTTPException(status_code=404, detail="No response file attached.")
    path = storage_service.resolve_path(item.response_file_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Response file missing from storage.")
    return FileResponse(path=str(path), filename=item.response_file_name or "response.bin")
