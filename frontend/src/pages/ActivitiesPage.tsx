import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Plus, MessageSquare, AlertCircle, Clock, Pencil } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { ActivityItem, CommentItem, Department, Project, User } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";
import { ActivityEditModal } from "../components/ActivityEditModal";

const ACTIVITY_STATUSES = ["Not Started", "In Progress", "Under Review", "On Hold", "Completed"] as const;

export function ActivitiesPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const isDeptAdmin = user?.role === "department_admin";

  const [activities, setActivities] = useState<ActivityItem[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);

  const [projectFilter, setProjectFilter] = useState(searchParams.get("project_id") || "");
  const [statusFilter, setStatusFilter] = useState("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    project_id: "",
    department_id: "",
    depends_on_activity_id: "",
    title: "",
    description: "",
    priority: "Medium",
    weight: "15",
    planned_hours: "16",
    due_date: new Date().toISOString().slice(0, 10),
    assignee_ids: [] as number[],
  });

  const [activeAct, setActiveAct] = useState<ActivityItem | null>(null);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [commentBody, setCommentBody] = useState("");

  const [extTarget, setExtTarget] = useState<ActivityItem | null>(null);
  const [extDate, setExtDate] = useState("");
  const [extReason, setExtReason] = useState("");
  const [editTarget, setEditTarget] = useState<ActivityItem | null>(null);

  const loadActivities = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (projectFilter) qs.set("project_id", projectFilter);
      if (statusFilter) qs.set("status", statusFilter);
      if (overdueOnly) qs.set("overdue_only", "true");
      if (user?.role === "employee") qs.set("assigned_to_me", "true");
      const data = await apiRequest<ActivityItem[]>(`/activities?${qs.toString()}`);
      setActivities(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load activities");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadActivities();
  }, [projectFilter, statusFilter, overdueOnly]);

  useEffect(() => {
    Promise.all([
      apiRequest<Project[]>("/projects"),
      apiRequest<Department[]>("/departments"),
      apiRequest<User[]>("/users/directory"),
    ])
      .then(([p, d, u]) => {
        setProjects(p);
        setDepartments(d);
        setDirectory(u.filter((x) => x.role !== "super_admin"));
      })
      .catch(() => {});
  }, []);

  const handleStatusChange = async (act: ActivityItem, nextStatus: string) => {
    setError("");
    try {
      await apiRequest(`/activities/${act.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await loadActivities();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update activity");
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/activities", {
        method: "POST",
        body: JSON.stringify({
          project_id: Number(form.project_id),
          department_id: Number(form.department_id),
          depends_on_activity_id: form.depends_on_activity_id ? Number(form.depends_on_activity_id) : null,
          title: form.title,
          description: form.description || null,
          priority: form.priority,
          weight: Number(form.weight),
          planned_hours: Number(form.planned_hours),
          due_date: form.due_date,
          assignee_ids: form.assignee_ids,
        }),
      });
      setCreateOpen(false);
      await loadActivities();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create activity");
    }
  };

  const openComments = async (act: ActivityItem) => {
    setActiveAct(act);
    setCommentBody("");
    try {
      const list = await apiRequest<CommentItem[]>(`/activities/${act.id}/comments`);
      setComments(list);
    } catch {
      setComments([]);
    }
  };

  const submitComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeAct || !commentBody.trim()) return;
    try {
      const added = await apiRequest<CommentItem>(`/activities/${activeAct.id}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: commentBody }),
      });
      setComments((prev) => [...prev, added]);
      setCommentBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to post comment");
    }
  };

  const handleExtension = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!extTarget) return;
    try {
      await apiRequest("/activities/deadline-requests", {
        method: "POST",
        body: JSON.stringify({
          activity_id: extTarget.id,
          requested_due_date: extDate,
          reason: extReason,
        }),
      });
      setExtTarget(null);
      setMsg("Deadline change request sent to your Department Admin.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit request");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {user?.role === "employee" ? "My Project Activities" : "Department Activities"}
          </h1>
          <p className="text-sm text-slate-500">
            Track assigned deliverables, update progress, and request deadline adjustments from Department Admins.
          </p>
        </div>
        {isDeptAdmin && (
          <button
            onClick={() => {
              setForm({
                project_id: projectFilter || (projects[0] ? String(projects[0].id) : ""),
                department_id: String(user?.department_id || (departments[0]?.id ?? "")),
                depends_on_activity_id: "",
                title: "",
                description: "",
                priority: "Medium",
                weight: "15",
                planned_hours: "16",
                due_date: new Date().toISOString().slice(0, 10),
                assignee_ids: [],
              });
              setCreateOpen(true);
            }}
            className="btn-primary"
          >
            <Plus className="h-4 w-4" />
            <span>Create Activity</span>
          </button>
        )}
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}

      <div className="card p-4 flex flex-wrap items-center gap-3">
        <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className="input-field sm:w-64">
          <option value="">All Accessible Projects</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>
          ))}
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="input-field sm:w-48">
          <option value="">All Statuses</option>
          {ACTIVITY_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
          <input type="checkbox" checked={overdueOnly} onChange={(e) => setOverdueOnly(e.target.checked)} />
          <span>Overdue Only</span>
        </label>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Activity & Project</th>
                <th className="px-4 py-3 text-left">Department</th>
                <th className="px-4 py-3 text-left">Assignees</th>
                <th className="px-4 py-3 text-left">Due Date</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">Loading activities...</td></tr>
              ) : activities.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">No activities match your filters.</td></tr>
              ) : (
                activities.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <Link to={`/projects/${a.project_id}`} className="font-mono text-xs font-bold text-navy-700 hover:underline">
                          {a.project_code}
                        </Link>
                        <StatusBadge value={a.priority} />
                      </div>
                      <div className="mt-0.5 font-semibold text-slate-900">{a.title}</div>
                      <div className="text-[11px] text-slate-400">
                        Progress {a.progress_percent}% • {a.actual_hours}h / {a.planned_hours}h
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">{a.department_name}</td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {a.assignees.map((x) => x.full_name).join(", ") || "Unassigned"}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className={`flex items-center gap-1 ${a.is_overdue ? "font-bold text-rose-600" : "text-slate-700"}`}>
                        {a.is_overdue && <AlertCircle className="h-3.5 w-3.5" />}
                        <span>{a.due_date}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={a.status}
                        onChange={(e) => handleStatusChange(a, e.target.value)}
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-semibold text-slate-800"
                      >
                        {ACTIVITY_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                      </select>
                    </td>
                    <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                      <button
                        onClick={() => setEditTarget(a)}
                        className="inline-flex items-center gap-1 rounded border border-navy-200 bg-navy-50 px-2.5 py-1 text-xs font-semibold text-navy-800 hover:bg-navy-100"
                      >
                        <Pencil className="h-3 w-3" /> Edit / History
                      </button>
                      {user?.role === "employee" && a.status !== "Completed" && (
                        <button
                          onClick={() => {
                            setExtTarget(a);
                            setExtDate(a.due_date);
                            setExtReason("");
                          }}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-xs font-medium text-navy-700 hover:bg-navy-50"
                        >
                          <Clock className="h-3.5 w-3.5" /> Extension
                        </button>
                      )}
                      <button
                        onClick={() => openComments(a)}
                        className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <MessageSquare className="h-3.5 w-3.5" /> Comments
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Department Activity" maxWidth="max-w-2xl">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="label-text">Project</label>
              <select required value={form.project_id} onChange={(e) => setForm({ ...form, project_id: e.target.value })} className="input-field">
                {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label-text">Department</label>
              <select required value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} className="input-field">
                {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="label-text">Activity Title</label>
            <input type="text" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="input-field" />
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} className="input-field">
              <option value="Low">Low</option>
              <option value="Medium">Medium</option>
              <option value="High">High</option>
              <option value="Critical">Critical</option>
            </select>
            <input type="number" min={1} max={100} value={form.weight} onChange={(e) => setForm({ ...form, weight: e.target.value })} className="input-field" placeholder="Weight" />
            <input type="number" min={0} value={form.planned_hours} onChange={(e) => setForm({ ...form, planned_hours: e.target.value })} className="input-field" placeholder="Planned h" />
            <input type="date" required value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} className="input-field" />
          </div>
          <div>
            <label className="label-text">Assign Employees</label>
            <div className="grid grid-cols-2 gap-2 max-h-32 overflow-y-auto rounded-lg border border-slate-200 p-2.5">
              {directory.map((u) => (
                <label key={u.id} className="flex items-center gap-2 text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    checked={form.assignee_ids.includes(u.id)}
                    onChange={() =>
                      setForm((prev) => ({
                        ...prev,
                        assignee_ids: prev.assignee_ids.includes(u.id)
                          ? prev.assignee_ids.filter((x) => x !== u.id)
                          : [...prev.assignee_ids, u.id],
                      }))
                    }
                  />
                  <span>{u.full_name} ({u.department_name})</span>
                </label>
              ))}
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Activity</button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(activeAct)} onClose={() => setActiveAct(null)} title={activeAct ? `Comments: ${activeAct.title}` : "Comments"}>
        <div className="space-y-4">
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {comments.length === 0 ? (
              <p className="text-xs text-slate-500">No comments yet.</p>
            ) : (
              comments.map((c) => (
                <div key={c.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="flex justify-between">
                    <span className="font-bold text-slate-900">{c.author_name}</span>
                    <span className="text-[11px] text-slate-400">{new Date(c.created_at).toLocaleString()}</span>
                  </div>
                  <p className="mt-1 text-slate-700">{c.body}</p>
                </div>
              ))
            )}
          </div>
          <form onSubmit={submitComment} className="flex gap-2 border-t border-slate-200 pt-3">
            <input type="text" value={commentBody} onChange={(e) => setCommentBody(e.target.value)} placeholder="Add activity update..." className="input-field" />
            <button type="submit" className="btn-primary">Post</button>
          </form>
        </div>
      </Modal>

      <Modal open={Boolean(extTarget)} onClose={() => setExtTarget(null)} title="Request Deadline Extension">
        <form onSubmit={handleExtension} className="space-y-3">
          <div className="text-xs text-slate-600">
            Activity: <strong>{extTarget?.title}</strong> (Due: {extTarget?.due_date})
          </div>
          <input type="date" required value={extDate} onChange={(e) => setExtDate(e.target.value)} className="input-field" />
          <textarea rows={2} required placeholder="Reason for extension..." value={extReason} onChange={(e) => setExtReason(e.target.value)} className="input-field" />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setExtTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Send Request</button>
          </div>
        </form>
      </Modal>

      <ActivityEditModal
        activity={editTarget}
        isAdmin={isDeptAdmin}
        onClose={() => setEditTarget(null)}
        onSaved={loadActivities}
      />
    </div>
  );
}
