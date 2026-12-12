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


def test_man_hours_removed_and_engineering_changes_register(client: TestClient):
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    design_eng2 = login(client, "design.eng2@projectconnect.demo")
    dev_admin = login(client, "dev.admin@projectconnect.demo")

    # 1. Man-Hours endpoints & fields removed across profiles
    assert client.get("/api/time-entries", headers=auth(sales_admin)).status_code == 404
    assert client.post("/api/time-entries", headers=auth(design_eng1), json={}).status_code == 404

    dash_res = client.get("/api/dashboard", headers=auth(design_eng1))
    assert dash_res.status_code == 200, dash_res.text
    dash = dash_res.json()
    assert "my_man_hours" not in dash["kpis"]

    rep = client.get("/api/reports/overview", headers=auth(sales_admin)).json()
    assert "employees" not in rep
    if rep["projects"]:
        assert "planned_hours" not in rep["projects"][0]
        assert "actual_hours" not in rep["projects"][0]

    # 2. Create project with Sales, Design, Dev and engineers
    depts = client.get("/api/departments", headers=auth(sales_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(sales_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    today = date.today()
    p_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": f"PRJ-REQ-{uuid.uuid4().hex[:6]}",
            "name": "Change Register & Client Input Project",
            "client_name": "Acme Pharma",
            "category": "Automation",
            "priority": "High",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=30)),
            "departments": [
                {"department_id": dept_map["SALES"]},
                {"department_id": dept_map["DESIGN"]},
                {"department_id": dept_map["DEV"]},
            ],
            "members": [
                {"user_id": uid["sales.exec1@projectconnect.demo"]},
                {"user_id": uid["design.eng1@projectconnect.demo"]},
                {"user_id": uid["design.eng2@projectconnect.demo"]},
            ],
        },
    )
    assert p_res.status_code == 201, p_res.text
    proj_id = p_res.json()["id"]

    # 3. Create a Task in Design + Dev to link a document revision
    t_res = client.post(
        "/api/tasks",
        headers=auth(design_admin),
        json={
            "project_id": proj_id,
            "title": "Update P&ID for Interlock",
            "description": "Revise P&ID and link to Engineering Changes.",
            "department_ids": [dept_map["DESIGN"], dept_map["DEV"]],
        },
    )
    assert t_res.status_code == 201, t_res.text
    task_id = t_res.json()["id"]

    # 4. Design uploads Detailed P&ID linked to task_id -> automatically creates Engineering Change record
    design_docs = client.get(f"/api/documents?project_id={proj_id}", headers=auth(design_admin)).json()
    dpid = next(d for d in design_docs if d["department_code"] == "DESIGN" and d["title"] == "Detailed P&ID")
    up_res = client.post(
        f"/api/documents/{dpid['id']}/upload",
        headers=auth(design_eng1),
        files={"file": ("dpid_v1.pdf", b"%PDF-1.4 dummy", "application/pdf")},
        data={
            "revision_number": "A",
            "comment": "Initial Detailed P&ID upload linked to task",
            "status": "Submitted",
            "related_task_id": str(task_id),
        },
    )
    assert up_res.status_code == 200, up_res.text

    # Sales uploads PO (unshared with Design/Dev)
    sales_docs = client.get(f"/api/documents?project_id={proj_id}", headers=auth(sales_admin)).json()
    po_doc = next(d for d in sales_docs if d["department_code"] == "SALES" and d["title"] == "Purchase Order (PO)")
    po_up = client.post(
        f"/api/documents/{po_doc['id']}/upload",
        headers=auth(sales_admin),
        files={"file": ("po.pdf", b"%PDF-1.4 po", "application/pdf")},
        data={"revision_number": "A", "comment": "Customer PO received", "status": "Submitted"},
    )
    assert po_up.status_code == 200, po_up.text

    # 5. Engineering Changes register: department counts + filters + document permission enforcement
    reg_design = client.get(
        f"/api/change-requests/register?project_id={proj_id}&department_id={dept_map['DESIGN']}",
        headers=auth(dev_admin),
    ).json()
    assert len(reg_design["records"]) == 1
    rec = reg_design["records"][0]
    assert rec["department_code"] == "DESIGN"
    assert rec["task_id"] == task_id
    assert rec["can_access_document"] is False  # Dev was NOT granted access to Design's Detailed P&ID
    assert rec["document_id"] is None

    # Grant individual access ONLY to design_eng1's Sales PO? Let's test Sales PO -> grant to design_eng1, NOT design_eng2
    grant_res = client.post(
        f"/api/documents/{po_doc['id']}/permissions",
        headers=auth(sales_admin),
        json={"user_id": uid["design.eng1@projectconnect.demo"], "access_level": "Download"},
    )
    assert grant_res.status_code == 200

    reg_eng1 = client.get(
        f"/api/change-requests/register?project_id={proj_id}&department_id={dept_map['SALES']}",
        headers=auth(design_eng1),
    ).json()
    reg_eng2 = client.get(
        f"/api/change-requests/register?project_id={proj_id}&department_id={dept_map['SALES']}",
        headers=auth(design_eng2),
    ).json()
    assert reg_eng1["records"][0]["can_access_document"] is True
    assert reg_eng1["records"][0]["document_id"] == po_doc["id"]
    assert reg_eng2["records"][0]["can_access_document"] is False
    assert reg_eng2["records"][0]["document_id"] is None
    assert client.get(f"/api/documents/{po_doc['id']}", headers=auth(design_eng2)).status_code == 403


