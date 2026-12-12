import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, Link2, Upload } from "lucide-react";
import { apiRequest } from "../api/client";
import { DOCUMENT_CARD_STATUS_OPTIONS, type Department, type DocumentItem, type ProjectMember, type ProjectTaskItem } from "../types";
import { Modal } from "./Modal";

interface DocumentCardModalProps {
  doc: DocumentItem | null;
  mode: "upload" | "status" | null;
  salesDepartmentId?: number | null;
  allDepartments?: Department[];
  members?: ProjectMember[];
  tasks?: ProjectTaskItem[];
  isAdmin?: boolean;
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

export function DocumentCardModal({
  doc,
  mode,
  salesDepartmentId,
  members = [],
  tasks = [],
  isAdmin = false,
  onClose,
  onSaved,
}: DocumentCardModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [revisionNumber, setRevisionNumber] = useState("A");
  const [subCategory, setSubCategory] = useState("BOM – Automation");
  const [statusVal, setStatusVal] = useState("Submitted");
  const [relatedTaskId, setRelatedTaskId] = useState("");
  const [uploadTab, setUploadTab] = useState<"file" | "link">("file");
  const [linkTitle, setLinkTitle] = useState("");
  const [linkUrl, setLinkUrl] = useState("");
  const [linkDesc, setLinkDesc] = useState("");
  const [progressPercent, setProgressPercent] = useState("0");
  const [weight, setWeight] = useState("1");
  const [priority, setPriority] = useState("Medium");
  const [assignedEngineerId, setAssignedEngineerId] = useState("");
  const [plannedStartDate, setPlannedStartDate] = useState("");
  const [expectedCompletionDate, setExpectedCompletionDate] = useState("");
  const [currentWorkDesc, setCurrentWorkDesc] = useState("");
  const [dependencies, setDependencies] = useState("");
  const [blockerDesc, setBlockerDesc] = useState("");
  const [comment, setComment] = useState("");
  const [flagMissingInput, setFlagMissingInput] = useState(false);
  const [missingReason, setMissingReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!doc || !mode) return;
    setError("");
    setFile(null);
    setComment("");
    setProgressPercent(String(doc.progress_percent ?? 0));
    setWeight(String(doc.weight ?? 1));
    setPriority(doc.priority || "Medium");
    setAssignedEngineerId(doc.assigned_engineer_id ? String(doc.assigned_engineer_id) : "");
    setPlannedStartDate(doc.planned_start_date || "");
    setExpectedCompletionDate(doc.expected_completion_date || "");
    setCurrentWorkDesc(doc.current_work_description || "");
    setDependencies(doc.dependencies || "");
    setBlockerDesc(doc.blocker_description || "");
    setFlagMissingInput(false);
    setMissingReason(doc.missing_input_reason || "");
    if (mode === "upload") {
      const cur = doc.current_revision_number;
      let nextRev = "A";
      if (cur && cur.length === 1 && cur >= "A" && cur < "Z") {
        nextRev = String.fromCharCode(cur.charCodeAt(0) + 1);
      } else if (cur) {
        nextRev = `${cur}-1`;
      }
      if (doc.title === "Customer Data") {
        setSubCategory("BOM – Automation");
        nextRev = `BOM-${(doc.revision_count || 0) + 1}`;
      }
      setRevisionNumber(nextRev);
      setStatusVal("Submitted");
    } else {
      setStatusVal(doc.status || "In Progress");
    }
  }, [doc?.id, mode]);

  if (!doc || !mode) return null;

  const deptMembers = members.filter((m) => m.department_id === doc.department_id);

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a file to upload.");
      return;
    }
    if (comment.trim().length < 3) {
      setError("A mandatory comment (at least 3 characters) is required when uploading or revising a document.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("revision_number", revisionNumber.trim().toUpperCase());
      fd.append("comment", comment.trim());
      fd.append("status", statusVal);
      if (doc.title === "Customer Data" && subCategory) {
        fd.append("sub_category", subCategory);
      }
      if (relatedTaskId) {
        fd.append("related_task_id", relatedTaskId);
      }
      fd.append("file", file);
      await apiRequest(`/documents/${doc.id}/upload`, { method: "POST", body: fd });
      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setSaving(false);
    }
  };

  const handleLinkSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!linkTitle.trim() || !linkUrl.trim()) return;
    setSaving(true);
    setError("");
    try {
      await apiRequest(`/documents/${doc.id}/external-links`, {
        method: "POST",
        body: JSON.stringify({
          title: linkTitle.trim(),
          url: linkUrl.trim(),
          description: linkDesc.trim() || null,
          revision_id: doc.current_revision_id || null,
        }),
      });
      setLinkTitle("");
      setLinkUrl("");
      setLinkDesc("");
      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save external link");
    } finally {
      setSaving(false);
    }
  };

  const handleStatusSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const statusOrProgressChanged = statusVal !== doc.status || Number(progressPercent) !== (doc.progress_percent ?? 0);
    if (statusOrProgressChanged && comment.trim().length < 3 && !flagMissingInput && !blockerDesc.trim()) {
      setError("Please enter a progress update or comment (at least 3 characters) when updating status or progress.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const payload: Record<string, unknown> = {
        status: statusVal,
        progress_percent: Number(progressPercent),
        priority,
        assigned_engineer_id: assignedEngineerId ? Number(assignedEngineerId) : 0,
        planned_start_date: plannedStartDate || undefined,
        expected_completion_date: expectedCompletionDate || undefined,
        current_work_description: currentWorkDesc.trim() || undefined,
        latest_progress_update: comment.trim() || undefined,
        dependencies: dependencies.trim() || undefined,
        blocker_description: blockerDesc.trim() || undefined,
        comment: comment.trim() || undefined,
      };
      if (isAdmin) {
        payload.weight = Number(weight);
      }
      if (flagMissingInput && salesDepartmentId) {
        payload.notify_department_id = salesDepartmentId;
        payload.waiting_for_department_id = salesDepartmentId;
        payload.missing_input_reason = missingReason.trim() || comment.trim() || "Missing required input from Sales.";
      } else if (!flagMissingInput && doc.missing_input_reason) {
        payload.missing_input_reason = "";
      }
      await apiRequest(`/documents/${doc.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update deliverable work");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={Boolean(doc && mode)}
      onClose={onClose}
      title={
        mode === "upload"
          ? `${doc.current_revision_id ? "Upload Revision" : "Upload Document"} — ${doc.title}`
          : `Update Deliverable Work — ${doc.title}`
      }
      maxWidth="max-w-2xl"
    >
      {error && (
        <div className="mb-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      {mode === "upload" ? (
        <div className="space-y-3 text-xs">
          <div className="flex gap-2 border-b border-slate-200 pb-2">
            <button
              type="button"
              onClick={() => setUploadTab("file")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold ${
                uploadTab === "file" ? "bg-navy-800 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              <Upload className="h-3.5 w-3.5" /> Upload File / Backup
            </button>
            <button
              type="button"
              onClick={() => setUploadTab("link")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold ${
                uploadTab === "link" ? "bg-navy-800 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              <Link2 className="h-3.5 w-3.5" /> Add External Link ({doc.external_links?.length || 0})
            </button>
          </div>

          {uploadTab === "link" ? (
            <div className="space-y-3">
              {(doc.external_links || []).length > 0 && (
                <div className="space-y-1.5 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  <div className="font-bold text-slate-800">Existing External Links</div>
                  {(doc.external_links || []).map((lnk) => (
                    <div key={lnk.id} className="flex items-center justify-between gap-2 rounded bg-white border border-slate-200 px-2.5 py-1.5">
                      <div className="min-w-0">
                        <div className="font-semibold text-slate-900 truncate">{lnk.title}</div>
                        <div className="text-[11px] text-slate-500">
                          By {lnk.submitted_by_name} • {new Date(lnk.created_at).toLocaleString()}
                          {lnk.description ? ` — ${lnk.description}` : ""}
                        </div>
                      </div>
                      <a
                        href={lnk.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded border border-navy-200 bg-navy-50 px-2 py-1 font-semibold text-navy-800 hover:bg-navy-100 shrink-0"
                      >
                        Open <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  ))}
                </div>
              )}
              <form onSubmit={handleLinkSubmit} className="space-y-3">
                <div>
                  <label className="label-text">Link Title *</label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    placeholder="e.g., OneDrive TIA Portal Backup Folder"
                    value={linkTitle}
                    onChange={(e) => setLinkTitle(e.target.value)}
                    className="input-field"
                  />
                </div>
                <div>
                  <label className="label-text">External URL (OneDrive / SharePoint / Shared Storage) *</label>
                  <input
                    type="url"
                    required
                    placeholder="https://..."
                    value={linkUrl}
                    onChange={(e) => setLinkUrl(e.target.value)}
                    className="input-field"
                  />
                </div>
                <div>
                  <label className="label-text">Description / Comment</label>
                  <textarea
                    rows={2}
                    placeholder="Optional notes about this backup location..."
                    value={linkDesc}
                    onChange={(e) => setLinkDesc(e.target.value)}
                    className="input-field"
                  />
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
                  <button type="submit" disabled={saving} className="btn-primary">
                    <Link2 className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save External Link"}
                  </button>
                </div>
              </form>
            </div>
          ) : (
        <form onSubmit={handleUploadSubmit} className="space-y-3 text-xs">
          <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 text-slate-600">
            Deliverable: <strong>{doc.document_number}</strong> • Department: <strong>{doc.department_name}</strong>
          </div>
          {doc.title === "Customer Data" && (
            <div>
              <label className="label-text">Customer Data Document Type</label>
              <select value={subCategory} onChange={(e) => setSubCategory(e.target.value)} className="input-field">
                <option value="BOM – Automation">BOM – Automation</option>
                <option value="BOM – Mechanical">BOM – Mechanical</option>
                <option value="BOM">BOM (General)</option>
                <option value="I/O Budget">I/O Budget</option>
                <option value="Customer Data">Other Customer Data</option>
              </select>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label-text">Revision Number</label>
              <input
                type="text"
                required
                value={revisionNumber}
                onChange={(e) => setRevisionNumber(e.target.value)}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Status After Upload</label>
              <select value={statusVal} onChange={(e) => setStatusVal(e.target.value)} className="input-field">
                {["Submitted", "In Progress", "Under Review", "Approved", "Completed"].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="label-text">File</label>
            <input
              type="file"
              required
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="input-field py-1.5"
            />
          </div>
          <div>
            <label className="label-text">Mandatory Upload / Revision Comment *</label>
            <textarea
              rows={2}
              required
              minLength={3}
              placeholder="Explain what this document contains or what changed in this revision (min 3 characters)..."
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              className="input-field"
            />
          </div>
          {tasks.length > 0 && (
            <div>
              <label className="label-text">Related Task (Optional — links to Engineering Changes)</label>
              <select
                value={relatedTaskId}
                onChange={(e) => setRelatedTaskId(e.target.value)}
                className="input-field"
              >
                <option value="">None (Independent document upload/revision)</option>
                {tasks.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.task_code} — {t.title} ({t.status})
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={saving} className="btn-primary">
              <Upload className="h-3.5 w-3.5" /> {saving ? "Uploading..." : "Upload File"}
            </button>
          </div>
        </form>
          )}
        </div>
      ) : (
        <form onSubmit={handleStatusSubmit} className="space-y-3 text-xs max-h-[75vh] overflow-y-auto pr-1">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div>
              <label className="label-text">Work Status</label>
              <select value={statusVal} onChange={(e) => setStatusVal(e.target.value)} className="input-field">
                {DOCUMENT_CARD_STATUS_OPTIONS.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Progress %</label>
              <input
                type="number"
                min={0}
                max={100}
                value={progressPercent}
                onChange={(e) => setProgressPercent(e.target.value)}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Priority</label>
              <select value={priority} onChange={(e) => setPriority(e.target.value)} className="input-field">
                {["Low", "Medium", "High", "Critical"].map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Weight {isAdmin ? "" : "(Admin)"}</label>
              <input
                type="number"
                min={0.1}
                max={100}
                step="0.1"
                disabled={!isAdmin}
                value={weight}
                onChange={(e) => setWeight(e.target.value)}
                className="input-field disabled:bg-slate-100"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="label-text">Assigned Engineer</label>
              <select value={assignedEngineerId} onChange={(e) => setAssignedEngineerId(e.target.value)} className="input-field">
                <option value="">Unassigned</option>
                {deptMembers.map((m) => (
                  <option key={m.user_id} value={m.user_id}>{m.full_name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Planned Start Date</label>
              <input type="date" value={plannedStartDate} onChange={(e) => setPlannedStartDate(e.target.value)} className="input-field" />
            </div>
            <div>
              <label className="label-text">Expected Completion</label>
              <input type="date" value={expectedCompletionDate} onChange={(e) => setExpectedCompletionDate(e.target.value)} className="input-field" />
            </div>
          </div>

          <div>
            <label className="label-text">Current Work Description</label>
            <textarea
              rows={2}
              placeholder="Describe what work is actively being done on this deliverable..."
              value={currentWorkDesc}
              onChange={(e) => setCurrentWorkDesc(e.target.value)}
              className="input-field"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="label-text">Dependencies</label>
              <input
                type="text"
                placeholder="e.g., Waiting for confirmed instrument list..."
                value={dependencies}
                onChange={(e) => setDependencies(e.target.value)}
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Blocker / Issue</label>
              <input
                type="text"
                placeholder="Any blocker or delay reason..."
                value={blockerDesc}
                onChange={(e) => setBlockerDesc(e.target.value)}
                className="input-field"
              />
            </div>
          </div>

          <div>
            <label className="label-text">Progress Update / Comment *</label>
            <textarea
              rows={2}
              placeholder="Summarize this progress update or status change..."
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              className="input-field"
            />
          </div>

          {doc.department_code === "DESIGN" && salesDepartmentId && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-2">
              <label className="flex items-center gap-2 font-semibold text-amber-900 cursor-pointer">
                <input
                  type="checkbox"
                  checked={flagMissingInput}
                  onChange={(e) => setFlagMissingInput(e.target.checked)}
                />
                <AlertTriangle className="h-3.5 w-3.5 text-amber-700" />
                <span>Flag Missing Sales Input &amp; Notify Sales Team</span>
              </label>
              {flagMissingInput && (
                <input
                  type="text"
                  required
                  placeholder="Specify missing input needed from Sales..."
                  value={missingReason}
                  onChange={(e) => setMissingReason(e.target.value)}
                  className="input-field bg-white"
                />
              )}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={saving} className="btn-primary">
              <CheckCircle2 className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Deliverable Update"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}
