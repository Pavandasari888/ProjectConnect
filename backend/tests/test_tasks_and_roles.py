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


def test_cross_department_tasks_lifecycle_and_rbac(client: TestClient):
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    dev_admin = login(client, "dev.admin@projectconnect.demo")
    sales_exec1 = login(client, "sales.exec1@projectconnect.demo")
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    super_admin = login(client, "superadmin@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(sales_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(sales_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    # Create two isolated projects A and B (Sales + Design in A, Sales + Dev in B)
    today = date.today()
    p_a_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": f"PRJ-TSK-A-{uuid.uuid4().hex[:6]}",
            "name": "Task Lifecycle Project A",
            "client_name": "Task Client A",
            "category": "Automation",
            "priority": "High",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=30)),
            "departments": [{"department_id": dept_map["SALES"]}, {"department_id": dept_map["DESIGN"]}],
            "members": [{"user_id": uid["sales.exec1@projectconnect.demo"]}, {"user_id": uid["design.eng1@projectconnect.demo"]}],
        },
    )
    assert p_a_res.status_code == 201, p_a_res.text
    proj_a_id = p_a_res.json()["id"]

    p_b_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": f"PRJ-TSK-B-{uuid.uuid4().hex[:6]}",
            "name": "Task Isolation Project B",
            "client_name": "Task Client B",
            "category": "Automation",
            "priority": "Medium",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=30)),
            "departments": [{"department_id": dept_map["SALES"]}, {"department_id": dept_map["DEV"]}],
            "members": [{"user_id": uid["sales.exec1@projectconnect.demo"]}],
        },
    )
    assert p_b_res.status_code == 201, p_b_res.text
    proj_b_id = p_b_res.json()["id"]

    # 1. Only Level 1 managers can create tasks; Level 2 engineer & Level 0 super_admin are blocked (403)
    for bad_token in (design_eng1, super_admin):
        bad_create = client.post(
            "/api/tasks",
            headers=auth(bad_token),
            json={
                "project_id": proj_a_id,
                "title": "Unauthorized Task",
                "description": "Should fail RBAC",
                "department_ids": [dept_map["DESIGN"]],
            },
        )
        assert bad_create.status_code == 403, bad_create.text

    # 2. Sales Admin creates a cross-department task in Project A for Sales + Design
    t_res = client.post(
        "/api/tasks",
        headers=auth(sales_admin),
        json={
            "project_id": proj_a_id,
            "title": "Clarify Reactor Nozzle Orientation",
            "description": "Need Design & Sales confirmation before P&ID freeze.",
            "department_ids": [dept_map["SALES"], dept_map["DESIGN"]],
            "priority": "High",
            "target_completion_date": str(today + timedelta(days=5)),
        },
    )
    assert t_res.status_code == 201, t_res.text
    task = t_res.json()
    task_id = task["id"]
    assert task["project_id"] == proj_a_id
    assert len(task["participations"]) == 2

    # 3. Project isolation: task appears in Project A, NOT in Project B, and Dev Admin (not in Project A) cannot view it
    proj_a_tasks = client.get(f"/api/tasks?project_id={proj_a_id}", headers=auth(sales_admin)).json()
    proj_b_tasks = client.get(f"/api/tasks?project_id={proj_b_id}", headers=auth(sales_admin)).json()
    assert any(t["id"] == task_id for t in proj_a_tasks)
    assert not any(t["id"] == task_id for t in proj_b_tasks)
    assert client.get(f"/api/tasks/{task_id}", headers=auth(dev_admin)).status_code == 403

    # 4. Design Admin acknowledges and assigns own-dept engineer; assigning Sales engineer by Design Admin is blocked (403)
    ack_res = client.post(f"/api/tasks/{task_id}/acknowledge", headers=auth(design_admin))
    assert ack_res.status_code == 200, ack_res.text

    cross_assign = client.post(
        f"/api/tasks/{task_id}/assign",
        headers=auth(design_admin),
        json={"engineer_ids": [uid["sales.exec1@projectconnect.demo"]]},
    )
    assert cross_assign.status_code == 403, cross_assign.text

    ok_assign = client.post(
        f"/api/tasks/{task_id}/assign",
        headers=auth(design_admin),
        json={"engineer_ids": [uid["design.eng1@projectconnect.demo"]]},
    )
    assert ok_assign.status_code == 200, ok_assign.text

    # 5. Engineer can comment and upload attachment
    c_res = client.post(
        f"/api/tasks/{task_id}/comments",
        headers=auth(design_eng1),
        json={"body": "Checked nozzle elevation; uploaded sketch."},
    )
    assert c_res.status_code in (200, 201), c_res.text
    assert any("Checked nozzle elevation" in c["body"] for c in c_res.json()["comments"])

    att_res = client.post(
        f"/api/tasks/{task_id}/attachments",
        headers=auth(design_eng1),
        files={"file": ("nozzle_sketch.txt", b"Nozzle sketch notes", "text/plain")},
        data={"notes": "Sketch v1"},
    )
    assert att_res.status_code in (200, 201), att_res.text
    assert len(att_res.json()["attachments"]) == 1

    # 6. Design submits; Sales has not submitted yet -> Creator cannot close yet (400)
    sub_design = client.post(
        f"/api/tasks/{task_id}/submit",
        headers=auth(design_admin),
        json={"comment": "Design nozzle orientation finalized."},
    )
    assert sub_design.status_code == 200, sub_design.text
    assert not all(p["status"] == "Submitted" for p in sub_design.json()["participations"])

    premature_close = client.post(
        f"/api/tasks/{task_id}/close",
        headers=auth(sales_admin),
        json={"closure_comment": "Trying early close"},
    )
    assert premature_close.status_code == 400, premature_close.text

    # 7. Creator requests changes from Design -> reopens Design participation & task
    req_chg = client.post(
        f"/api/tasks/{task_id}/request-changes",
        headers=auth(sales_admin),
        json={"department_id": dept_map["DESIGN"], "reason": "Please add flange rating."},
    )
    assert req_chg.status_code == 200, req_chg.text
    assert req_chg.json()["status"] == "Changes Requested"

    # Design re-submits, Sales submits -> now all depts submitted -> can_close is True
    assert client.post(
        f"/api/tasks/{task_id}/submit",
        headers=auth(design_admin),
        json={"comment": "Added ANSI 150# flange rating."},
    ).status_code == 200
    sub_sales = client.post(
        f"/api/tasks/{task_id}/submit",
        headers=auth(sales_admin),
        json={"comment": "Sales confirmed with client."},
    )
    assert sub_sales.status_code == 200, sub_sales.text
    assert all(p["status"] == "Submitted" for p in sub_sales.json()["participations"])

    # 8. Non-creator (Design Admin) cannot close (403); Creator (Sales Admin) closes successfully
    non_creator_close = client.post(
        f"/api/tasks/{task_id}/close",
        headers=auth(design_admin),
        json={"closure_comment": "Design trying to close"},
    )
    assert non_creator_close.status_code == 403, non_creator_close.text

    final_close = client.post(
        f"/api/tasks/{task_id}/close",
        headers=auth(sales_admin),
        json={"closure_comment": "All departments submitted and verified."},
    )
    assert final_close.status_code == 200, final_close.text
    assert final_close.json()["status"] == "Closed"

    # 9. Task lifecycle events appear in Project Audit History (and NOT cluttering major-milestone Journey)
    act_logs = client.get(f"/api/projects/{proj_a_id}/activity", headers=auth(sales_admin)).json()
    assert any("TASK_CREATED" in str(ev) or "Clarify Reactor Nozzle Orientation" in str(ev) for ev in act_logs)


