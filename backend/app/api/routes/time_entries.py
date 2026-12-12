from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.deps import (
    assert_project_access,
    get_accessible_project_ids,
    get_current_user,
    perm_flag,
)
from app.db.session import get_db
from app.models import Activity, Document, Project, TimeEntry, User
from app.schemas.engineering import TimeEntryCreateRequest, TimeEntryOut
from app.services.audit import log_activity


router = APIRouter(prefix="/time-entries", tags=["Man-Hour Tracking"])


def _to_minutes(t) -> int:
    return t.hour * 60 + t.minute


def serialize_time_entry(entry: TimeEntry) -> TimeEntryOut:
    return TimeEntryOut(
        id=entry.id,
        user_id=entry.user_id,
        user_name=entry.user.full_name if entry.user else "",
        department_id=entry.department_id,
        department_name=entry.department.name if entry.department else (entry.user.department.name if entry.user and entry.user.department else None),
        project_id=entry.project_id,
        project_code=entry.project.project_code if entry.project else "",
        project_name=entry.project.name if entry.project else "",
        activity_id=entry.activity_id,
        document_id=entry.document_id,
        activity_title=(entry.document.title if entry.document else (entry.activity.title if entry.activity else "General Deliverable")),
        work_date=entry.work_date,
        start_time=entry.start_time,
        end_time=entry.end_time,
        break_minutes=entry.break_minutes,
        total_hours=entry.total_hours,
        description=entry.description,
        created_at=entry.created_at,
    )


