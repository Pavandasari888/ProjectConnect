import csv
from datetime import date
import io
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_accessible_project_ids, get_current_user, get_user_document_access_level, perm_flag
from app.db.session import get_db
from app.models import (
    Activity,
    ChangeRequest,
    CustomerInput,
    Department,
    Document,
    Project,
    User,
)
from app.services.completion import COMPLETED_STATUSES, compute_weighted_progress, evaluate_timeline_state


router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


def _assert_reports_access(user: User) -> None:
    role = user.role.name if user.role else ""
    if role == "department_admin":
        return
    if perm_flag(user, "can_view_all_reports"):
        return
    raise HTTPException(
        status_code=403,
        detail="Reports are restricted to Department Admins and authorized oversight users.",
    )


@router.get("/overview")
def get_reports_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_reports_access(current_user)
    today = date.today()
    accessible_ids = get_accessible_project_ids(db, current_user)

    proj_q = db.query(Project).filter(Project.is_deleted == False).options(joinedload(Project.created_by), joinedload(Project.creator_department))
    if accessible_ids is not None:
        projects = proj_q.filter(Project.id.in_(accessible_ids)).all() if accessible_ids else []
    else:
        projects = proj_q.all()

    p_ids = [p.id for p in projects]

    def scoped(model):
        q = db.query(model)
        if accessible_ids is not None:
            return q.filter(model.project_id.in_(p_ids)) if p_ids else q.filter(model.id == -1)
        return q

    activities = scoped(Activity).options(joinedload(Activity.department)).all()
    docs = [doc for doc in scoped(Document).all() if get_user_document_access_level(db, current_user, doc) != "No Access"]
    ecrs = scoped(ChangeRequest).all()
    inputs = scoped(CustomerInput).all()

    project_rows = []
    for p in projects:
        p_acts = [a for a in activities if a.project_id == p.id]
        p_overdue = sum(1 for a in p_acts if a.status != "Completed" and a.due_date < today)
        p_open_ecrs = sum(1 for e in ecrs if e.project_id == p.id and e.status not in ("Closed", "Rejected"))
        p_pending_in = sum(
            1
            for i in inputs
            if i.project_id == p.id and i.status in ("Requested", "Awaiting Response", "Overdue")
        )
        project_rows.append(
            {
                "id": p.id,
                "project_code": p.project_code,
                "name": p.name,
                "client_name": p.client_name,
                "creator_department": p.creator_department.name if p.creator_department else "",
                "status": p.status,
                "priority": p.priority,
                "completion_percentage": p.completion_percentage,
                "expected_completion_date": p.expected_completion_date,
                "total_activities": len(p_acts),
                "overdue_activities": p_overdue,
                "open_ecrs": p_open_ecrs,
                "pending_inputs": p_pending_in,
            }
        )

    departments = db.query(Department).order_by(Department.id.asc()).all()
    dept_rows = []
    for d in departments:
        d_docs = [doc for doc in docs if doc.department_id == d.id and doc.status != "Not Available"]
        prog, _ = compute_weighted_progress([(doc.status, doc.progress_percent, doc.weight) for doc in d_docs])
        dept_rows.append(
            {
                "code": d.code,
                "name": d.name,
                "total_activities": len(d_docs),
                "completed_activities": sum(1 for doc in d_docs if doc.status in COMPLETED_STATUSES),
                "overdue_activities": sum(1 for doc in d_docs if evaluate_timeline_state(doc.status, doc.expected_completion_date, today) == "Overdue"),
                "progress_percent": prog,
            }
        )

    doc_breakdown = {}
    for doc in docs:
        doc_breakdown[doc.status] = doc_breakdown.get(doc.status, 0) + 1

    ecr_breakdown = {}
    for ecr in ecrs:
        ecr_breakdown[ecr.status] = ecr_breakdown.get(ecr.status, 0) + 1

    return {
        "projects": project_rows,
        "departments": dept_rows,
        "document_breakdown": doc_breakdown,
        "ecr_breakdown": ecr_breakdown,
    }


@router.get("/export-csv")
def export_portfolio_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    overview = get_reports_overview(current_user=current_user, db=db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Project Code",
            "Project Name",
            "Client",
            "Owner Dept",
            "Status",
            "Priority",
            "Completion %",
            "Target Date",
            "Total Activities",
            "Overdue Activities",
            "Open ECRs",
            "Pending Inputs",
        ]
    )
    for r in overview["projects"]:
        writer.writerow(
            [
                r["project_code"],
                r["name"],
                r["client_name"],
                r["creator_department"],
                r["status"],
                r["priority"],
                r["completion_percentage"],
                r["expected_completion_date"],
                r["total_activities"],
                r["overdue_activities"],
                r["open_ecrs"],
                r["pending_inputs"],
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="project_connect_report.csv"'},
    )