def test_department_private_client_inputs_and_engineer_replacement(client: TestClient):
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    design_eng2 = login(client, "design.eng2@projectconnect.demo")
    val_admin = login(client, "val.admin@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(sales_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(sales_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    today = date.today()
    p_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": f"PRJ-CI-{uuid.uuid4().hex[:6]}",
            "name": "Client Input & Replacement Project",
            "client_name": "BioTech Corp",
            "category": "Validation",
            "priority": "Medium",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=30)),
            "departments": [
                {"department_id": dept_map["SALES"]},
                {"department_id": dept_map["DESIGN"]},
                {"department_id": dept_map["VAL"]},
            ],
            "members": [
                {"user_id": uid["design.eng1@projectconnect.demo"]},
            ],
        },
    )
    assert p_res.status_code == 201, p_res.text
    proj_id = p_res.json()["id"]

    # 1. Design Engineer records a department-private Client Input
    ci_res = client.post(
        "/api/customer-inputs",
        headers=auth(design_eng1),
        json={
            "project_id": proj_id,
            "title": "Additional Reactor R-101 Interlock",
            "description": "Client requested extra temperature interlock on R-101.",
            "required_by_date": str(today + timedelta(days=7)),
        },
    )
    assert ci_res.status_code == 201, ci_res.text
    ci_id = ci_res.json()["id"]

    # Sales & Validation CANNOT see Design's private Client Input
    sales_cis = client.get(f"/api/customer-inputs?project_id={proj_id}", headers=auth(sales_admin)).json()
    val_cis = client.get(f"/api/customer-inputs?project_id={proj_id}", headers=auth(val_admin)).json()
    assert not any(c["id"] == ci_id for c in sales_cis)
    assert not any(c["id"] == ci_id for c in val_cis)
    assert client.post(
        f"/api/customer-inputs/{ci_id}/status",
        headers=auth(sales_admin),
        json={"status": "Closed"},
    ).status_code == 403

    # 2. Only Design Manager can convert Design's Client Input into a Task (Design Engineer & Sales Manager blocked 403)
    assert client.post(
        f"/api/customer-inputs/{ci_id}/convert-to-task",
        headers=auth(design_eng1),
        json={"title": "Eng Convert", "description": "Fail", "department_ids": [dept_map["DESIGN"]]},
    ).status_code == 403
    assert client.post(
        f"/api/customer-inputs/{ci_id}/convert-to-task",
        headers=auth(sales_admin),
        json={"title": "Sales Convert", "description": "Fail", "department_ids": [dept_map["DESIGN"]]},
    ).status_code == 403

    conv_res = client.post(
        f"/api/customer-inputs/{ci_id}/convert-to-task",
        headers=auth(design_admin),
        json={
            "title": "Implement R-101 Temperature Interlock",
            "description": "Design & Validation to implement and test R-101 interlock.",
            "department_ids": [dept_map["DESIGN"], dept_map["VAL"]],
            "priority": "High",
        },
    )
    assert conv_res.status_code == 201, conv_res.text
    conv_data = conv_res.json()
    assert conv_data["converted_task_id"] is not None
    linked_task_detail = client.get(f"/api/tasks/{conv_data['converted_task_id']}", headers=auth(val_admin)).json()
    assert linked_task_detail["source_client_input_id"] == ci_id

    # 3. Engineer replacement on ongoing project: replace design.eng1 with design.eng2
    assert client.get(f"/api/projects/{proj_id}", headers=auth(design_eng2)).status_code == 403
    rep_res = client.post(
        f"/api/projects/{proj_id}/members/replace",
        headers=auth(design_admin),
        json={
            "old_user_id": uid["design.eng1@projectconnect.demo"],
            "new_user_id": uid["design.eng2@projectconnect.demo"],
            "reason": "Shift reallocation",
        },
    )
    assert rep_res.status_code == 200, rep_res.text

    # New engineer has immediate access; old engineer loses access (403); assignment history recorded
    assert client.get(f"/api/projects/{proj_id}", headers=auth(design_eng2)).status_code == 200
    assert client.get(f"/api/projects/{proj_id}", headers=auth(design_eng1)).status_code == 403
    hist = client.get(f"/api/projects/{proj_id}/assignment-history", headers=auth(design_admin)).json()
    assert any(h["action_type"] == "Replaced" and h["reason"] == "Shift reallocation" for h in hist)
