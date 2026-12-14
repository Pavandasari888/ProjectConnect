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


def test_creator_only_settings_immutable_task_creator_milestones_and_batch_engineers(client: TestClient):
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    dev_admin = login(client, "dev.admin@projectconnect.demo")
    dev_eng1 = login(client, "dev.eng1@projectconnect.demo")
    design_eng1 = login(client, "design.eng1@projectconnect.demo")
    design_eng2 = login(client, "design.eng2@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(sales_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}
    directory = client.get("/api/users/directory", headers=auth(sales_admin)).json()
    uid = {u["email"]: u["id"] for u in directory}

    # 1. Sales Admin creates a project involving Sales, Design, and Dev
    today = date.today()
    p_name = f"Creator Ownership Project {uuid.uuid4().hex[:6]}"
    p_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": f"PRJ-OWN-{uuid.uuid4().hex[:6]}",
            "name": p_name,
            "client_name": "Nova Pharma",
            "category": "Automation",
            "priority": "High",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=30)),
            "departments": [
                {"department_id": dept_map["SALES"]},
                {"department_id": dept_map["DESIGN"]},
                {"department_id": dept_map["DEV"]},
            ],
            "members": [{"user_id": uid["dev.eng1@projectconnect.demo"]}],
        },
    )
    assert p_res.status_code == 201, p_res.text
    proj_id = p_res.json()["id"]

    # 2. Other participating Department Managers (Design, Dev) CANNOT rename, edit settings, add/remove dept, or delete project
    assert client.patch(
        f"/api/projects/{proj_id}",
        headers=auth(design_admin),
        json={"name": "Hijacked Name"},
    ).status_code == 403
    assert client.post(
        f"/api/projects/{proj_id}/departments",
        headers=auth(design_admin),
        json={"department_id": dept_map["VAL"]},
    ).status_code == 403
    assert client.request(
        "DELETE",
        f"/api/projects/{proj_id}",
        headers=auth(dev_admin),
        json={"confirm_project_name": p_name},
    ).status_code == 403

    # Creator CAN edit settings
    upd = client.patch(
        f"/api/projects/{proj_id}",
        headers=auth(sales_admin),
        json={"name": f"{p_name} Updated"},
    )
    assert upd.status_code == 200, upd.text

    # 3. Task Creator is immutable (reassign-creator returns 403)
    t_res = client.post(
        "/api/tasks",
        headers=auth(design_admin),
        json={
            "project_id": proj_id,
            "title": "Immutable Owner Task",
            "description": "Task owner cannot be changed.",
            "department_ids": [dept_map["DESIGN"], dept_map["DEV"]],
        },
    )
    assert t_res.status_code == 201, t_res.text
    task_id = t_res.json()["id"]
    assert client.post(
        f"/api/tasks/{task_id}/reassign-creator",
        headers=auth(sales_admin),
        json={"new_creator_id": uid["sales.admin@projectconnect.demo"], "reason": "Try takeover"},
    ).status_code == 403

    # 4. Multi-engineer batch assignment (Design Manager adds BOTH design.eng1 and design.eng2)
    # Cross-department batch assignment is blocked (403)
    assert client.post(
        f"/api/projects/{proj_id}/members/batch",
        headers=auth(design_admin),
        json={"user_ids": [uid["dev.eng1@projectconnect.demo"]]},
    ).status_code == 403

    batch_res = client.post(
        f"/api/projects/{proj_id}/members/batch",
        headers=auth(design_admin),
        json={
            "user_ids": [uid["design.eng1@projectconnect.demo"], uid["design.eng2@projectconnect.demo"]],
            "project_role": "Design Engineer",
            "reason": "Added two Design engineers simultaneously",
        },
    )
    assert batch_res.status_code == 200, batch_res.text
    assert client.get(f"/api/projects/{proj_id}", headers=auth(design_eng1)).status_code == 200
    assert client.get(f"/api/projects/{proj_id}", headers=auth(design_eng2)).status_code == 200

    # 5. Department-private milestones vs explicitly promoted milestones
    ms_priv = client.post(
        f"/api/projects/{proj_id}/milestones",
        headers=auth(design_admin),
        json={
            "department_id": dept_map["DESIGN"],
            "title": "Design Internal P&ID Review",
            "due_date": str(today + timedelta(days=10)),
        },
    )
    assert ms_priv.status_code == 201, ms_priv.text
    ms_id = ms_priv.json()["id"]
    assert ms_priv.json()["is_project_timeline"] is False

    # Dev engineer cannot see Design's private milestone; Design engineer CAN
    dev_ms = client.get(f"/api/projects/{proj_id}/milestones", headers=auth(dev_eng1)).json()
    des_ms = client.get(f"/api/projects/{proj_id}/milestones", headers=auth(design_eng1)).json()
    assert not any(m["id"] == ms_id for m in dev_ms)
    assert any(m["id"] == ms_id for m in des_ms)

    # Not in overall project journey until Project Creator explicitly promotes it
    j_before = client.get(f"/api/projects/{proj_id}/journey", headers=auth(sales_admin)).json()
    assert not any(e["title"] == "Design Internal P&ID Review" for e in j_before["events"])

    # Non-creator cannot promote; Creator CAN promote
    assert client.post(
        f"/api/projects/{proj_id}/milestones/{ms_id}/promote-timeline?include=true",
        headers=auth(design_admin),
    ).status_code == 403
    assert client.post(
        f"/api/projects/{proj_id}/milestones/{ms_id}/promote-timeline?include=true",
        headers=auth(sales_admin),
    ).status_code == 200

    j_after = client.get(f"/api/projects/{proj_id}/journey", headers=auth(sales_admin)).json()
    assert any(e["title"] == "Design Internal P&ID Review" for e in j_after["events"])

    # 6. Client Input omits client_contact_name and exposes client_name
    ci_res = client.post(
        "/api/customer-inputs",
        headers=auth(design_eng1),
        json={
            "project_id": proj_id,
            "title": "Client Valve Spec",
            "description": "Use SS316L diaphragm valves.",
            "required_by_date": str(today + timedelta(days=5)),
        },
    )
    assert ci_res.status_code == 201, ci_res.text
    ci_data = ci_res.json()
    assert ci_data["client_name"] == "Nova Pharma"
    assert "client_contact_name" not in ci_data
