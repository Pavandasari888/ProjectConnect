import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Download,
  Lock,
  MessageSquare,
  Paperclip,
  RotateCcw,
  Send,
  ShieldCheck,
  UserCheck,
  Users,
} from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { ProjectMember, ProjectTaskDetail, User } from "../types";
import { Modal } from "./Modal";
import { StatusBadge } from "./StatusBadge";

interface TaskDetailModalProps {
  taskId: number | null;
  projectMembers?: ProjectMember[];
  directory?: User[];
  onClose: () => void;
  onUpdated: () => Promise<void> | void;
}

export function TaskDetailModal({
  taskId,
  projectMembers = [],
  directory = [],
  onClose,
  onUpdated,
}: TaskDetailModalProps) {
  const { user } = useAuth();
  const [task, setTask] = useState<ProjectTaskDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  // Comment & attachment
  const [commentBody, setCommentBody] = useState("");
  const [attachFile, setAttachFile] = useState<File | null>(null);
  const [attachNotes, setAttachNotes] = useState("");

  // Department engineer assignment
  const [selectedEngIds, setSelectedEngIds] = useState<number[]>([]);
  const [assignOpen, setAssignOpen] = useState(false);

  // Department submission
  const [submitComment, setSubmitComment] = useState("");
  const [submitOpen, setSubmitOpen] = useState(false);

  // Creator request changes
  const [changesDeptId, setChangesDeptId] = useState<number | null>(null);
  const [changesReason, setChangesReason] = useState("");

  // Creator closure
  const [closureComment, setClosureComment] = useState("");
  const [closeOpen, setCloseOpen] = useState(false);

  // Reassign creator
  const [reassignOpen, setReassignOpen] = useState(false);
  const [newCreatorId, setNewCreatorId] = useState("");
  const [reassignReason, setReassignReason] = useState("");

  // Audit tabs
  const [subTab, setSubTab] = useState<"discussion" | "submissions" | "history">("discussion");

  const loadTask = async (id: number) => {
    setLoading(true);
    setError("");
    try {
      const detail = await apiRequest<ProjectTaskDetail>(`/tasks/${id}`);
      setTask(detail);
      const myPart = detail.participations.find((p) => p.department_id === user?.department_id);
      if (myPart) {
        setSelectedEngIds(myPart.assigned_engineers.map((e) => e.user_id));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load task details");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!taskId) {
      setTask(null);
      return;
    }
    setMsg("");
    setError("");
    setAssignOpen(false);
    setSubmitOpen(false);
    setCloseOpen(false);
    setReassignOpen(false);
    setChangesDeptId(null);
    loadTask(taskId);
  }, [taskId]);

  if (!taskId) return null;

  const isCreator = Boolean(task && user && task.created_by_id === user.id);
  const isDeptAdmin = user?.role === "department_admin";
  const isSuperAdmin = user?.role === "super_admin";
  const isClosedOrCancelled = task?.status === "Closed" || task?.status === "Cancelled";
  const canCloseTask = Boolean(
    task && task.participations.length > 0 && task.participations.every((p) => p.status === "Submitted")
  );
  const myParticipation = task?.participations.find((p) => p.department_id === user?.department_id);

  // Engineers in current manager's department who are members of this project
  const ownDeptProjectEngineers = projectMembers.filter(
    (m) => m.department_id === user?.department_id && m.role === "employee"
  );

  // Eligible Level 1 managers for creator reassignment
  const eligibleCreators = directory.filter(
    (u) => u.role === "department_admin" && u.is_active && u.id !== task?.created_by_id
  );

  const runAction = async (fn: () => Promise<void>, successText: string) => {
    setError("");
    setMsg("");
    try {
      await fn();
      setMsg(successText);
      if (taskId) await loadTask(taskId);
      await onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  };

  const handleAcknowledge = () =>
    runAction(
      () => apiRequest(`/tasks/${taskId}/acknowledge`, { method: "POST" }).then(() => undefined),
      "Department participation acknowledged."
    );

  const handleAssignEngineers = (e: React.FormEvent) => {
    e.preventDefault();
    runAction(
      async () => {
        await apiRequest(`/tasks/${taskId}/assign`, {
          method: "POST",
          body: JSON.stringify({ engineer_ids: selectedEngIds }),
        });
        setAssignOpen(false);
      },
      "Department engineers assigned."
    );
  };

  const handleAddComment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentBody.trim()) return;
    runAction(
      async () => {
        await apiRequest(`/tasks/${taskId}/comments`, {
          method: "POST",
          body: JSON.stringify({ body: commentBody.trim() }),
        });
        setCommentBody("");
      },
      "Comment posted."
    );
  };

  const handleUploadAttachment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!attachFile) return;
    runAction(
      async () => {
        const fd = new FormData();
        fd.append("file", attachFile);
        if (attachNotes.trim()) fd.append("notes", attachNotes.trim());
        await apiRequest(`/tasks/${taskId}/attachments`, { method: "POST", body: fd });
        setAttachFile(null);
        setAttachNotes("");
      },
      "Attachment uploaded."
    );
  };

  const handleSubmitDept = (e: React.FormEvent) => {
    e.preventDefault();
    if (!submitComment.trim()) return;
    runAction(
      async () => {
        await apiRequest(`/tasks/${taskId}/submit`, {
          method: "POST",
          body: JSON.stringify({ comment: submitComment.trim() }),
        });
        setSubmitComment("");
        setSubmitOpen(false);
      },
      "Department completion submitted."
    );
  };

  const handleRequestChanges = (e: React.FormEvent) => {
    e.preventDefault();
    if (!changesDeptId || !changesReason.trim()) return;
    runAction(
      async () => {
        await apiRequest(`/tasks/${taskId}/request-changes`, {
          method: "POST",
          body: JSON.stringify({ department_id: changesDeptId, reason: changesReason.trim() }),
        });
        setChangesDeptId(null);
        setChangesReason("");
      },
      "Changes requested from department."
    );
  };

  const handleCloseTask = (e: React.FormEvent) => {
    e.preventDefault();
    if (!closureComment.trim()) return;
    runAction(
      async () => {
        await apiRequest(`/tasks/${taskId}/close`, {
          method: "POST",
          body: JSON.stringify({ closure_comment: closureComment.trim() }),
        });
        setClosureComment("");
        setCloseOpen(false);
      },
      "Task closed."
    );
  };

  const handleReassignCreator = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCreatorId || !reassignReason.trim()) return;
    runAction(
      async () => {
        await apiRequest(`/tasks/${taskId}/reassign-creator`, {
          method: "POST",
          body: JSON.stringify({ new_creator_id: Number(newCreatorId), reason: reassignReason.trim() }),
        });
        setReassignOpen(false);
        setReassignReason("");
      },
      "Task creator reassigned."
    );
  };

  const handleStatusChange = (newStatus: "On Hold" | "Cancelled" | "In Progress") =>
    runAction(
      () =>
        apiRequest(`/tasks/${taskId}/status`, {
          method: "PATCH",
          body: JSON.stringify({ status: newStatus }),
        }).then(() => undefined),
      `Task status updated to ${newStatus}.`
    );

  return (
    <Modal
      open={Boolean(taskId)}
      onClose={onClose}
      title={task ? `${task.task_code} — ${task.title}` : "Task Details"}
      maxWidth="max-w-4xl"
    >
      {loading && !task ? (
        <div className="py-10 text-center text-sm text-slate-500">Loading task details...</div>
      ) : !task ? (
        <div className="py-6 text-sm text-rose-600">{error || "Unable to load task."}</div>
      ) : (
        <div className="space-y-5 text-xs">
          {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-rose-700">{error}</div>}
          {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-emerald-800">{msg}</div>}

          {/* Header Metadata */}
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono font-bold text-navy-800">{task.task_code}</span>
                <StatusBadge value={task.status} />
                <StatusBadge value={task.priority} />
                <span className="text-slate-500">
                  Project: <strong>{task.project_code}</strong> ({task.project_name})
                </span>
              </div>
              <div className="text-slate-500 flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" />
                Target: <strong>{task.target_completion_date || "Not set"}</strong>
              </div>
            </div>
            <p className="text-sm text-slate-800 whitespace-pre-wrap">{task.description}</p>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-slate-500 border-t border-slate-200">
              <span>
                Created by <strong>{task.created_by_name}</strong> on{" "}
                {new Date(task.created_at).toLocaleString()}
              </span>
              {!isClosedOrCancelled && (isCreator || isSuperAdmin || isDeptAdmin) && (
                <div className="flex flex-wrap items-center gap-2">
                  {isCreator && task.status !== "On Hold" && (
                    <button
                      type="button"
                      onClick={() => handleStatusChange("On Hold")}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      Put On Hold
                    </button>
                  )}
                  {isCreator && task.status === "On Hold" && (
                    <button
                      type="button"
                      onClick={() => handleStatusChange("In Progress")}
                      className="rounded border border-blue-300 bg-blue-50 px-2 py-0.5 font-semibold text-blue-700 hover:bg-blue-100"
                    >
                      Resume
                    </button>
                  )}
                  {isCreator && (
                    <button
                      type="button"
                      onClick={() => {
                        if (window.confirm("Cancel this task?")) handleStatusChange("Cancelled");
                      }}
                      className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 font-semibold text-rose-700 hover:bg-rose-100"
                    >
                      Cancel Task
                    </button>
                  )}
                  {directory.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setReassignOpen((v) => !v)}
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      Reassign Creator
                    </button>
                  )}
                </div>
              )}
            </div>

            {reassignOpen && (
              <form onSubmit={handleReassignCreator} className="mt-2 rounded border border-slate-200 bg-white p-3 space-y-2">
                <div className="font-bold text-slate-800">Controlled Creator Reassignment (Audited)</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <select
                    required
                    value={newCreatorId}
                    onChange={(e) => setNewCreatorId(e.target.value)}
                    className="input-field"
                  >
                    <option value="">Select new Level 1 Manager...</option>
                    {eligibleCreators.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.full_name} ({m.department_name})
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    required
                    minLength={3}
                    placeholder="Reason for reassignment..."
                    value={reassignReason}
                    onChange={(e) => setReassignReason(e.target.value)}
                    className="input-field"
                  />
                </div>
                <div className="flex justify-end gap-2">
                  <button type="button" onClick={() => setReassignOpen(false)} className="btn-secondary text-xs">
                    Cancel
                  </button>
                  <button type="submit" className="btn-primary text-xs">
                    Confirm Reassignment
                  </button>
                </div>
              </form>
            )}
          </div>

          {/* Participating Departments */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h4 className="font-bold text-slate-900 flex items-center gap-1.5 text-sm">
                <Users className="h-4 w-4 text-navy-700" />
                Participating Departments ({task.participations.length})
              </h4>
              {isDeptAdmin && myParticipation && !isClosedOrCancelled && (
                <div className="flex flex-wrap items-center gap-2">
                  {myParticipation.status === "Request Received" && (
                    <button
                      type="button"
                      onClick={handleAcknowledge}
                      className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 font-semibold text-white hover:bg-blue-700"
                    >
                      <UserCheck className="h-3.5 w-3.5" /> Acknowledge ({myParticipation.department_name})
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setAssignOpen((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Assign {myParticipation.department_name} Engineers
                  </button>
                  {myParticipation.status !== "Submitted" && (
                    <button
                      type="button"
                      onClick={() => setSubmitOpen((v) => !v)}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Submit {myParticipation.department_name} Work
                    </button>
                  )}
                </div>
              )}
            </div>

            {/* Assign own department engineers panel */}
            {assignOpen && isDeptAdmin && myParticipation && (
              <form onSubmit={handleAssignEngineers} className="rounded-lg border border-blue-200 bg-blue-50/50 p-3 space-y-2">
                <div className="font-bold text-slate-800">
                  Assign {myParticipation.department_name} Engineers (Project Members Only)
                </div>
                {ownDeptProjectEngineers.length === 0 ? (
                  <p className="text-slate-500 italic">
                    No {myParticipation.department_name} Level 2 engineers are assigned to this project yet. Add them in Project Settings first.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                    {ownDeptProjectEngineers.map((eng) => {
                      const checked = selectedEngIds.includes(eng.user_id);
                      return (
                        <label
                          key={eng.user_id}
                          className="flex items-center gap-2 rounded border border-slate-200 bg-white px-2.5 py-1.5 cursor-pointer"
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setSelectedEngIds((prev) =>
                                checked ? prev.filter((id) => id !== eng.user_id) : [...prev, eng.user_id]
                              )
                            }
                          />
                          <span className="font-medium text-slate-800">{eng.full_name}</span>
                          <span className="text-[11px] text-slate-400">{eng.project_role || "Engineer"}</span>
                        </label>
                      );
                    })}
                  </div>
                )}
                <div className="flex justify-end gap-2">
                  <button type="button" onClick={() => setAssignOpen(false)} className="btn-secondary text-xs">
                    Cancel
                  </button>
                  <button type="submit" className="btn-primary text-xs">
                    Save Assignment
                  </button>
                </div>
              </form>
            )}

            {/* Department Submit panel */}
            {submitOpen && isDeptAdmin && myParticipation && (
              <form onSubmit={handleSubmitDept} className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-3 space-y-2">
                <div className="font-bold text-emerald-900">
                  Submit {myParticipation.department_name} Completion
                </div>
                <textarea
                  rows={2}
                  required
                  minLength={3}
                  placeholder="Provide completion summary / remarks for the task creator..."
                  value={submitComment}
                  onChange={(e) => setSubmitComment(e.target.value)}
                  className="input-field"
                />
                <div className="flex justify-end gap-2">
                  <button type="button" onClick={() => setSubmitOpen(false)} className="btn-secondary text-xs">
                    Cancel
                  </button>
                  <button type="submit" className="btn-primary text-xs">
                    Submit Department Response
                  </button>
                </div>
              </form>
            )}

            {/* Department Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {task.participations.map((p) => (
                <div key={p.id} className="rounded-lg border border-slate-200 bg-white p-3 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">{p.department_name}</span>
                    <StatusBadge value={p.status} />
                  </div>
                  <div className="text-[11px] text-slate-500">
                    Manager: <strong>{p.dept_manager_name || "Unassigned"}</strong>
                  </div>
                  <div className="text-[11px] text-slate-600">
                    Assigned Engineers:{" "}
                    {p.assigned_engineers.length > 0
                      ? p.assigned_engineers.map((e) => e.full_name).join(", ")
                      : "None assigned yet"}
                  </div>
                  {p.submission_comment && (
                    <div className="rounded bg-emerald-50 border border-emerald-200 px-2 py-1 text-[11px] text-emerald-900">
                      <strong>Submission:</strong> {p.submission_comment}
                    </div>
                  )}
                  {p.changes_requested_reason && (
                    <div className="rounded bg-amber-50 border border-amber-200 px-2 py-1 text-[11px] text-amber-900">
                      <strong>Changes Requested:</strong> {p.changes_requested_reason}
                    </div>
                  )}
                  {isCreator && !isClosedOrCancelled && p.status === "Submitted" && (
                    <div className="pt-1">
                      <button
                        type="button"
                        onClick={() => setChangesDeptId(p.department_id)}
                        className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800 hover:bg-amber-100"
                      >
                        <RotateCcw className="h-3 w-3" /> Request Changes
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>

            {changesDeptId && (
              <form onSubmit={handleRequestChanges} className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-2">
                <div className="font-bold text-amber-900">
                  Request Changes from{" "}
                  {task.participations.find((p) => p.department_id === changesDeptId)?.department_name}
                </div>
                <textarea
                  rows={2}
                  required
                  minLength={3}
                  placeholder="Explain what changes or additional input are required..."
                  value={changesReason}
                  onChange={(e) => setChangesReason(e.target.value)}
                  className="input-field"
                />
                <div className="flex justify-end gap-2">
                  <button type="button" onClick={() => setChangesDeptId(null)} className="btn-secondary text-xs">
                    Cancel
                  </button>
                  <button type="submit" className="btn-primary text-xs">
                    Send Change Request
                  </button>
                </div>
              </form>
            )}
          </div>

          {/* Creator-Only Closure Section */}
          {task.status === "Closed" ? (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 space-y-1">
              <div className="font-bold text-emerald-900 flex items-center gap-1.5">
                <ShieldCheck className="h-4 w-4" /> Task Closed
              </div>
              <div className="text-emerald-800">
                Closed by <strong>{task.closed_by_name}</strong> on{" "}
                {task.closed_at ? new Date(task.closed_at).toLocaleString() : "—"}
              </div>
              {task.closure_comment && <div className="text-emerald-900">"{task.closure_comment}"</div>}
            </div>
          ) : !isClosedOrCancelled && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div className="flex items-center gap-2 text-slate-700">
                <Lock className="h-4 w-4 text-navy-700 shrink-0" />
                <span>
                  {canCloseTask
                    ? "All participating departments have submitted. Ready for creator closure."
                    : "Final closure is restricted to the task creator after every participating department submits."}
                </span>
              </div>
              {isCreator && (
                <button
                  type="button"
                  disabled={!canCloseTask}
                  onClick={() => setCloseOpen((v) => !v)}
                  className={`btn-primary text-xs shrink-0 ${!canCloseTask ? "opacity-50 cursor-not-allowed" : ""}`}
                >
                  Close Task
                </button>
              )}
            </div>
          )}

          {closeOpen && isCreator && canCloseTask && (
            <form onSubmit={handleCloseTask} className="rounded-lg border border-navy-200 bg-navy-50/40 p-3 space-y-2">
              <div className="font-bold text-slate-900">Final Creator Closure Confirmation</div>
              <textarea
                rows={2}
                required
                minLength={3}
                placeholder="Final closure remarks..."
                value={closureComment}
                onChange={(e) => setClosureComment(e.target.value)}
                className="input-field"
              />
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setCloseOpen(false)} className="btn-secondary text-xs">
                  Cancel
                </button>
                <button type="submit" className="btn-primary text-xs">
                  Confirm Close Task
                </button>
              </div>
            </form>
          )}

          {/* Discussion / Submissions / Audit History Tabs */}
          <div className="space-y-3">
            <div className="flex gap-2 border-b border-slate-200">
              <button
                type="button"
                onClick={() => setSubTab("discussion")}
                className={`px-3 py-2 font-semibold border-b-2 ${
                  subTab === "discussion" ? "border-navy-700 text-navy-800" : "border-transparent text-slate-500"
                }`}
              >
                Discussion &amp; Attachments ({task.comments.length} / {task.attachments.length})
              </button>
              <button
                type="button"
                onClick={() => setSubTab("submissions")}
                className={`px-3 py-2 font-semibold border-b-2 ${
                  subTab === "submissions" ? "border-navy-700 text-navy-800" : "border-transparent text-slate-500"
                }`}
              >
                Submissions ({task.submissions.length})
              </button>
              <button
                type="button"
                onClick={() => setSubTab("history")}
                className={`px-3 py-2 font-semibold border-b-2 ${
                  subTab === "history" ? "border-navy-700 text-navy-800" : "border-transparent text-slate-500"
                }`}
              >
                Status Audit ({task.history.length})
              </button>
            </div>

            {subTab === "discussion" && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <div className="lg:col-span-2 space-y-3">
                  <div className="max-h-64 overflow-y-auto space-y-2 pr-1">
                    {task.comments.length === 0 ? (
                      <p className="text-slate-400 italic">No comments yet.</p>
                    ) : (
                      task.comments.map((c) => (
                        <div
                          key={c.id}
                          className={`rounded-lg border p-2.5 ${
                            c.comment_type !== "comment"
                              ? "border-slate-200 bg-slate-50 text-slate-600"
                              : "border-slate-200 bg-white text-slate-800"
                          }`}
                        >
                          <div className="flex items-center justify-between text-[11px] text-slate-500 mb-1">
                            <span>
                              <strong className="text-slate-800">{c.author_name}</strong>{" "}
                              {c.department_name ? `(${c.department_name})` : ""}
                            </span>
                            <span>{new Date(c.created_at).toLocaleString()}</span>
                          </div>
                          <div className="whitespace-pre-wrap">{c.body}</div>
                        </div>
                      ))
                    )}
                  </div>
                  {!isClosedOrCancelled && (
                    <form onSubmit={handleAddComment} className="flex gap-2">
                      <input
                        type="text"
                        required
                        placeholder="Add a permanent comment to this task..."
                        value={commentBody}
                        onChange={(e) => setCommentBody(e.target.value)}
                        className="input-field flex-1"
                      />
                      <button type="submit" className="btn-primary text-xs">
                        <MessageSquare className="h-3.5 w-3.5" /> Post
                      </button>
                    </form>
                  )}
                </div>

                <div className="space-y-2.5 border-t lg:border-t-0 lg:border-l border-slate-200 pt-3 lg:pt-0 lg:pl-4">
                  <div className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Paperclip className="h-3.5 w-3.5 text-navy-700" /> Attachments ({task.attachments.length})
                  </div>
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {task.attachments.length === 0 ? (
                      <p className="text-slate-400 italic">No files attached.</p>
                    ) : (
                      task.attachments.map((att) => (
                        <div key={att.id} className="flex items-center justify-between gap-2 rounded border border-slate-200 p-2 bg-white">
                          <div className="min-w-0">
                            <div className="font-medium text-slate-800 truncate">{att.file_name}</div>
                            <div className="text-[10px] text-slate-500">
                              {att.uploaded_by_name} {att.department_name ? `• ${att.department_name}` : ""}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => downloadProtectedFile(`/tasks/${task.id}/attachments/${att.id}/download`, att.file_name)}
                            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-100 shrink-0"
                            title="Download"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                  {!isClosedOrCancelled && (
                    <form onSubmit={handleUploadAttachment} className="space-y-1.5 pt-1">
                      <input
                        type="file"
                        onChange={(e) => setAttachFile(e.target.files?.[0] || null)}
                        className="block w-full text-[11px] text-slate-600"
                      />
                      <input
                        type="text"
                        placeholder="File note (optional)"
                        value={attachNotes}
                        onChange={(e) => setAttachNotes(e.target.value)}
                        className="input-field"
                      />
                      <button type="submit" disabled={!attachFile} className="btn-secondary w-full text-xs">
                        <Send className="h-3 w-3" /> Upload File
                      </button>
                    </form>
                  )}
                </div>
              </div>
            )}

            {subTab === "submissions" && (
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {task.submissions.length === 0 ? (
                  <p className="text-slate-400 italic">No department submissions yet.</p>
                ) : (
                  task.submissions.map((s) => (
                    <div key={s.id} className="rounded-lg border border-slate-200 bg-white p-3">
                      <div className="flex items-center justify-between text-[11px] text-slate-500">
                        <span>
                          <strong className="text-slate-900">{s.department_name}</strong> submitted by{" "}
                          <strong>{s.submitted_by_name}</strong>
                        </span>
                        <span>{new Date(s.created_at).toLocaleString()}</span>
                      </div>
                      <p className="mt-1 text-slate-800">{s.comment}</p>
                    </div>
                  ))
                )}
              </div>
            )}

            {subTab === "history" && (
              <div className="space-y-1.5 max-h-64 overflow-y-auto">
                {task.history.map((h) => (
                  <div key={h.id} className="flex items-center justify-between rounded border border-slate-200 bg-white px-3 py-2 text-[11px]">
                    <div>
                      <span className="font-semibold text-slate-800">{h.changed_by_name}</span>
                      {h.department_name ? ` (${h.department_name})` : ""}:{" "}
                      {h.previous_status ? `${h.previous_status} → ` : ""}
                      <strong>{h.new_status}</strong>
                      {h.comment ? ` — ${h.comment}` : ""}
                    </div>
                    <span className="text-slate-400 shrink-0 ml-2">{new Date(h.created_at).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
