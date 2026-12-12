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

from app.db.migrations import consolidate_customer_data_cards, ensure_schema_columns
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


def test_project_admin_doc_permissions_and_customer_data(client: TestClient):
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    dev_admin = login(client, "dev.admin@projectconnect.demo")
    sales_exec1 = login(client, "sales.exec1@projectconnect.demo")
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    design_eng2 = login(client, "design.eng2@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(sales_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(sales_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    # 1. Standalone Activities API removed (404)
    assert client.get("/api/activities", headers=auth(sales_admin)).status_code == 404

    # 2. Create Project A (Sales + Design) and Project B (Sales only)
    pa_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": "PRJ-V4-A",
            "name": "Delta Sterile Bioreactor",
            "client_name": "Helios Bio",
            "start_date": date.today().isoformat(),
            "expected_completion_date": (date.today() + timedelta(days=30)).isoformat(),
            "priority": "High",
            "departments": [{"department_id": dept_map["SALES"]}, {"department_id": dept_map["DESIGN"]}],
            "members": [
                {"user_id": uid["sales.exec1@projectconnect.demo"], "project_role": "Sales Lead"},
                {"user_id": uid["design.eng1@projectconnect.demo"], "project_role": "Design Lead"},
                {"user_id": uid["design.eng2@projectconnect.demo"], "project_role": "Design Support"},
            ],
        },
    )
    assert pa_res.status_code == 201, pa_res.text
    pa_id = pa_res.json()["id"]

    pb_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": "PRJ-V4-B",
            "name": "Gamma Isolator",
            "client_name": "Nordic Pharma",
            "start_date": date.today().isoformat(),
            "expected_completion_date": (date.today() + timedelta(days=40)).isoformat(),
            "priority": "Medium",
            "departments": [{"department_id": dept_map["SALES"]}],
            "members": [{"user_id": uid["sales.exec1@projectconnect.demo"], "project_role": "Sales Lead"}],
        },
    )
    assert pb_res.status_code == 201, pb_res.text
    pb_id = pb_res.json()["id"]

    # 3. Sales Customer Data consolidation: 4 cards, NO separate Automation/Mechanical BOM or I/O Budget cards
    sales_docs = client.get(f"/api/documents?project_id={pa_id}", headers=auth(sales_exec1)).json()
    sales_titles = {d["title"] for d in sales_docs if d["department_code"] == "SALES" and d["is_placeholder_card"]}
    assert sales_titles == {"Purchase Order (PO)", "Commercial Offer", "P&ID", "Customer Data"}
    assert "BOM – Automation" not in sales_titles
    assert "BOM – Mechanical" not in sales_titles
    assert "I/O Budget" not in sales_titles

    # Upload Automation BOM, Mechanical BOM, and I/O Budget into the single Customer Data card
    cdata = next(d for d in sales_docs if d["title"] == "Customer Data")
    for rev_tag, sub_cat, fname in [
        ("BOMA-1", "BOM – Automation", "auto_bom.xlsx"),
        ("BOMM-1", "BOM – Mechanical", "mech_bom.xlsx"),
        ("IOB-1", "I/O Budget", "io_budget.xlsx"),
    ]:
        up = client.post(
            f"/api/documents/{cdata['id']}/upload",
            headers=auth(sales_exec1),
            data={"revision_number": rev_tag, "sub_category": sub_cat, "comment": f"Uploaded {sub_cat}", "status": "Submitted"},
            files={"file": (fname, b"excel bytes", "application/octet-stream")},
        )
        assert up.status_code == 200, up.text
    cdata_detail = client.get(f"/api/documents/{cdata['id']}", headers=auth(sales_exec1)).json()
    assert cdata_detail["revision_count"] == 3
    assert {r["sub_category"] for r in cdata_detail["revisions"]} == {"BOM – Automation", "BOM – Mechanical", "I/O Budget"}

    # 4. Department-Owned Document Access Control
    po_card = next(d for d in sales_docs if d["title"] == "Purchase Order (PO)")
    po_up = client.post(
        f"/api/documents/{po_card['id']}/upload",
        headers=auth(sales_exec1),
        data={"revision_number": "A", "comment": "Signed customer PO", "status": "Approved"},
        files={"file": ("PO_Signed.pdf", b"%PDF-1.4 PO", "application/pdf")},
    )
    assert po_up.status_code == 200, po_up.text
    po_rev_id = po_up.json()["current_revision_id"]

    # Design Admin & Design Engineers CANNOT see unshared Sales PO card anywhere!
    design_visible_docs = client.get(f"/api/documents?project_id={pa_id}", headers=auth(design_eng1)).json()
    assert all(d["id"] != po_card["id"] for d in design_visible_docs)
    assert client.get(f"/api/documents/{po_card['id']}", headers=auth(design_eng1)).status_code == 403
    assert client.get(f"/api/documents/{po_card['id']}/revisions/{po_rev_id}/download", headers=auth(design_eng1)).status_code == 403
    ov_design = client.get(f"/api/projects/{pa_id}/overview-summary", headers=auth(design_eng1)).json()
    sales_in_ov = next(d for d in ov_design["departments"] if d["code"] == "SALES")
    assert all(x["id"] != po_card["id"] for x in sales_in_ov["deliverables"])

    # Design Admin CANNOT grant itself access to a Sales document (403)!
    assert (
        client.post(
            f"/api/documents/{po_card['id']}/permissions",
            headers=auth(design_admin),
            json={"user_id": uid["design.admin@projectconnect.demo"], "access_level": "Edit"},
        ).status_code
        == 403
    )

    # Sales Admin grants View-only to design.eng1 -> can view card, CANNOT download (403)
    grant_view = client.post(
        f"/api/documents/{po_card['id']}/permissions",
        headers=auth(sales_admin),
        json={"user_id": uid["design.eng1@projectconnect.demo"], "access_level": "View"},
    )
    assert grant_view.status_code == 200, grant_view.text
    assert client.get(f"/api/documents/{po_card['id']}", headers=auth(design_eng1)).status_code == 200
    assert client.get(f"/api/documents/{po_card['id']}/revisions/{po_rev_id}/download", headers=auth(design_eng1)).status_code == 403
    # Other Design engineer (design.eng2) still has No Access!
    assert client.get(f"/api/documents/{po_card['id']}", headers=auth(design_eng2)).status_code == 403

    # Upgrade design.eng1 to Download -> download succeeds; revoke -> immediately blocked (403)!
    grant_dl = client.post(
        f"/api/documents/{po_card['id']}/permissions",
        headers=auth(sales_admin),
        json={"user_id": uid["design.eng1@projectconnect.demo"], "access_level": "Download"},
    )
    assert grant_dl.status_code == 200
    perm_id = grant_dl.json()["permissions"][0]["id"]
    assert client.get(f"/api/documents/{po_card['id']}/revisions/{po_rev_id}/download", headers=auth(design_eng1)).status_code == 200

    assert client.delete(f"/api/documents/{po_card['id']}/permissions/{perm_id}", headers=auth(sales_admin)).status_code == 200
    assert client.get(f"/api/documents/{po_card['id']}", headers=auth(design_eng1)).status_code == 403
    assert client.get(f"/api/documents/{po_card['id']}/revisions/{po_rev_id}/download", headers=auth(design_eng1)).status_code == 403

    # 5. Complete Sales & Handover -> IPDS stays Not Started under Design until Design acknowledges
    for c in [x for x in sales_docs if x["department_code"] == "SALES" and x["is_placeholder_card"] and x["title"] in ("Commercial Offer", "P&ID")]:
        assert (
            client.post(
                f"/api/documents/{c['id']}/upload",
                headers=auth(sales_exec1),
                data={"revision_number": "A", "comment": f"Approved {c['title']}", "status": "Approved"},
                files={"file": (f"{c['document_number']}.txt", b"ok", "text/plain")},
            ).status_code
            == 200
        )
    assert (
        client.post(
            f"/api/projects/{pa_id}/sales-handover",
            headers=auth(sales_admin),
            json={"handover_comment": "Sales complete, ready for Design."},
        ).status_code
        == 200
    )
    ipds = next(
        m for m in client.get(f"/api/projects/{pa_id}/milestones", headers=auth(design_admin)).json() if m["milestone_type"] == "IPDS"
    )
    assert ipds["department_code"] == "DESIGN"
    assert ipds["status"] == "Not Started"
    assert client.post(f"/api/projects/{pa_id}/design-acknowledge-handover", headers=auth(design_admin)).status_code == 200

    # 6. Project Settings, Department Removal (revokes access, preserves history), and Deletion
    # Employee cannot edit or delete project (403)
    assert client.patch(f"/api/projects/{pa_id}", headers=auth(sales_exec1), json={"name": "Hack"}).status_code == 403
    assert client.request("DELETE", f"/api/projects/{pa_id}", headers=auth(sales_exec1), json={"confirm_project_name": "Delta Sterile Bioreactor"}).status_code == 403

    # Manager edits project name & code
    upd_proj = client.patch(
        f"/api/projects/{pa_id}",
        headers=auth(sales_admin),
        json={"name": "Delta Sterile Bioreactor v2", "priority": "Critical"},
    )
    assert upd_proj.status_code == 200
    assert upd_proj.json()["name"] == "Delta Sterile Bioreactor v2"

    # Remove Design department -> revokes Design Admin & Design Eng access immediately!
    rem_dept = client.delete(f"/api/projects/{pa_id}/departments/{dept_map['DESIGN']}", headers=auth(sales_admin))
    assert rem_dept.status_code == 200
    assert "DESIGN" not in rem_dept.json()["involved_department_codes"]
    assert client.get(f"/api/projects/{pa_id}", headers=auth(design_admin)).status_code == 403
    assert client.get(f"/api/projects/{pa_id}", headers=auth(design_eng1)).status_code == 403
    # Historical records preserved (Sales still sees Design docs/milestones in DB)
    assert len(client.get(f"/api/projects/{pa_id}/milestones", headers=auth(sales_admin)).json()) >= 1

    # Delete Project B requires exact project name confirmation
    bad_del = client.request(
        "DELETE",
        f"/api/projects/{pb_id}",
        headers=auth(sales_admin),
        json={"confirm_project_name": "Wrong Name"},
    )
    assert bad_del.status_code == 400
    good_del = client.request(
        "DELETE",
        f"/api/projects/{pb_id}",
        headers=auth(sales_admin),
        json={"confirm_project_name": "Gamma Isolator", "reason": "Duplicate test entry"},
    )
    assert good_del.status_code == 200
    assert client.get(f"/api/projects/{pb_id}", headers=auth(sales_admin)).status_code == 404


