# Project Connect

**Project Connect** is a centralized, browser-based enterprise project collaboration platform uniting four departments:

1. **Sales**
2. **Design**
3. **Development**
4. **Validation**

Everything in Project Connect is organized around projects—from Sales creation and commercial handover through Design schematics, Development implementation, and Validation acceptance.

---

## Architecture & Access Control Model

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | React 18, TypeScript, Tailwind CSS, Vite | Role-scoped, department-customized UI with project-centric 8-tab workspace & Gantt timeline |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x | REST API enforcing Role, Department, and Project-based access control |
| **Database** | SQLite (local dev) / PostgreSQL 16 (Docker/prod) | 24 normalized tables (`DepartmentAdmins`, `ProjectDepartments`, `ProjectTimelines`, `ProjectMilestones`, `Activities`, `DocumentPermissions`, `ChangeRequests`, `UserPermissions`, etc.) |
| **Storage** | Abstract `StorageBackend` (`LocalFileStorage`, S3-ready) | Private storage served only through authorized RBAC-checked download endpoints |

### Role & Visibility Matrix
- **Super Admin (`super_admin`):** System administration (users, Department Admin assignment, Access Control oversight flags, System Settings, System Audit Logs). **Does not** receive unrestricted project or confidential document access by default unless explicitly granted in Access Control.
- **Department Admin (`department_admin`):** Creates projects, adds involved departments, assigns employees, manages official project timelines & milestones, reviews deliverables, and manages Admin-only Engineering Changes. Sees **only** projects involving their department.
- **Employee (`employee`):** Project-centric workspace (`My Projects` → `Overview / Departments / Timeline / Activities / Documents / Communication / Milestones / History`). Sees all 4 department sections on assigned projects, manages only their own department's deliverables and assigned activities, tracks their own man-hours, and **cannot** access Engineering Change Management or create projects/timelines.

---

## Demo Test Accounts (Fictional)

**Password for all demo accounts:** `DemoPass@2026!`

| Role | Department | Email |
|---|---|---|
| **Super Admin** | System | `superadmin@projectconnect.demo` |
| **Sales Admin** | Sales | `sales.admin@projectconnect.demo` |
| **Design Admin** | Design | `design.admin@projectconnect.demo` |
| **Development Admin** | Development | `dev.admin@projectconnect.demo` |
| **Validation Admin** | Validation | `val.admin@projectconnect.demo` |
| **Sales Executive 1 / 2** | Sales | `sales.exec1@projectconnect.demo` / `sales.exec2@projectconnect.demo` |
| **Design Engineer 1 / 2** | Design | `design.eng1@projectconnect.demo` / `design.eng2@projectconnect.demo` |
| **Development Engineer 1 / 2** | Development | `dev.eng1@projectconnect.demo` / `dev.eng2@projectconnect.demo` |
| **Validation Engineer 1 / 2** | Validation | `val.eng1@projectconnect.demo` / `val.eng2@projectconnect.demo` |

### Seeded Cross-Department Visibility Scenarios
- `PRJ-2026-001` (*Pharmaceutical Automation System*): Involves **Sales, Design, Development, Validation**.
- `PRJ-2026-002` (*Cleanroom HVAC Telemetry Feasibility*): Involves **Sales & Design only** (hidden from Development & Validation).
- `PRJ-2026-003` (*Batch Control & MES Connector*): Involves **Design & Development only** (hidden from Sales & Validation).

---

## Running Locally

### Option 1: Launch Both Servers Together
```powershell
powershell -ExecutionPolicy Bypass -File d:\Development\start-dev.ps1
```
Open `http://127.0.0.1:5173` in your browser (Swagger API docs: `http://127.0.0.1:8000/docs`).

### Option 2: Start Separately
**Backend:**
```powershell
Set-Location "d:\Development\backend"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

**Frontend:**
```powershell
$env:PATH = "d:\Development\.tools\node;$env:PATH"
Set-Location "d:\Development\frontend"
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

---

## Automated Testing & Production Build

**Run all 17+ backend security, visibility, and workflow scenarios:**
```powershell
d:\Development\backend\.venv\Scripts\pytest.exe -v d:\Development\backend\tests
```

**Build frontend production bundle:**
```powershell
$env:PATH = "d:\Development\.tools\node;$env:PATH"
Set-Location "d:\Development\frontend"
npm.cmd run build
```

---

## Docker / PostgreSQL Production Deployment

Copy `backend/.env.example` to `backend/.env`, configure `SECRET_KEY` and `POSTGRES_PASSWORD`, and run:
```bash
docker compose up -d --build
```
Access the production application at `http://localhost:3000`.
