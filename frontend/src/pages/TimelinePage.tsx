import { useEffect, useState } from "react";
import { CalendarRange, Check, X } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DeadlineChangeItem, Project, ProjectMilestone, ProjectTimeline } from "../types";
import { StatusBadge } from "../components/StatusBadge";

export function TimelinePage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [timelines, setTimelines] = useState<ProjectTimeline[]>([]);
  const [milestones, setMilestones] = useState<ProjectMilestone[]>([]);
  const [extRequests, setExtRequests] = useState<DeadlineChangeItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadOverview = async (pid: string) => {
    if (!pid) return;
    setLoading(true);
    try {
      const [tl, ms, reqs] = await Promise.all([
        apiRequest<ProjectTimeline[]>(`/projects/${pid}/timelines`),
        apiRequest<ProjectMilestone[]>(`/projects/${pid}/milestones`),
        apiRequest<DeadlineChangeItem[]>(`/activities/deadline-requests?project_id=${pid}`),
      ]);
      setTimelines(tl);
      setMilestones(ms);
      setExtRequests(reqs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load timeline");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    apiRequest<Project[]>("/projects")
      .then((list) => {
        setProjects(list);
        if (list[0]) {
          const pid = String(list[0].id);
          setSelectedProjectId(pid);
          loadOverview(pid);
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load projects");
        setLoading(false);
      });
  }, []);

  const handleReviewExtension = async (reqId: number, status: "Approved" | "Rejected") => {
    try {
      await apiRequest(`/activities/deadline-requests/${reqId}/review`, {
        method: "POST",
        body: JSON.stringify({ status, review_notes: `Reviewed by Department Admin (${status})` }),
      });
      await loadOverview(selectedProjectId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to review request");
    }
  };

  const activeProj = projects.find((p) => String(p.id) === selectedProjectId);
  const projStartMs = activeProj ? new Date(activeProj.start_date).getTime() : 0;
  const projEndMs = activeProj ? Math.max(projStartMs + 86400000, new Date(activeProj.expected_completion_date).getTime()) : 1;
  const totalSpan = Math.max(1, projEndMs - projStartMs);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Project Timelines & Milestones</h1>
          <p className="text-sm text-slate-500">
            Department Gantt schedule, milestone tracking, and employee deadline extension approvals.
          </p>
        </div>
        <select
          value={selectedProjectId}
          onChange={(e) => {
            setSelectedProjectId(e.target.value);
            loadOverview(e.target.value);
          }}
          className="input-field sm:w-80"
        >
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.project_code} — {p.name}
            </option>
          ))}
        </select>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      {loading ? (
        <div className="text-sm text-slate-500">Loading timelines...</div>
      ) : !activeProj ? (
        <div className="card p-8 text-center text-sm text-slate-500">No projects available.</div>
      ) : (
        <>
          <div className="card p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <CalendarRange className="h-4 w-4 text-navy-700" />
                Gantt Schedule ({activeProj.start_date} to {activeProj.expected_completion_date})
              </h2>
            </div>
            {timelines.length === 0 ? (
              <p className="text-xs text-slate-500">No department phases defined for this project yet.</p>
            ) : (
              <div className="space-y-3">
                {timelines.map((tl) => {
                  const sMs = new Date(tl.start_date).getTime();
                  const eMs = new Date(tl.end_date).getTime();
                  const leftPct = Math.max(0, Math.min(95, ((sMs - projStartMs) / totalSpan) * 100));
                  const widthPct = Math.max(5, Math.min(100 - leftPct, ((eMs - sMs + 86400000) / totalSpan) * 100));
                  return (
                    <div key={tl.id} className="space-y-1">
                      <div className="flex flex-wrap justify-between text-xs">
                        <span>
                          <strong className="text-navy-800">{tl.department_name}</strong> — {tl.phase_name}
                        </span>
                        <span className="flex items-center gap-2 text-slate-500">
                          {tl.start_date} → {tl.end_date} ({tl.planned_days}d)
                          <StatusBadge value={tl.status} />
                        </span>
                      </div>
                      <div className="relative h-5 w-full rounded bg-slate-100 overflow-hidden">
                        <div
                          className={`absolute top-0.5 bottom-0.5 rounded ${
                            tl.status === "Completed" ? "bg-emerald-600" : "bg-navy-700"
                          }`}
                          style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="card p-5">
              <h2 className="text-base font-bold text-slate-900 mb-3">Milestones</h2>
              <div className="space-y-2.5 text-xs">
                {milestones.map((m) => (
                  <div key={m.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-3">
                    <div>
                      <div className="font-bold text-navy-700">{m.department_name}</div>
                      <div className="font-semibold text-slate-900">{m.title}</div>
                      <div className="text-slate-500">Due: {m.due_date}</div>
                    </div>
                    <StatusBadge value={m.is_overdue ? "Overdue" : m.status} />
                  </div>
                ))}
              </div>
            </div>

            <div className="card p-5">
              <h2 className="text-base font-bold text-slate-900 mb-3">Employee Deadline Extension Requests</h2>
              {extRequests.length === 0 ? (
                <p className="text-xs text-slate-500">No pending deadline change requests.</p>
              ) : (
                <div className="space-y-3 text-xs">
                  {extRequests.map((r) => (
                    <div key={r.id} className="rounded-lg border border-slate-200 p-3 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-900">{r.activity_title}</span>
                        <StatusBadge value={r.status} />
                      </div>
                      <div className="text-slate-600">
                        {r.requested_by_name} requested {r.current_due_date} → <strong>{r.requested_due_date}</strong>
                      </div>
                      <p className="text-slate-500">{r.reason}</p>
                      {r.status === "Pending" && (
                        <div className="flex gap-2 pt-1">
                          <button onClick={() => handleReviewExtension(r.id, "Approved")} className="btn-primary text-xs py-1 px-2.5">
                            <Check className="h-3.5 w-3.5" /> Approve
                          </button>
                          <button onClick={() => handleReviewExtension(r.id, "Rejected")} className="btn-secondary text-xs py-1 px-2.5">
                            <X className="h-3.5 w-3.5" /> Reject
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