def test_role_hierarchy_soft_delete_and_level_based_doc_permissions(client: TestClient):
    super_admin = login(client, "superadmin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    sales_admin = login(client, "sales.admin@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(super_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}

    # 1. Level 0 Super Admin is blocked from creating Level 2 Engineers (403)
    unique_tag = uuid.uuid4().hex[:6]
    blocked_eng = client.post(
        "/api/users",
        headers=auth(super_admin),
        json={
            "email": f"blocked.eng.{unique_tag}@projectconnect.demo",
            "full_name": "Blocked Engineer",
            "password": "Password123!",
            "role": "employee",
            "department_id": dept_map["DESIGN"],
        },
    )
    assert blocked_eng.status_code == 403, blocked_eng.text

    # 2. Level 1 Design Admin creates a new Level 2 Design Engineer; blocked from creating in Sales (403)
    cross_eng = client.post(
        "/api/users",
        headers=auth(design_admin),
        json={
            "email": f"cross.eng.{unique_tag}@projectconnect.demo",
            "full_name": "Cross Dept Eng",
            "password": "Password123!",
            "role": "employee",
            "department_id": dept_map["SALES"],
        },
    )
    assert cross_eng.status_code == 403, cross_eng.text

    new_eng_email = f"temp.design.eng.{unique_tag}@projectconnect.demo"
    created_eng_res = client.post(
        "/api/users",
        headers=auth(design_admin),
        json={
            "email": new_eng_email,
            "full_name": f"Temp Design Eng {unique_tag}",
            "password": "Password123!",
            "role": "employee",
            "department_id": dept_map["DESIGN"],
            "job_title": "Process Engineer",
        },
    )
    assert created_eng_res.status_code == 201, created_eng_res.text
    new_eng_id = created_eng_res.json()["id"]
    assert created_eng_res.json()["role_level"] == 2

    # 3. Level-Based Document Access Grant:
    # Create project with Sales + Design + new Design Engineer, then grant Sales doc to Design Level 2 Engineers
    today = date.today()
    p_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": f"PRJ-LVL-{unique_tag}",
            "name": "Level-Based Doc Access Project",
            "client_name": "Level Client",
            "category": "Automation",
            "priority": "Medium",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=20)),
            "departments": [{"department_id": dept_map["SALES"]}, {"department_id": dept_map["DESIGN"]}],
            "members": [{"user_id": new_eng_id}],
        },
    )
    assert p_res.status_code == 201, p_res.text
    proj_id = p_res.json()["id"]

    sales_docs = client.get(f"/api/documents?project_id={proj_id}", headers=auth(sales_admin)).json()
    cust_doc = next(d for d in sales_docs if d["department_code"] == "SALES")

    # Before grant: new Design Engineer cannot see Sales doc
    eng_token = login(client, new_eng_email, "Password123!")
    assert client.get(f"/api/documents/{cust_doc['id']}", headers=auth(eng_token)).status_code == 403

    # Grant Download access specifically to new Design Engineer (individual user selection)
    grant_res = client.post(
        f"/api/documents/{cust_doc['id']}/permissions",
        headers=auth(sales_admin),
        json={
            "user_id": new_eng_id,
            "access_level": "Download",
        },
    )
    assert grant_res.status_code == 200, grant_res.text

    # Now new Design Engineer can view the Sales doc, while other Design engineers still cannot!
    assert client.get(f"/api/documents/{cust_doc['id']}", headers=auth(eng_token)).status_code == 200
    design_eng1_token = login(client, "design.eng1@projectconnect.demo")
    assert client.get(f"/api/documents/{cust_doc['id']}", headers=auth(design_eng1_token)).status_code == 403

    # 4. Soft-delete the temporary Design Engineer (Level 1 Design Admin only; Super Admin blocked 403)
    assert client.delete(f"/api/users/{new_eng_id}", headers=auth(super_admin)).status_code == 403
    del_res = client.delete(f"/api/users/{new_eng_id}", headers=auth(design_admin))
    assert del_res.status_code == 200, del_res.text

    # Deleted engineer no longer appears in active user list and cannot log in
    active_users = client.get("/api/users", headers=auth(design_admin)).json()
    assert not any(u["id"] == new_eng_id for u in active_users)
    bad_login = client.post("/api/auth/login", json={"email": new_eng_email, "password": "Password123!"})
    assert bad_login.status_code in (401, 403)
