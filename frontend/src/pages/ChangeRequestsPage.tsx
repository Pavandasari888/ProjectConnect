import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Building2,
  ExternalLink,
  FileText,
  Filter,
  GitPullRequest,
  Lock,
  Plus,
  Search,
} from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type {
  ChangeRequestItem,
  Department,
  EngineeringChangeRegisterOut,
  Project,
  ProjectTaskItem,
  User,
} from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";
import { getDepartmentColor } from "../utils/theme";

const CHANGE_TYPES = ["New Upload", "Revision", "Submission", "Other"];

const ECR_STATUSES = [
  "Change Requested",
  "Impact Assessment",
  "Under Review",
  "Approved",
  "Rejected",
  "Implementation",
  "Verification",
  "Closed",
];

export function ChangeRequestsPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const canViewEcrs = user?.role === "department_admin" || Boolean(user?.permissions?.can_access_ecm);

  const [viewMode, setViewMode] = useState<"register" | "ecr">("register");
  const [registerData, setRegisterData] = useState<EngineeringChangeRegisterOut | null>(null);
  const [ecrs, setEcrs] = useState<ChangeRequestItem[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);
  const [tasks, setTasks] = useState<ProjectTaskItem[]>([]);

  // Register filters
  const [projectFilter, setProjectFilter] = useState(searchParams.get("project_id") || "");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [changeTypeFilter, setChangeTypeFilter] = useState("");
  const [taskFilter, setTaskFilter] = useState("");
  const [userFilter, setUserFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [searchText, setSearchText] = useState("");

  // ECR filter
  const [ecrStatusFilter, setEcrStatusFilter] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    project_id: "",
    title: "",
    description: "",
    reason: "",
    responsible_department_id: "",
    assigned_admin_id: "",
    priority: "High",
    target_completion_date: "",
    impact_assessment: "",
    affected_deliverables: "",
  });

  const loadRegister = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (projectFilter) qs.set("project_id", projectFilter);
      if (departmentFilter) qs.set("department_id", departmentFilter);
      if (changeTypeFilter) qs.set("change_type", changeTypeFilter);
      if (taskFilter) qs.set("task_id", taskFilter);
      if (userFilter) qs.set("changed_by_id", userFilter);
      if (dateFrom) qs.set("date_from", dateFrom);
      if (dateTo) qs.set("date_to", dateTo);
      if (searchText.trim()) qs.set("search", searchText.trim());
      const data = await apiRequest<EngineeringChangeRegisterOut>(`/change-requests/register?${qs.toString()}`);
      setRegisterData(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Engineering Changes register");
    } finally {
      setLoading(false);
    }
  };

  const loadEcrs = async () => {
    if (!canViewEcrs) return;
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (projectFilter) qs.set("project_id", projectFilter);
      if (ecrStatusFilter) qs.set("status", ecrStatusFilter);
      const data = await apiRequest<ChangeRequestItem[]>(`/change-requests?${qs.toString()}`);
      setEcrs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load formal ECRs");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (viewMode === "register") {
      loadRegister();
    } else {
      loadEcrs();
    }
  }, [
    viewMode,
    projectFilter,
    departmentFilter,
    changeTypeFilter,
    taskFilter,
    userFilter,
    dateFrom,
    dateTo,
    ecrStatusFilter,
  ]);

  useEffect(() => {
    Promise.all([
      apiRequest<Project[]>("/projects"),
      apiRequest<Department[]>("/departments"),
      apiRequest<User[]>("/users/directory"),
      apiRequest<ProjectTaskItem[]>("/tasks"),
    ])
      .then(([p, d, u, t]) => {
        setProjects(p);
        setDepartments(d);
        setDirectory(u);
        setTasks(t);
      })
      .catch(() => {});
  }, []);

  const admins = directory.filter((u) => u.role === "department_admin");

  const handleCreateEcr = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/change-requests", {
        method: "POST",
        body: JSON.stringify({
          project_id: Number(form.project_id),
          title: form.title,
          description: form.description,
          reason: form.reason,
          responsible_department_id: Number(form.responsible_department_id),
          assigned_admin_id: form.assigned_admin_id ? Number(form.assigned_admin_id) : null,
          priority: form.priority,
          target_completion_date: form.target_completion_date || null,
          impact_assessment: form.impact_assessment || null,
          affected_deliverables: form.affected_deliverables || null,
        }),
      });
      setCreateOpen(false);
      await loadEcrs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create engineering change request");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <GitPullRequest className="h-6 w-6 text-navy-700" />
            <span>Engineering Changes — Project Change Register</span>
          </h1>
          <p className="text-sm text-slate-500">
            Central department-wise register automatically recording document uploads, revisions, submissions, and task-linked changes.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canViewEcrs && (
            <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 text-xs">
              <button
                type="button"
                onClick={() => setViewMode("register")}
                className={`rounded-md px-3 py-1.5 font-semibold ${
                  viewMode === "register" ? "bg-navy-800 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                Change Register
              </button>
              <button
                type="button"
                onClick={() => setViewMode("ecr")}
                className={`rounded-md px-3 py-1.5 font-semibold ${
                  viewMode === "ecr" ? "bg-navy-800 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                Formal ECRs
              </button>
            </div>
          )}
          {canViewEcrs && viewMode === "ecr" && (
            <button onClick={() => setCreateOpen(true)} className="btn-primary text-xs">
              <Plus className="h-4 w-4" />
              <span>Raise ECR</span>
            </button>
          )}
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      {viewMode === "register" ? (
        <>
          {/* 4 Department Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {(registerData?.department_counts || []).map((dc) => {
              const selected = departmentFilter === String(dc.department_id);
              const color = getDepartmentColor(dc.department_code);
              return (
                <button
                  key={dc.department_id}
                  type="button"
                  onClick={() =>
                    setDepartmentFilter(selected ? "" : String(dc.department_id))
                  }
                  className={`card p-4 text-left transition-all ${
                    selected ? "ring-2 ring-navy-700 border-navy-700 bg-navy-50/40" : "hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-bold"
                      style={{ backgroundColor: `${color.hex}15`, color: color.hex }}
                    >
                      <Building2 className="h-3.5 w-3.5" />
                      {dc.department_name}
                    </span>
                    <span className="text-2xl font-extrabold text-slate-900">{dc.change_count}</span>
                  </div>
                  <div className="mt-2 text-xs text-slate-500">
                    {selected ? "Showing this department (click to show all)" : "Click to filter recorded changes"}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Filters */}
          <div className="card p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs font-bold text-slate-700">
                <Filter className="h-3.5 w-3.5 text-navy-700" /> Filter Change Register
              </div>
              {(projectFilter || departmentFilter || changeTypeFilter || taskFilter || userFilter || dateFrom || dateTo || searchText) && (
                <button
                  type="button"
                  onClick={() => {
                    setProjectFilter("");
                    setDepartmentFilter("");
                    setChangeTypeFilter("");
                    setTaskFilter("");
                    setUserFilter("");
                    setDateFrom("");
                    setDateTo("");
                    setSearchText("");
                  }}
                  className="text-xs font-semibold text-navy-700 hover:underline"
                >
                  Clear All Filters
                </button>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <div className="relative">
                <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  placeholder="Search doc, comment, task..."
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && loadRegister()}
                  className="input-field pl-8"
                />
              </div>
              <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className="input-field">
                <option value="">All Accessible Projects</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>
                ))}
              </select>
              <select value={departmentFilter} onChange={(e) => setDepartmentFilter(e.target.value)} className="input-field">
                <option value="">All Departments</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
              <select value={changeTypeFilter} onChange={(e) => setChangeTypeFilter(e.target.value)} className="input-field">
                <option value="">All Change Types</option>
                {CHANGE_TYPES.map((ct) => (
                  <option key={ct} value={ct}>{ct}</option>
                ))}
              </select>
              <select value={taskFilter} onChange={(e) => setTaskFilter(e.target.value)} className="input-field">
                <option value="">All Related Tasks</option>
                {tasks.map((t) => (
                  <option key={t.id} value={t.id}>{t.task_code} — {t.title}</option>
                ))}
              </select>
              <select value={userFilter} onChange={(e) => setUserFilter(e.target.value)} className="input-field">
                <option value="">All Contributors</option>
                {directory.map((u) => (
                  <option key={u.id} value={u.id}>{u.full_name} ({u.department_name || "System"})</option>
                ))}
              </select>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="input-field"
                title="From Date"
              />
              <div className="flex gap-2">
                <input
                  type="date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                  className="input-field flex-1"
                  title="To Date"
                />
                <button type="button" onClick={loadRegister} className="btn-secondary text-xs">
                  Apply
                </button>
              </div>
            </div>
          </div>

          {/* Change Records List */}
          <div className="space-y-3">
            {loading ? (
              <div className="card p-8 text-center text-sm text-slate-500">Loading Engineering Changes...</div>
            ) : !registerData || registerData.records.length === 0 ? (
              <div className="card p-8 text-center text-sm text-slate-500">
                No engineering changes recorded for the selected filters. Document uploads, revisions, and submissions automatically appear here.
              </div>
            ) : (
              registerData.records.map((rec) => {
                const deptColor = getDepartmentColor(rec.department_code);
                return (
                  <div key={rec.id} className="card p-4 space-y-2">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className="rounded-full px-2.5 py-0.5 text-xs font-bold"
                          style={{ backgroundColor: `${deptColor.hex}15`, color: deptColor.hex }}
                        >
                          {rec.department_name}
                        </span>
                        <span className="font-bold text-slate-900 text-sm">{rec.document_name}</span>
                        {rec.revision_number && (
                          <span className="rounded bg-slate-100 border border-slate-200 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
                            Rev {rec.revision_number}
                          </span>
                        )}
                        <StatusBadge value={rec.change_type} />
                      </div>
                      <div className="text-xs text-slate-500">
                        <Link to={`/projects/${rec.project_id}`} className="font-semibold text-navy-700 hover:underline">
                          {rec.project_code} — {rec.project_name}
                        </Link>
                      </div>
                    </div>

                    <p className="text-xs text-slate-700 whitespace-pre-wrap">{rec.comment}</p>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs text-slate-500">
                      <div className="flex flex-wrap items-center gap-3">
                        <span>
                          Updated by <strong className="text-slate-800">{rec.changed_by_name}</strong> on{" "}
                          {new Date(rec.created_at).toLocaleString()}
                        </span>
                        {rec.task_code && (
                          <span className="inline-flex items-center gap-1.5 rounded bg-blue-50 border border-blue-200 px-2 py-0.5 text-blue-900">
                            Related Task: <strong>{rec.task_code}</strong> ({rec.task_status})
                            {rec.task_departments.length > 0 && ` • ${rec.task_departments.join(", ")}`}
                          </span>
                        )}
                      </div>
                      <div>
                        {rec.can_access_document && rec.document_id ? (
                          <Link
                            to={`/documents/${rec.document_id}`}
                            className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 font-semibold text-navy-700 hover:bg-slate-50"
                          >
                            <FileText className="h-3.5 w-3.5" /> Open Document <ExternalLink className="h-3 w-3" />
                          </Link>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-400">
                            <Lock className="h-3 w-3" /> Restricted Document
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </>
      ) : (
        <>
          <div className="card p-4 flex flex-wrap gap-3">
            <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className="input-field sm:w-64">
              <option value="">All Involved Projects</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
            </select>
            <select value={ecrStatusFilter} onChange={(e) => setEcrStatusFilter(e.target.value)} className="input-field sm:w-52">
              <option value="">All ECR Statuses</option>
              {ECR_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>

          <div className="card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-4 py-3 text-left">ECR Code</th>
                    <th className="px-4 py-3 text-left">Project</th>
                    <th className="px-4 py-3 text-left">Responsible Dept</th>
                    <th className="px-4 py-3 text-left">Priority</th>
                    <th className="px-4 py-3 text-left">Status</th>
                    <th className="px-4 py-3 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 bg-white">
                  {loading ? (
                    <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">Loading ECRs...</td></tr>
                  ) : ecrs.length === 0 ? (
                    <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">No formal ECRs found.</td></tr>
                  ) : (
                    ecrs.map((e) => (
                      <tr key={e.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3">
                          <div className="font-mono font-bold text-navy-800">{e.ecr_code}</div>
                          <div className="font-semibold text-slate-900">{e.title}</div>
                        </td>
                        <td className="px-4 py-3 text-xs">
                          <div className="font-mono text-slate-700">{e.project_code}</div>
                          <div className="text-slate-500">{e.project_name}</div>
                        </td>
                        <td className="px-4 py-3 text-xs">{e.responsible_department_name}</td>
                        <td className="px-4 py-3"><StatusBadge value={e.priority} /></td>
                        <td className="px-4 py-3"><StatusBadge value={e.status} /></td>
                        <td className="px-4 py-3 text-right">
                          <Link to={`/change-requests/${e.id}`} className="btn-secondary text-xs">Open</Link>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Raise Formal Engineering Change Request" maxWidth="max-w-2xl">
            <form onSubmit={handleCreateEcr} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="label-text">Project *</label>
                  <select required value={form.project_id} onChange={(e) => setForm({ ...form, project_id: e.target.value })} className="input-field">
                    <option value="">Select project...</option>
                    {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="label-text">Responsible Department *</label>
                  <select required value={form.responsible_department_id} onChange={(e) => setForm({ ...form, responsible_department_id: e.target.value })} className="input-field">
                    <option value="">Select department...</option>
                    {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label className="label-text">Change Title *</label>
                <input type="text" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Reason *</label>
                <input type="text" required value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Technical Description *</label>
                <textarea rows={3} required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="input-field" />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div>
                  <label className="label-text">Assign Dept Admin</label>
                  <select value={form.assigned_admin_id} onChange={(e) => setForm({ ...form, assigned_admin_id: e.target.value })} className="input-field">
                    <option value="">Auto / Unassigned</option>
                    {admins.map((a) => <option key={a.id} value={a.id}>{a.full_name} ({a.department_name})</option>)}
                  </select>
                </div>
                <div>
                  <label className="label-text">Priority</label>
                  <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} className="input-field">
                    <option value="Low">Low</option>
                    <option value="Medium">Medium</option>
                    <option value="High">High</option>
                    <option value="Critical">Critical</option>
                  </select>
                </div>
                <div>
                  <label className="label-text">Target Completion</label>
                  <input type="date" value={form.target_completion_date} onChange={(e) => setForm({ ...form, target_completion_date: e.target.value })} className="input-field" />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setCreateOpen(false)} className="btn-secondary">Cancel</button>
                <button type="submit" className="btn-primary">Submit Change Request</button>
              </div>
            </form>
          </Modal>
        </>
      )}
    </div>
  );
}
