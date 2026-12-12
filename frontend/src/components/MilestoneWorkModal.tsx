import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, History, Paperclip, Upload } from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import { DOCUMENT_CARD_STATUS_OPTIONS, type ProjectMember, type ProjectMilestone } from "../types";
import { Modal } from "./Modal";
import { StatusBadge } from "./StatusBadge";

interface MilestoneWorkModalProps {
  milestone: ProjectMilestone | null;
  projectId: number;
  members: ProjectMember[];
  isAdmin: boolean;
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

export function MilestoneWorkModal({
  milestone,
  projectId,
  members,
  isAdmin,
  onClose,
  onSaved,
}: MilestoneWorkModalProps) {
  const [subTab, setSubTab] = useState<"work" | "attachments" | "history">("work");
  const [statusVal, setStatusVal] = useState("Not Started");
  const [progress, setProgress] = useState("0");
  const [weight, setWeight] = useState("1");
  const [priority, setPriority] = useState("Medium");
  const [assignedEngId, setAssignedEngId] = useState("");
  const [startDate, setStartDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [workDesc, setWorkDesc] = useState("");
  const [dependencies, setDependencies] = useState("");
  const [blocker, setBlocker] = useState("");
  const [pendingInputs, setPendingInputs] = useState("");
  const [comment, setComment] = useState("");

  const [attFile, setAttFile] = useState<File | null>(null);
  const [attNotes, setAttNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!milestone) return;
    setSubTab("work");
    setError("");
    setMsg("");
    setStatusVal(milestone.status || "Not Started");
    setProgress(String(milestone.progress_percent ?? 0));
    setWeight(String(milestone.weight ?? 1));
    setPriority(milestone.priority || "Medium");
    setAssignedEngId(milestone.assigned_engineer_id ? String(milestone.assigned_engineer_id) : "");
    setStartDate(milestone.start_date || "");
    setDueDate(milestone.due_date || "");
    setWorkDesc(milestone.current_work_description || milestone.description || "");
    setDependencies(milestone.dependencies || "");
    setBlocker(milestone.blocker_description || "");
    setPendingInputs(milestone.pending_inputs || "");
    setComment("");
    setAttFile(null);
    setAttNotes("");
  }, [milestone?.id]);

  if (!milestone) return null;

