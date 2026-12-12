import React, { useEffect, useState } from "react";
import { Download, History, Paperclip, Save, Upload } from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import type { ActivityHistoryItem, ActivityItem, ProjectMember } from "../types";
import { Modal } from "./Modal";
import { StatusBadge } from "./StatusBadge";

const ACTIVITY_STATUSES = ["Not Started", "In Progress", "Under Review", "On Hold", "Completed"] as const;
const PRIORITIES = ["Low", "Medium", "High", "Critical"] as const;

interface ActivityEditModalProps {
  activity: ActivityItem | null;
  isAdmin: boolean;
  members?: ProjectMember[];
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

export function ActivityEditModal({
  activity,
  isAdmin,
  members = [],
  onClose,
  onSaved,
}: ActivityEditModalProps) {
  const [subTab, setSubTab] = useState<"edit" | "attachments" | "history">("edit");
  const [history, setHistory] = useState<ActivityHistoryItem[]>([]);
  const [loadingHist, setLoadingHist] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    title: "",
    description: "",
    priority: "Medium",
    status: "Not Started",
    progress_percent: "0",
    weight: "10",
    planned_hours: "8",
    start_date: "",
    due_date: "",
    completion_notes: "",
    change_comment: "",
    assignee_ids: [] as number[],
  });

  const [attFile, setAttFile] = useState<File | null>(null);
  const [attNotes, setAttNotes] = useState("");

  useEffect(() => {
    if (!activity) return;
    setSubTab("edit");
    setError("");
    setMsg("");
    setForm({
      title: activity.title,
      description: activity.description || "",
      priority: activity.priority,
      status: activity.status,
      progress_percent: String(activity.progress_percent),
      weight: String(activity.weight),
      planned_hours: String(activity.planned_hours),
      start_date: activity.start_date || "",
      due_date: activity.due_date,
      completion_notes: activity.completion_notes || "",
      change_comment: "",
      assignee_ids: activity.assignees.map((a) => a.id),
    });
    setAttFile(null);
    setAttNotes("");
  }, [activity?.id]);

  const loadHistory = async (id: number) => {
    setLoadingHist(true);
    try {
      const rows = await apiRequest<ActivityHistoryItem[]>(`/activities/${id}/history`);
      setHistory(rows);
    } catch {
      setHistory([]);
    } finally {
      setLoadingHist(false);
    }
  };

  useEffect(() => {
    if (activity && subTab === "history") {
      loadHistory(activity.id);
    }
  }, [activity?.id, subTab]);

  if (!activity) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    setMsg("");
    try {
      const body: Record<string, unknown> = {
        title: form.title.trim(),
        description: form.description,
        status: form.status,
        progress_percent: Number(form.progress_percent),
        completion_notes: form.completion_notes,
        change_comment: form.change_comment.trim() || undefined,
      };
      if (isAdmin) {
        body.priority = form.priority;
        body.weight = Number(form.weight);
        body.planned_hours = Number(form.planned_hours);
        body.start_date = form.start_date || undefined;
        body.due_date = form.due_date;
        if (members.length > 0) {
          body.assignee_ids = form.assignee_ids;
        }
      }
      await apiRequest(`/activities/${activity.id}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      await onSaved();
      setMsg("Activity updated and recorded in audit history.");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update activity");
    } finally {
      setSaving(false);
    }
  };

  const handleUploadAttachment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!attFile) return;
    setSaving(true);
    setError("");
    setMsg("");
    try {
      const fd = new FormData();
      fd.append("file", attFile);
      if (attNotes.trim()) fd.append("notes", attNotes.trim());
      await apiRequest(`/activities/${activity.id}/attachments`, {
        method: "POST",
        body: fd,
      });
      setAttFile(null);
      setAttNotes("");
      setMsg("Attachment uploaded.");
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Attachment upload failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal open={Boolean(activity)} onClose={onClose} title={`Manage Activity: ${activity.title}`} maxWidth="max-w-2xl">
      <div className="space-y-4">
        <div className="flex gap-3 border-b border-slate-200 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setSubTab("edit")}
            className={`pb-2 border-b-2 ${subTab === "edit" ? "border-navy-800 text-navy-800" : "border-transparent text-slate-500"}`}
          >
            Edit Activity
          </button>
          <button
            type="button"
            onClick={() => setSubTab("attachments")}
            className={`pb-2 border-b-2 inline-flex items-center gap-1 ${subTab === "attachments" ? "border-navy-800 text-navy-800" : "border-transparent text-slate-500"}`}
          >
            <Paperclip className="h-3.5 w-3.5" /> Attachments ({activity.attachments?.length || 0})
          </button>
          <button
            type="button"
            onClick={() => setSubTab("history")}
            className={`pb-2 border-b-2 inline-flex items-center gap-1 ${subTab === "history" ? "border-navy-800 text-navy-800" : "border-transparent text-slate-500"}`}
          >
            <History className="h-3.5 w-3.5" /> Edit History
          </button>
        </div>

        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</div>}
        {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">{msg}</div>}

        {subTab === "edit" && (
          <form onSubmit={handleSave} className="space-y-3 text-xs">
            <div>
              <label className="label-text">Title</label>
              <input
                type="text"
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                className="input-field"
              />
            </div>

            <div>
              <label className="label-text">Description</label>
              <textarea
                rows={2}
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="input-field"
              />
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label className="label-text">Status</label>
                <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })} className="input-field">
                  {ACTIVITY_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              <div>
                <label className="label-text">Progress %</label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={form.progress_percent}
                  onChange={(e) => setForm({ ...form, progress_percent: e.target.value })}
                  className="input-field"
                />
              </div>
              <div>
                <label className="label-text">Priority</label>
                <select
                  disabled={!isAdmin}
                  value={form.priority}
                  onChange={(e) => setForm({ ...form, priority: e.target.value })}
                  className="input-field disabled:bg-slate-100"
                >
                  {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </div>
              <div>
                <label className="label-text">Weight %</label>
                <input
                  type="number"
                  min={1}
                  max={100}
                  disabled={!isAdmin}
                  value={form.weight}
                  onChange={(e) => setForm({ ...form, weight: e.target.value })}
                  className="input-field disabled:bg-slate-100"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="label-text">Start Date</label>
                <input
                  type="date"
                  disabled={!isAdmin}
                  value={form.start_date}
                  onChange={(e) => setForm({ ...form, start_date: e.target.value })}
                  className="input-field disabled:bg-slate-100"
                />
              </div>
              <div>
                <label className="label-text">Due Date</label>
                <input
                  type="date"
                  required
                  disabled={!isAdmin}
                  value={form.due_date}
                  onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                  className="input-field disabled:bg-slate-100"
                />
              </div>
              <div>
                <label className="label-text">Planned Hours</label>
                <input
                  type="number"
                  min={0}
                  disabled={!isAdmin}
                  value={form.planned_hours}
                  onChange={(e) => setForm({ ...form, planned_hours: e.target.value })}
                  className="input-field disabled:bg-slate-100"
                />
              </div>
            </div>

            {!isAdmin && (
              <p className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded px-2.5 py-1.5">
                Official start/due dates, weights, and assignees are controlled by your Department Admin.
              </p>
            )}

            {isAdmin && members.length > 0 && (
              <div>
                <label className="label-text">Assigned Team Members</label>
                <div className="grid grid-cols-2 gap-1.5 max-h-28 overflow-y-auto border border-slate-200 rounded p-2">
                  {members.map((m) => (
                    <label key={m.user_id} className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={form.assignee_ids.includes(m.user_id)}
                        onChange={() =>
                          setForm((prev) => ({
                            ...prev,
                            assignee_ids: prev.assignee_ids.includes(m.user_id)
                              ? prev.assignee_ids.filter((x) => x !== m.user_id)
                              : [...prev.assignee_ids, m.user_id],
                          }))
                        }
                      />
                      <span>{m.full_name} ({m.department_name})</span>
                    </label>
                  ))}
                </div>
              </div>
            )}

            <div>
              <label className="label-text">Completion / Work Notes</label>
              <textarea
                rows={2}
                placeholder="Summary of work completed, blockers, or output remarks..."
                value={form.completion_notes}
                onChange={(e) => setForm({ ...form, completion_notes: e.target.value })}
                className="input-field"
              />
            </div>

            <div>
              <label className="label-text">Reason / Audit Comment for Change</label>
              <input
                type="text"
                placeholder="Optional note explaining why this activity was updated..."
                value={form.change_comment}
                onChange={(e) => setForm({ ...form, change_comment: e.target.value })}
                className="input-field"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
              <button type="submit" disabled={saving} className="btn-primary">
                <Save className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </form>
        )}

        {subTab === "attachments" && (
          <div className="space-y-4 text-xs">
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {(!activity.attachments || activity.attachments.length === 0) ? (
                <p className="text-slate-500">No files attached to this activity yet.</p>
              ) : (
                activity.attachments.map((att) => (
                  <div key={att.id} className="flex items-center justify-between border border-slate-200 rounded-lg p-2.5 bg-slate-50">
                    <div>
                      <div className="font-semibold text-slate-900">{att.file_name}</div>
                      <div className="text-[11px] text-slate-500">
                        {(att.file_size / 1024).toFixed(1)} KB • Uploaded by {att.uploaded_by_name} on {new Date(att.created_at).toLocaleString()}
                      </div>
                      {att.notes && <div className="text-slate-600 mt-0.5">{att.notes}</div>}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        downloadProtectedFile(
                          `/activities/${activity.id}/attachments/${att.id}/download`,
                          att.file_name
                        ).catch((err) => setError(err.message))
                      }
                      className="btn-secondary text-xs shrink-0"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleUploadAttachment} className="border-t border-slate-200 pt-3 space-y-2.5">
              <div className="font-semibold text-slate-800">Upload New Attachment</div>
              <input
                type="file"
                required
                onChange={(e) => setAttFile(e.target.files?.[0] || null)}
                className="input-field py-1.5"
              />
              <input
                type="text"
                placeholder="Attachment note (optional)"
                value={attNotes}
                onChange={(e) => setAttNotes(e.target.value)}
                className="input-field"
              />
              <div className="flex justify-end">
                <button type="submit" disabled={saving || !attFile} className="btn-primary">
                  <Upload className="h-3.5 w-3.5" /> {saving ? "Uploading..." : "Attach File"}
                </button>
              </div>
            </form>
          </div>
        )}

        {subTab === "history" && (
          <div className="space-y-2 max-h-72 overflow-y-auto text-xs">
            {loadingHist ? (
              <p className="text-slate-500">Loading edit history...</p>
            ) : history.length === 0 ? (
              <p className="text-slate-500">No edits or changes recorded for this activity yet.</p>
            ) : (
              history.map((h) => (
                <div key={h.id} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900 capitalize">{h.field_name.replace(/_/g, " ")}</span>
                    <span className="text-[11px] text-slate-400">
                      {h.changed_by_name} • {new Date(h.created_at).toLocaleString()}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    {h.old_value && (
                      <span className="line-through text-slate-400 bg-white px-1.5 py-0.5 rounded border border-slate-200">
                        {h.old_value}
                      </span>
                    )}
                    {h.old_value && <span>→</span>}
                    {h.new_value && (
                      <StatusBadge value={h.new_value} />
                    )}
                  </div>
                  {h.comment && <div className="text-slate-600 italic">Note: {h.comment}</div>}
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
