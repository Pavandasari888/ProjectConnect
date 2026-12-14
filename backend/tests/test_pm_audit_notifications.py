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


def test_project_management_global_monitoring_and_audit_excludes_login_logout(client: TestClient):
    pm_token = login(client, "superadmin@projectconnect.demo")
    sales_admin = login(client, "sales.admin@projectconnect.demo")
    design_admin = login(client, "design.admin@projectconnect.demo")
    val_admin = login(client, "val.admin@projectconnect.demo")

    depts = client.get("/api/departments", headers=auth(sales_admin)).json()
    dept_map = {d["code"]: d["id"] for d in depts}

    # 1. Sales Admin creates a project involving ONLY Sales & Design (PM is NOT manually added)
    today = date.today()
    p_res = client.post(
        "/api/projects",
        headers=auth(sales_admin),
        json={
            "project_code": f"PRJ-PM-{uuid.uuid4().hex[:6]}",
            "name": "PM Automatic Visibility Project",
            "client_name": "PM Test Client",
            "category": "Automation",
            "priority": "High",
            "start_date": str(today),
            "expected_completion_date": str(today + timedelta(days=30)),
            "departments": [
                {"department_id": dept_map["SALES"]},
                {"department_id": dept_map["DESIGN"]},
            ],
            "members": [],
        },
    )
    assert p_res.status_code == 201, p_res.text
    proj = p_res.json()
    proj_id = proj["id"]

    # 2. Project Management automatically sees the project, documents (without individual grants), tasks, milestones, and changes
    pm_projects = client.get("/api/projects", headers=auth(pm_token)).json()
    assert any(p["id"] == proj_id for p in pm_projects)
    pm_proj_detail = client.get(f"/api/projects/{proj_id}", headers=auth(pm_token)).json()
    assert pm_proj_detail["created_by_name"] == "Arjun Mehta"  # Original creator preserved

    pm_docs = client.get(f"/api/documents?project_id={proj_id}", headers=auth(pm_token)).json()
    assert len(pm_docs) > 0
    # Project Management does NOT become a contributing department (no PM document cards)
    assert all(d["department_code"] in ("SALES", "DESIGN", "DEV", "VAL") for d in pm_docs)

    # Create a Design private milestone & a Task -> PM can monitor both
    ms_res = client.post(
        f"/api/projects/{proj_id}/milestones",
        headers=auth(design_admin),
        json={"department_id": dept_map["DESIGN"], "title": "Design Private Check", "due_date": str(today + timedelta(days=5))},
    )
    assert ms_res.status_code == 201
    pm_milestones = client.get(f"/api/projects/{proj_id}/milestones", headers=auth(pm_token)).json()
    assert any(m["title"] == "Design Private Check" for m in pm_milestones)

    t_res = client.post(
        "/api/tasks",
        headers=auth(design_admin),
        json={
            "project_id": proj_id,
            "title": "PM Monitored Task",
            "description": "PM can monitor without being assigned.",
            "department_ids": [dept_map["DESIGN"], dept_map["SALES"]],
        },
    )
    assert t_res.status_code == 201
    task_id = t_res.json()["id"]
    assert client.get(f"/api/tasks/{task_id}", headers=auth(pm_token)).status_code == 200

    # 3. Audit History excludes LOGIN / LOGOUT events while retaining project/task events
    client.post("/api/auth/logout", headers=auth(val_admin))
    audit_logs = client.get("/api/system/audit-logs?limit=200", headers=auth(pm_token)).json()
    assert not any(
        a["action"] in ("LOGIN", "LOGOUT", "AUTH_LOGIN", "AUTH_LOGOUT", "USER_LOGIN", "USER_LOGOUT")
        for a in audit_logs
    )
    assert any(a["action"] == "PROJECT_CREATED" for a in audit_logs)

    feed_logs = client.get("/api/notifications/activity-feed", headers=auth(pm_token)).json()
    assert not any(
        a["action"] in ("LOGIN", "LOGOUT", "AUTH_LOGIN", "AUTH_LOGOUT", "USER_LOGIN", "USER_LOGOUT")
        for a in feed_logs
    )

    # 4. Notifications include target entity references and mark-read works
    sales_notifs = client.get("/api/notifications", headers=auth(sales_admin)).json()["items"]
    task_notif = next((n for n in sales_notifs if n["entity_type"] == "task" and n["entity_id"] == task_id), None)
    assert task_notif is not None
    assert task_notif["project_id"] == proj_id
    mark_res = client.post(f"/api/notifications/{task_notif['id']}/read", headers=auth(sales_admin))
    assert mark_res.status_code == 200


def test_theme_preference(client):
    def _login(email: str) -> str:
        res = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
        assert res.status_code == 200, res.text
        return res.json()["access_token"]

    sales_token = _login("sales.admin@projectconnect.demo")
    design_token = _login("design.admin@projectconnect.demo")

    # Default theme preference is 'system' (or valid mode)
    me_sales = client.get("/api/auth/me", headers={"Authorization": f"Bearer {sales_token}"})
    assert me_sales.status_code == 200
    assert me_sales.json()["theme_preference"] in ("light", "dark", "system")

    # Update Sales Admin to 'dark' -> persists without affecting Design Admin
    upd_dark = client.put(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {sales_token}"},
        json={"theme_preference": "dark"},
    )
    assert upd_dark.status_code == 200
    assert upd_dark.json()["theme_preference"] == "dark"

    me_sales_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {sales_token}"})
    assert me_sales_after.json()["theme_preference"] == "dark"

    # Design Admin remains independent
    upd_light = client.put(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {design_token}"},
        json={"theme_preference": "light"},
    )
    assert upd_light.status_code == 200
    assert upd_light.json()["theme_preference"] == "light"
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {sales_token}"}).json()["theme_preference"] == "dark"

    # Invalid theme value rejected with 400
    bad_res = client.put(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {sales_token}"},
        json={"theme_preference": "midnight"},
    )
    assert bad_res.status_code == 400

    # Restore to 'system'
    for tok in (sales_token, design_token):
        r = client.put("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}, json={"theme_preference": "system"})
        assert r.status_code == 200
        assert r.json()["theme_preference"] == "system"
