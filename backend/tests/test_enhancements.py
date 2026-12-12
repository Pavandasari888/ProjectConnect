from datetime import date, timedelta
from pathlib import Path
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.migrations import ensure_schema_columns
from app.db.seed import DEMO_PASSWORD
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str) -> str:
    r = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_full_enhancement_workflows_and_rbac(client: TestClient):
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    dev_admin = login(client, "dev.admin@projectconnect.demo")
    val_admin = login(client, "val.admin@projectconnect.demo")
    sales_eng1 = login(client, "sales.exec1@projectconnect.demo")
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    dev_eng1 = login(client, "dev.eng1@projectconnect.demo")
    dev_eng2 = login(client, "dev.eng2@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(sales_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(sales_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    # 1. Sales Admin creates a new project assigning ONLY Sales & Design
    create_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": "PRJ-ENH-2026",
            "name": "Bioreactor Control Skid Automation",
            "client_name": "Helios LifeSciences",
            "description": "End-to-end Sales -> Design IPDS -> Development enhancement verification.",
            "category": "Bioprocess Automation",
            "start_date": date.today().isoformat(),
            "expected_completion_date": (date.today() + timedelta(days=45)).isoformat(),
            "priority": "High",
            "departments": [
                {"department_id": dept_map["SALES"]},
                {"department_id": dept_map["DESIGN"]},
            ],
            "members": [
                {"user_id": uid["sales.exec1@projectconnect.demo"], "project_role": "Sales Lead"},
                {"user_id": uid["design.eng1@projectconnect.demo"], "project_role": "Design Lead"},
            ],
        },
    )
    assert create_res.status_code == 201, create_res.text
    project = create_res.json()
    pid = project["id"]

    # Check Dev Admin and Val Admin received PROJECT_CREATED_OPPORTUNITY notifications with full metadata
    dev_notifs = client.get("/api/notifications", headers=auth(dev_admin)).json()["items"]
    val_notifs = client.get("/api/notifications", headers=auth(val_admin)).json()["items"]
    dev_opp = next((n for n in dev_notifs if n["event_type"] == "PROJECT_CREATED_OPPORTUNITY" and n["project_id"] == pid), None)
    val_opp = next((n for n in val_notifs if n["event_type"] == "PROJECT_CREATED_OPPORTUNITY" and n["project_id"] == pid), None)
    assert dev_opp is not None
    assert val_opp is not None
    assert "PRJ-ENH-2026" in dev_opp["message"]
    assert "Helios LifeSciences" in dev_opp["message"]
    assert "Sales" in dev_opp["message"]

    # 2. Strict RBAC: Receiving notification does NOT grant project access to Dev Admin or Dev Eng1 yet
    assert client.get(f"/api/projects/{pid}", headers=auth(dev_admin)).status_code == 403
    assert client.get(f"/api/documents?project_id={pid}", headers=auth(dev_admin)).status_code == 403
    assert client.get(f"/api/activities?project_id={pid}", headers=auth(dev_admin)).status_code == 403
    assert client.get(f"/api/projects/{pid}", headers=auth(dev_eng1)).status_code == 403

    # Dev Admin CAN view limited invitation preview without leaking docs/activities
    prev_res = client.get(f"/api/projects/{pid}/invitation-preview", headers=auth(dev_admin))
    assert prev_res.status_code == 200, prev_res.text
    prev = prev_res.json()
    assert prev["project_code"] == "PRJ-ENH-2026"
    assert prev["already_participating"] is False

    # 3. Dev Admin formally participates and assigns dev.eng1 (not dev.eng2)
    part_res = client.post(
        f"/api/projects/{pid}/participate",
        headers=auth(dev_admin),
        json={"employee_ids": [uid["dev.eng1@projectconnect.demo"]]},
    )
    assert part_res.status_code == 200, part_res.text
    assert "DEV" in part_res.json()["involved_department_codes"]

    # Now Dev Admin and assigned Dev Eng1 have access; unassigned Dev Eng2 still cannot access project
    assert client.get(f"/api/projects/{pid}", headers=auth(dev_admin)).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=auth(dev_eng1)).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=auth(dev_eng2)).status_code == 403

    dev_eng1_notifs = client.get("/api/notifications", headers=auth(dev_eng1)).json()["items"]
    assert any(n["project_id"] == pid and n["event_type"] == "EMPLOYEE_ASSIGNED" for n in dev_eng1_notifs)

    # 4 & 5. Verify 6 Empty Sales Cards and 5 Empty Design Cards auto-created
    docs_res = client.get(f"/api/documents?project_id={pid}", headers=auth(sales_eng1))
    assert docs_res.status_code == 200, docs_res.text
    all_docs = docs_res.json()
    sales_cards = [d for d in all_docs if d["department_code"] == "SALES" and d["is_placeholder_card"]]
    design_cards = [d for d in all_docs if d["department_code"] == "DESIGN" and d["is_placeholder_card"]]

    assert [c["title"] for c in sorted(sales_cards, key=lambda x: x["card_order"])] == [
        "Purchase Order (PO)",
        "Commercial Offer",
        "BOM – Automation",
        "BOM – Mechanical",
        "P&ID",
        "I/O Budget",
    ]
    assert [c["title"] for c in sorted(design_cards, key=lambda x: x["card_order"])] == [
        "Detailed P&ID",
        "MIL",
        "Control Logic",
        "Authentication Matrix",
        "Panel Drawing",
    ]
    assert all(c["current_revision_id"] is None and c["status"] == "Not Started" for c in sales_cards + design_cards)

    # 6. Mandatory comment check + File upload on Sales PO card + Rev B preserves Rev A
    po_card = next(c for c in sales_cards if c["title"] == "Purchase Order (PO)")
    bad_upload = client.post(
        f"/api/documents/{po_card['id']}/upload",
        headers=auth(sales_eng1),
        data={"revision_number": "A", "comment": "hi", "status": "Submitted"},
        files={"file": ("PO_RevA.pdf", b"%PDF-1.4 PO Rev A", "application/pdf")},
    )
    assert bad_upload.status_code == 400

    # Design engineer CANNOT upload to a Sales card
    forbidden_upload = client.post(
        f"/api/documents/{po_card['id']}/upload",
        headers=auth(design_eng1),
        data={"revision_number": "A", "comment": "Design unauthorized try", "status": "Submitted"},
        files={"file": ("PO_hack.pdf", b"bad", "application/pdf")},
    )
    assert forbidden_upload.status_code == 403

    up_a = client.post(
        f"/api/documents/{po_card['id']}/upload",
        headers=auth(sales_eng1),
        data={"revision_number": "A", "comment": "Initial signed customer PO uploaded", "status": "Submitted"},
        files={"file": ("PO_RevA.pdf", b"PO Rev A content", "application/pdf")},
    )
    assert up_a.status_code == 200, up_a.text
    rev_a_id = up_a.json()["current_revision_id"]

    up_b = client.post(
        f"/api/documents/{po_card['id']}/upload",
        headers=auth(sales_eng1),
        data={"revision_number": "B", "comment": "Updated PO delivery schedule", "status": "Completed"},
        files={"file": ("PO_RevB.pdf", b"PO Rev B content", "application/pdf")},
    )
    assert up_b.status_code == 200, up_b.text
    po_detail = client.get(f"/api/documents/{po_card['id']}", headers=auth(sales_eng1)).json()
    assert po_detail["revision_count"] == 2
    assert len(po_detail["revisions"]) == 2
    # Both Rev A and Rev B remain downloadable
    assert client.get(f"/api/documents/{po_card['id']}/revisions/{rev_a_id}/download", headers=auth(sales_eng1)).status_code == 200

    # 7. Update status & comment WITHOUT uploading a file on Commercial Offer -> Pending, then Completed
    co_card = next(c for c in sales_cards if c["title"] == "Commercial Offer")
    patch_co = client.patch(
        f"/api/documents/{co_card['id']}",
        headers=auth(sales_eng1),
        json={"status": "Pending", "comment": "Awaiting final finance discount signoff"},
    )
    assert patch_co.status_code == 200, patch_co.text
    assert patch_co.json()["status"] == "Pending"
    assert len(patch_co.json()["status_history"]) >= 1

    # 8. Attempt Sales Handover before all 6 Sales cards are complete -> MUST fail cleanly (400)
    early_handover = client.post(
        f"/api/projects/{pid}/sales-handover",
        headers=auth(sales_admin),
        json={"handover_comment": "Trying early handover"},
    )
    assert early_handover.status_code == 400
    assert "Purchase Order (PO)" not in early_handover.json()["detail"]
    assert "Not Started" in early_handover.json()["detail"]

    # Complete remaining Sales cards: upload files to CO, BOM-A, P&ID, mark BOM-M & I/O Budget as Not Available
    for c in [co_card, *(x for x in sales_cards if x["title"] in ("BOM – Automation", "P&ID"))]:
        r = client.post(
            f"/api/documents/{c['id']}/upload",
            headers=auth(sales_eng1),
            data={"revision_number": "A", "comment": f"Approved {c['title']} package", "status": "Approved"},
            files={"file": (f"{c['document_number']}.txt", b"sales deliverable", "text/plain")},
        )
        assert r.status_code == 200, r.text

    for c in [x for x in sales_cards if x["title"] in ("BOM – Mechanical", "I/O Budget")]:
        r = client.patch(
            f"/api/documents/{c['id']}",
            headers=auth(sales_eng1),
            json={"status": "Not Available", "comment": f"No {c['title']} applicable for scope"},
        )
        assert r.status_code == 200, r.text

    # Non-Sales admin / employee cannot trigger sales-handover
    assert (
        client.post(
            f"/api/projects/{pid}/sales-handover",
            headers=auth(sales_eng1),
            json={"handover_comment": "Employee handover blocked"},
        ).status_code
        == 403
    )

    # 9. Sales Admin completes Sales & Handover to Design (IPDS)
    handover_res = client.post(
        f"/api/projects/{pid}/sales-handover",
        headers=auth(sales_admin),
        json={"handover_comment": "All commercial & baseline technical inputs finalized for Design kickoff."},
    )
    assert handover_res.status_code == 200, handover_res.text
    proj_after_ho = handover_res.json()
    assert proj_after_ho["status"] == "Active"  # Overall project remains open!
    sales_dept_ov = next(d for d in proj_after_ho["departments"] if d["code"] == "SALES")
    assert sales_dept_ov["dept_status"] == "Completed"
    assert sales_dept_ov["completed_at"] is not None

    # Verify explicit IPDS Milestone (not a document card)
    milestones = client.get(f"/api/projects/{pid}/milestones", headers=auth(design_admin)).json()
    ipds_ms = next((m for m in milestones if m["milestone_type"] == "IPDS"), None)
    assert ipds_ms is not None
    assert ipds_ms["preceding_department"] == "Sales"
    assert ipds_ms["department_code"] == "DESIGN"
    assert ipds_ms["status"] == "Completed"

    # Design Admin notified & can acknowledge handover
    design_notifs = client.get("/api/notifications", headers=auth(design_admin)).json()["items"]
    assert any(n["project_id"] == pid and n["event_type"] == "SALES_HANDOVER_IPDS" for n in design_notifs)
    ack_res = client.post(f"/api/projects/{pid}/design-acknowledge-handover", headers=auth(design_admin))
    assert ack_res.status_code == 200, ack_res.text

    # 10. Design Engineer uploads to Detailed P&ID and flags missing Sales input notifying Sales
    dpid_card = next(c for c in design_cards if c["title"] == "Detailed P&ID")
    ctrl_card = next(c for c in design_cards if c["title"] == "Control Logic")
    assert (
        client.post(
            f"/api/documents/{dpid_card['id']}/upload",
            headers=auth(design_eng1),
            data={"revision_number": "A", "comment": "Initial Detailed P&ID Rev A draft", "status": "Submitted"},
            files={"file": ("DPID_RevA.txt", b"Detailed PID", "text/plain")},
        ).status_code
        == 200
    )

    flag_res = client.patch(
        f"/api/documents/{ctrl_card['id']}",
        headers=auth(design_eng1),
        json={
            "status": "Pending",
            "comment": "Need final safety interlock setpoint from Sales",
            "missing_input_reason": "Confirm reactor high-temp interlock limit",
            "notify_department_id": dept_map["SALES"],
            "waiting_for_department_id": dept_map["SALES"],
        },
    )
    assert flag_res.status_code == 200, flag_res.text
    assert flag_res.json()["missing_input_reason"] == "Confirm reactor high-temp interlock limit"
    sales_notifs = client.get("/api/notifications", headers=auth(sales_admin)).json()["items"]
    assert any(n["project_id"] == pid and n["event_type"] == "MISSING_INPUT_FLAGGED" for n in sales_notifs)

    # 11. Activity Edit After Creation, RBAC on dates, Attachments & History
    act_create = client.post(
        "/api/activities",
        headers=auth(design_admin),
        json={
            "project_id": pid,
            "department_id": dept_map["DESIGN"],
            "title": "Draft Detailed P&ID Loop Sheet",
            "description": "Initial instrument loop drawing",
            "priority": "Medium",
            "weight": 20,
            "planned_hours": 16,
            "due_date": (date.today() + timedelta(days=10)).isoformat(),
            "assignee_ids": [uid["design.eng1@projectconnect.demo"]],
        },
    )
    assert act_create.status_code == 201, act_create.text
    act_id = act_create.json()["id"]

    # Design Admin edits title, priority, due_date, notes
    admin_edit = client.patch(
        f"/api/activities/{act_id}",
        headers=auth(design_admin),
        json={
            "title": "Draft Detailed P&ID & HART Loop Sheet",
            "priority": "High",
            "due_date": (date.today() + timedelta(days=12)).isoformat(),
            "change_comment": "Expanded scope to include HART tags",
        },
    )
    assert admin_edit.status_code == 200, admin_edit.text

    # Employee CANNOT modify due_date / assignees (403), CAN modify progress/notes
    emp_bad_edit = client.patch(
        f"/api/activities/{act_id}",
        headers=auth(design_eng1),
        json={"due_date": (date.today() + timedelta(days=30)).isoformat()},
    )
    assert emp_bad_edit.status_code == 403

    emp_good_edit = client.patch(
        f"/api/activities/{act_id}",
        headers=auth(design_eng1),
        json={
            "status": "In Progress",
            "progress_percent": 50,
            "completion_notes": "Loop diagrams 50% complete",
            "change_comment": "Progress update by engineer",
        },
    )
    assert emp_good_edit.status_code == 200, emp_good_edit.text

    # Activity Attachment upload & download
    att_res = client.post(
        f"/api/activities/{act_id}/attachments",
        headers=auth(design_eng1),
        data={"notes": "Loop markup PDF"},
        files={"file": ("loop_markup.txt", b"markup notes", "text/plain")},
    )
    assert att_res.status_code == 201, att_res.text
    att_id = att_res.json()["id"]
    assert client.get(f"/api/activities/{act_id}/attachments/{att_id}/download", headers=auth(design_eng1)).status_code == 200

    # Activity History contains field-level diff records
    act_hist = client.get(f"/api/activities/{act_id}/history", headers=auth(design_admin)).json()
    changed_fields = {h["field_name"] for h in act_hist}
    assert {"title", "priority", "due_date", "status", "progress_percent", "completion_notes", "attachment"} <= changed_fields

    # Employee still cannot access ECM
    assert client.get(f"/api/change-requests?project_id={pid}", headers=auth(design_eng1)).status_code == 403

    # 12. Project Timeline Chronological Journey Verification
    journey_res = client.get(f"/api/projects/{pid}/journey", headers=auth(design_admin))
    assert journey_res.status_code == 200, journey_res.text
    journey = journey_res.json()
    assert journey["ipds_reached"] is True
    assert journey["ipds_timestamp"] is not None
    titles = " | ".join(e["title"] for e in journey["events"])
    assert "Project Created" in titles
    assert "IPDS" in titles
    assert "Design Handover Received" in titles
    assert any(e["stage_type"] == "document" for e in journey["events"])
    assert any(e["stage_type"] == "activity" for e in journey["events"])


