from datetime import date, timedelta
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models import Document, Project, ProjectMilestone


COMPLETED_STATUSES = {"Completed", "Approved"}
IN_PROGRESS_STATUSES = {"In Progress", "Submitted", "Under Review", "Changes Required", "Submitted for Review", "Revision Required"}
PENDING_BLOCKED_STATUSES = {"Not Started", "Pending", "Pending Input", "On Hold", "Delayed", "Draft", "Rejected"}


def effective_deliverable_progress(status: str, progress_percent: int) -> float:
    if status in COMPLETED_STATUSES:
        return 100.0
    if status in ("Not Started", "Not Available"):
        return 0.0
    if progress_percent and progress_percent > 0:
        return float(max(0, min(100, progress_percent)))
    if status in ("Submitted", "Under Review", "Submitted for Review"):
        return 80.0
    if status in ("In Progress", "Changes Required", "Revision Required"):
        return 25.0
    return 0.0


def evaluate_timeline_state(status: str, expected_date: Optional[date], today: Optional[date] = None) -> str:
    """Distinguish Completed, Overdue, Upcoming, In Progress, and Pending based on planned dates."""
    today = today or date.today()
    if status in COMPLETED_STATUSES:
        return "Completed"
    if status == "Not Available":
        return "Not Available"
    if status == "Delayed" or (expected_date is not None and expected_date < today):
        return "Overdue"
    if status == "Not Started" and expected_date is not None and today <= expected_date <= today + timedelta(days=7):
        return "Upcoming"
    if status in IN_PROGRESS_STATUSES:
        return "In Progress"
    return "Pending"


def _collect_project_deliverables(db: Session, project_id: int) -> Tuple[List[Document], List[ProjectMilestone]]:
    docs = (
        db.query(Document)
        .filter(Document.project_id == project_id)
        .all()
    )
    ipds_milestones = (
        db.query(ProjectMilestone)
        .filter(ProjectMilestone.project_id == project_id, ProjectMilestone.milestone_type == "IPDS")
        .all()
    )
    return docs, ipds_milestones


def compute_weighted_progress(items: List[Tuple[str, int, float]]) -> Tuple[float, str]:
    """
    Compute weighted progress from (status, progress_percent, weight) tuples.
    Excludes 'Not Available' items from the denominator.
    """
    applicable = [(st, prog, w) for st, prog, w in items if st != "Not Available"]
    if not applicable:
        return 0.0, "No applicable deliverables configured yet"

    total_weight = sum(max(float(w or 0.0), 0.0) for _, _, w in applicable)
    if total_weight <= 0:
        avg = sum(effective_deliverable_progress(st, prog) for st, prog, _ in applicable) / len(applicable)
        return round(avg, 1), "Equal average across applicable deliverables (weights unset)"

    weighted_sum = sum(max(float(w or 0.0), 0.0) * effective_deliverable_progress(st, prog) for st, prog, w in applicable)
    return round(weighted_sum / total_weight, 1), "Weighted average of deliverable progress and configured weights"


def derive_project_schedule_status(
    project: Project,
    dept_items: List[Tuple[str, int, float, Optional[date]]],
    overall_pct: float,
) -> str:
    """Return overall schedule status separately from percentage."""
    if project.status in ("Completed", "Archived"):
        return project.status
    today = date.today()
    applicable = [x for x in dept_items if x[0] != "Not Available"]
    if not applicable:
        return "Not Started"
    if all(x[0] == "Not Started" for x in applicable) and overall_pct == 0:
        return "Not Started"
    if any(x[0] == "Delayed" or (x[3] is not None and x[3] < today and x[0] not in COMPLETED_STATUSES) for x in applicable):
        return "Delayed"
    if project.expected_completion_date < today and overall_pct < 100.0:
        return "Delayed"
    if any(x[0] in ("Pending Input", "On Hold", "Changes Required") for x in applicable):
        return "At Risk"
    if project.status == "On Hold":
        return "On Hold"
    return "In Progress"


def recalculate_project_completion(db: Session, project_id: int) -> float:
    """Compute project completion percentage using deliverable progress & configured weights."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        return 0.0

    docs, ipds_milestones = _collect_project_deliverables(db, project_id)
    items: List[Tuple[str, int, float]] = [
        (d.status, d.progress_percent, d.weight) for d in docs
    ] + [
        (m.status, m.progress_percent, m.weight) for m in ipds_milestones
    ]

    pct, _ = compute_weighted_progress(items)
    project.completion_percentage = pct
    return pct
