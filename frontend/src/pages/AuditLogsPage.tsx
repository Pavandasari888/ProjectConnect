import { useEffect, useState } from "react";
import { ScrollText, Search } from "lucide-react";
import { apiRequest } from "../api/client";
import type { ActivityLogItem } from "../types";
import { StatusBadge } from "../components/StatusBadge";

export function AuditLogsPage() {
  const [logs, setLogs] = useState<ActivityLogItem[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const qs = actionFilter.trim() ? `?action=${encodeURIComponent(actionFilter.trim())}` : "";
      const data = await apiRequest<ActivityLogItem[]>(`/system/audit-logs${qs}`);
      setLogs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit logs");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <ScrollText className="h-6 w-6 text-navy-700" /> System-Wide Audit Logs
        </h1>
        <p className="text-sm text-slate-500">
          Immutable security, authentication, permission, and lifecycle audit trail across the platform.
        </p>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      <div className="card p-4 flex gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && load()}
            placeholder="Filter by action (e.g., LOGIN, PROJECT_CREATED, ACCESS_PERMISSIONS)..."
            className="input-field pl-9"
          />
        </div>
        <button onClick={load} className="btn-secondary">Filter</button>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 uppercase font-semibold text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Timestamp</th>
                <th className="px-4 py-3 text-left">Actor</th>
                <th className="px-4 py-3 text-left">Action</th>
                <th className="px-4 py-3 text-left">Scope</th>
                <th className="px-4 py-3 text-left">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-500">Loading audit logs...</td></tr>
              ) : (
                logs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                    <td className="px-4 py-2.5">
                      <span className="font-semibold text-slate-900">{l.actor_name}</span>{" "}
                      <StatusBadge value={l.actor_role} />
                    </td>
                    <td className="px-4 py-2.5 font-mono font-semibold text-navy-800">{l.action}</td>
                    <td className="px-4 py-2.5 text-slate-600">{l.project_code} {l.department_name ? `(${l.department_name})` : ""}</td>
                    <td className="px-4 py-2.5 text-slate-700">{l.details}</td>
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
