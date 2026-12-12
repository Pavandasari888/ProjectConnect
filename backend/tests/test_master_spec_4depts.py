from datetime import date, timedelta
from pathlib import Path
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.seed import DEMO_PASSWORD
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> str:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_development_and_validation_cards_rar_pptx_external_links_and_timeline(client: TestClient):
    super_admin = login(client, "superadmin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    dev_admin = login(client, "dev.admin@projectconnect.demo")
    dev_eng1 = login(client, "dev.eng1@projectconnect.demo")
    val_admin = login(client, "val.admin@projectconnect.demo")
    val_eng1 = login(client, "val.eng1@projectconnect.demo")
    sales_exec1 = login(client, "sales.exec1@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(super_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(super_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    # 1. Super Admin (Project Manager) creates a 4-department project
    today = date.today()
    p_res = client.post(
        "/api/projects",
        headers=auth(super_admin),
        json={
            "project_code": f"PRJ-4D-{uuid.uuid4().hex[:6]}",
            "name": "Four Department Automation Project",
            "client_name": "Global Pharma",
            "category": "Turnkey Automation",
            "priority": "High",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=45)),
            "departments": [
                {"department_id": dept_map["SALES"]},
                {"department_id": dept_map["DESIGN"]},
                {"department_id": dept_map["DEV"]},
                {"department_id": dept_map["VAL"]},
            ],
            "members": [
                {"user_id": uid["sales.exec1@projectconnect.demo"]},
                {"user_id": uid["dev.eng1@projectconnect.demo"]},
                {"user_id": uid["val.eng1@projectconnect.demo"]},
            ],
        },
    )
    assert p_res.status_code == 201, p_res.text
    proj_id = p_res.json()["id"]

    # 2. Verify Development predefined cards (Program Backup, HMI Backup) + RAR upload + External Link + Custom Card
    dev_docs = client.get(f"/api/documents?project_id={proj_id}", headers=auth(dev_admin)).json()
    dev_titles = {d["title"] for d in dev_docs if d["department_code"] == "DEV"}
    assert "Program Backup" in dev_titles
    assert "HMI Backup" in dev_titles

    prog_card = next(d for d in dev_docs if d["department_code"] == "DEV" and d["title"] == "Program Backup")
    rar_up = client.post(
        f"/api/documents/{prog_card['id']}/upload",
        headers=auth(dev_eng1),
        files={"file": ("plc_tia_backup.rar", b"Rar!dummy_plc_backup", "application/x-rar-compressed")},
        data={"revision_number": "A", "comment": "Initial TIA Portal PLC backup archive", "status": "Submitted"},
    )
    assert rar_up.status_code == 200, rar_up.text

    hmi_card = next(d for d in dev_docs if d["department_code"] == "DEV" and d["title"] == "HMI Backup")
    link_res = client.post(
        f"/api/documents/{hmi_card['id']}/external-links",
        headers=auth(dev_eng1),
        json={
            "title": "OneDrive HMI Runtime Backup",
            "url": "https://onedrive.live.com/example/hmi-backup",
            "description": "Large WinCC Unified backup folder",
        },
    )
    assert link_res.status_code == 201, link_res.text
    assert len(link_res.json()["external_links"]) == 1

    # Add custom Development card (and block duplicate)
    custom_dev = client.post(
        "/api/documents/cards",
        headers=auth(dev_admin),
        json={"project_id": proj_id, "department_id": dept_map["DEV"], "title": "SCADA Tag Export"},
    )
    assert custom_dev.status_code == 201, custom_dev.text
    dup_dev = client.post(
        "/api/documents/cards",
        headers=auth(dev_admin),
        json={"project_id": proj_id, "department_id": dept_map["DEV"], "title": "SCADA Tag Export"},
    )
    assert dup_dev.status_code == 400

    # 3. Verify Validation predefined cards (DQ, IQ, OQ) + PowerPoint upload + Site File custom card referencing Design doc
    val_docs = client.get(f"/api/documents?project_id={proj_id}", headers=auth(val_admin)).json()
    val_titles = {d["title"] for d in val_docs if d["department_code"] == "VAL"}
    assert "DQ – Design Qualification" in val_titles
    assert "IQ – Installation Qualification" in val_titles
    assert "OQ – Operational Qualification" in val_titles

    dq_card = next(d for d in val_docs if d["department_code"] == "VAL" and d["title"] == "DQ – Design Qualification")
    pptx_up = client.post(
        f"/api/documents/{dq_card['id']}/upload",
        headers=auth(val_eng1),
        files={"file": ("dq_overview.pptx", b"PK\x03\x04pptx_dummy", "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
        data={"revision_number": "A", "comment": "DQ presentation deck uploaded", "status": "Submitted"},
    )
    assert pptx_up.status_code == 200, pptx_up.text

    design_docs = client.get(f"/api/documents?project_id={proj_id}", headers=auth(design_admin)).json()
    dpid_doc = next(d for d in design_docs if d["department_code"] == "DESIGN" and d["title"] == "Detailed P&ID")
    site_file = client.post(
        "/api/documents/cards",
        headers=auth(val_admin),
        json={
            "project_id": proj_id,
            "department_id": dept_map["VAL"],
            "title": "Site File",
            "description": "Validation Site File linked to Detailed P&ID",
            "source_document_id": dpid_doc["id"],
        },
    )
    assert site_file.status_code == 201, site_file.text
    assert site_file.json()["source_document_id"] == dpid_doc["id"]

    # 4. Engineering Changes Register records Dev & Val changes under their respective departments
    reg_dev = client.get(
        f"/api/change-requests/register?project_id={proj_id}&department_id={dept_map['DEV']}",
        headers=auth(dev_admin),
    ).json()
    assert len(reg_dev["records"]) >= 2

    reg_val = client.get(
        f"/api/change-requests/register?project_id={proj_id}&department_id={dept_map['VAL']}",
        headers=auth(val_admin),
    ).json()
    assert len(reg_val["records"]) >= 1

    # 5. Project Timeline shows major milestones only (no engineer assignments or task comments)
    t_res = client.post(
        "/api/tasks",
        headers=auth(dev_admin),
        json={
            "project_id": proj_id,
            "title": "Minor Control Logic Clarification",
            "description": "Should not clutter major timeline.",
            "department_ids": [dept_map["DEV"], dept_map["DESIGN"]],
        },
    )
    assert t_res.status_code == 201

    journey = client.get(f"/api/projects/{proj_id}/journey", headers=auth(super_admin)).json()
    titles = [e["title"] for e in journey["events"]]
    assert any("Project Created" in t for t in titles)
    assert any("Program Backup Submitted" in t for t in titles)
    assert any("DQ – Design Qualification Submitted" in t for t in titles)
    assert not any("Engineer Assigned" in t for t in titles)
    assert not any("Task Created" in t for t in titles)

    # Sales engineer cannot access Development's external links without explicit grant (403); Dev engineer can (200)
    assert client.get(f"/api/documents/{hmi_card['id']}/external-links", headers=auth(sales_exec1)).status_code == 403
    assert client.get(f"/api/documents/{hmi_card['id']}/external-links", headers=auth(dev_eng1)).status_code == 200


def test_department_invitation_and_approval_workflow(client: TestClient):
    dev_admin = login(client, "dev.admin@projectconnect.demo")
    val_admin = login(client, "val.admin@projectconnect.demo")
    val_eng1 = login(client, "val.eng1@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(dev_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(dev_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    today = date.today()
    p_res = client.post(
        "/api/projects",
        headers=auth(dev_admin),
        json={
            "project_code": f"PRJ-INV-{uuid.uuid4().hex[:6]}",
            "name": "Department Invitation Approval Project",
            "client_name": "MedTech",
            "category": "Automation",
            "priority": "Medium",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=30)),
            "departments": [{"department_id": dept_map["DEV"]}],
            "members": [],
        },
    )
    assert p_res.status_code == 201, p_res.text
    proj_id = p_res.json()["id"]

    # Dev Manager invites Validation -> Validation has NO access before approval!
    inv_res = client.post(
        f"/api/projects/{proj_id}/department-invitations",
        headers=auth(dev_admin),
        json={"department_id": dept_map["VAL"], "notes": "Need Validation for IQ/OQ"},
    )
    assert inv_res.status_code == 201, inv_res.text
    inv_id = inv_res.json()["id"]

    assert client.get(f"/api/projects/{proj_id}", headers=auth(val_admin)).status_code == 403
    assert client.get(f"/api/projects/{proj_id}", headers=auth(val_eng1)).status_code == 403

    # Validation Manager sees pending invitation and approves it
    my_invs = client.get("/api/projects/department-invitations/mine?status=Pending", headers=auth(val_admin)).json()
    assert any(i["id"] == inv_id for i in my_invs)

    # Dev Manager cannot approve on behalf of Validation (403)
    assert client.post(
        f"/api/projects/{proj_id}/department-invitations/{inv_id}/respond",
        headers=auth(dev_admin),
        json={"decision": "Approved"},
    ).status_code == 403

    resp = client.post(
        f"/api/projects/{proj_id}/department-invitations/{inv_id}/respond",
        headers=auth(val_admin),
        json={"decision": "Approved", "notes": "Validation team ready"},
    )
    assert resp.status_code == 200, resp.text

    # Now Validation Manager has access, while individual engineer still needs explicit assignment
    assert client.get(f"/api/projects/{proj_id}", headers=auth(val_admin)).status_code == 200
    assert client.get(f"/api/projects/{proj_id}", headers=auth(val_eng1)).status_code == 403

    assign_res = client.post(
        f"/api/projects/{proj_id}/members",
        headers=auth(val_admin),
        json={"user_id": uid["val.eng1@projectconnect.demo"], "project_role": "Validation Engineer"},
    )
    assert assign_res.status_code == 200, assign_res.text
    assert client.get(f"/api/projects/{proj_id}", headers=auth(val_eng1)).status_code == 200
