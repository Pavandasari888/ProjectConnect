import React, { useEffect, useState } from "react";
import { Building2, ShieldCheck } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Department, User } from "../types";
import { ProgressBar } from "../components/ProgressBar";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";

export function DepartmentsPage() {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === "super_admin";

  const [departments, setDepartments] = useState<Department[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [assignDept, setAssignDept] = useState<Department | null>(null);
  const [selectedUserId, setSelectedUserId] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const data = await apiRequest<Department[]>("/departments");
      setDepartments(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load departments");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    if (isSuperAdmin) {
      apiRequest<User[]>("/users/directory").then(setDirectory).catch(() => {});
    }
  }, [isSuperAdmin]);

  const handleAssignAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignDept || !selectedUserId) return;
    setError("");
    try {
      await apiRequest(`/departments/${assignDept.id}/assign-admin`, {
        method: "POST",
        body: JSON.stringify({ user_id: Number(selectedUserId) }),
      });
      setAssignDept(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assign department admin");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Departments (Sales • Design • Development • Validation)</h1>
        <p className="text-sm text-slate-500">
          Four core project departments, each led by a designated Department Admin.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-500">Loading departments...</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {departments.map((d) => (
            <div key={d.id} className="card p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div className="rounded-lg bg-navy-800 p-2.5 text-white">
                      <Building2 className="h-5 w-5" />
                    </div>
                    <div>
                      <span className="font-mono text-xs font-bold text-navy-700">{d.code}</span>
                      <h3 className="text-lg font-bold text-slate-900">{d.name}</h3>
                    </div>
                  </div>
                  <StatusBadge value={d.is_active ? "Active" : "Archived"} />
                </div>

                {d.description && <p className="mt-2 text-xs text-slate-600">{d.description}</p>}

                <div className="mt-3 flex items-center justify-between rounded-lg bg-slate-50 border border-slate-200 px-3 py-2 text-xs">
                  <div>
                    <span className="text-slate-500">Department Admin: </span>
                    <strong className="text-slate-900">{d.admin_name || "Unassigned"}</strong>
                  </div>
                  {isSuperAdmin && (
                    <button
                      onClick={() => {
                        setAssignDept(d);
                        const cand = directory.find((u) => u.role !== "super_admin");
                        setSelectedUserId(cand ? String(cand.id) : "");
                      }}
                      className="inline-flex items-center gap-1 font-semibold text-navy-700 hover:underline"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" /> Assign Admin
                    </button>
                  )}
                </div>
              </div>

              <div className="space-y-3 border-t border-slate-100 pt-3">
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="rounded-lg bg-slate-50 p-2">
                    <div className="font-bold text-slate-900">{d.member_count}</div>
                    <div className="text-slate-500">Members</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2">
                    <div className="font-bold text-amber-700">{d.open_activities}</div>
                    <div className="text-slate-500">Open Activities</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2">
                    <div className="font-bold text-emerald-700">{d.completed_activities}</div>
                    <div className="text-slate-500">Completed</div>
                  </div>
                </div>
                <ProgressBar value={d.progress_percent} label="Scoped Activity Progress" />
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        open={Boolean(assignDept)}
        onClose={() => setAssignDept(null)}
        title={`Assign Primary Admin — ${assignDept?.name}`}
      >
        <form onSubmit={handleAssignAdmin} className="space-y-4">
          <select
            required
            value={selectedUserId}
            onChange={(e) => setSelectedUserId(e.target.value)}
            className="input-field"
          >
            {directory
              .filter((u) => u.role !== "super_admin")
              .map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} ({u.email})
                </option>
              ))}
          </select>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAssignDept(null)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary">
              Assign Admin
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
