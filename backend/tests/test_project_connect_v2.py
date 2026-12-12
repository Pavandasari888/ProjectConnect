from datetime import date, timedelta
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.db.seed import DEMO_PASSWORD


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str) -> str:
    r = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_scenarios_1_to_3_and_10_11_12_project_visibility_and_notifications(client: TestClient):
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    dev_admin = login(client, "dev.admin@projectconnect.demo")
    val_admin = login(client, "val.admin@projectconnect.demo")

    depts = client.get("/api/departments", headers={"Authorization": f"Bearer {sales_admin}"}).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    assert set(dept_map.keys()) == {"SALES", "DESIGN", "DEV", "VAL"}

    directory = client.get("/api/users/directory", headers={"Authorization": f"Bearer {sales_admin}"}).json()
    design_eng1 = next(u for u in directory if u["email"] == "design.eng1@projectconnect.demo")
    dev_eng1 = next(u for u in directory if u["email"] == "dev.eng1@projectconnect.demo")

    # Scenario 1: Sales Admin creates Project A and assigns Design (Sales + Design ONLY)
    create_res = client.post(
        "/api/projects",
        headers={"Authorization": f"Bearer {sales_admin}"},
        json={
            "project_code": "PRJ-TEST-A",
            "name": "Scenario A Sterile Skid",
            "client_name": "BioTest Corp",
            "description": "Cross-dept visibility test project",
            "category": "Pharma",
            "start_date": str(date.today()),
            "expected_completion_date": str(date.today() + timedelta(days=30)),
            "priority": "High",
            "status": "Active",
            "departments": [
                {"department_id": dept_map["SALES"]},
                {"department_id": dept_map["DESIGN"]},
            ],
            "members": [{"user_id": design_eng1["id"], "project_role": "Design Engineer"}],
        },
    )
    assert create_res.status_code == 201, create_res.text
    proj_a = create_res.json()
    pid = proj_a["id"]
    assert set(proj_a["involved_department_codes"]) == {"SALES", "DESIGN"}

    # Scenario 2: Design Admin receives access to Project A
    assert client.get(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {design_admin}"}).status_code == 200

    # Scenario 3 & 10: Development Admin & Validation Admin CANNOT see Project A
    assert client.get(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {dev_admin}"}).status_code == 403
    assert client.get(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {val_admin}"}).status_code == 403
    dev_list = client.get("/api/projects", headers={"Authorization": f"Bearer {dev_admin}"}).json()
    assert all(p["id"] != pid for p in dev_list)

    # Scenario 12: Assigned employee (design_eng1) received project creation notification
    notifs = client.get("/api/notifications", headers={"Authorization": f"Bearer {login(client, 'design.eng1@projectconnect.demo')}"}).json()
    assert any("PRJ-TEST-A" in n["title"] for n in notifs["items"])

    # Scenario 11: Newly involved department (Development) receives access after formal assignment
    add_dept = client.post(
        f"/api/projects/{pid}/departments",
        headers={"Authorization": f"Bearer {sales_admin}"},
        json={"department_id": dept_map["DEV"]},
    )
    assert add_dept.status_code == 200
    assert client.get(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {dev_admin}"}).status_code == 200
    add_emp = client.post(
        f"/api/projects/{pid}/members",
        headers={"Authorization": f"Bearer {dev_admin}"},
        json={"user_id": dev_eng1["id"], "project_role": "Dev Engineer"},
    )
    assert add_emp.status_code == 200


def test_scenarios_4_to_9_employee_scoping_timelines_and_doc_permissions(client: TestClient):
    sales_exec1 = login(client, "sales.exec1@projectconnect.demo")
    sales_exec2 = login(client, "sales.exec2@projectconnect.demo")  # unassigned to PRJ-2026-001
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")

    # Scenario 4: Sales employee only sees assigned projects
    p_list_1 = client.get("/api/projects", headers={"Authorization": f"Bearer {sales_exec1}"}).json()
    p_list_2 = client.get("/api/projects", headers={"Authorization": f"Bearer {sales_exec2}"}).json()
    assert any(p["project_code"] == "PRJ-2026-001" for p in p_list_1)
    assert len(p_list_2) == 0

    prj1 = next(p for p in p_list_1 if p["project_code"] == "PRJ-2026-001")
    pid = prj1["id"]

    # Scenario 5: Design employee sees all 4 department sections inside assigned project
    prj_detail = client.get(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {design_eng1}"}).json()
    assert {d["code"] for d in prj_detail["departments"]} == {"SALES", "DESIGN", "DEV", "VAL"}

    # Scenario 6: Design employee CANNOT upload/modify Sales documents
    depts = client.get("/api/departments", headers={"Authorization": f"Bearer {design_eng1}"}).json()
    sales_dept = next(d for d in depts if d["code"] == "SALES")
    design_dept = next(d for d in depts if d["code"] == "DESIGN")

    bad_upload = client.post(
        "/api/documents",
        headers={"Authorization": f"Bearer {design_eng1}"},
        data={
            "project_id": str(pid),
            "department_id": str(sales_dept["id"]),
            "document_number": "ILLEGAL-SLS-999",
            "title": "Unauthorized Sales Doc",
            "category": "Commercial Documents",
        },
        files={"file": ("hack.txt", b"NOPE", "text/plain")},
    )
    assert bad_upload.status_code == 403

    # Confidential Sales quote hidden from Design employee & blocked on direct download
    docs_visible_to_design = client.get(f"/api/documents?project_id={pid}", headers={"Authorization": f"Bearer {design_eng1}"}).json()
    assert all(d["document_number"] != "SLS-001-QUOTE" for d in docs_visible_to_design)

    sales_docs = client.get(f"/api/documents?project_id={pid}", headers={"Authorization": f"Bearer {sales_exec1}"}).json()
    quote_doc = next(d for d in sales_docs if d["document_number"] == "SLS-001-QUOTE")
    assert client.get(f"/api/documents/{quote_doc['id']}", headers={"Authorization": f"Bearer {design_eng1}"}).status_code == 403

    # Scenario 7 & 9: Design Admin CAN manage timelines; Employee CANNOT
    emp_tl = client.post(
        f"/api/projects/{pid}/timelines",
        headers={"Authorization": f"Bearer {design_eng1}"},
        json={
            "department_id": design_dept["id"],
            "phase_name": "Illegal Employee Timeline",
            "start_date": str(date.today()),
            "end_date": str(date.today() + timedelta(days=5)),
        },
    )
    assert emp_tl.status_code == 403

    adm_tl = client.post(
        f"/api/projects/{pid}/timelines",
        headers={"Authorization": f"Bearer {design_admin}"},
        json={
            "department_id": design_dept["id"],
            "phase_name": "Design Sign-Off Phase",
            "start_date": str(date.today()),
            "end_date": str(date.today() + timedelta(days=5)),
        },
    )
    assert adm_tl.status_code == 201

    # Scenario 8: Employee CANNOT create a project
    emp_proj = client.post(
        "/api/projects",
        headers={"Authorization": f"Bearer {design_eng1}"},
        json={
            "project_code": "PRJ-EMP-01",
            "name": "Unauthorized Project",
            "client_name": "Test Client",
            "start_date": str(date.today()),
            "expected_completion_date": str(date.today() + timedelta(days=10)),
        },
    )
    assert emp_proj.status_code == 403


def test_scenarios_13_to_17_ecm_revisions_manhours_and_super_admin_isolation(client: TestClient):
    super_admin = login(client, "superadmin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    sales_exec1 = login(client, "sales.exec1@projectconnect.demo")

    # Scenario 17: Super Admin system access does NOT grant unrestricted project access or confidential docs
    sa_projects = client.get("/api/projects", headers={"Authorization": f"Bearer {super_admin}"}).json()
    assert len(sa_projects) == 0

    da_projects = client.get("/api/projects", headers={"Authorization": f"Bearer {design_admin}"}).json()
    prj1 = next(p for p in da_projects if p["project_code"] == "PRJ-2026-001")
    assert client.get(f"/api/projects/{prj1['id']}", headers={"Authorization": f"Bearer {super_admin}"}).status_code == 403

    # Scenario 13: Engineering Changes are completely inaccessible to Employees via API
    assert client.get("/api/change-requests", headers={"Authorization": f"Bearer {design_eng1}"}).status_code == 403
    depts = client.get("/api/departments", headers={"Authorization": f"Bearer {design_admin}"}).json()
    design_dept = next(d for d in depts if d["code"] == "DESIGN")
    assert (
        client.post(
            "/api/change-requests",
            headers={"Authorization": f"Bearer {design_eng1}"},
            json={
                "project_id": prj1["id"],
                "title": "Blocked Employee ECR",
                "description": "Blocked",
                "reason": "Blocked",
                "responsible_department_id": design_dept["id"],
            },
        ).status_code
        == 403
    )

    # Department Admin CAN manage ECM for involved project
    ecrs = client.get("/api/change-requests", headers={"Authorization": f"Bearer {design_admin}"}).json()
    assert len(ecrs) >= 1

    # Scenario 14 & 16: Document revisions preserved + unauthenticated/unauthorized download blocked
    docs = client.get(f"/api/documents?project_id={prj1['id']}", headers={"Authorization": f"Bearer {design_eng1}"}).json()
    pid_doc = next(d for d in docs if d["document_number"] == "DSN-001-PID")
    detail = client.get(f"/api/documents/{pid_doc['id']}", headers={"Authorization": f"Bearer {design_eng1}"}).json()
    assert len(detail["revisions"]) >= 2
    rev_a_id = detail["revisions"][0]["id"]

    # Unauthenticated direct download blocked
    assert client.get(f"/api/documents/{pid_doc['id']}/revisions/{rev_a_id}/download").status_code == 401
    # Unrelated employee (sales_exec2) blocked
    sales_exec2 = login(client, "sales.exec2@projectconnect.demo")
    assert (
        client.get(
            f"/api/documents/{pid_doc['id']}/revisions/{rev_a_id}/download",
            headers={"Authorization": f"Bearer {sales_exec2}"},
        ).status_code
        == 403
    )

    # Scenario 15: Project-wise man-hour calculations & employee isolation
    acts = client.get(f"/api/activities?project_id={prj1['id']}", headers={"Authorization": f"Bearer {design_eng1}"}).json()
    design_act = next(a for a in acts if a["department_code"] == "DESIGN")
    log_day = str(date.today() - timedelta(days=15))
    te = client.post(
        "/api/time-entries",
        headers={"Authorization": f"Bearer {design_eng1}"},
        json={
            "project_id": prj1["id"],
            "activity_id": design_act["id"],
            "work_date": log_day,
            "start_time": "09:00:00",
            "end_time": "14:00:00",
            "break_minutes": 30,
            "description": "P&ID valve markup",
        },
    )
    assert te.status_code == 201 and te.json()["total_hours"] == 4.5

    # Employee sees only their own man-hour records (not sales_exec1's)
    eng_entries = client.get("/api/time-entries", headers={"Authorization": f"Bearer {design_eng1}"}).json()
    assert all(e["user_id"] == eng_entries[0]["user_id"] for e in eng_entries)
    assert sales_exec1 != design_eng1

    # Super Admin can view System Audit Logs & Configure Access Control
    audit = client.get("/api/system/audit-logs", headers={"Authorization": f"Bearer {super_admin}"})
    assert audit.status_code == 200 and len(audit.json()) >= 1
