import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Download, Upload } from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import type { ChangeRequestItem, CommentItem } from "../types";
import { StatusBadge } from "../components/StatusBadge";

const ECR_STAGES = [
  "Change Requested",
  "Impact Assessment",
  "Under Review",
  "Approved",
  "Rejected",
  "Implementation",
  "Verification",
  "Closed",
];

export function ChangeRequestDetailPage() {
  const { ecrId } = useParams<{ ecrId: string }>();

  const [ecr, setEcr] = useState<ChangeRequestItem | null>(null);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const [nextStatus, setNextStatus] = useState("Impact Assessment");
  const [notes, setNotes] = useState("");
  const [impact, setImpact] = useState("");
  const [affected, setAffected] = useState("");
  const [implDetails, setImplDetails] = useState("");

  const [attachFile, setAttachFile] = useState<File | null>(null);
  const [attachNote, setAttachNote] = useState("");
  const [commentBody, setCommentBody] = useState("");

  const load = async () => {
    if (!ecrId) return;
    setLoading(true);
    try {
      const [item, comms] = await Promise.all([
        apiRequest<ChangeRequestItem>(`/change-requests/${ecrId}`),
        apiRequest<CommentItem[]>(`/change-requests/${ecrId}/comments`),
      ]);
      setEcr(item);
      setComments(comms);
      setImpact(item.impact_assessment || "");
      setAffected(item.affected_deliverables || "");
      setImplDetails(item.implementation_details || "");
      const idx = ECR_STAGES.indexOf(item.status);
      setNextStatus(ECR_STAGES[Math.min(idx + 1, ECR_STAGES.length - 1)] || "Closed");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load change request");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [ecrId]);

  const handleTransition = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ecr) return;
    setError("");
    setMsg("");
    try {
      const updated = await apiRequest<ChangeRequestItem>(`/change-requests/${ecr.id}/transition`, {
        method: "POST",
        body: JSON.stringify({
          new_status: nextStatus,
          notes: notes || `Moved to ${nextStatus}`,
          impact_assessment: impact || null,
          affected_deliverables: affected || null,
          implementation_details: implDetails || null,
        }),
      });
      setEcr(updated);
      setNotes("");
      setMsg(`Change request transitioned to ${updated.status}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Transition failed");
    }
  };

  const handleAttach = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ecr || !attachFile) return;
    setError("");
    try {
      const fd = new FormData();
      fd.append("notes", attachNote || "Supporting attachment");
      fd.append("file", attachFile);
      const updated = await apiRequest<ChangeRequestItem>(`/change-requests/${ecr.id}/supporting-file`, {
        method: "POST",
        body: fd,
      });
      setEcr(updated);
      setAttachFile(null);
      setAttachNote("");
      setMsg("Supporting file attached to change audit log.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Attachment failed");
    }
  };

  const handlePostComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ecr || !commentBody.trim()) return;
    try {
      const added = await apiRequest<CommentItem>(`/change-requests/${ecr.id}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: commentBody }),
      });
      setComments((prev) => [...prev, added]);
      setCommentBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comment failed");
    }
  };

  if (loading) return <div className="text-sm text-slate-500">Loading change request...</div>;
  if (!ecr) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error || "Change request not found"}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <Link to="/change-requests" className="inline-flex items-center gap-1 text-xs font-semibold text-navy-700 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Engineering Change Requests
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-2.5">
          <span className="font-mono rounded bg-navy-100 px-2.5 py-0.5 text-xs font-bold text-navy-800">{ecr.ecr_code}</span>
          <h1 className="text-2xl font-bold text-slate-900">{ecr.title}</h1>
          <StatusBadge value={ecr.status} />
          <StatusBadge value={ecr.priority} />
        </div>
        <p className="mt-1 text-xs text-slate-500">
          {ecr.project_code} — {ecr.project_name} • Responsible Dept: {ecr.responsible_department_name} • Raised {ecr.date_raised} by {ecr.requested_by_name}
        </p>
      </div>

      <div className="card p-4 overflow-x-auto">
        <div className="flex items-center gap-2 min-w-max">
          {ECR_STAGES.filter((s) => s !== "Rejected" || ecr.status === "Rejected").map((stage) => (
            <div
              key={stage}
              className={`rounded-lg border px-3 py-1.5 text-xs font-semibold ${
                ecr.status === stage ? "border-navy-700 bg-navy-800 text-white" : "border-slate-200 bg-slate-50 text-slate-500"
              }`}
            >
              {stage}
            </div>
          ))}
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="card p-5 space-y-3 text-sm">
            <div>
              <div className="text-xs font-bold uppercase text-slate-400">Description</div>
              <p className="mt-1 text-slate-800">{ecr.description}</p>
            </div>
            <div>
              <div className="text-xs font-bold uppercase text-slate-400">Reason</div>
              <p className="mt-1 text-slate-800">{ecr.reason}</p>
            </div>
            <div className="grid grid-cols-2 gap-3 border-t border-slate-100 pt-2 text-xs">
              <div><span className="font-semibold text-slate-500">Assigned Admin:</span> {ecr.assigned_admin_name || "—"}</div>
              <div><span className="font-semibold text-slate-500">Target Date:</span> {ecr.target_completion_date || "—"}</div>
              <div className="col-span-2"><span className="font-semibold text-slate-500">Affected Deliverables:</span> {ecr.affected_deliverables || "—"}</div>
              <div className="col-span-2"><span className="font-semibold text-slate-500">Impact Assessment:</span> {ecr.impact_assessment || "Pending"}</div>
              <div className="col-span-2"><span className="font-semibold text-slate-500">Implementation Details:</span> {ecr.implementation_details || "Pending"}</div>
            </div>
          </div>

          <div className="card p-5">
            <h2 className="text-base font-bold text-slate-900 mb-3">Admin Workflow Transition</h2>
            <form onSubmit={handleTransition} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <select value={nextStatus} onChange={(e) => setNextStatus(e.target.value)} className="input-field">
                  {ECR_STAGES.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <input type="text" value={affected} onChange={(e) => setAffected(e.target.value)} placeholder="Affected deliverables" className="input-field" />
              </div>
              <textarea rows={2} value={impact} onChange={(e) => setImpact(e.target.value)} placeholder="Impact assessment" className="input-field" />
              <textarea rows={2} value={implDetails} onChange={(e) => setImplDetails(e.target.value)} placeholder="Implementation details" className="input-field" />
              <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Transition audit note..." className="input-field" />
              <div className="flex justify-end">
                <button type="submit" className="btn-primary">Update Change Stage</button>
              </div>
            </form>
          </div>

          <div className="card p-5">
            <h2 className="text-sm font-bold text-slate-900 mb-3">Attach Supporting Document</h2>
            <form onSubmit={handleAttach} className="flex flex-col sm:flex-row gap-2">
              <input type="text" value={attachNote} onChange={(e) => setAttachNote(e.target.value)} placeholder="Attachment note..." className="input-field" />
              <input type="file" required onChange={(e) => setAttachFile(e.target.files?.[0] || null)} className="input-field py-1.5" />
              <button type="submit" className="btn-secondary whitespace-nowrap"><Upload className="h-4 w-4" /> Attach</button>
            </form>
          </div>
        </div>

        <div className="space-y-6">
          <div className="card p-5">
            <h2 className="text-base font-bold text-slate-900 mb-3">Audit History</h2>
            <div className="space-y-3 max-h-80 overflow-y-auto">
              {(ecr.history || []).map((h) => (
                <div key={h.id} className="border-l-2 border-navy-400 pl-3 text-xs">
                  <div className="font-bold">{h.previous_status ? `${h.previous_status} → ` : ""}{h.new_status}</div>
                  {h.notes && <p className="text-slate-700 mt-0.5">{h.notes}</p>}
                  {h.supporting_file_name && (
                    <button
                      onClick={() => downloadProtectedFile(`/change-requests/${ecr.id}/history/${h.id}/download`, h.supporting_file_name!).catch((err) => setError(err.message))}
                      className="mt-1 inline-flex items-center gap-1 text-[11px] font-semibold text-navy-700 hover:underline"
                    >
                      <Download className="h-3 w-3" /> {h.supporting_file_name}
                    </button>
                  )}
                  <div className="text-[11px] text-slate-400 mt-0.5">{h.changed_by_name} • {new Date(h.created_at).toLocaleString()}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-5">
            <h2 className="text-base font-bold text-slate-900 mb-3">Admin Comments</h2>
            <div className="space-y-2 max-h-48 overflow-y-auto mb-3">
              {comments.map((c) => (
                <div key={c.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                  <div className="font-bold">{c.author_name}</div>
                  <p className="mt-0.5 text-slate-700">{c.body}</p>
                </div>
              ))}
            </div>
            <form onSubmit={handlePostComment} className="flex gap-2">
              <input type="text" value={commentBody} onChange={(e) => setCommentBody(e.target.value)} placeholder="Add note..." className="input-field" />
              <button type="submit" className="btn-primary">Post</button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