@router.get("", response_model=List[TimeEntryOut])
def list_time_entries(
    project_id: Optional[int] = Query(default=None),
    user_id: Optional[int] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    if role_name == "super_admin" and not perm_flag(current_user, "can_view_all_manhours"):
        raise HTTPException(
            status_code=403,
            detail="Super Admin requires explicit man-hour oversight permission to view time entries.",
        )

    accessible_ids = get_accessible_project_ids(db, current_user)
    query = db.query(TimeEntry).options(
        joinedload(TimeEntry.user).joinedload(User.department),
        joinedload(TimeEntry.department),
        joinedload(TimeEntry.project),
        joinedload(TimeEntry.activity),
        joinedload(TimeEntry.document),
    )

    if role_name == "employee":
        # Employees can ONLY view their own detailed man-hour records
        query = query.filter(TimeEntry.user_id == current_user.id)
    elif role_name == "department_admin":
        # Department Admins view their department's effort across their involved projects
        if current_user.department_id:
            query = query.filter(TimeEntry.department_id == current_user.department_id)
        if accessible_ids is not None:
            if not accessible_ids:
                return []
            query = query.filter(TimeEntry.project_id.in_(accessible_ids))
    elif accessible_ids is not None:
        if not accessible_ids:
            return []
        query = query.filter(TimeEntry.project_id.in_(accessible_ids))

    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        query = query.filter(TimeEntry.project_id == project_id)
    if user_id is not None and role_name != "employee":
        query = query.filter(TimeEntry.user_id == user_id)
    if date_from is not None:
        query = query.filter(TimeEntry.work_date >= date_from)
    if date_to is not None:
        query = query.filter(TimeEntry.work_date <= date_to)

    entries = query.order_by(TimeEntry.work_date.desc(), TimeEntry.start_time.desc()).all()
    return [serialize_time_entry(e) for e in entries]


@router.post("", response_model=TimeEntryOut, status_code=status.HTTP_201_CREATED)
def create_time_entry(
    payload: TimeEntryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_project_access(db, current_user, payload.project_id)
    if current_user.role.name == "super_admin":
        raise HTTPException(status_code=403, detail="Super Admin does not log project man-hours.")

    target_title = ""
    target_dept_id = current_user.department_id
    if payload.document_id is not None:
        doc = db.query(Document).filter(Document.id == payload.document_id, Document.project_id == payload.project_id).first()
        if not doc:
            raise HTTPException(status_code=400, detail="Selected deliverable does not belong to this project.")
        target_title = doc.title
        target_dept_id = target_dept_id or doc.department_id
    elif payload.activity_id is not None:
        activity = db.query(Activity).filter(Activity.id == payload.activity_id, Activity.project_id == payload.project_id).first()
        if not activity:
            raise HTTPException(status_code=400, detail="Selected item does not belong to this project.")
        target_title = activity.title
        target_dept_id = target_dept_id or activity.department_id
    else:
        raise HTTPException(status_code=400, detail="Select a deliverable to log hours against.")

    start_min = _to_minutes(payload.start_time)
    end_min = _to_minutes(payload.end_time)
    if end_min <= start_min:
        raise HTTPException(status_code=400, detail="End time must be after start time.")

    net_minutes = (end_min - start_min) - payload.break_minutes
    if net_minutes <= 0:
        raise HTTPException(status_code=400, detail="Total working duration must exceed break duration.")

    same_day = (
        db.query(TimeEntry)
        .filter(TimeEntry.user_id == current_user.id, TimeEntry.work_date == payload.work_date)
        .all()
    )
    for existing in same_day:
        ex_start = _to_minutes(existing.start_time)
        ex_end = _to_minutes(existing.end_time)
        if start_min < ex_end and end_min > ex_start:
            raise HTTPException(
                status_code=400,
                detail=f"Overlapping time entry detected on {payload.work_date} ({existing.start_time.strftime('%H:%M')} - {existing.end_time.strftime('%H:%M')}).",
            )

    total_hours = round(net_minutes / 60.0, 2)
    dept_id = target_dept_id
    entry = TimeEntry(
        user_id=current_user.id,
        department_id=dept_id,
        project_id=payload.project_id,
        activity_id=payload.activity_id,
        document_id=payload.document_id,
        work_date=payload.work_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        break_minutes=payload.break_minutes,
        total_hours=total_hours,
        description=payload.description.strip(),
    )
    db.add(entry)
    db.flush()

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=payload.project_id,
        department_id=dept_id,
        action="TIME_ENTRY_LOGGED",
        entity_type="time_entry",
        entity_id=entry.id,
        details=f"{current_user.full_name} logged {total_hours}h on '{target_title}'.",
    )
    db.commit()

    loaded = (
        db.query(TimeEntry)
        .options(
            joinedload(TimeEntry.user).joinedload(User.department),
            joinedload(TimeEntry.department),
            joinedload(TimeEntry.project),
            joinedload(TimeEntry.activity),
            joinedload(TimeEntry.document),
        )
        .filter(TimeEntry.id == entry.id)
        .first()
    )
    return serialize_time_entry(loaded)


@router.get("/summary")
def get_effort_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = current_user.role.name if current_user.role else ""
    if role_name == "super_admin" and not perm_flag(current_user, "can_view_all_manhours"):
        raise HTTPException(status_code=403, detail="Super Admin requires explicit man-hour oversight permission.")

    accessible_ids = get_accessible_project_ids(db, current_user)
    entry_q = db.query(TimeEntry).options(
        joinedload(TimeEntry.user).joinedload(User.department),
        joinedload(TimeEntry.department),
        joinedload(TimeEntry.project),
        joinedload(TimeEntry.activity).joinedload(Activity.department),
    )
    act_q = db.query(Activity).options(joinedload(Activity.project), joinedload(Activity.department))

    if role_name == "employee":
        entry_q = entry_q.filter(TimeEntry.user_id == current_user.id)
        if accessible_ids is not None:
            act_q = act_q.filter(Activity.project_id.in_(accessible_ids)) if accessible_ids else act_q.filter(Activity.id == -1)
    elif role_name == "department_admin":
        if current_user.department_id:
            entry_q = entry_q.filter(TimeEntry.department_id == current_user.department_id)
            act_q = act_q.filter(Activity.department_id == current_user.department_id)
        if accessible_ids is not None:
            if not accessible_ids:
                return {"by_project": [], "by_department": [], "by_employee": []}
            entry_q = entry_q.filter(TimeEntry.project_id.in_(accessible_ids))
            act_q = act_q.filter(Activity.project_id.in_(accessible_ids))
    elif accessible_ids is not None:
        if not accessible_ids:
            return {"by_project": [], "by_department": [], "by_employee": []}
        entry_q = entry_q.filter(TimeEntry.project_id.in_(accessible_ids))
        act_q = act_q.filter(Activity.project_id.in_(accessible_ids))

    entries = entry_q.all()
    activities = act_q.all()

    by_project_map = {}
    for a in activities:
        pid = a.project_id
        if pid not in by_project_map:
            by_project_map[pid] = {
                "project_id": pid,
                "project_code": a.project.project_code if a.project else "",
                "project_name": a.project.name if a.project else "",
                "planned_hours": 0.0,
                "actual_hours": 0.0,
            }
        by_project_map[pid]["planned_hours"] += float(a.planned_hours)
    for e in entries:
        pid = e.project_id
        if pid not in by_project_map:
            by_project_map[pid] = {
                "project_id": pid,
                "project_code": e.project.project_code if e.project else "",
                "project_name": e.project.name if e.project else "",
                "planned_hours": 0.0,
                "actual_hours": 0.0,
            }
        by_project_map[pid]["actual_hours"] += float(e.total_hours)

    by_dept_map = {}
    for a in activities:
        dname = a.department.name if a.department else "Unassigned"
        if dname not in by_dept_map:
            by_dept_map[dname] = {"department_name": dname, "planned_hours": 0.0, "actual_hours": 0.0}
        by_dept_map[dname]["planned_hours"] += float(a.planned_hours)
    for e in entries:
        dname = e.department.name if e.department else "Unassigned"
        if dname not in by_dept_map:
            by_dept_map[dname] = {"department_name": dname, "planned_hours": 0.0, "actual_hours": 0.0}
        by_dept_map[dname]["actual_hours"] += float(e.total_hours)

    by_emp_map = {}
    for e in entries:
        uid = e.user_id
        if uid not in by_emp_map:
            by_emp_map[uid] = {
                "user_id": uid,
                "full_name": e.user.full_name if e.user else "",
                "department_name": e.department.name if e.department else "—",
                "actual_hours": 0.0,
                "entries_count": 0,
            }
        by_emp_map[uid]["actual_hours"] += float(e.total_hours)
        by_emp_map[uid]["entries_count"] += 1

    for v in by_project_map.values():
        v["planned_hours"] = round(v["planned_hours"], 2)
        v["actual_hours"] = round(v["actual_hours"], 2)
    for v in by_dept_map.values():
        v["planned_hours"] = round(v["planned_hours"], 2)
        v["actual_hours"] = round(v["actual_hours"], 2)
    for v in by_emp_map.values():
        v["actual_hours"] = round(v["actual_hours"], 2)

    return {
        "by_project": list(by_project_map.values()),
        "by_department": list(by_dept_map.values()),
        "by_employee": sorted(by_emp_map.values(), key=lambda x: x["actual_hours"], reverse=True),
    }