  const deptMembers = members.filter((m) => m.department_id === milestone.department_id);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const body: Record<string, unknown> = {
        status: statusVal,
        progress_percent: Number(progress),
        priority,
        assigned_engineer_id: assignedEngId ? Number(assignedEngId) : 0,
        start_date: startDate || undefined,
        due_date: dueDate || undefined,
        current_work_description: workDesc.trim() || undefined,
        latest_progress_update: comment.trim() || undefined,
        dependencies: dependencies.trim() || undefined,
        blocker_description: blocker.trim() || undefined,
        pending_inputs: pendingInputs.trim() || undefined,
        comment: comment.trim() || undefined,
      };
      if (isAdmin) {
        body.weight = Number(weight);
      }
      await apiRequest(`/projects/${projectId}/milestones/${milestone.id}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update milestone");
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
      await apiRequest(`/projects/${projectId}/milestones/${milestone.id}/attachments`, {
        method: "POST",
        body: fd,
      });
      setAttFile(null);
      setAttNotes("");
      setMsg("Attachment uploaded to milestone.");
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal open={Boolean(milestone)} onClose={onClose} title={`Manage Milestone: ${milestone.title}`} maxWidth="max-w-2xl">
      <div className="space-y-4 text-xs">
        <div className="flex gap-4 border-b border-slate-200 font-semibold">
          <button
            type="button"
            onClick={() => setSubTab("work")}
            className={`pb-2 border-b-2 ${subTab === "work" ? "border-navy-800 text-navy-800" : "border-transparent text-slate-500"}`}
          >
            Work &amp; Progress
          </button>
          <button
            type="button"
            onClick={() => setSubTab("attachments")}
            className={`pb-2 border-b-2 inline-flex items-center gap-1 ${subTab === "attachments" ? "border-navy-800 text-navy-800" : "border-transparent text-slate-500"}`}
          >
            <Paperclip className="h-3.5 w-3.5" /> Attachments ({milestone.attachments?.length || 0})
          </button>
          <button
            type="button"
            onClick={() => setSubTab("history")}
            className={`pb-2 border-b-2 inline-flex items-center gap-1 ${subTab === "history" ? "border-navy-800 text-navy-800" : "border-transparent text-slate-500"}`}
          >
            <History className="h-3.5 w-3.5" /> Update History ({milestone.history?.length || 0})
          </button>
        </div>

        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-rose-700">{error}</div>}
        {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-emerald-800">{msg}</div>}

        {subTab === "work" && (
          <form onSubmit={handleSave} className="space-y-3">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label className="label-text">Status</label>
                <select value={statusVal} onChange={(e) => setStatusVal(e.target.value)} className="input-field">
                  {DOCUMENT_CARD_STATUS_OPTIONS.filter((s) => s !== "Not Available").map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label-text">Progress %</label>
                <input type="number" min={0} max={100} value={progress} onChange={(e) => setProgress(e.target.value)} className="input-field" />
              </div>
              <div>
                <label className="label-text">Priority</label>
                <select value={priority} onChange={(e) => setPriority(e.target.value)} className="input-field">
                  {["Low", "Medium", "High", "Critical"].map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </div>
              <div>
                <label className="label-text">Weight {isAdmin ? "" : "(Admin)"}</label>
                <input type="number" min={0.1} max={100} step="0.1" disabled={!isAdmin} value={weight} onChange={(e) => setWeight(e.target.value)} className="input-field disabled:bg-slate-100" />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="label-text">Responsible Engineer</label>
                <select value={assignedEngId} onChange={(e) => setAssignedEngId(e.target.value)} className="input-field">
                  <option value="">Department Manager / Unassigned</option>
                  {deptMembers.map((m) => (
                    <option key={m.user_id} value={m.user_id}>{m.full_name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label-text">Planned Start</label>
                <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="input-field" />
              </div>
              <div>
                <label className="label-text">Expected Completion</label>
                <input type="date" required value={dueDate} onChange={(e) => setDueDate(e.target.value)} className="input-field" />
              </div>
            </div>

            <div>
              <label className="label-text">Current Work Description</label>
              <textarea rows={2} value={workDesc} onChange={(e) => setWorkDesc(e.target.value)} className="input-field" />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="label-text">Dependencies</label>
                <input type="text" value={dependencies} onChange={(e) => setDependencies(e.target.value)} className="input-field" />
              </div>
              <div>
                <label className="label-text">Pending Inputs</label>
                <input type="text" value={pendingInputs} onChange={(e) => setPendingInputs(e.target.value)} className="input-field" />
              </div>
              <div>
                <label className="label-text">Blocker</label>
                <input type="text" value={blocker} onChange={(e) => setBlocker(e.target.value)} className="input-field" />
              </div>
            </div>

            <div>
              <label className="label-text">Progress Update / Comment</label>
              <textarea rows={2} placeholder="Summarize milestone progress or IPDS review remarks..." value={comment} onChange={(e) => setComment(e.target.value)} className="input-field" />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
              <button type="submit" disabled={saving} className="btn-primary">
                <CheckCircle2 className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Milestone Update"}
              </button>
            </div>
          </form>
        )}

        {subTab === "attachments" && (
          <div className="space-y-4">
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {(!milestone.attachments || milestone.attachments.length === 0) ? (
                <p className="text-slate-500">No deliverable files attached to this milestone yet.</p>
              ) : (
                milestone.attachments.map((att) => (
                  <div key={att.id} className="flex items-center justify-between border border-slate-200 rounded-lg p-2.5 bg-slate-50">
                    <div>
                      <div className="font-semibold text-slate-900">{att.file_name}</div>
                      <div className="text-[11px] text-slate-500">
                        {(att.file_size / 1024).toFixed(1)} KB • {att.uploaded_by_name} • {new Date(att.created_at).toLocaleString()}
                      </div>
                      {att.notes && <div className="text-slate-600 mt-0.5">{att.notes}</div>}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        downloadProtectedFile(
                          `/projects/${projectId}/milestones/${milestone.id}/attachments/${att.id}/download`,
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
              <div className="font-semibold text-slate-800">Attach Deliverable File to Milestone</div>
              <input type="file" required onChange={(e) => setAttFile(e.target.files?.[0] || null)} className="input-field py-1.5" />
              <input type="text" placeholder="Attachment notes (optional)" value={attNotes} onChange={(e) => setAttNotes(e.target.value)} className="input-field" />
              <div className="flex justify-end">
                <button type="submit" disabled={saving || !attFile} className="btn-primary">
                  <Upload className="h-3.5 w-3.5" /> {saving ? "Uploading..." : "Attach File"}
                </button>
              </div>
            </form>
          </div>
        )}

        {subTab === "history" && (
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {(!milestone.history || milestone.history.length === 0) ? (
              <p className="text-slate-500">No updates recorded yet.</p>
            ) : (
              milestone.history.map((h) => (
                <div key={h.id} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50 space-y-1">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      {h.previous_status && <span className="text-slate-400 line-through">{h.previous_status}</span>}
                      <span>→</span>
                      <StatusBadge value={h.new_status} />
                      {h.new_progress !== null && <span className="font-semibold text-slate-700">{h.new_progress}%</span>}
                    </div>
                    <span className="text-[11px] text-slate-400">{h.changed_by_name} • {new Date(h.created_at).toLocaleString()}</span>
                  </div>
                  {h.comment && <div className="text-slate-700 italic">{h.comment}</div>}
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
