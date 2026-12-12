from datetime import date, datetime, time, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.storage import storage_service
from app.models import (
    Activity,
    ActivityAssignment,
    ActivityLog,
    ChangeRequest,
    ChangeRequestHistory,
    Comment,
    CustomerInput,
    Department,
    DepartmentAdmin,
    Document,
    DocumentReview,
    DocumentRevision,
    Notification,
    Project,
    ProjectDepartment,
    ProjectMember,
    ProjectMilestone,
    ProjectTimeline,
    Role,
    SystemSetting,
    TimeEntry,
    User,
    UserPermission,
)
from app.services.completion import recalculate_project_completion
from app.services.document_cards import ensure_project_document_cards


DEMO_PASSWORD = "DemoPass@2026!"


def seed_database(db: Session) -> None:
    """Populate realistic fictional 4-department data idempotently."""
    if db.query(Role).count() > 0:
        return

    roles = {
        "super_admin": Role(name="super_admin", role_level=0, description="System administrator: users, department setup, access control, settings, audit logs"),
        "department_admin": Role(name="department_admin", role_level=1, description="Department Manager: creates projects, defines timelines/milestones, manages dept deliverables & ECM"),
        "employee": Role(name="employee", role_level=2, description="Department employee: project-centric execution, tasks, department files, comments & man-hours"),
    }
    db.add_all(roles.values())
    db.flush()

    departments = {
        "SALES": Department(code="SALES", name="Sales", description="Customer requirements, quotations, commercial documents, and project handovers"),
        "DESIGN": Department(code="DESIGN", name="Design", description="P&ID, general arrangement, electrical/instrumentation drawings, and design freeze"),
        "DEV": Department(code="DEV", name="Development", description="System implementation, configuration, software deliverables, and internal testing"),
        "VAL": Department(code="VAL", name="Validation", description="Test planning, test case execution, observations, retesting, and final acceptance"),
    }
    db.add_all(departments.values())
    db.flush()

    pw_hash = hash_password(DEMO_PASSWORD)

    def make_user(email: str, full_name: str, role_key: str, dept_key: str | None, title: str, phone: str) -> User:
        u = User(
            email=email,
            full_name=full_name,
            password_hash=pw_hash,
            role_id=roles[role_key].id,
            department_id=departments[dept_key].id if dept_key else None,
            job_title=title,
            phone=phone,
        )
        db.add(u)
        db.flush()
        db.add(UserPermission(user_id=u.id))
        return u

    users = {
        "super_admin": make_user("superadmin@projectconnect.demo", "Siddharth Kulkarni", "super_admin", None, "System Administrator", "+1-555-0100"),
        # 4 Department Admins
        "sales_admin": make_user("sales.admin@projectconnect.demo", "Arjun Mehta", "department_admin", "SALES", "Sales Department Manager", "+1-555-0110"),
        "design_admin": make_user("design.admin@projectconnect.demo", "Priya Sharma", "department_admin", "DESIGN", "Design Department Manager", "+1-555-0120"),
        "dev_admin": make_user("dev.admin@projectconnect.demo", "Meera Nair", "department_admin", "DEV", "Development Department Manager", "+1-555-0130"),
        "val_admin": make_user("val.admin@projectconnect.demo", "Kabir Verma", "department_admin", "VAL", "Validation Department Manager", "+1-555-0140"),
        # Department Employees (2 per department)
        "sales_1": make_user("sales.exec1@projectconnect.demo", "Riya Kapoor", "employee", "SALES", "Senior Sales Executive", "+1-555-0111"),
        "sales_2": make_user("sales.exec2@projectconnect.demo", "Karan Malhotra", "employee", "SALES", "Commercial Proposals Executive", "+1-555-0112"),
        "design_1": make_user("design.eng1@projectconnect.demo", "Vikram Joshi", "employee", "DESIGN", "Lead Process & P&ID Engineer", "+1-555-0121"),
        "design_2": make_user("design.eng2@projectconnect.demo", "Rohan Deshmukh", "employee", "DESIGN", "Electrical Design Engineer", "+1-555-0122"),
        "dev_1": make_user("dev.eng1@projectconnect.demo", "Sneha Iyer", "employee", "DEV", "Senior Automation Developer", "+1-555-0131"),
        "dev_2": make_user("dev.eng2@projectconnect.demo", "Ananya Rao", "employee", "DEV", "SCADA & MES Developer", "+1-555-0132"),
        "val_1": make_user("val.eng1@projectconnect.demo", "Devansh Patel", "employee", "VAL", "Lead Validation Engineer", "+1-555-0141"),
        "val_2": make_user("val.eng2@projectconnect.demo", "Neha Kulkarni", "employee", "VAL", "QA & Acceptance Engineer", "+1-555-0142"),
    }

    # Designated Department Admins
    db.add_all([
        DepartmentAdmin(department_id=departments["SALES"].id, user_id=users["sales_admin"].id, is_primary=True),
        DepartmentAdmin(department_id=departments["DESIGN"].id, user_id=users["design_admin"].id, is_primary=True),
        DepartmentAdmin(department_id=departments["DEV"].id, user_id=users["dev_admin"].id, is_primary=True),
        DepartmentAdmin(department_id=departments["VAL"].id, user_id=users["val_admin"].id, is_primary=True),
    ])

    # Default System Settings
    db.add_all([
        SystemSetting(key="company_name", value="Apex Industrial Automation (Fictional)", description="Organization display name"),
        SystemSetting(key="default_upload_limit_mb", value="50", description="Maximum document revision upload size in MB"),
        SystemSetting(key="require_review_remarks_on_reject", value="true", description="Enforce remarks when rejecting or requesting document revisions"),
    ])

    today = date.today()

    # PROJECT 1: All 4 departments involved (Created by Sales Admin)
    p1 = Project(
        project_code="PRJ-2026-001",
        name="Pharmaceutical Automation System",
        client_name="Apex BioPharma Ltd. (Fictional)",
        description="End-to-end sterile reactor skid automation from commercial handover through P&ID design, system development, and IQ/OQ validation.",
        category="Pharma Turnkey",
        created_by_id=users["sales_admin"].id,
        creator_department_id=departments["SALES"].id,
        start_date=today - timedelta(days=20),
        expected_completion_date=today + timedelta(days=35),
        priority="High",
        status="Active",
        overall_timeline_notes="4-stage sequential + overlapping execution across Sales, Design, Development, and Validation.",
    )
    # PROJECT 2: Sales + Design ONLY (Dev & Val CANNOT see this project)
    p2 = Project(
        project_code="PRJ-2026-002",
        name="Cleanroom HVAC Telemetry Feasibility",
        client_name="Nordic MedTech (Fictional)",
        description="Front-end commercial scoping and HVAC P&ID/electrical architectural design package.",
        category="Design & Consulting",
        created_by_id=users["sales_admin"].id,
        creator_department_id=departments["SALES"].id,
        start_date=today - timedelta(days=10),
        expected_completion_date=today + timedelta(days=20),
        priority="Medium",
        status="Active",
    )
    # PROJECT 3: Design + Development ONLY (Sales & Val CANNOT see this project)
    p3 = Project(
        project_code="PRJ-2026-003",
        name="Batch Control & MES Connector",
        client_name="Vanguard Specialty Chem (Fictional)",
        description="Internal engineering design and MES interface development upgrade.",
        category="System Upgrade",
        created_by_id=users["design_admin"].id,
        creator_department_id=departments["DESIGN"].id,
        start_date=today - timedelta(days=30),
        expected_completion_date=today - timedelta(days=2),
        priority="Critical",
        status="Delayed",
    )
    db.add_all([p1, p2, p3])
    db.flush()

    # ProjectDepartments
    db.add_all([
        ProjectDepartment(project_id=p1.id, department_id=departments["SALES"].id, dept_admin_id=users["sales_admin"].id, dept_status="Completed", start_date=today - timedelta(days=20), end_date=today - timedelta(days=10), added_by_id=users["sales_admin"].id),
        ProjectDepartment(project_id=p1.id, department_id=departments["DESIGN"].id, dept_admin_id=users["design_admin"].id, dept_status="Active", start_date=today - timedelta(days=12), end_date=today + timedelta(days=5), added_by_id=users["sales_admin"].id),
        ProjectDepartment(project_id=p1.id, department_id=departments["DEV"].id, dept_admin_id=users["dev_admin"].id, dept_status="Active", start_date=today - timedelta(days=2), end_date=today + timedelta(days=20), added_by_id=users["sales_admin"].id),
        ProjectDepartment(project_id=p1.id, department_id=departments["VAL"].id, dept_admin_id=users["val_admin"].id, dept_status="Planning", start_date=today + timedelta(days=15), end_date=today + timedelta(days=35), added_by_id=users["sales_admin"].id),
        # P2: Sales & Design ONLY
        ProjectDepartment(project_id=p2.id, department_id=departments["SALES"].id, dept_admin_id=users["sales_admin"].id, dept_status="Active", start_date=today - timedelta(days=10), end_date=today + timedelta(days=2), added_by_id=users["sales_admin"].id),
        ProjectDepartment(project_id=p2.id, department_id=departments["DESIGN"].id, dept_admin_id=users["design_admin"].id, dept_status="Active", start_date=today - timedelta(days=4), end_date=today + timedelta(days=20), added_by_id=users["sales_admin"].id),
        # P3: Design & Development ONLY
        ProjectDepartment(project_id=p3.id, department_id=departments["DESIGN"].id, dept_admin_id=users["design_admin"].id, dept_status="Completed", start_date=today - timedelta(days=30), end_date=today - timedelta(days=15), added_by_id=users["design_admin"].id),
        ProjectDepartment(project_id=p3.id, department_id=departments["DEV"].id, dept_admin_id=users["dev_admin"].id, dept_status="Delayed", start_date=today - timedelta(days=16), end_date=today - timedelta(days=2), added_by_id=users["design_admin"].id),
    ])

    # ProjectMembers (Note: sales_2, design_2, dev_2, val_2 are NOT assigned to every project so employee project scoping is verifiable!)
    db.add_all([
        ProjectMember(project_id=p1.id, user_id=users["sales_1"].id, project_role="Sales Lead", can_upload_docs=True, can_view_confidential=True, assigned_by_id=users["sales_admin"].id),
        ProjectMember(project_id=p1.id, user_id=users["design_1"].id, project_role="Design Lead", can_upload_docs=True, can_view_confidential=True, assigned_by_id=users["design_admin"].id),
        ProjectMember(project_id=p1.id, user_id=users["dev_1"].id, project_role="Development Lead", can_upload_docs=True, can_view_confidential=False, assigned_by_id=users["dev_admin"].id),
        ProjectMember(project_id=p1.id, user_id=users["val_1"].id, project_role="Validation Lead", can_upload_docs=True, can_view_confidential=False, assigned_by_id=users["val_admin"].id),
        # P2 members: sales_1 and design_2
        ProjectMember(project_id=p2.id, user_id=users["sales_1"].id, project_role="Account Executive", can_upload_docs=True, assigned_by_id=users["sales_admin"].id),
        ProjectMember(project_id=p2.id, user_id=users["design_2"].id, project_role="HVAC Design Engineer", can_upload_docs=True, assigned_by_id=users["design_admin"].id),
        # P3 members: design_1 and dev_2
        ProjectMember(project_id=p3.id, user_id=users["design_1"].id, project_role="Design Reviewer", can_upload_docs=True, assigned_by_id=users["design_admin"].id),
        ProjectMember(project_id=p3.id, user_id=users["dev_2"].id, project_role="MES Developer", can_upload_docs=True, assigned_by_id=users["dev_admin"].id),
    ])

    # Timelines (Department-wise Gantt phases)
    db.add_all([
        ProjectTimeline(project_id=p1.id, department_id=departments["SALES"].id, phase_name="Requirement Collection & Technical Handover", start_date=today - timedelta(days=20), end_date=today - timedelta(days=10), planned_days=10, status="Completed", created_by_id=users["sales_admin"].id),
        ProjectTimeline(project_id=p1.id, department_id=departments["DESIGN"].id, phase_name="P&ID & Electrical Drawing Freeze", start_date=today - timedelta(days=12), end_date=today + timedelta(days=5), planned_days=17, status="In Progress", created_by_id=users["design_admin"].id),
        ProjectTimeline(project_id=p1.id, department_id=departments["DEV"].id, phase_name="System Configuration & Implementation", start_date=today - timedelta(days=2), end_date=today + timedelta(days=20), planned_days=22, status="In Progress", created_by_id=users["dev_admin"].id),
        ProjectTimeline(project_id=p1.id, department_id=departments["VAL"].id, phase_name="Test Execution & Final Acceptance", start_date=today + timedelta(days=15), end_date=today + timedelta(days=35), planned_days=20, status="Planned", created_by_id=users["val_admin"].id),
        ProjectTimeline(project_id=p2.id, department_id=departments["SALES"].id, phase_name="Commercial Scoping", start_date=today - timedelta(days=10), end_date=today + timedelta(days=2), planned_days=12, status="In Progress", created_by_id=users["sales_admin"].id),
        ProjectTimeline(project_id=p2.id, department_id=departments["DESIGN"].id, phase_name="Cleanroom Schematics", start_date=today - timedelta(days=4), end_date=today + timedelta(days=20), planned_days=24, status="In Progress", created_by_id=users["design_admin"].id),
    ])

    # Milestones
    db.add_all([
        ProjectMilestone(project_id=p1.id, department_id=departments["SALES"].id, title="Signed PO & Sales Handover Complete", due_date=today - timedelta(days=10), completed_date=today - timedelta(days=11), status="Completed", created_by_id=users["sales_admin"].id),
        ProjectMilestone(project_id=p1.id, department_id=departments["DESIGN"].id, title="P&ID & Electrical Design Freeze", due_date=today + timedelta(days=5), status="Pending", created_by_id=users["design_admin"].id),
        ProjectMilestone(project_id=p1.id, department_id=departments["DEV"].id, title="Internal Implementation Review", due_date=today + timedelta(days=20), status="Pending", created_by_id=users["dev_admin"].id),
        ProjectMilestone(project_id=p1.id, department_id=departments["VAL"].id, title="Final Validation Sign-Off", due_date=today + timedelta(days=35), status="Pending", created_by_id=users["val_admin"].id),
        ProjectMilestone(project_id=p3.id, department_id=departments["DEV"].id, title="MES Interface Cutover", due_date=today - timedelta(days=2), status="Pending", created_by_id=users["dev_admin"].id),
    ])

    # Activities
    a1 = Activity(project_id=p1.id, department_id=departments["SALES"].id, title="Customer Requirements & Order Confirmation", description="Capture URS and confirm commercial scope.", priority="High", status="Completed", weight=20.0, planned_hours=16.0, progress_percent=100, start_date=today - timedelta(days=20), due_date=today - timedelta(days=10), created_by_id=users["sales_admin"].id)
    a2 = Activity(project_id=p1.id, department_id=departments["DESIGN"].id, title="Prepare Reactor P&ID & Instrument List", description="Produce Rev A/B P&ID drawings.", priority="High", status="Under Review", weight=30.0, planned_hours=32.0, progress_percent=85, start_date=today - timedelta(days=12), due_date=today + timedelta(days=3), created_by_id=users["design_admin"].id)
    a3 = Activity(project_id=p1.id, department_id=departments["DEV"].id, title="Develop Batch Control Sequence & HMI Screens", description="Implement software deliverables and run internal testing.", priority="Critical", status="In Progress", weight=30.0, planned_hours=40.0, progress_percent=50, start_date=today - timedelta(days=2), due_date=today + timedelta(days=16), created_by_id=users["dev_admin"].id)
    a4 = Activity(project_id=p1.id, department_id=departments["VAL"].id, title="Draft IQ/OQ Test Plan & Test Cases", description="Prepare validation protocol ahead of test execution.", priority="Medium", status="Not Started", weight=20.0, planned_hours=24.0, progress_percent=0, start_date=today + timedelta(days=15), due_date=today + timedelta(days=28), created_by_id=users["val_admin"].id)
    a5 = Activity(project_id=p2.id, department_id=departments["SALES"].id, title="Collect Cleanroom Airflow Spec from Client", priority="Medium", status="In Progress", weight=40.0, planned_hours=12.0, progress_percent=60, due_date=today + timedelta(days=2), created_by_id=users["sales_admin"].id)
    a6 = Activity(project_id=p2.id, department_id=departments["DESIGN"].id, title="Draft HVAC General Arrangement Drawings", priority="High", status="In Progress", weight=60.0, planned_hours=24.0, progress_percent=40, due_date=today + timedelta(days=14), created_by_id=users["design_admin"].id)
    a7 = Activity(project_id=p3.id, department_id=departments["DEV"].id, title="Finalize MES OPC-UA Data Bridge", priority="Critical", status="In Progress", weight=100.0, planned_hours=36.0, progress_percent=70, due_date=today - timedelta(days=3), created_by_id=users["dev_admin"].id)
    db.add_all([a1, a2, a3, a4, a5, a6, a7])
    db.flush()

    a3.depends_on_activity_id = a2.id
    a4.depends_on_activity_id = a3.id

    db.add_all([
        ActivityAssignment(activity_id=a1.id, user_id=users["sales_1"].id),
        ActivityAssignment(activity_id=a2.id, user_id=users["design_1"].id),
        ActivityAssignment(activity_id=a3.id, user_id=users["dev_1"].id),
        ActivityAssignment(activity_id=a4.id, user_id=users["val_1"].id),
        ActivityAssignment(activity_id=a5.id, user_id=users["sales_1"].id),
        ActivityAssignment(activity_id=a6.id, user_id=users["design_2"].id),
        ActivityAssignment(activity_id=a7.id, user_id=users["dev_2"].id),
    ])
    db.flush()

    recalculate_project_completion(db, p1.id)
    recalculate_project_completion(db, p2.id)
    recalculate_project_completion(db, p3.id)

    # Department-wise Documents (including confidential commercial quotation & shared engineering deliverables)
    doc_sales = Document(
        project_id=p1.id,
        department_id=departments["SALES"].id,
        document_number="SLS-001-URS",
        title="Pharma Automation User Requirements & Handover",
        category="Project Handover Documents",
        description="Signed technical handover package from Sales to Design/Development/Validation.",
        status="Approved",
        is_confidential=False,
        shared_with_all_project_depts=True,
        created_by_id=users["sales_1"].id,
    )
    doc_sales_conf = Document(
        project_id=p1.id,
        department_id=departments["SALES"].id,
        document_number="SLS-001-QUOTE",
        title="Confidential Commercial Pricing & Margin Sheet",
        category="Quotations",
        description="Internal Sales commercial quotation — restricted from non-Sales departments.",
        status="Approved",
        is_confidential=True,
        shared_with_all_project_depts=False,
        created_by_id=users["sales_admin"].id,
    )
    doc_design = Document(
        project_id=p1.id,
        department_id=departments["DESIGN"].id,
        document_number="DSN-001-PID",
        title="Sterile Reactor Skid P&ID Drawing",
        category="P&ID",
        description="Main process & instrumentation schematic for Reactor R-101.",
        status="Submitted for Review",
        is_confidential=False,
        shared_with_all_project_depts=True,
        created_by_id=users["design_1"].id,
    )
    doc_dev = Document(
        project_id=p1.id,
        department_id=departments["DEV"].id,
        document_number="DEV-001-SPEC",
        title="Batch Sequence Software Implementation Spec",
        category="Development Documents",
        description="Functional configuration and state-machine specification.",
        status="Draft",
        is_confidential=False,
        shared_with_all_project_depts=True,
        created_by_id=users["dev_1"].id,
    )
    doc_p2 = Document(
        project_id=p2.id,
        department_id=departments["DESIGN"].id,
        document_number="DSN-002-GA",
        title="Cleanroom HVAC General Arrangement",
        category="Technical Drawings",
        status="Draft",
        is_confidential=False,
        shared_with_all_project_depts=True,
        created_by_id=users["design_2"].id,
    )
    db.add_all([doc_sales, doc_sales_conf, doc_design, doc_dev, doc_p2])
    db.flush()

    f_urs = storage_service.save_bytes(b"SALES HANDOVER PRJ-2026-001\nURS Rev A approved.\n", "SLS-001-URS_RevA.txt", "text/plain", f"projects/{p1.id}/dept_{departments['SALES'].id}")
    f_q = storage_service.save_bytes(b"CONFIDENTIAL COMMERCIAL QUOTE\nMargin: 28%\n", "SLS-001-QUOTE_RevA.txt", "text/plain", f"projects/{p1.id}/dept_{departments['SALES'].id}")
    f_pid_a = storage_service.save_bytes(b"P&ID PRJ-2026-001 Rev A\nInitial Reactor R-101 P&ID.\n", "DSN-001-PID_RevA.txt", "text/plain", f"projects/{p1.id}/dept_{departments['DESIGN'].id}")
    f_pid_b = storage_service.save_bytes(b"P&ID PRJ-2026-001 Rev B\nUpdated relief valve PSV-102.\n", "DSN-001-PID_RevB.txt", "text/plain", f"projects/{p1.id}/dept_{departments['DESIGN'].id}")
    f_dev = storage_service.save_bytes(b"DEV SPEC PRJ-2026-001 Rev A\nBatch states.\n", "DEV-001-SPEC_RevA.txt", "text/plain", f"projects/{p1.id}/dept_{departments['DEV'].id}")
    f_p2 = storage_service.save_bytes(b"HVAC GA PRJ-2026-002 Rev A\n", "DSN-002-GA_RevA.txt", "text/plain", f"projects/{p2.id}/dept_{departments['DESIGN'].id}")

    r_urs = DocumentRevision(document_id=doc_sales.id, revision_number="A", file_name=f_urs.original_filename, file_path=f_urs.storage_key, file_size=f_urs.file_size, mime_type=f_urs.mime_type, checksum_sha256=f_urs.checksum_sha256, uploaded_by_id=users["sales_1"].id, change_description="Initial handover URS", approval_status="Approved")
    r_q = DocumentRevision(document_id=doc_sales_conf.id, revision_number="A", file_name=f_q.original_filename, file_path=f_q.storage_key, file_size=f_q.file_size, mime_type=f_q.mime_type, checksum_sha256=f_q.checksum_sha256, uploaded_by_id=users["sales_admin"].id, change_description="Commercial quote", approval_status="Approved")
    r_pid_a = DocumentRevision(document_id=doc_design.id, revision_number="A", file_name=f_pid_a.original_filename, file_path=f_pid_a.storage_key, file_size=f_pid_a.file_size, mime_type=f_pid_a.mime_type, checksum_sha256=f_pid_a.checksum_sha256, uploaded_by_id=users["design_1"].id, change_description="Initial P&ID submission", approval_status="Revision Required")
    r_pid_b = DocumentRevision(document_id=doc_design.id, revision_number="B", file_name=f_pid_b.original_filename, file_path=f_pid_b.storage_key, file_size=f_pid_b.file_size, mime_type=f_pid_b.mime_type, checksum_sha256=f_pid_b.checksum_sha256, uploaded_by_id=users["design_1"].id, change_description="Updated PSV-102 isolation valve", approval_status="Submitted for Review")
    r_dev = DocumentRevision(document_id=doc_dev.id, revision_number="A", file_name=f_dev.original_filename, file_path=f_dev.storage_key, file_size=f_dev.file_size, mime_type=f_dev.mime_type, checksum_sha256=f_dev.checksum_sha256, uploaded_by_id=users["dev_1"].id, change_description="Initial development spec", approval_status="Draft")
    r_p2 = DocumentRevision(document_id=doc_p2.id, revision_number="A", file_name=f_p2.original_filename, file_path=f_p2.storage_key, file_size=f_p2.file_size, mime_type=f_p2.mime_type, checksum_sha256=f_p2.checksum_sha256, uploaded_by_id=users["design_2"].id, change_description="Initial HVAC GA", approval_status="Draft")
    db.add_all([r_urs, r_q, r_pid_a, r_pid_b, r_dev, r_p2])
    db.flush()

    doc_sales.current_revision_id = r_urs.id
    doc_sales_conf.current_revision_id = r_q.id
    doc_design.current_revision_id = r_pid_b.id
    doc_dev.current_revision_id = r_dev.id
    doc_p2.current_revision_id = r_p2.id

    db.add(DocumentReview(
        document_id=doc_design.id,
        revision_id=r_pid_a.id,
        reviewer_id=users["design_admin"].id,
        decision="Revision Required",
        remarks="Add PSV-102 manual bypass isolation.",
        previous_status="Submitted for Review",
        new_status="Revision Required",
        reviewed_at=datetime.now(timezone.utc) - timedelta(days=4),
    ))

    # Admin-only Engineering Change Request
    ecr1 = ChangeRequest(
        ecr_code="ECR-2026-001",
        project_id=p1.id,
        title="Upgrade Reactor Jacket Valve to Smart Positioner",
        description="Replace analog pneumatic valve positioner with HART smart diagnostics positioner.",
        reason="Client requested predictive valve diagnostics for batch compliance.",
        requested_by_id=users["sales_admin"].id,
        requesting_department_id=departments["SALES"].id,
        responsible_department_id=departments["DESIGN"].id,
        assigned_admin_id=users["design_admin"].id,
        priority="High",
        date_raised=today - timedelta(days=5),
        target_completion_date=today + timedelta(days=6),
        status="Impact Assessment",
        impact_assessment="Updates DSN-001-PID loop sheet and Development HART scaling block.",
        affected_deliverables="DSN-001-PID, DEV-001-SPEC",
    )
    db.add(ecr1)
    db.flush()
    db.add(ChangeRequestHistory(
        change_request_id=ecr1.id,
        changed_by_id=users["sales_admin"].id,
        previous_status=None,
        new_status="Change Requested",
        notes="Sales Admin raised ECR-2026-001 following client review.",
    ))

    # Man-hours
    db.add_all([
        TimeEntry(user_id=users["sales_1"].id, department_id=departments["SALES"].id, project_id=p1.id, activity_id=a1.id, work_date=today - timedelta(days=12), start_time=time(9, 0), end_time=time(17, 0), break_minutes=60, total_hours=7.0, description="Compiled customer URS and handover package."),
        TimeEntry(user_id=users["design_1"].id, department_id=departments["DESIGN"].id, project_id=p1.id, activity_id=a2.id, work_date=today - timedelta(days=5), start_time=time(9, 30), end_time=time(18, 0), break_minutes=30, total_hours=8.0, description="Drafted Reactor R-101 P&ID Rev B updates."),
        TimeEntry(user_id=users["dev_1"].id, department_id=departments["DEV"].id, project_id=p1.id, activity_id=a3.id, work_date=today - timedelta(days=1), start_time=time(9, 0), end_time=time(17, 30), break_minutes=30, total_hours=8.0, description="Implemented batch sequence state machine."),
        TimeEntry(user_id=users["dev_2"].id, department_id=departments["DEV"].id, project_id=p3.id, activity_id=a7.id, work_date=today - timedelta(days=2), start_time=time(10, 0), end_time=time(16, 30), break_minutes=30, total_hours=6.0, description="Configured OPC-UA tags for MES connector."),
    ])

    # Customer Inputs
    db.add_all([
        CustomerInput(
            project_id=p1.id,
            department_id=departments["SALES"].id,
            description="Confirm cleanroom utility steam pressure (3.5 vs 4.5 bar) for SIP cycle.",
            requested_by_id=users["sales_1"].id,
            client_contact_name="Dr. Elena Rostova (Apex BioPharma)",
            requested_date=today - timedelta(days=6),
            required_by_date=today + timedelta(days=4),
            status="Awaiting Response",
            follow_up_remarks="Needed before Design Freeze milestone.",
        ),
        CustomerInput(
            project_id=p2.id,
            department_id=departments["SALES"].id,
            description="Provide existing AHU controller BACnet IP schedule.",
            requested_by_id=users["sales_1"].id,
            client_contact_name="Henrik Lindqvist (Nordic MedTech)",
            requested_date=today - timedelta(days=8),
            required_by_date=today - timedelta(days=1),
            status="Overdue",
            follow_up_remarks="Follow-up call scheduled with client facilities.",
        ),
    ])

    # Project Comments & Activity Logs & Notifications
    db.add_all([
        Comment(entity_type="project", entity_id=p1.id, project_id=p1.id, department_id=departments["SALES"].id, author_id=users["sales_1"].id, body="Commercial handover uploaded. Design team can proceed with P&ID freeze."),
        Comment(entity_type="project", entity_id=p1.id, project_id=p1.id, department_id=departments["DESIGN"].id, author_id=users["design_1"].id, body="Rev B P&ID uploaded with PSV-102 isolation valve."),
        Notification(user_id=users["design_admin"].id, project_id=p1.id, event_type="PROJECT_CREATED", title="New Project Created: PRJ-2026-001", message="Created By: Arjun Mehta (Sales) | Project: Pharmaceutical Automation System | Your Department: Design"),
        Notification(user_id=users["design_1"].id, project_id=p1.id, event_type="ACTIVITY_ASSIGNED", title="Assigned Activity: Prepare Reactor P&ID", message="You are assigned to 'Prepare Reactor P&ID & Instrument List' on PRJ-2026-001."),
        ActivityLog(project_id=p1.id, department_id=departments["SALES"].id, actor_id=users["sales_admin"].id, action="PROJECT_CREATED", entity_type="project", entity_id=p1.id, details="Sales Admin created PRJ-2026-001 involving Sales, Design, Development, and Validation."),
        ActivityLog(project_id=p1.id, department_id=departments["DESIGN"].id, actor_id=users["design_1"].id, action="DOCUMENT_REVISION_UPLOADED", entity_type="document", entity_id=doc_design.id, details="Uploaded DSN-001-PID Rev B for Design Review."),
    ])

    ensure_project_document_cards(db, p1, users["sales_admin"].id)
    ensure_project_document_cards(db, p2, users["design_admin"].id)
    ensure_project_document_cards(db, p3, users["dev_admin"].id)

    db.commit()
