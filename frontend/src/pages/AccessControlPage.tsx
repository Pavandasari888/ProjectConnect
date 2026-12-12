import { useEffect, useState } from "react";
import { KeyRound } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { User, UserPermissions } from "../types";
import { StatusBadge } from "../components/StatusBadge";

const PERM_KEYS: { key: keyof UserPermissions; label: string }[] = [
  { key: "can_view_all_projects", label: "View All Projects" },
  { key: "can_view_confidential_docs", label: "View Confidential Docs" },
  { key: "can_access_ecm", label: "Access ECM Oversight" },
  { key: "can_view_all_reports", label: "View Portfolio Reports" },
];

export function AccessControlPage() {
  const { refreshUser } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const list = await apiRequest<User[]>("/system/access-control");
      setUsers(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load access control");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const toggleFlag = async (u: User, key: keyof UserPermissions) => {
    setError("");
    setMsg("");
    try {
      const nextVal = !u.permissions[key];
      await apiRequest(`/system/access-control/${u.id}`, {
        method: "PUT",
        body: JSON.stringify({ [key]: nextVal }),
      });
      setMsg(`Updated '${key}' for ${u.full_name} to ${nextVal}.`);
      await load();
      await refreshUser();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update permission");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <KeyRound className="h-6 w-6 text-navy-700" /> Access Control & Oversight Permissions
        </h1>
        <p className="text-sm text-slate-500">
          Explicitly configure oversight permissions. Super Admin and Employee accounts have zero unrestricted project/confidential access by default.
        </p>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 uppercase font-semibold text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">User</th>
                <th className="px-4 py-3 text-left">Role / Dept</th>
                {PERM_KEYS.map((p) => (
                  <th key={p.key} className="px-3 py-3 text-center">{p.label}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-500">Loading permissions...</td></tr>
              ) : (
                users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{u.full_name}</div>
                      <div className="text-slate-400">{u.email}</div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={u.role} />
                      <div className="mt-0.5 text-slate-500">{u.department_name || "System"}</div>
                    </td>
                    {PERM_KEYS.map((p) => (
                      <td key={p.key} className="px-3 py-3 text-center">
                        <input
                          type="checkbox"
                          checked={Boolean(u.permissions?.[p.key])}
                          onChange={() => toggleFlag(u, p.key)}
                          className="h-4 w-4 accent-navy-800 cursor-pointer"
                        />
                      </td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
