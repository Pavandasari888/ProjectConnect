import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Download,
  Send,
  Upload,
  CheckCircle2,
  XCircle,
  RotateCcw,
  History,
  Lock,
  Share2,
} from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { ChangeRequestItem, CommentItem, Department, DocumentItem, User } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";
import { DocumentCardModal } from "../components/DocumentCardModal";
import { DocumentPermissionModal } from "../components/DocumentPermissionModal";

export function DocumentDetailPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const { user } = useAuth();

  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [ecrs, setEcrs] = useState<ChangeRequestItem[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionMsg, setActionMsg] = useState("");

  const [revModalOpen, setRevModalOpen] = useState(false);
  const [revNum, setRevNum] = useState("");
  const [revSubCategory, setRevSubCategory] = useState("BOM – Automation");
  const [revChangeDesc, setRevChangeDesc] = useState("");
  const [revEcrId, setRevEcrId] = useState("");
  const [revFile, setRevFile] = useState<File | null>(null);

  const [permModalOpen, setPermModalOpen] = useState(false);

  const [decision, setDecision] = useState<"Approved" | "Changes Required" | "Revision Required" | "Rejected">("Approved");
  const [remarks, setRemarks] = useState("");
  const [commentBody, setCommentBody] = useState("");
  const [cardModalMode, setCardModalMode] = useState<"upload" | "status" | null>(null);

  const loadAll = async () => {
    if (!documentId) return;
    setLoading(true);
    setError("");
    try {
      const [d, c, depts] = await Promise.all([
        apiRequest<DocumentItem>(`/documents/${documentId}`),
        apiRequest<CommentItem[]>(`/documents/${documentId}/comments`),
        apiRequest<Department[]>("/departments"),
      ]);
      setDoc(d);
      setComments(c);
      setDepartments(depts);
      if (user?.role === "department_admin") {
        apiRequest<ChangeRequestItem[]>(`/change-requests?project_id=${d.project_id}`)
          .then(setEcrs)
          .catch(() => {});
        apiRequest<User[]>("/users/directory")
          .then(setDirectory)
          .catch(() => {});
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [documentId]);

  if (loading) return <div className="text-sm text-slate-500">Loading document details...</div>;
  if (!doc) {
    return (
      <div className="space-y-3">
        <Link to="/documents" className="inline-flex items-center gap-1 text-sm font-semibold text-navy-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Documents
        </Link>
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error || "Document not found"}
        </div>
      </div>
    );
  }

  const isOwningDept = user?.department_id === doc.department_id;
  const isDeptAdmin = user?.role === "department_admin";
  const nextSuggestedRev = (() => {
    const cur = doc.current_revision_number || "A";
    if (cur.length === 1 && cur >= "A" && cur < "Z") return String.fromCharCode(cur.charCodeAt(0) + 1);
    return `${cur}-1`;
  })();

  const handleSubmitForReview = async () => {
    setError("");
    setActionMsg("");
    try {
      const updated = await apiRequest<DocumentItem>(`/documents/${doc.id}/submit-review`, { method: "POST" });
      setDoc(updated);
      setActionMsg("Document submitted for review.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submit failed");
    }
  };

  const handleUploadRevision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!revFile) return;
    if (revChangeDesc.trim().length < 3) {
      setError("A mandatory comment (at least 3 characters) explaining this revision is required.");
      return;
    }
    setError("");
    setActionMsg("");
    try {
      const fd = new FormData();
      fd.append("revision_number", revNum);
      fd.append("change_description", revChangeDesc);
      if (revEcrId) fd.append("related_change_request_id", revEcrId);
      if (doc.title === "Customer Data" && revSubCategory) fd.append("sub_category", revSubCategory);
      fd.append("file", revFile);
      const updated = await apiRequest<DocumentItem>(`/documents/${doc.id}/revisions`, { method: "POST", body: fd });
      setDoc(updated);
      setRevModalOpen(false);
      setRevFile(null);
      setActionMsg(`Uploaded Revision ${revNum}. All prior revisions remain preserved.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Revision upload failed");
    }
  };

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setActionMsg("");
    try {
      const updated = await apiRequest<DocumentItem>(`/documents/${doc.id}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, remarks }),
      });
      setDoc(updated);
      setRemarks("");
      setActionMsg(`Review recorded: ${decision}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review failed");
    }
  };

  const handlePostComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentBody.trim()) return;
    try {
      const added = await apiRequest<CommentItem>(`/documents/${doc.id}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: commentBody }),
      });
      setComments((prev) => [...prev, added]);
      setCommentBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comment failed");
    }
  };

  const currentRev = doc.revisions?.find((r) => r.id === doc.current_revision_id);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to="/documents" className="inline-flex items-center gap-1 text-xs font-semibold text-navy-700 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Document Repository
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2.5">
            <span className="font-mono rounded bg-navy-100 px-2.5 py-0.5 text-xs font-bold text-navy-800">
              {doc.document_number}
            </span>
            <h1 className="text-2xl font-bold text-slate-900">{doc.title}</h1>
            <StatusBadge value={doc.status} />
            {doc.is_confidential && (
              <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2.5 py-0.5 text-xs font-bold text-rose-800">
                <Lock className="h-3 w-3" /> Confidential ({doc.department_name})
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {doc.project_code} — {doc.project_name} • {doc.department_name} • {doc.category}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {currentRev && (
            <button
              onClick={() =>
                downloadProtectedFile(
                  `/documents/${doc.id}/revisions/${currentRev.id}/download`,
                  currentRev.file_name
                ).catch((err) => setError(err.message))
              }
              className="btn-secondary"
            >
              <Download className="h-4 w-4" /> Download Rev {currentRev.revision_number}
            </button>
          )}
          {isOwningDept && (
            <>
              <button
                onClick={() => setCardModalMode("status")}
                className="btn-secondary"
              >
                Update Status & Comment
              </button>
              <button
                onClick={() => {
                  if (!doc.current_revision_id) {
                    setCardModalMode("upload");
                  } else {
                    setRevNum(nextSuggestedRev);
                    setRevChangeDesc("");
                    setRevEcrId("");
                    setRevFile(null);
                    setRevModalOpen(true);
                  }
                }}
                className="btn-secondary"
              >
                <Upload className="h-4 w-4" /> {doc.current_revision_id ? "Upload Revision" : "Upload Document"}
              </button>
              {doc.current_revision_id && doc.status !== "Under Review" && doc.status !== "Approved" && (
                <button onClick={handleSubmitForReview} className="btn-primary">
                  <Send className="h-4 w-4" /> Submit for Review
                </button>
              )}
              {isDeptAdmin && (
                <button
                  onClick={() => setPermModalOpen(true)}
                  className="btn-secondary"
                >
                  <Share2 className="h-4 w-4" /> Permissions
                </button>
              )}
            </>
          )}
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {actionMsg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{actionMsg}</div>}

      {/* Admin Review Panel */}
      {isDeptAdmin && currentRev && (
        <div className="card p-5 border-navy-200 bg-navy-50/30">
          <h2 className="text-base font-bold text-slate-900">
            Department Admin Deliverable Review — Revision {currentRev.revision_number}
          </h2>
          <form onSubmit={handleReviewSubmit} className="mt-3 space-y-3">
            <div className="flex flex-wrap gap-3">
              <button type="button" onClick={() => setDecision("Approved")} className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold ${decision === "Approved" ? "border-emerald-600 bg-emerald-50 text-emerald-800" : "border-slate-300 bg-white text-slate-700"}`}>
                <CheckCircle2 className="h-4 w-4" /> Approve
              </button>
              <button type="button" onClick={() => setDecision("Changes Required")} className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold ${decision === "Changes Required" ? "border-orange-600 bg-orange-50 text-orange-800" : "border-slate-300 bg-white text-slate-700"}`}>
                <RotateCcw className="h-4 w-4" /> Changes Required
              </button>
              <button type="button" onClick={() => setDecision("Revision Required")} className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold ${decision === "Revision Required" ? "border-amber-600 bg-amber-50 text-amber-800" : "border-slate-300 bg-white text-slate-700"}`}>
                <RotateCcw className="h-4 w-4" /> Request Revision
              </button>
              <button type="button" onClick={() => setDecision("Rejected")} className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold ${decision === "Rejected" ? "border-rose-600 bg-rose-50 text-rose-800" : "border-slate-300 bg-white text-slate-700"}`}>
                <XCircle className="h-4 w-4" /> Reject
              </button>
            </div>
            <textarea
              rows={2}
              required={decision !== "Approved"}
              value={remarks}
              onChange={(e) => setRemarks(e.target.value)}
              placeholder="Review remarks..."
              className="input-field"
            />
            <div className="flex justify-end">
              <button type="submit" className="btn-primary">Submit Review Decision</button>
            </div>
          </form>
        </div>
      )}

      {/* Immutable Revision History */}
      <div className="card overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3.5 flex items-center gap-2">
          <History className="h-4 w-4 text-navy-700" />
          <h2 className="text-base font-bold text-slate-900">
            Immutable Revision History ({doc.revisions?.length || 0} Revisions)
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 uppercase font-semibold text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Revision</th>
                <th className="px-4 py-3 text-left">File & Checksum</th>
                <th className="px-4 py-3 text-left">Change Description</th>
                <th className="px-4 py-3 text-left">Uploaded By</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {(doc.revisions || []).map((r) => (
                <tr key={r.id} className={r.id === doc.current_revision_id ? "bg-navy-50/40" : ""}>
                  <td className="px-4 py-3 font-bold text-navy-800">
                    Rev {r.revision_number}
                    {r.id === doc.current_revision_id && (
                      <span className="ml-1.5 rounded bg-navy-700 px-1.5 py-0.5 text-[10px] text-white">CURRENT</span>
                    )}
                    {r.sub_category && (
                      <div className="mt-1 inline-block rounded bg-[#D97706]/10 border border-[#D97706]/30 px-1.5 py-0.5 text-[10px] font-semibold text-[#D97706]">
                        {r.sub_category}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-800">{r.file_name}</div>
                    <div className="font-mono text-[10px] text-slate-400">
                      {(r.file_size / 1024).toFixed(1)} KB • SHA256: {r.checksum_sha256.slice(0, 12)}...
                    </div>
                  </td>
                  <td className="px-4 py-3 text-slate-700">{r.change_description}</td>
                  <td className="px-4 py-3 text-slate-600">
                    <div>{r.uploaded_by_name}</div>
                    <div className="text-[11px] text-slate-400">{new Date(r.created_at).toLocaleString()}</div>
                  </td>
                  <td className="px-4 py-3"><StatusBadge value={r.approval_status} /></td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() =>
                        downloadProtectedFile(`/documents/${doc.id}/revisions/${r.id}/download`, r.file_name).catch((err) =>
                          setError(err.message)
                        )
                      }
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Reviews & Comments */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5">
          <h2 className="text-base font-bold text-slate-900 mb-3">Approval Records</h2>
          {(doc.reviews || []).length === 0 ? (
            <p className="text-xs text-slate-500">No formal reviews recorded yet.</p>
          ) : (
            <div className="space-y-3">
              {doc.reviews!.map((rv) => (
                <div key={rv.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                  <div className="flex justify-between">
                    <span className="font-bold">Rev {rv.revision_number} — {rv.reviewer_name}</span>
                    <StatusBadge value={rv.decision} />
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    {rv.previous_status} → {rv.new_status} • {new Date(rv.reviewed_at).toLocaleString()}
                  </div>
                  {rv.remarks && <p className="mt-1 text-slate-700">{rv.remarks}</p>}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-5 flex flex-col justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900 mb-3">Document Comments</h2>
            <div className="space-y-2.5 max-h-60 overflow-y-auto">
              {comments.length === 0 ? (
                <p className="text-xs text-slate-500">No comments yet.</p>
              ) : (
                comments.map((c) => (
                  <div key={c.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                    <div className="flex justify-between">
                      <span className="font-bold text-slate-900">
                        {c.author_name} ({c.department_name || c.author_role})
                      </span>
                      <span className="text-[11px] text-slate-400">{new Date(c.created_at).toLocaleString()}</span>
                    </div>
                    <p className="mt-1 text-slate-700">{c.body}</p>
                  </div>
                ))
              )}
            </div>
          </div>
          <form onSubmit={handlePostComment} className="mt-4 flex gap-2 border-t border-slate-200 pt-3">
            <input type="text" value={commentBody} onChange={(e) => setCommentBody(e.target.value)} placeholder="Add comment..." className="input-field" />
            <button type="submit" className="btn-primary">Post</button>
          </form>
        </div>
      </div>

      {/* Upload Revision Modal */}
      <Modal open={revModalOpen} onClose={() => setRevModalOpen(false)} title={`Upload Revision — ${doc.document_number}`}>
        <form onSubmit={handleUploadRevision} className="space-y-4">
          {doc.title === "Customer Data" && (
            <div>
              <label className="label-text">Customer Data Document Type</label>
              <select value={revSubCategory} onChange={(e) => setRevSubCategory(e.target.value)} className="input-field">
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
              <label className="label-text">New Revision</label>
              <input type="text" required value={revNum} onChange={(e) => setRevNum(e.target.value)} className="input-field" />
            </div>
            {isDeptAdmin && (
              <div>
                <label className="label-text">Related ECR (Optional)</label>
                <select value={revEcrId} onChange={(e) => setRevEcrId(e.target.value)} className="input-field">
                  <option value="">None</option>
                  {ecrs.map((e) => <option key={e.id} value={e.id}>{e.ecr_code}</option>)}
                </select>
              </div>
            )}
          </div>
          <textarea rows={2} required minLength={3} placeholder="Mandatory revision comment (min 3 characters)..." value={revChangeDesc} onChange={(e) => setRevChangeDesc(e.target.value)} className="input-field" />
          <input type="file" required onChange={(e) => setRevFile(e.target.files?.[0] || null)} className="input-field py-1.5" />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setRevModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Upload Revision</button>
          </div>
        </form>
      </Modal>

      <DocumentPermissionModal
        doc={permModalOpen ? doc : null}
        departments={departments}
        directory={directory}
        onClose={() => setPermModalOpen(false)}
        onUpdated={loadAll}
      />

      <DocumentCardModal
        doc={cardModalMode ? doc : null}
        mode={cardModalMode}
        salesDepartmentId={departments.find((d) => d.code === "SALES")?.id ?? null}
        onClose={() => setCardModalMode(null)}
        onSaved={loadAll}
      />
    </div>
  );
}
