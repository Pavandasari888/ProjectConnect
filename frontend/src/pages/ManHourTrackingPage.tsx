import React, { useEffect, useState } from "react";
import { Clock, Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DocumentItem, Project, TimeEntryItem } from "../types";
import { Modal } from "../components/Modal";

interface EffortSummary {
  by_project: { project_id: number; project_code: string; project_name: string; planned_hours: number; actual_hours: number }[];
  by_department: { department_name: string; planned_hours: number; actual_hours: number }[];
  by_employee: { user_id: number; full_name: string; department_name: string; actual_hours: number; entries_count: number }[];
}

export function ManHourTrackingPage() {
  const { user } = useAuth();
  const canLog = user?.role !== "super_admin";

  const [entries, setEntries] = useState<TimeEntryItem[]>([]);
  const [summary, setSummary] = useState<EffortSummary | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [deliverables, setDeliverables] = useState<DocumentItem[]>([]);
  const [projectFilter, setProjectFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({
    project_id: "",
    document_id: "",
    work_date: new Date().toISOString().slice(0, 10),
    start_time: "09:00",
    end_time: "17:30",
    break_minutes: "30",
    description: "",
  });

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (projectFilter) qs.set("project_id", projectFilter);
      const [list, sum] = await Promise.all([
        apiRequest<TimeEntryItem[]>(`/time-entries?${qs.toString()}`),
        apiRequest<EffortSummary>("/time-entries/summary"),
      ]);
      setEntries(list);
      setSummary(sum);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load time entries");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [projectFilter]);

  useEffect(() => {
    Promise.all([apiRequest<Project[]>("/projects"), apiRequest<DocumentItem[]>("/documents")])
      .then(([p, d]) => {
        setProjects(p);
        setDeliverables(d);
      })
      .catch(() => {});
  }, []);

  const computedHours = (() => {
    const [sh, sm] = form.start_time.split(":").map(Number);
    const [eh, em] = form.end_time.split(":").map(Number);
    if (isNaN(sh) || isNaN(eh)) return 0;
    const net = eh * 60 + em - (sh * 60 + sm) - Number(form.break_minutes || 0);
    return net > 0 ? Math.round((net / 60) * 100) / 100 : 0;
  })();

  const handleLog = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/time-entries", {
        method: "POST",
        body: JSON.stringify({
          project_id: Number(form.project_id),
          document_id: Number(form.document_id),
          work_date: form.work_date,
          start_time: `${form.start_time}:00`,
          end_time: `${form.end_time}:00`,
          break_minutes: Number(form.break_minutes),
          description: form.description,
        }),
      });
      setModalOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to log time entry");
    }
  };

  const filteredDeliverables = deliverables.filter((d) => String(d.project_id) === form.project_id);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {user?.role === "employee" ? "My Man-Hours" : `${user?.department_name || "Department"} Man-Hour Tracking`}
          </h1>
          <p className="text-sm text-slate-500">
            {user?.role === "employee"
              ? "Record your working hours against assigned project deliverables."
              : "Monitor department project-wise and employee-wise effort."}
          </p>
        </div>
        {canLog && (
          <button
            onClick={() => {
              const pid = projects[0] ? String(projects[0].id) : "";
              const firstDoc = deliverables.find((d) => String(d.project_id) === pid);
              setForm({
                project_id: pid,
                document_id: firstDoc ? String(firstDoc.id) : "",
                work_date: new Date().toISOString().slice(0, 10),
                start_time: "09:00",
                end_time: "17:30",
                break_minutes: "30",
                description: "",
              });
              setModalOpen(true);
            }}
            className="btn-primary"
          >
            <Plus className="h-4 w-4" />
            <span>Log Work Hours</span>
          </button>
        )}
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      {summary && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="card p-4">
            <h2 className="text-xs font-bold uppercase text-slate-500 mb-3">Project Planned vs Actual</h2>
            <div className="space-y-2 text-xs">
              {summary.by_project.map((p) => (
                <div key={p.project_id} className="flex items-center justify-between border-b border-slate-100 pb-1.5">
                  <span className="font-semibold text-slate-800 truncate">{p.project_code} — {p.project_name}</span>
                  <span className="font-mono font-bold text-navy-800 shrink-0 ml-2">
                    {p.actual_hours}h / {p.planned_hours}h
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-4">
            <h2 className="text-xs font-bold uppercase text-slate-500 mb-3">Department Effort</h2>
            <div className="space-y-2 text-xs">
              {summary.by_department.map((d) => (
                <div key={d.department_name} className="flex items-center justify-between border-b border-slate-100 pb-1.5">
                  <span className="font-medium text-slate-800">{d.department_name}</span>
                  <span className="font-mono font-bold text-navy-800">
                    {d.actual_hours}h / {d.planned_hours}h
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-4">
            <h2 className="text-xs font-bold uppercase text-slate-500 mb-3">
              {user?.role === "employee" ? "My Summary" : "Employee Effort"}
            </h2>
            <div className="space-y-2 text-xs">
              {summary.by_employee.map((e) => (
                <div key={e.user_id} className="flex items-center justify-between border-b border-slate-100 pb-1.5">
                  <div>
                    <div className="font-semibold text-slate-800">{e.full_name}</div>
                    <div className="text-[11px] text-slate-400">{e.department_name}</div>
                  </div>
                  <span className="font-mono font-bold text-emerald-700">{e.actual_hours}h</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="card p-4 flex items-center gap-3">
        <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className="input-field sm:w-72">
          <option value="">All Accessible Projects</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Date & Shift</th>
                <th className="px-4 py-3 text-left">Employee</th>
                <th className="px-4 py-3 text-left">Project & Activity</th>
                <th className="px-4 py-3 text-left">Description</th>
                <th className="px-4 py-3 text-right">Total Hours</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-500">Loading timesheets...</td></tr>
              ) : entries.length === 0 ? (
                <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-500">No time entries recorded.</td></tr>
              ) : (
                entries.map((te) => (
                  <tr key={te.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 text-xs">
                      <div className="font-semibold text-slate-900">{te.work_date}</div>
                      <div className="text-slate-500">
                        {te.start_time.slice(0, 5)} – {te.end_time.slice(0, 5)} ({te.break_minutes}m break)
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-semibold text-slate-900">{te.user_name}</div>
                      <div className="text-slate-500">{te.department_name || "—"}</div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-bold text-navy-700">{te.project_code}</div>
                      <div className="text-slate-700">{te.activity_title}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">{te.description}</td>
                    <td className="px-4 py-3 text-right font-mono font-bold text-navy-800">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-slate-400" />
                        {te.total_hours.toFixed(2)}h
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record Man-Hours">
        <form onSubmit={handleLog} className="space-y-4">
          <div>
            <label className="label-text">Project</label>
            <select
              required
              value={form.project_id}
              onChange={(e) => {
                const pid = e.target.value;
                const first = deliverables.find((d) => String(d.project_id) === pid);
                setForm({ ...form, project_id: pid, document_id: first ? String(first.id) : "" });
              }}
              className="input-field"
            >
              {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label-text">Deliverable</label>
            <select required value={form.document_id} onChange={(e) => setForm({ ...form, document_id: e.target.value })} className="input-field">
              <option value="">Select deliverable...</option>
              {filteredDeliverables.map((d) => <option key={d.id} value={d.id}>{d.document_number} — {d.title}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <input type="date" required value={form.work_date} onChange={(e) => setForm({ ...form, work_date: e.target.value })} className="input-field col-span-2 sm:col-span-1" />
            <input type="time" required value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} className="input-field" />
            <input type="time" required value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} className="input-field" />
            <input type="number" min={0} max={240} value={form.break_minutes} onChange={(e) => setForm({ ...form, break_minutes: e.target.value })} className="input-field" />
          </div>
          <div className="rounded-lg bg-navy-50 px-3 py-2 text-xs font-semibold text-navy-800">
            Calculated Net Hours: {computedHours.toFixed(2)} hours
          </div>
          <textarea rows={2} required placeholder="Work description..." value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="input-field" />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Time Entry</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