def test_existing_database_migration_preserves_data(tmp_path):
    """Verify ensure_schema_columns safely upgrades an older SQLite database without losing rows."""
    db_file = tmp_path / "legacy_v2.db"
    raw = sqlite3.connect(db_file)
    raw.executescript(
        """
        CREATE TABLE project_departments (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            department_id INTEGER NOT NULL,
            dept_status VARCHAR(40) NOT NULL DEFAULT 'Active'
        );
        INSERT INTO project_departments (id, project_id, department_id, dept_status) VALUES (1, 10, 1, 'Active');

        CREATE TABLE project_milestones (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            department_id INTEGER NOT NULL,
            title VARCHAR(200) NOT NULL,
            due_date DATE NOT NULL,
            status VARCHAR(40) NOT NULL DEFAULT 'Pending'
        );
        INSERT INTO project_milestones (id, project_id, department_id, title, due_date, status)
        VALUES (1, 10, 2, 'Design Freeze', '2026-06-01', 'Pending');

        CREATE TABLE documents (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            department_id INTEGER NOT NULL,
            document_number VARCHAR(80) NOT NULL,
            title VARCHAR(220) NOT NULL,
            status VARCHAR(40) NOT NULL DEFAULT 'Draft'
        );
        INSERT INTO documents (id, project_id, department_id, document_number, title, status)
        VALUES (1, 10, 1, 'SLS-001', 'Legacy Quotation', 'Approved');

        CREATE TABLE activities (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            department_id INTEGER NOT NULL,
            title VARCHAR(200) NOT NULL,
            due_date DATE NOT NULL,
            status VARCHAR(40) NOT NULL DEFAULT 'In Progress'
        );
        INSERT INTO activities (id, project_id, department_id, title, due_date, status)
        VALUES (1, 10, 1, 'Legacy Task', '2026-06-15', 'In Progress');
        """
    )
    raw.commit()
    raw.close()

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    ensure_schema_columns(engine)

    with engine.connect() as conn:
        assert conn.execute(text("SELECT title, status FROM documents WHERE id = 1")).fetchone() == ("Legacy Quotation", "Approved")
        assert conn.execute(text("SELECT is_placeholder_card, card_order FROM documents WHERE id = 1")).fetchone() == (0, 0)
        assert conn.execute(text("SELECT milestone_type FROM project_milestones WHERE id = 1")).scalar() == "STANDARD"
        assert conn.execute(text("SELECT completion_notes FROM activities WHERE id = 1")).scalar() is None
    engine.dispose()
