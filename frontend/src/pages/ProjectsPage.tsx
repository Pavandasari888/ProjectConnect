import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search, FolderKanban, CheckCircle2, XCircle, Building2 } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Department, Project, ProjectDepartmentInvitationItem, User } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { ProgressBar } from "../components/ProgressBar";
import { Modal } from "../components/Modal";

export function ProjectsPage() {
  const { user } = useAuth();
  const canCreateProject = user?.role === "department_admin" || user?.role === "super_admin";

  const [projects, setProjects] = useState<Project[]>([]);
  const [invitations, setInvitations] = useState<ProjectDepartmentInvitationItem[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    project_code: "",
    name: "",
    client_name: "",
    description: "",
    category: "Turnkey Automation",
    start_date: new Date().toISOString().slice(0, 10),
    expected_completion_date: "",
    priority: "High",
    status: "Active",
    overall_timeline_notes: "",
    department_ids: [] as number[],
    member_ids: [] as number[],
    initial_milestone_title: "",
    initial_milestone_due: "",
  });

  const loadProjects = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (statusFilter) qs.set("status", statusFilter);
      if (search.trim()) qs.set("search", search.trim());
      const data = await apiRequest<Project[]>(`/projects?${qs.toString()}`);
      setProjects(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load projects");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadProjects();
  }, [statusFilter]);

  useEffect(() => {
    if (canCreateProject) {
      Promise.all([
        apiRequest<Department[]>("/departments"),
        apiRequest<User[]>("/users/directory"),
        apiRequest<ProjectDepartmentInvitationItem[]>("/projects/department-invitations/mine?status=Pending"),
      ])
        .then(([d, u, invs]) => {
          setDepartments(d);
          setDirectory(u);
          setInvitations(invs);
        })
        .catch(() => {});
    }
  }, [canCreateProject]);

  const handleRespondInvitation = async (inv: ProjectDepartmentInvitationItem, decision: "Approved" | "Rejected") => {
    setError("");
    try {
      await apiRequest(`/projects/${inv.project_id}/department-invitations/${inv.id}/respond`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      setInvitations((prev) => prev.filter((x) => x.id !== inv.id));
      await loadProjects();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to respond to invitation");
    }
  };

  const toggleDept = (id: number) => {
    if (id === user?.department_id) return; // Creator's department is always involved
    setForm((prev) => ({
      ...prev,
      department_ids: prev.department_ids.includes(id)
        ? prev.department_ids.filter((x) => x !== id)
        : [...prev.department_ids, id],
    }));
  };

  const toggleMember = (id: number) => {
    setForm((prev) => ({
      ...prev,
      member_ids: prev.member_ids.includes(id)
        ? prev.member_ids.filter((x) => x !== id)
        : [...prev.member_ids, id],
    }));
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const milestones =
        form.initial_milestone_title.trim() && form.initial_milestone_due && user?.department_id
          ? [
              {
                department_id: user.department_id,
                title: form.initial_milestone_title.trim(),
                due_date: form.initial_milestone_due,
              },
            ]
          : [];

      await apiRequest("/projects", {
        method: "POST",
        body: JSON.stringify({
          project_code: form.project_code,
          name: form.name,
          client_name: form.client_name,
          description: form.description || null,
          category: form.category,
          start_date: form.start_date,
          expected_completion_date: form.expected_completion_date,
          priority: form.priority,
          status: form.status,
          overall_timeline_notes: form.overall_timeline_notes || null,
          departments: form.department_ids.map((did) => ({ department_id: did })),
          members: form.member_ids.map((uid) => ({ user_id: uid, project_role: "Project Member", can_upload_docs: true })),
          milestones,
        }),
      });
      setCreateOpen(false);
      await loadProjects();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
    }
  };

  const eligibleEmployees = directory.filter(
    (u) => u.role === "employee" && u.department_id && form.department_ids.includes(u.department_id)
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {user?.role === "employee" ? "My Assigned Projects" : "Department Projects"}
          </h1>
          <p className="text-sm text-slate-500">
            Visibility is strictly enforced by involved departments and formal project assignments.
          </p>
        </div>
        {canCreateProject && (
          <button
            onClick={async () => {
              let nextCode = `PRJ-${new Date().getFullYear()}-${String(Date.now()).slice(-4)}`;
              try {
                const res = await apiRequest<{ next_code: string }>("/projects/next-code");
                if (res?.next_code) nextCode = res.next_code;
              } catch {
                // keep fallback
              }
              setForm({
                project_code: nextCode,
                name: "",
                client_name: "",
                description: "",
                category: "Turnkey Automation",
                start_date: new Date().toISOString().slice(0, 10),
                expected_completion_date: "",
                priority: "High",
                status: "Active",
                overall_timeline_notes: "",
                department_ids: user?.department_id ? [user.department_id] : [],
                member_ids: [],
                initial_milestone_title: "",
                initial_milestone_due: "",
              });
              setCreateOpen(true);
            }}
            className="btn-primary"
          >
            <Plus className="h-4 w-4" />
            <span>Create New Project</span>
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {invitations.length > 0 && (
        <div className="card border-amber-200 bg-amber-50/70 p-4 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-bold text-amber-950">
            <Building2 className="h-4 w-4 text-amber-700" />
            <span>Pending Department Participation Invitations ({invitations.length})</span>
          </div>
          <div className="space-y-2">
            {invitations.map((inv) => (
              <div
                key={inv.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-white px-3.5 py-2.5 text-xs"
              >
                <div>
                  <div className="font-bold text-slate-900">
                    {inv.project_code} — {inv.project_name} ({inv.client_name})
                  </div>
                  <div className="text-slate-500">
                    Invited by <strong>{inv.invited_by_name}</strong> for <strong>{inv.department_name}</strong>
                    {inv.notes ? ` • "${inv.notes}"` : ""}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleRespondInvitation(inv, "Approved")}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => handleRespondInvitation(inv, "Rejected")}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 font-semibold text-rose-700 hover:bg-rose-100"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="card p-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadProjects()}
            placeholder="Search by project ID, name, or client..."
            className="input-field pl-9"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="input-field sm:w-48"
        >
          <option value="">All Statuses</option>
          <option value="Planning">Planning</option>
          <option value="Active">Active</option>
          <option value="Delayed">Delayed</option>
          <option value="Completed">Completed</option>
          <option value="On Hold">On Hold</option>
        </select>
        <button onClick={loadProjects} className="btn-secondary">
          Search
        </button>
      </div>

      {loading ? (
        <div className="text-sm text-slate-500">Loading projects...</div>
      ) : projects.length === 0 ? (
        <div className="card p-10 text-center text-sm text-slate-500">
          No visible projects match your department or assignment scope.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {projects.map((p) => (
            <div key={p.id} className="card p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <FolderKanban className="h-4 w-4 text-navy-700" />
                      <span className="font-mono text-xs font-bold text-navy-700">{p.project_code}</span>
                      <span className="text-[11px] rounded bg-slate-100 px-2 py-0.5 text-slate-600">
                        {p.category}
                      </span>
                    </div>
                    <Link
                      to={`/projects/${p.id}`}
                      className="mt-1 block text-lg font-bold text-slate-900 hover:text-navy-700"
                    >
                      {p.name}
                    </Link>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <StatusBadge value={p.priority} />
                    <StatusBadge value={p.status} />
                  </div>
                </div>

                {p.description && <p className="mt-2 text-xs text-slate-600 line-clamp-2">{p.description}</p>}

                <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-600">
                  <div>
                    <span className="font-semibold text-slate-800">Client:</span> {p.client_name}
                  </div>
                  <div>
                    <span className="font-semibold text-slate-800">Created By:</span> {p.created_by_name} ({p.creator_department_name})
                  </div>
                  <div>
                    <span className="font-semibold text-slate-800">Start:</span> {p.start_date}
                  </div>
                  <div>
                    <span className="font-semibold text-slate-800">Target End:</span> {p.expected_completion_date}
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap gap-1.5">
                  {p.departments.map((d) => (
                    <span
                      key={d.department_id}
                      className={`rounded px-2 py-0.5 text-[11px] font-semibold border ${
                        d.is_involved
                          ? "bg-navy-50 text-navy-800 border-navy-200"
                          : "bg-slate-50 text-slate-400 border-slate-200"
                      }`}
                    >
                      {d.name} {d.is_involved ? "✓" : ""}
                    </span>
                  ))}
                </div>
              </div>

              <div className="space-y-3 border-t border-slate-100 pt-3">
                <ProgressBar
                  value={p.completion_percentage}
                  label={`Completion (${p.total_activities} activities)`}
                  colorClass={p.status === "Delayed" ? "bg-rose-600" : p.status === "Completed" ? "bg-emerald-600" : "bg-navy-700"}
                />
                <div className="flex items-center justify-between text-xs">
                  <div className="flex gap-3 text-slate-500">
                    <span>Overdue: <strong className={p.overdue_activities ? "text-rose-600" : ""}>{p.overdue_activities}</strong></span>
                    <span>Pending Inputs: <strong>{p.pending_inputs}</strong></span>
                  </div>
                  <Link to={`/projects/${p.id}`} className="btn-primary py-1.5 px-3 text-xs">
                    Open Project Workspace
                  </Link>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Department Admin Project Creation Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create New Project"
        subtitle={`Creator recorded automatically: ${user?.full_name} (${user?.department_name})`}
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="label-text">Unique Project ID</label>
              <input
                type="text"
                required
                value={form.project_code}
                onChange={(e) => setForm({ ...form, project_code: e.target.value })}
                className="input-field"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="label-text">Project Name</label>
              <input
                type="text"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="input-field"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="label-text">Client Name</label>
              <input
                type="text"
                required
                value={form.client_name}
                onChange={(e) => setForm({ ...form, client_name: e.target.value })}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Project Category</label>
              <input
                type="text"
                required
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="input-field"
              />
            </div>
          </div>

          <div>
            <label className="label-text">Project Description</label>
            <textarea
              rows={2}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="input-field"
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div>
              <label className="label-text">Start Date</label>
              <input
                type="date"
                required
                value={form.start_date}
                onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Expected Completion</label>
              <input
                type="date"
                required
                value={form.expected_completion_date}
                onChange={(e) => setForm({ ...form, expected_completion_date: e.target.value })}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Priority</label>
              <select
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: e.target.value })}
                className="input-field"
              >
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
                <option value="Critical">Critical</option>
              </select>
            </div>
            <div>
              <label className="label-text">Initial Status</label>
              <select
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
                className="input-field"
              >
                <option value="Planning">Planning</option>
                <option value="Active">Active</option>
              </select>
            </div>
          </div>

          <div>
            <label className="label-text">Involved Departments (Only selected departments receive access)</label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {departments.map((d) => {
                const isOwn = d.id === user?.department_id;
                return (
                  <label
                    key={d.id}
                    className={`flex items-center gap-2 rounded-lg border px-2.5 py-2 text-xs cursor-pointer ${
                      form.department_ids.includes(d.id)
                        ? "border-navy-600 bg-navy-50 text-navy-900 font-semibold"
                        : "border-slate-200 bg-white text-slate-700"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={form.department_ids.includes(d.id)}
                      disabled={isOwn}
                      onChange={() => toggleDept(d.id)}
                    />
                    <span>
                      {d.name} {isOwn ? "(Yours)" : ""}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>

          <div>
            <label className="label-text">Assign Employees (From Selected Departments)</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-32 overflow-y-auto rounded-lg border border-slate-200 p-2.5">
              {eligibleEmployees.map((u) => (
                <label key={u.id} className="flex items-center gap-2 text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    checked={form.member_ids.includes(u.id)}
                    onChange={() => toggleMember(u.id)}
                  />
                  <span>
                    {u.full_name} <span className="text-slate-400">({u.department_name})</span>
                  </span>
                </label>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 border-t border-slate-200 pt-3">
            <div>
              <label className="label-text">Initial Milestone (Optional)</label>
              <input
                type="text"
                value={form.initial_milestone_title}
                onChange={(e) => setForm({ ...form, initial_milestone_title: e.target.value })}
                placeholder="e.g., Technical Handover Complete"
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Milestone Due Date</label>
              <input
                type="date"
                value={form.initial_milestone_due}
                onChange={(e) => setForm({ ...form, initial_milestone_due: e.target.value })}
                className="input-field"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary">
              Create & Notify Team
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
