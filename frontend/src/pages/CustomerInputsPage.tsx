import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  ClipboardList,
  Download,
  Lock,
  Plus,
  Reply,
} from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { CustomerInputItem, Project, User } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";
import { TaskDetailModal } from "../components/TaskDetailModal";

export function CustomerInputsPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const isDeptAdmin = user?.role === "department_admin";

  const [items, setItems] = useState<CustomerInputItem[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);
  const [projectFilter, setProjectFilter] = useState(searchParams.get("project_id") || "");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    project_id: "",
    title: "",
    description: "",
    client_contact_name: "",
    required_by_date: new Date().toISOString().slice(0, 10),
    follow_up_remarks: "",
  });

  const [respTarget, setRespTarget] = useState<CustomerInputItem | null>(null);
  const [respText, setRespText] = useState("");
  const [respFile, setRespFile] = useState<File | null>(null);

  // Convert Client Input -> Task
  const [convertTarget, setConvertTarget] = useState<CustomerInputItem | null>(null);
  const [convertProject, setConvertProject] = useState<Project | null>(null);
  const [convertForm, setConvertForm] = useState({
    title: "",
    description: "",
    priority: "Medium",
    target_completion_date: "",
    department_ids: [] as number[],
  });

  const [activeTaskId, setActiveTaskId] = useState<number | null>(null);
  const [activeTaskMembers, setActiveTaskMembers] = useState<Project["members"]>([]);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (projectFilter) qs.set("project_id", projectFilter);
      if (statusFilter) qs.set("status", statusFilter);
      const data = await apiRequest<CustomerInputItem[]>(`/customer-inputs?${qs.toString()}`);
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Client Inputs");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [projectFilter, statusFilter]);

  useEffect(() => {
    Promise.all([
      apiRequest<Project[]>("/projects"),
      apiRequest<User[]>("/users/directory"),
    ])
      .then(([p, d]) => {
        setProjects(p);
        setDirectory(d);
      })
      .catch(() => {});
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      await apiRequest("/customer-inputs", {
        method: "POST",
        body: JSON.stringify({
          project_id: Number(form.project_id),
          title: form.title || null,
          description: form.description,
          client_contact_name: form.client_contact_name || null,
          required_by_date: form.required_by_date,
          follow_up_remarks: form.follow_up_remarks || null,
        }),
      });
      setCreateOpen(false);
      setForm({
        project_id: "",
        title: "",
        description: "",
        client_contact_name: "",
        required_by_date: new Date().toISOString().slice(0, 10),
        follow_up_remarks: "",
      });
      setMsg("Department-private Client Input recorded.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record Client Input");
    }
  };

  const handleRespond = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!respTarget) return;
    setError("");
    try {
      const fd = new FormData();
      fd.append("response_text", respText);
      if (respFile) fd.append("file", respFile);
      await apiRequest(`/customer-inputs/${respTarget.id}/respond`, { method: "POST", body: fd });
      setRespTarget(null);
      setRespText("");
      setRespFile(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record response");
    }
  };

  const handleCloseInput = async (id: number) => {
    try {
      await apiRequest(`/customer-inputs/${id}/status`, {
        method: "POST",
        body: JSON.stringify({ status: "Closed" }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to close Client Input");
    }
  };

  const openConvertModal = async (item: CustomerInputItem) => {
    setError("");
    setConvertTarget(item);
    try {
      const proj = await apiRequest<Project>(`/projects/${item.project_id}`);
      setConvertProject(proj);
      const involved = proj.departments.filter((d) => d.is_involved).map((d) => d.department_id);
      setConvertForm({
        title: item.title || item.description.slice(0, 120),
        description: item.description,
        priority: "Medium",
        target_completion_date: item.required_by_date || "",
        department_ids: involved,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load project details");
    }
  };

  const handleConvertSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!convertTarget) return;
    if (convertForm.department_ids.length === 0) {
      setError("Select at least one participating department for the task.");
      return;
    }
    setError("");
    setMsg("");
    try {
      await apiRequest(`/customer-inputs/${convertTarget.id}/convert-to-task`, {
        method: "POST",
        body: JSON.stringify({
          title: convertForm.title,
          description: convertForm.description,
          department_ids: convertForm.department_ids,
          priority: convertForm.priority,
          target_completion_date: convertForm.target_completion_date || null,
        }),
      });
      setConvertTarget(null);
      setConvertProject(null);
      setMsg("Client Input converted into a cross-department Task.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to convert Client Input to Task");
    }
  };

  const openLinkedTask = async (item: CustomerInputItem) => {
    if (!item.converted_task_id) return;
    setActiveTaskId(item.converted_task_id);
    try {
      const proj = await apiRequest<Project>(`/projects/${item.project_id}`);
      setActiveTaskMembers(proj.members || []);
    } catch {
      setActiveTaskMembers([]);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <span>Client Inputs</span>
            <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
              <Lock className="h-3 w-3" /> {user?.department_name || "Department"}-Private
            </span>
          </h1>
          <p className="text-sm text-slate-500">
            Department-private client instructions, clarifications, and inputs. Only your department can view these until a Department Manager converts an item into a cross-department Task.
          </p>
        </div>
        {user?.role !== "super_admin" && (
          <button onClick={() => setCreateOpen(true)} className="btn-primary">
            <Plus className="h-4 w-4" />
            <span>Record Client Input</span>
          </button>
        )}
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}

      <div className="card p-4 flex flex-wrap gap-3">
        <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className="input-field sm:w-64">
          <option value="">All Accessible Projects</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="input-field sm:w-52">
          <option value="">All Statuses</option>
          <option value="Requested">Requested</option>
          <option value="Awaiting Response">Awaiting Response</option>
          <option value="Overdue">Overdue</option>
          <option value="Received">Received</option>
          <option value="Closed">Closed</option>
        </select>
      </div>

      <div className="space-y-3">
        {loading ? (
          <div className="card p-8 text-center text-sm text-slate-500">Loading Client Inputs...</div>
        ) : items.length === 0 ? (
          <div className="card p-8 text-center text-sm text-slate-500">
            No Client Inputs recorded for your department in the selected filter.
          </div>
        ) : (
          items.map((item) => (
            <div key={item.id} className="card p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-navy-800">{item.project_code}</span>
                    <span className="text-xs font-semibold text-slate-500">({item.project_name})</span>
                    <span className="rounded-full bg-slate-100 border border-slate-200 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                      {item.department_name}
                    </span>
                    <StatusBadge value={item.status} />
                  </div>
                  {item.title && <h3 className="mt-1 font-bold text-slate-900">{item.title}</h3>}
                  <p className="mt-1 text-sm text-slate-800 whitespace-pre-wrap">{item.description}</p>
                </div>
                <div className="text-right text-xs text-slate-500">
                  <div>Client Contact: <strong>{item.client_contact_name}</strong></div>
                  <div>Required by: <strong className={item.status === "Overdue" ? "text-rose-600" : ""}>{item.required_by_date}</strong></div>
                  <div>Recorded by: {item.requested_by_name} on {item.requested_date}</div>
                </div>
              </div>

              {item.response_text && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                  <div className="font-bold">Client Response / Attachment</div>
                  <div className="mt-0.5">{item.response_text}</div>
                  {item.response_file_name && (
                    <button
                      onClick={() => downloadProtectedFile(`/customer-inputs/${item.id}/download`, item.response_file_name!)}
                      className="mt-2 inline-flex items-center gap-1 rounded border border-emerald-300 bg-white px-2.5 py-1 font-semibold text-emerald-800 hover:bg-emerald-100"
                    >
                      <Download className="h-3.5 w-3.5" /> {item.response_file_name}
                    </button>
                  )}
                </div>
              )}

              {item.converted_task_id && (
                <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
                  <div className="space-y-0.5">
                    <div className="font-bold text-blue-950 flex items-center gap-1.5">
                      <ClipboardList className="h-3.5 w-3.5 text-blue-700" />
                      Converted into Task: <span className="font-mono">{item.converted_task_code}</span> — {item.converted_task_title}
                    </div>
                    <div className="text-blue-800 flex flex-wrap items-center gap-2">
                      <span>Participating: <strong>{item.converted_task_departments.join(", ") || "—"}</strong></span>
                      {item.converted_task_status && <StatusBadge value={item.converted_task_status} />}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => openLinkedTask(item)}
                    className="btn-secondary text-xs"
                  >
                    Open Task
                  </button>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
                <div className="text-xs text-slate-500">{item.follow_up_remarks || ""}</div>
                <div className="flex flex-wrap items-center gap-2">
                  {isDeptAdmin && !item.converted_task_id && item.department_id === user?.department_id && (
                    <button
                      type="button"
                      onClick={() => openConvertModal(item)}
                      className="btn-primary text-xs"
                    >
                      <ClipboardList className="h-3.5 w-3.5" /> Create Task
                    </button>
                  )}
                  <button
                    onClick={() => {
                      setRespTarget(item);
                      setRespText(item.response_text || "");
                      setRespFile(null);
                    }}
                    className="btn-secondary text-xs"
                  >
                    <Reply className="h-3.5 w-3.5" /> Record Response
                  </button>
                  {item.status !== "Closed" && (
                    <button
                      onClick={() => handleCloseInput(item.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Close
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Record Client Input Modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Record Department-Private Client Input">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="label-text">Project *</label>
            <select required value={form.project_id} onChange={(e) => setForm({ ...form, project_id: e.target.value })} className="input-field">
              <option value="">Select project...</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label-text">Client Input Title</label>
            <input
              type="text"
              placeholder="e.g., Additional temperature interlock for Reactor R-101"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="input-field"
            />
          </div>
          <div>
            <label className="label-text">Detailed Description / Client Instruction *</label>
            <textarea rows={3} required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="input-field" />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="label-text">Client Contact</label>
              <input type="text" placeholder="Optional (defaults to project client)" value={form.client_contact_name} onChange={(e) => setForm({ ...form, client_contact_name: e.target.value })} className="input-field" />
            </div>
            <div>
              <label className="label-text">Required By Date *</label>
              <input type="date" required value={form.required_by_date} onChange={(e) => setForm({ ...form, required_by_date: e.target.value })} className="input-field" />
            </div>
          </div>
          <div>
            <label className="label-text">Follow-up Notes</label>
            <input type="text" value={form.follow_up_remarks} onChange={(e) => setForm({ ...form, follow_up_remarks: e.target.value })} className="input-field" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Private Input</button>
          </div>
        </form>
      </Modal>

      {/* Record Response Modal */}
      <Modal open={Boolean(respTarget)} onClose={() => setRespTarget(null)} title="Record Client Response">
        <form onSubmit={handleRespond} className="space-y-4">
          <div>
            <label className="label-text">Response Details *</label>
            <textarea rows={3} required value={respText} onChange={(e) => setRespText(e.target.value)} className="input-field" />
          </div>
          <div>
            <label className="label-text">Supporting Attachment (optional)</label>
            <input type="file" onChange={(e) => setRespFile(e.target.files?.[0] || null)} className="input-field py-1.5" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setRespTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Response</button>
          </div>
        </form>
      </Modal>

      {/* Convert Client Input -> Task Modal (Dept Manager Only) */}
      <Modal
        open={Boolean(convertTarget)}
        onClose={() => setConvertTarget(null)}
        title="Convert Client Input into Cross-Department Task"
        maxWidth="max-w-xl"
      >
        <form onSubmit={handleConvertSubmit} className="space-y-4 text-xs">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="font-bold text-slate-800">Source Client Input (#{convertTarget?.id})</div>
            <div className="text-slate-600 mt-0.5">
              Originating Department: <strong>{convertTarget?.department_name}</strong>. The private Client Input record remains private to {convertTarget?.department_name}; only the Task title, description, and attachments you share in the Task will be visible to participating departments.
            </div>
          </div>
          <div>
            <label className="label-text">Task Title *</label>
            <input
              type="text"
              required
              minLength={3}
              value={convertForm.title}
              onChange={(e) => setConvertForm({ ...convertForm, title: e.target.value })}
              className="input-field"
            />
          </div>
          <div>
            <label className="label-text">Task Description *</label>
            <textarea
              rows={3}
              required
              minLength={3}
              value={convertForm.description}
              onChange={(e) => setConvertForm({ ...convertForm, description: e.target.value })}
              className="input-field"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="label-text">Priority</label>
              <select
                value={convertForm.priority}
                onChange={(e) => setConvertForm({ ...convertForm, priority: e.target.value })}
                className="input-field"
              >
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
                <option value="Critical">Critical</option>
              </select>
            </div>
            <div>
              <label className="label-text">Target Completion Date</label>
              <input
                type="date"
                value={convertForm.target_completion_date}
                onChange={(e) => setConvertForm({ ...convertForm, target_completion_date: e.target.value })}
                className="input-field"
              />
            </div>
          </div>
          <div>
            <label className="label-text">Participating Departments *</label>
            <div className="grid grid-cols-2 gap-2 mt-1">
              {(convertProject?.departments || [])
                .filter((d) => d.is_involved)
                .map((d) => {
                  const checked = convertForm.department_ids.includes(d.department_id);
                  return (
                    <label key={d.department_id} className="flex items-center gap-2 rounded border border-slate-200 px-2.5 py-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setConvertForm((prev) => ({
                            ...prev,
                            department_ids: checked
                              ? prev.department_ids.filter((id) => id !== d.department_id)
                              : [...prev.department_ids, d.department_id],
                          }))
                        }
                      />
                      <span className="font-semibold text-slate-800">{d.name}</span>
                    </label>
                  );
                })}
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setConvertTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Linked Task</button>
          </div>
        </form>
      </Modal>

      <TaskDetailModal
        taskId={activeTaskId}
        projectMembers={activeTaskMembers}
        directory={directory}
        onClose={() => setActiveTaskId(null)}
        onUpdated={load}
      />
    </div>
  );
}