def test_legacy_sqlite_migration_and_customer_data_consolidation(tmp_path):
    db_file = tmp_path / "legacy_v3_to_v4.db"
    raw = sqlite3.connect(db_file)
    raw.executescript(
        """
        CREATE TABLE departments (id INTEGER PRIMARY KEY, code VARCHAR(20) NOT NULL, name VARCHAR(100) NOT NULL);
        INSERT INTO departments (id, code, name) VALUES (1, 'SALES', 'Sales');

        CREATE TABLE projects (id INTEGER PRIMARY KEY, project_code VARCHAR(40) NOT NULL, name VARCHAR(200) NOT NULL);
        INSERT INTO projects (id, project_code, name) VALUES (1, 'PRJ-2026-001', 'Legacy Project');

        CREATE TABLE documents (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL,
            department_id INTEGER NOT NULL,
            document_number VARCHAR(80) NOT NULL,
            title VARCHAR(220) NOT NULL,
            category VARCHAR(80) NOT NULL,
            status VARCHAR(40) NOT NULL DEFAULT 'Draft',
            current_revision_id INTEGER,
            created_by_id INTEGER NOT NULL,
            card_order INTEGER NOT NULL DEFAULT 0
        );
        INSERT INTO documents (id, project_id, department_id, document_number, title, category, status, current_revision_id, created_by_id)
        VALUES
            (10, 1, 1, 'SLS-001-BOMA', 'BOM – Automation', 'BOM – Automation', 'Submitted', 100, 1),
            (11, 1, 1, 'SLS-001-BOMM', 'BOM – Mechanical', 'BOM – Mechanical', 'Submitted', 101, 1),
            (12, 1, 1, 'SLS-001-IOB', 'I/O Budget', 'I/O Budget', 'Submitted', 102, 1);

        CREATE TABLE document_revisions (
            id INTEGER PRIMARY KEY,
            document_id INTEGER NOT NULL,
            revision_number VARCHAR(20) NOT NULL,
            file_name VARCHAR(255) NOT NULL
        );
        INSERT INTO document_revisions (id, document_id, revision_number, file_name)
        VALUES
            (100, 10, 'A', 'auto_bom.xlsx'),
            (101, 11, 'A', 'mech_bom.xlsx'),
            (102, 12, 'A', 'io_budget.xlsx');

        CREATE TABLE document_permissions (
            id INTEGER PRIMARY KEY,
            document_id INTEGER NOT NULL,
            department_id INTEGER,
            user_id INTEGER,
            can_view BOOLEAN NOT NULL DEFAULT 1,
            can_edit BOOLEAN NOT NULL DEFAULT 0,
            granted_by_id INTEGER NOT NULL
        );
        """
    )
    raw.commit()
    raw.close()

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    ensure_schema_columns(engine)
    consolidate_customer_data_cards(engine)

    with engine.connect() as conn:
        docs = conn.execute(text("SELECT id, title FROM documents ORDER BY id")).fetchall()
        assert len(docs) == 1
        assert docs[0][1] == "Customer Data"
        revs = conn.execute(text("SELECT file_name, sub_category FROM document_revisions ORDER BY id")).fetchall()
        assert len(revs) == 3
        assert {r[1] for r in revs} == {"BOM – Automation", "BOM – Mechanical", "I/O Budget"}
    engine.dispose()
