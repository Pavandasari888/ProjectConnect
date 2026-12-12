from typing import List, Tuple
from sqlalchemy.orm import Session

from app.models import Department, Document, Project, ProjectMilestone


SALES_DEFAULT_CARDS: List[Tuple[str, str, str]] = [
    ("PO", "Purchase Order (PO)", "Purchase Order (PO)"),
    ("CO", "Commercial Offer", "Commercial Offer"),
    ("PID", "P&ID", "P&ID"),
    ("CDATA", "Customer Data", "Customer Data"),
]

DESIGN_DEFAULT_CARDS: List[Tuple[str, str, str]] = [
    ("DPID", "Detailed P&ID", "Detailed P&ID"),
    ("MIL", "MIL", "MIL"),
    ("CTRL", "Control Logic", "Control Logic"),
    ("AUTH", "Authentication Matrix", "Authentication Matrix"),
    ("PNL", "Panel Drawing", "Panel Drawing"),
    ("ARCH", "System Architecture", "System Architecture"),
]

DEV_DEFAULT_CARDS: List[Tuple[str, str, str]] = [
    ("PRGBK", "Program Backup", "Program Backup"),
    ("HMIBK", "HMI Backup", "HMI Backup"),
]

VAL_DEFAULT_CARDS: List[Tuple[str, str, str]] = [
    ("DQ", "DQ – Design Qualification", "DQ – Design Qualification"),
    ("IQ", "IQ – Installation Qualification", "IQ – Installation Qualification"),
    ("OQ", "OQ – Operational Qualification", "OQ – Operational Qualification"),
]


def ensure_project_document_cards(db: Session, project: Project, created_by_id: int) -> None:
    """
    Create the 6 empty Sales document cards, 5 empty Design document cards,
    and the distinct IPDS Design milestone for a project if they do not already exist.
    Never overwrites existing cards or marks them completed.
    """
    sales_dept = db.query(Department).filter(Department.code == "SALES").first()
    design_dept = db.query(Department).filter(Department.code == "DESIGN").first()
    dev_dept = db.query(Department).filter(Department.code == "DEV").first()
    val_dept = db.query(Department).filter(Department.code == "VAL").first()

    code_slug = project.project_code.replace("PRJ-", "").replace("-", "")

    if sales_dept:
        for idx, (suffix, title, category) in enumerate(SALES_DEFAULT_CARDS, start=1):
            doc_num = f"SLS-{code_slug}-{suffix}"
            exists = (
                db.query(Document)
                .filter(
                    Document.project_id == project.id,
                    Document.department_id == sales_dept.id,
                    (Document.document_number == doc_num) | (Document.category == category),
                )
                .first()
            )
            if not exists:
                db.add(
                    Document(
                        project_id=project.id,
                        department_id=sales_dept.id,
                        document_number=doc_num,
                        title=title,
                        category=category,
                        description=None,
                        status="Not Started",
                        progress_percent=0,
                        weight=1.0,
                        priority=project.priority or "Medium",
                        planned_start_date=project.start_date,
                        expected_completion_date=project.expected_completion_date,
                        is_placeholder_card=True,
                        card_order=idx,
                        is_confidential=False,
                        shared_with_all_project_depts=True,
                        created_by_id=created_by_id,
                    )
                )

    if design_dept:
        # Ensure IPDS exists as a distinct Design milestone (never under Sales)
        ipds_exists = (
            db.query(ProjectMilestone)
            .filter(
                ProjectMilestone.project_id == project.id,
                ProjectMilestone.milestone_type == "IPDS",
            )
            .first()
        )
        if not ipds_exists:
            db.add(
                ProjectMilestone(
                    project_id=project.id,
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
                    created_by_id=created_by_id,
                )
            )

        for idx, (suffix, title, category) in enumerate(DESIGN_DEFAULT_CARDS, start=1):
            doc_num = f"DSN-{code_slug}-{suffix}"
            exists = (
                db.query(Document)
                .filter(
                    Document.project_id == project.id,
                    Document.department_id == design_dept.id,
                    (Document.document_number == doc_num) | (Document.category == category),
                )
                .first()
            )
            if not exists:
                db.add(
                    Document(
                        project_id=project.id,
                        department_id=design_dept.id,
                        document_number=doc_num,
                        title=title,
                        category=category,
                        description=None,
                        status="Not Started",
                        progress_percent=0,
                        weight=1.0,
                        priority=project.priority or "Medium",
                        planned_start_date=project.start_date,
                        expected_completion_date=project.expected_completion_date,
                        is_placeholder_card=True,
                        card_order=idx,
                        is_confidential=False,
                        shared_with_all_project_depts=True,
                        created_by_id=created_by_id,
                    )
                )

    for dept_obj, prefix, specs in (
        (dev_dept, "DEV", DEV_DEFAULT_CARDS),
        (val_dept, "VAL", VAL_DEFAULT_CARDS),
    ):
        if not dept_obj:
            continue
        for idx, (suffix, title, category) in enumerate(specs, start=1):
            doc_num = f"{prefix}-{code_slug}-{suffix}"
            exists = (
                db.query(Document)
                .filter(
                    Document.project_id == project.id,
                    Document.department_id == dept_obj.id,
                    (Document.document_number == doc_num) | (Document.category == category),
                )
                .first()
            )
            if not exists:
                db.add(
                    Document(
                        project_id=project.id,
                        department_id=dept_obj.id,
                        document_number=doc_num,
                        title=title,
                        category=category,
                        description=None,
                        status="Not Started",
                        progress_percent=0,
                        weight=1.0,
                        priority=project.priority or "Medium",
                        planned_start_date=project.start_date,
                        expected_completion_date=project.expected_completion_date,
                        is_placeholder_card=True,
                        card_order=idx,
                        is_confidential=False,
                        shared_with_all_project_depts=True,
                        created_by_id=created_by_id,
                    )
                )
