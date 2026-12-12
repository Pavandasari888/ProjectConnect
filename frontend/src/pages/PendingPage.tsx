import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Clock, ExternalLink, FileText, Milestone } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { DocumentItem, Project, ProjectMilestone } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { DocumentCardModal } from "../components/DocumentCardModal";
import { getDepartmentColor } from "../utils/theme";

interface PendingRow {
  key: string;
  itemType: "document" | "milestone";
  id: number;
  projectId: number;
  projectCode: string;
  projectName: string;
  departmentCode: string;
  departmentName: string;
  title: string;
  status: string;
  timelineState: string;
  progressPercent: number;
  expectedDate: string | null;
  responsiblePerson: string | null;
  latestUpdate: string | null;
  dependencyOrBlocker: string | null;
  rawDoc?: DocumentItem;
  rawMilestone?: ProjectMilestone;
}

export function PendingPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const [projects, setProjects] = useState<Project[]>([]);
  const [rows, setRows] = useState<PendingRow[]>([]);
  const [projectFilter, setProjectFilter] = useState(searchParams.get("project_id") || "");
  const [stateFilter, setStateFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editDoc, setEditDoc] = useState<{ doc: DocumentItem; mode: "upload" | "status" } | null>(null);

  const loadPending = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = projectFilter ? `?project_id=${projectFilter}` : "";
      const [projs, docs] = await Promise.all([
        apiRequest<Project[]>("/projects"),
        apiRequest<DocumentItem[]>(`/documents${qs}`),
      ]);
      setProjects(projs);

      const targetProjects = projectFilter
        ? projs.filter((p) => String(p.id) === projectFilter)
        : projs;

      const msLists = await Promise.all(
        targetProjects.map((p) =>
          apiRequest<ProjectMilestone[]>(`/projects/${p.id}/milestones`).catch(() => [])
        )
      );

      const pendingRows: PendingRow[] = [];
      const projNameMap = new Map(projs.map((p) => [p.id, p]));

      for (const d of docs) {
        if (d.status === "Completed" || d.status === "Approved" || d.status === "Not Available") {
          continue;
        }
        pendingRows.push({
          key: `doc-${d.id}`,
          itemType: "document",
          id: d.id,
          projectId: d.project_id,
          projectCode: d.project_code,
          projectName: d.project_name,
          departmentCode: d.department_code,
          departmentName: d.department_name,
          title: d.title,
          status: d.status,
          timelineState: d.timeline_state || "Pending",
          progressPercent: d.progress_percent ?? 0,
          expectedDate: d.expected_completion_date,
          responsiblePerson: d.assigned_engineer_name || d.responsible_manager_name || null,
          latestUpdate: d.latest_progress_update || d.latest_comment,
          dependencyOrBlocker: d.blocker_description || d.dependencies || d.missing_input_reason,
          rawDoc: d,
        });
      }

      for (const list of msLists) {
        for (const m of list) {
          if (m.status === "Completed" || m.status === "Approved") continue;
          const p = projNameMap.get(m.project_id);
          pendingRows.push({
            key: `ms-${m.id}`,
            itemType: "milestone",
            id: m.id,
            projectId: m.project_id,
            projectCode: p?.project_code || `PRJ-${m.project_id}`,
            projectName: p?.name || "",
            departmentCode: m.department_code,
            departmentName: m.department_name,
            title: m.title,
            status: m.status,
            timelineState: m.timeline_state || (m.is_overdue ? "Overdue" : "Pending"),
            progressPercent: m.progress_percent ?? 0,
            expectedDate: m.due_date,
            responsiblePerson: m.assigned_engineer_name || m.responsible_manager_name || null,
            latestUpdate: m.latest_progress_update || m.description,
            dependencyOrBlocker: m.blocker_description || m.dependencies || m.pending_inputs,
            rawMilestone: m,
          });
        }
      }

      pendingRows.sort((a, b) => (a.expectedDate || "9999-12-31").localeCompare(b.expectedDate || "9999-12-31"));
      setRows(pendingRows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load pending deliverables");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPending();
  }, [projectFilter]);

  const filtered = rows.filter((r) => !stateFilter || r.timelineState === stateFilter);
  const counts = {
    Overdue: rows.filter((r) => r.timelineState === "Overdue").length,
    Upcoming: rows.filter((r) => r.timelineState === "Upcoming").length,
    "In Progress": rows.filter((r) => r.timelineState === "In Progress").length,
    Pending: rows.filter((r) => r.timelineState === "Pending").length,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Pending Deliverables &amp; Timeline Tracker</h1>
          <p className="text-sm text-slate-500">
            Unfinished deliverables and milestones evaluated against their planned completion dates.
          </p>
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      {/* Timeline Status Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <button
          onClick={() => setStateFilter(stateFilter === "Overdue" ? "" : "Overdue")}
          className={`card p-4 text-left border-l-4 border-l-[#DC2626] transition ${stateFilter === "Overdue" ? "ring-2 ring-[#DC2626]" : ""}`}
        >
          <div className="text-xs font-semibold text-slate-500 flex items-center gap-1.5">
            <AlertCircle className="h-3.5 w-3.5 text-[#DC2626]" /> Overdue
          </div>
          <div className="mt-1 text-2xl font-bold text-[#DC2626]">{counts.Overdue}</div>
          <div className="text-[11px] text-slate-400">Target date passed, still incomplete</div>
        </button>

        <button
          onClick={() => setStateFilter(stateFilter === "Upcoming" ? "" : "Upcoming")}
          className={`card p-4 text-left border-l-4 border-l-[#DC8A24] transition ${stateFilter === "Upcoming" ? "ring-2 ring-[#DC8A24]" : ""}`}
        >
          <div className="text-xs font-semibold text-slate-500 flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-[#DC8A24]" /> Upcoming
          </div>
          <div className="mt-1 text-2xl font-bold text-[#DC8A24]">{counts.Upcoming}</div>
          <div className="text-[11px] text-slate-400">Not started, deadline approaching</div>
        </button>

        <button
          onClick={() => setStateFilter(stateFilter === "In Progress" ? "" : "In Progress")}
          className={`card p-4 text-left border-l-4 border-l-[#2563EB] transition ${stateFilter === "In Progress" ? "ring-2 ring-[#2563EB]" : ""}`}
        >
          <div className="text-xs font-semibold text-slate-500 flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-[#2563EB]" /> In Progress
          </div>
          <div className="mt-1 text-2xl font-bold text-[#2563EB]">{counts["In Progress"]}</div>
          <div className="text-[11px] text-slate-400">Work has started</div>
        </button>

        <button
          onClick={() => setStateFilter(stateFilter === "Pending" ? "" : "Pending")}
          className={`card p-4 text-left border-l-4 border-l-[#64748B] transition ${stateFilter === "Pending" ? "ring-2 ring-[#64748B]" : ""}`}
        >
          <div className="text-xs font-semibold text-slate-500 flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-[#64748B]" /> Pending
          </div>
          <div className="mt-1 text-2xl font-bold text-[#64748B]">{counts.Pending}</div>
          <div className="text-[11px] text-slate-400">Not completed, deadline not reached</div>
        </button>
      </div>

      <div className="card p-4 flex flex-wrap items-center gap-3">
        <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className="input-field sm:w-72">
          <option value="">All Accessible Projects</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.project_code} — {p.name}
            </option>
          ))}
        </select>
        <select value={stateFilter} onChange={(e) => setStateFilter(e.target.value)} className="input-field sm:w-52">
          <option value="">All Timeline States</option>
          <option value="Overdue">Overdue</option>
          <option value="Upcoming">Upcoming</option>
          <option value="In Progress">In Progress</option>
          <option value="Pending">Pending</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 uppercase font-semibold text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Project &amp; Deliverable</th>
                <th className="px-4 py-3 text-left">Department</th>
                <th className="px-4 py-3 text-left">Responsible</th>
                <th className="px-4 py-3 text-left">Progress</th>
                <th className="px-4 py-3 text-left">Target Date</th>
                <th className="px-4 py-3 text-left">Timeline State</th>
                <th className="px-4 py-3 text-left">Work Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-500">Loading pending deliverables...</td></tr>
              ) : filtered.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-500">No pending deliverables match the selected filter.</td></tr>
              ) : (
                filtered.map((r) => {
                  const deptClr = getDepartmentColor(r.departmentCode);
                  const canEditOwn = user?.role !== "super_admin" && r.rawDoc && user?.department_id === r.rawDoc.department_id;
                  return (
                    <tr key={r.key} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          {r.itemType === "milestone" ? (
                            <Milestone className="h-3.5 w-3.5 text-[#7C3AED]" />
                          ) : (
                            <FileText className="h-3.5 w-3.5 text-[#D97706]" />
                          )}
                          <Link to={`/projects/${r.projectId}`} className="font-mono font-bold text-navy-700 hover:underline">
                            {r.projectCode}
                          </Link>
                        </div>
                        <div className="font-semibold text-slate-900 mt-0.5">{r.title}</div>
                        {r.dependencyOrBlocker && (
                          <div className="text-[11px] text-[#DC8A24] mt-0.5">Blocker/Dep: {r.dependencyOrBlocker}</div>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${deptClr.bg} ${deptClr.text} ${deptClr.border}`}>
                          {r.departmentName}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{r.responsiblePerson || "Unassigned"}</td>
                      <td className="px-4 py-3 font-semibold text-slate-800">{r.progressPercent}%</td>
                      <td className={`px-4 py-3 ${r.timelineState === "Overdue" ? "font-bold text-[#DC2626]" : "text-slate-700"}`}>
                        {r.expectedDate || "—"}
                      </td>
                      <td className="px-4 py-3"><StatusBadge value={r.timelineState} /></td>
                      <td className="px-4 py-3"><StatusBadge value={r.status} /></td>
                      <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                        {canEditOwn && r.rawDoc && (
                          <button
                            onClick={() => setEditDoc({ doc: r.rawDoc!, mode: "status" })}
                            className="rounded border border-navy-200 bg-navy-50 px-2.5 py-1 font-semibold text-navy-800 hover:bg-navy-100"
                          >
                            Update Work
                          </button>
                        )}
                        <Link
                          to={r.itemType === "document" ? `/documents/${r.id}` : `/projects/${r.projectId}`}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Open <ExternalLink className="h-3 w-3" />
                        </Link>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <DocumentCardModal
        doc={editDoc?.doc || null}
        mode={editDoc?.mode || null}
        onClose={() => setEditDoc(null)}
        onSaved={loadPending}
      />
    </div>
  );
}
