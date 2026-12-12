import { useEffect, useState } from "react";
import { Download, BarChart3 } from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { ProgressBar } from "../components/ProgressBar";

interface ReportsOverview {
  projects: {
    id: number;
    project_code: string;
    name: string;
    client_name: string;
    creator_department: string;
    status: string;
    priority: string;
    completion_percentage: number;
    expected_completion_date: string;
    total_activities: number;
    overdue_activities: number;
    open_ecrs: number;
    pending_inputs: number;
  }[];
  departments: {
    code: string;
    name: string;
    total_activities: number;
    completed_activities: number;
    overdue_activities: number;
    progress_percent: number;
  }[];
  document_breakdown: Record<string, number>;
  ecr_breakdown: Record<string, number>;
}

export function ReportsPage() {
  const [data, setData] = useState<ReportsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest<ReportsOverview>("/reports/overview")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load reports"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="text-sm text-slate-500">Generating reports...</div>;
  if (error || !data) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error || "Unable to load reports"}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Department &amp; Project Reports</h1>
          <p className="text-sm text-slate-500">
            Scoped analytics for involved projects, deliverable progress, and change summaries.
          </p>
        </div>
        <button
          onClick={() =>
            downloadProtectedFile("/reports/export-csv", "project_connect_report.csv").catch((err) =>
              setError(err.message)
            )
          }
          className="btn-primary"
        >
          <Download className="h-4 w-4" />
          <span>Export CSV</span>
        </button>
      </div>

      <div className="card overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3.5 flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-navy-700" />
          <h2 className="text-base font-bold text-slate-900">Project Performance Summary</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 uppercase font-semibold text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Project</th>
                <th className="px-4 py-3 text-left">Client / Lead Dept</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-left w-44">Completion</th>
                <th className="px-4 py-3 text-right">Overdue</th>
                <th className="px-4 py-3 text-right">Open ECRs</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {data.projects.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <div className="font-mono font-bold text-navy-800">{p.project_code}</div>
                    <div className="font-medium text-slate-900">{p.name}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    <div>{p.client_name}</div>
                    <div className="text-slate-400">{p.creator_department}</div>
                  </td>
                  <td className="px-4 py-3"><StatusBadge value={p.status} /></td>
                  <td className="px-4 py-3"><ProgressBar value={p.completion_percentage} label={`${p.completion_percentage}%`} /></td>
                  <td className={`px-4 py-3 text-right font-bold ${p.overdue_activities > 0 ? "text-rose-600" : "text-slate-600"}`}>
                    {p.overdue_activities}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold text-slate-800">{p.open_ecrs}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5 space-y-4">
          <h2 className="text-base font-bold text-slate-900">Department Progress (4 Departments)</h2>
          <div className="space-y-3">
            {data.departments.map((d) => (
              <div key={d.code} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="font-semibold text-slate-800">
                    {d.code} — {d.name} ({d.completed_activities}/{d.total_activities} deliverables)
                  </span>
                  <span className="font-mono text-slate-600">{d.progress_percent}%</span>
                </div>
                <ProgressBar value={d.progress_percent} />
              </div>
            ))}
          </div>
        </div>

        <div className="card p-5 space-y-4">
          <h2 className="text-base font-bold text-slate-900">Document &amp; Change Breakdown</h2>
          <div className="grid grid-cols-2 gap-4 text-xs">
            <div>
              <div className="font-bold uppercase text-slate-500 mb-2">Documents</div>
              {Object.entries(data.document_breakdown).map(([k, v]) => (
                <div key={k} className="flex justify-between"><span>{k}</span><strong>{v}</strong></div>
              ))}
            </div>
            <div>
              <div className="font-bold uppercase text-slate-500 mb-2">Engineering Changes</div>
              {Object.entries(data.ecr_breakdown).map(([k, v]) => (
                <div key={k} className="flex justify-between"><span>{k}</span><strong>{v}</strong></div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
