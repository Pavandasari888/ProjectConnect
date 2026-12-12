import React, { useEffect, useState } from "react";
import { Shield, Trash2, UserPlus } from "lucide-react";
import { apiRequest } from "../api/client";
import type { Department, DocumentItem, DocumentPermissionItem, User } from "../types";
import { Modal } from "./Modal";
import { StatusBadge } from "./StatusBadge";

interface DocumentPermissionModalProps {
  doc: DocumentItem | null;
  departments: Department[];
  directory: User[];
  onClose: () => void;
  onUpdated: () => Promise<void> | void;
}

const ACCESS_LEVELS = ["View", "Download", "Edit", "No Access"] as const;

export function DocumentPermissionModal({
  doc,
  departments,
  directory,
  onClose,
  onUpdated,
}: DocumentPermissionModalProps) {
  const [perms, setPerms] = useState<DocumentPermissionItem[]>([]);
  const [targetType, setTargetType] = useState<"user" | "department">("user");
  const [targetUserId, setTargetUserId] = useState("");
  const [targetDeptId, setTargetDeptId] = useState("");
  const [accessLevel, setAccessLevel] = useState<(typeof ACCESS_LEVELS)[number]>("View");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const loadPerms = async (docId: number) => {
    setLoading(true);
    setError("");
    try {
      const list = await apiRequest<DocumentPermissionItem[]>(`/documents/${docId}/permissions`);
      setPerms(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document permissions");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!doc) return;
    setMsg("");
    loadPerms(doc.id);
    const otherDepts = departments.filter((d) => d.id !== doc.department_id);
    setTargetDeptId(otherDepts[0] ? String(otherDepts[0].id) : "");
    const otherUsers = directory.filter((u) => u.role !== "super_admin" && u.department_id !== doc.department_id);
    setTargetUserId(otherUsers[0] ? String(otherUsers[0].id) : "");
  }, [doc?.id]);

  if (!doc) return null;

  const otherDepts = departments.filter((d) => d.id !== doc.department_id);
  const eligibleUsers = directory.filter((u) => u.role !== "super_admin");

  const handleGrant = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      const body: Record<string, unknown> = { access_level: accessLevel };
      if (targetType === "user") {
        if (!targetUserId) return;
        body.user_id = Number(targetUserId);
      } else {
        if (!targetDeptId) return;
        body.department_id = Number(targetDeptId);
      }
      await apiRequest(`/documents/${doc.id}/permissions`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setMsg("Access permission saved.");
      await loadPerms(doc.id);
      await onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update permission");
    }
  };

  const handleRevoke = async (permId: number) => {
    setError("");
    setMsg("");
    try {
      await apiRequest(`/documents/${doc.id}/permissions/${permId}`, { method: "DELETE" });
      setMsg("Access permission revoked.");
      await loadPerms(doc.id);
      await onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke permission");
    }
  };

  return (
    <Modal open={Boolean(doc)} onClose={onClose} title={`Document Access Control — ${doc.title}`} maxWidth="max-w-2xl">
      <div className="space-y-4 text-xs">
        <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 flex items-center justify-between">
          <div>
            <div className="font-bold text-slate-900">{doc.document_number} — {doc.title}</div>
            <div className="text-slate-500">
              Owned by <strong>{doc.department_name}</strong>. Only {doc.department_name} Admin can grant or revoke external access.
            </div>
          </div>
          <Shield className="h-5 w-5 text-navy-700 shrink-0" />
        </div>

        {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-rose-700">{error}</div>}
        {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-emerald-800">{msg}</div>}

        <form onSubmit={handleGrant} className="rounded-lg border border-slate-200 p-3.5 space-y-3 bg-white">
          <div className="font-bold text-slate-800 flex items-center gap-1.5">
            <UserPlus className="h-3.5 w-3.5 text-navy-700" /> Grant or Update Access
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label className="label-text">Grant To</label>
              <select
                value={targetType}
                onChange={(e) => setTargetType(e.target.value as "user" | "department")}
                className="input-field"
              >
                <option value="user">Individual Engineer / Manager</option>
                <option value="department">Entire Department</option>
              </select>
            </div>
            <div>
              <label className="label-text">{targetType === "user" ? "Select Engineer / Manager" : "Select Department"}</label>
              {targetType === "user" ? (
                <select value={targetUserId} onChange={(e) => setTargetUserId(e.target.value)} className="input-field">
                  {eligibleUsers.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name} ({u.department_name || "No Dept"} • {u.role === "department_admin" ? "Manager" : "Engineer"})
                    </option>
                  ))}
                </select>
              ) : (
                <select value={targetDeptId} onChange={(e) => setTargetDeptId(e.target.value)} className="input-field">
                  {otherDepts.map((d) => (
                    <option key={d.id} value={d.id}>{d.name}</option>
                  ))}
                </select>
              )}
            </div>
            <div>
              <label className="label-text">Permission Level</label>
              <select
                value={accessLevel}
                onChange={(e) => setAccessLevel(e.target.value as (typeof ACCESS_LEVELS)[number])}
                className="input-field"
              >
                <option value="View">View (Read-only)</option>
                <option value="Download">Download (View &amp; Download)</option>
                <option value="Edit">Edit (View, Download &amp; Update)</option>
                <option value="No Access">No Access (Explicit Block)</option>
              </select>
            </div>
          </div>
          <p className="text-[11px] text-slate-500">
            Select individual engineers or managers to grant targeted document access without exposing documents to other users at the same role level.
          </p>
          <div className="flex justify-end">
            <button type="submit" className="btn-primary text-xs">Save Permission</button>
          </div>
        </form>

        <div className="space-y-2">
          <div className="font-bold text-slate-800">Current External Access Grants ({perms.length})</div>
          {loading ? (
            <p className="text-slate-500">Loading permissions...</p>
          ) : perms.length === 0 ? (
            <p className="text-slate-500 italic">
              No external departments or users have been granted access. Only {doc.department_name} members can see this card.
            </p>
          ) : (
            <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
              {perms.map((p) => (
                <div key={p.id} className="flex items-center justify-between px-3 py-2.5 bg-white">
                  <div>
                    <div className="font-semibold text-slate-900">
                      {p.user_name
                        ? `User: ${p.user_name}`
                        : `Department: ${p.department_name}`}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Level: <strong>{p.access_level || (p.can_edit ? "Edit" : p.can_download ? "Download" : "View")}</strong>
                      {p.granted_by_name ? ` • Granted by ${p.granted_by_name}` : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge value={p.access_level || (p.can_edit ? "Edit" : "View")} />
                    <button
                      type="button"
                      onClick={() => handleRevoke(p.id)}
                      className="inline-flex items-center gap-1 rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100"
                    >
                      <Trash2 className="h-3 w-3" /> Revoke
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
