from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_accessible_project_ids, get_current_user, get_user_document_access_level, perm_flag
from app.db.session import get_db
from app.models import (
    ActivityLog,
    ChangeRequest,
    Comment,
    CustomerInput,
    Department,
    DepartmentAdmin,
    Document,
    Notification,
    Project,
    ProjectMilestone,
    User,
)
from app.services.completion import COMPLETED_STATUSES, evaluate_timeline_state


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("")
def get_role_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    dept_code = current_user.department.code if current_user.department else None
    dept_name = current_user.department.name if current_user.department else None
    today = date.today()
    accessible_ids = get_accessible_project_ids(db, current_user)

    # Super Admin System Dashboard (separate from project access by default)
    if role_name == "super_admin" and not perm_flag(current_user, "can_view_all_projects"):
        total_users = db.query(User).count()
        active_users = db.query(User).filter(User.is_active == True).count()
        depts = db.query(Department).options(joinedload(Department.admin_assignments).joinedload(DepartmentAdmin.user)).all()
        dept_coverage = [
            {
                "code": d.code,
                "name": d.name,
                "admin_name": next((da.user.full_name for da in d.admin_assignments if da.is_primary and da.user), "Unassigned"),
                "user_count": db.query(User).filter(User.department_id == d.id).count(),
            }
            for d in depts
        ]
        recent_audit = (
            db.query(ActivityLog)
            .options(joinedload(ActivityLog.actor), joinedload(ActivityLog.department))
            .order_by(ActivityLog.created_at.desc())
            .limit(12)
            .all()
        )
        return {
            "role": "super_admin",
            "department_code": None,
            "department_name": "System Administration",
            "kpis": {
                "total_users": total_users,
                "active_users": active_users,
                "inactive_users": total_users - active_users,
                "departments_configured": len(depts),
                "audit_events": db.query(ActivityLog).count(),
                "assigned_projects": len(accessible_ids or []),
            },
            "department_coverage": dept_coverage,
            "recent_activity": [
                {
                    "id": l.id,
                    "project_code": "SYSTEM",
                    "department_name": l.department.name if l.department else None,
                    "actor_name": l.actor.full_name if l.actor else "",
                    "action": l.action,
                    "details": l.details,
                    "created_at": l.created_at,
                }
                for l in recent_audit
            ],
            "projects": [],
        }

    # Scoped Project Portfolio for Department Admin / Employee / Authorized Oversight
    proj_q = db.query(Project).filter(Project.is_deleted == False).options(joinedload(Project.created_by), joinedload(Project.creator_department))
    if accessible_ids is not None:
        projects = proj_q.filter(Project.id.in_(accessible_ids)).order_by(Project.updated_at.desc()).all() if accessible_ids else []
    else:
        projects = proj_q.order_by(Project.updated_at.desc()).all()

    p_ids = [p.id for p in projects]

    def scoped(model):
        q = db.query(model)
        if accessible_ids is not None:
            return q.filter(model.project_id.in_(p_ids)) if p_ids else q.filter(model.id == -1)
        return q

    docs = [
        d for d in (
            scoped(Document)
            .options(joinedload(Document.project), joinedload(Document.department), joinedload(Document.assigned_engineer))
            .all()
        )
        if get_user_document_access_level(db, current_user, d) != "No Access"
    ]
    milestones = (
        scoped(ProjectMilestone)
        .options(joinedload(ProjectMilestone.project), joinedload(ProjectMilestone.department), joinedload(ProjectMilestone.assigned_engineer))
        .all()
    )
    inputs = scoped(CustomerInput).options(joinedload(CustomerInput.project)).all()
    ecrs = scoped(ChangeRequest).all() if role_name == "department_admin" or perm_flag(current_user, "can_access_ecm") else []

    dept_docs = [d for d in docs if current_user.department_id and d.department_id == current_user.department_id]
    dept_ipds = [
        m for m in milestones
        if m.milestone_type == "IPDS" and current_user.department_id and m.department_id == current_user.department_id
    ]
    if role_name == "employee":
        my_docs = [d for d in dept_docs if d.assigned_engineer_id is None or d.assigned_engineer_id == current_user.id]
        my_ipds = [m for m in dept_ipds if m.assigned_engineer_id is None or m.assigned_engineer_id == current_user.id]
    else:
        my_docs = dept_docs
        my_ipds = dept_ipds

    deliverable_items = []
    for d in my_docs:
        if d.status == "Not Available":
            continue
        t_state = evaluate_timeline_state(d.status, d.expected_completion_date, today)
        deliverable_items.append(
            {
                "id": d.id,
                "item_type": "document",
                "project_id": d.project_id,
                "project_code": d.project.project_code if d.project else "",
                "title": d.title,
                "status": d.status,
                "timeline_state": t_state,
                "priority": d.priority,
                "progress_percent": d.progress_percent,
                "due_date": d.expected_completion_date,
                "assigned_engineer_name": d.assigned_engineer.full_name if d.assigned_engineer else None,
                "current_work_description": d.current_work_description,
                "dependencies": d.dependencies or d.missing_input_reason,
                "is_overdue": t_state == "Overdue",
                "link": f"/documents/{d.id}",
            }
        )
    for m in my_ipds:
        t_state = evaluate_timeline_state(m.status, m.due_date, today)
        deliverable_items.append(
            {
                "id": m.id,
                "item_type": "milestone",
                "project_id": m.project_id,
                "project_code": m.project.project_code if m.project else "",
                "title": m.title,
                "status": m.status,
                "timeline_state": t_state,
                "priority": m.priority,
                "progress_percent": m.progress_percent,
                "due_date": m.due_date,
                "assigned_engineer_name": m.assigned_engineer.full_name if m.assigned_engineer else None,
                "current_work_description": m.current_work_description,
                "dependencies": m.dependencies or m.pending_inputs,
                "is_overdue": t_state == "Overdue",
                "link": f"/projects/{m.project_id}",
            }
        )

    pending_deliverables = [x for x in deliverable_items if x["timeline_state"] != "Completed"]
    upcoming_deadlines = [
        x for x in pending_deliverables
        if x["due_date"] is not None and today <= x["due_date"] <= today + timedelta(days=14)
    ]
    overdue_deliverables = [x for x in pending_deliverables if x["timeline_state"] == "Overdue"]

    docs_awaiting_action = [
        {
            "id": d.id,
            "project_id": d.project_id,
            "project_code": d.project.project_code if d.project else "",
            "document_number": d.document_number,
            "title": d.title,
            "category": d.category,
            "status": d.status,
        }
        for d in dept_docs
        if d.status in ("Submitted for Review", "Submitted", "Under Review", "Revision Required", "Changes Required", "Draft", "Pending", "Pending Input", "Delayed")
    ]

    recent_comments_q = scoped(Comment).options(joinedload(Comment.author), joinedload(Comment.department))
    recent_comments = [
        {
            "id": c.id,
            "project_id": c.project_id,
            "author_name": c.author.full_name if c.author else "",
            "department_name": c.department.name if c.department else "",
            "body": c.body,
            "created_at": c.created_at,
        }
        for c in recent_comments_q.order_by(Comment.created_at.desc()).limit(6).all()
    ]

    recent_logs = (
        scoped(ActivityLog)
        .options(joinedload(ActivityLog.actor), joinedload(ActivityLog.department), joinedload(ActivityLog.project))
        .order_by(ActivityLog.created_at.desc())
        .limit(10)
        .all()
    )

    notifications = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(6)
        .all()
    )

    pending_inputs = [
        {
            "id": i.id,
            "project_id": i.project_id,
            "project_code": i.project.project_code if i.project else "",
            "description": i.description,
            "client_name": i.project.client_name if i.project else "",
            "required_by_date": i.required_by_date,
            "status": "Overdue" if i.status in ("Requested", "Awaiting Response") and i.required_by_date < today else i.status,
        }
        for i in inputs
        if i.status in ("Requested", "Awaiting Response", "Overdue")
    ]

    dept_milestones = [
        {
            "id": m.id,
            "project_id": m.project_id,
            "project_code": m.project.project_code if m.project else "",
            "title": m.title,
            "due_date": m.due_date,
            "status": m.status,
        }
        for m in milestones
        if (not current_user.department_id or m.department_id == current_user.department_id) and m.status != "Completed"
    ]

    return {
        "role": role_name,
        "department_code": dept_code,
        "department_name": dept_name,
        "kpis": {
            "assigned_projects": len(projects),
            "pending_deliverables": len(pending_deliverables),
            "completed_deliverables": sum(1 for x in deliverable_items if x["timeline_state"] == "Completed"),
            "upcoming_deadlines": len(upcoming_deadlines),
            "overdue_deliverables": len(overdue_deliverables),
            "docs_awaiting_action": len(docs_awaiting_action),
            "department_documents": len(dept_docs),
            "pending_customer_inputs": len(pending_inputs),
            "open_change_requests": sum(1 for e in ecrs if e.status not in ("Closed", "Rejected")),
        },
        "projects": [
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
                "updated_at": p.updated_at,
            }
            for p in projects
        ],
        "pending_items": pending_deliverables[:12],
        "upcoming_deadlines": upcoming_deadlines[:6],
        "overdue_items": overdue_deliverables[:6],
        "docs_awaiting_action": docs_awaiting_action[:6],
        "pending_customer_inputs": pending_inputs[:6],
        "upcoming_milestones": dept_milestones[:6],
        "recent_comments": recent_comments,
        "notifications": [
            {
                "id": n.id,
                "project_id": n.project_id,
                "title": n.title,
                "message": n.message,
                "is_read": n.is_read,
                "created_at": n.created_at,
            }
            for n in notifications
        ],
        "recent_activity": [
            {
                "id": l.id,
                "project_code": l.project.project_code if l.project else "SYSTEM",
                "department_name": l.department.name if l.department else None,
                "actor_name": l.actor.full_name if l.actor else "",
                "action": l.action,
                "details": l.details,
                "created_at": l.created_at,
            }
            for l in recent_logs
        ],
    }
