from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_accessible_project_ids, get_current_user, require_roles
from app.db.session import get_db
from app.models import Department, DepartmentAdmin, Document, ProjectMilestone, Role, User
from app.schemas.project import DepartmentAssignAdminRequest, DepartmentOut
from app.services.audit import log_activity
from app.services.completion import COMPLETED_STATUSES, compute_weighted_progress


router = APIRouter(prefix="/departments", tags=["Departments"])


@router.get("", response_model=List[DepartmentOut])
def list_departments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns the 4 primary departments (Sales, Design, Development, Validation) with scoped stats."""
    depts = (
        db.query(Department)
        .options(joinedload(Department.admin_assignments).joinedload(DepartmentAdmin.user))
        .order_by(Department.id.asc())
        .all()
    )
    accessible_ids = get_accessible_project_ids(db, current_user)

    result: List[DepartmentOut] = []
    for d in depts:
        member_count = db.query(User).filter(User.department_id == d.id, User.is_active == True).count()
        doc_q = db.query(Document).filter(Document.department_id == d.id)
        ms_q = db.query(ProjectMilestone).filter(ProjectMilestone.department_id == d.id, ProjectMilestone.milestone_type == "IPDS")
        if accessible_ids is not None:
            if not accessible_ids:
                docs = []
                ipds_ms = []
            else:
                docs = doc_q.filter(Document.project_id.in_(accessible_ids)).all()
                ipds_ms = ms_q.filter(ProjectMilestone.project_id.in_(accessible_ids)).all()
        else:
            docs = doc_q.all()
            ipds_ms = ms_q.all()

        items = [(doc.status, doc.progress_percent, doc.weight) for doc in docs if doc.status != "Not Available"] + [
            (m.status, m.progress_percent, m.weight) for m in ipds_ms
        ]
        completed = sum(1 for st, _, _ in items if st in COMPLETED_STATUSES)
        open_acts = len(items) - completed
        progress, _ = compute_weighted_progress(items)

        primary_admin = next((da.user for da in d.admin_assignments if da.is_primary and da.user), None)
        if not primary_admin and d.admin_assignments:
            primary_admin = d.admin_assignments[0].user

        result.append(
            DepartmentOut(
                id=d.id,
                code=d.code,
                name=d.name,
                description=d.description,
                is_active=d.is_active,
                admin_id=primary_admin.id if primary_admin else None,
                admin_name=primary_admin.full_name if primary_admin else None,
                member_count=member_count,
                open_activities=open_acts,
                completed_activities=completed,
                progress_percent=progress,
            )
        )
    return result


@router.post("/{department_id}/assign-admin", response_model=DepartmentOut)
def assign_department_admin(
    department_id: int,
    payload: DepartmentAssignAdminRequest,
    super_admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    dept = db.query(Department).filter(Department.id == department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")

    user = db.query(User).options(joinedload(User.role)).filter(User.id == payload.user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="Target user not found or inactive.")
    if user.role.name == "super_admin":
        raise HTTPException(status_code=400, detail="Super Admin cannot be assigned as a Department Admin.")

    dept_admin_role = db.query(Role).filter(Role.name == "department_admin").first()
    if dept_admin_role:
        user.role_id = dept_admin_role.id
    user.department_id = dept.id

    db.query(DepartmentAdmin).filter(DepartmentAdmin.department_id == dept.id).update({"is_primary": False})
    existing = (
        db.query(DepartmentAdmin)
        .filter(DepartmentAdmin.department_id == dept.id, DepartmentAdmin.user_id == user.id)
        .first()
    )
    if existing:
        existing.is_primary = True
    else:
        db.add(DepartmentAdmin(department_id=dept.id, user_id=user.id, is_primary=True))

    log_activity(
        db=db,
        actor_id=super_admin.id,
        department_id=dept.id,
        action="DEPARTMENT_ADMIN_ASSIGNED",
        entity_type="department",
        entity_id=dept.id,
        details=f"Super Admin assigned {user.full_name} as primary Admin for {dept.name}.",
    )
    db.commit()

    depts = list_departments(current_user=super_admin, db=db)
    return next(x for x in depts if x.id == dept.id)
