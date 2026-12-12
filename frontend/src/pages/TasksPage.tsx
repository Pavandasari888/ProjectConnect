import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckSquare, ExternalLink, Filter } from "lucide-react";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { TaskDetailModal } from "../components/TaskDetailModal";
import type { Project, ProjectTaskItem, User } from "../types";

export function TasksPage() {
  const [tasks, setTasks] = useState<ProjectTaskItem[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);
  const [projectFilter, setProjectFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [activeTaskId, setActiveTaskId] = useState<number | null>(null);
  const [activeProjectMembers, setActiveProjectMembers] = useState<Project["members"]>([]);

  const loadTasks = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (projectFilter) qs.set("project_id", projectFilter);
      if (statusFilter) qs.set("status_filter", statusFilter);
      const query = qs.toString() ? `?${qs.toString()}` : "";
      const [taskList, projList, dirList] = await Promise.all([
        apiRequest<ProjectTaskItem[]>(`/tasks${query}`),
        apiRequest<Project[]>("/projects"),
        apiRequest<User[]>("/users/directory"),
      ]);
      setTasks(taskList);
      setProjects(projList);
      setDirectory(dirList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tasks");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTasks();
  }, [projectFilter, statusFilter]);

  const openTaskModal = async (t: ProjectTaskItem) => {
    setActiveTaskId(t.id);
    try {
      const detail = await apiRequest<Project>(`/projects/${t.project_id}`);
      setActiveProjectMembers(detail.members || []);
    } catch {
      setActiveProjectMembers([]);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
            <CheckSquare className="h-6 w-6 text-navy-700" />
            <span>My Tasks &amp; Cross-Department Tickets</span>
          </h1>
          <p className="text-sm text-slate-500">
            Tasks across your authorized projects. Tasks are independent of document deliverables and are created inside each project.
          </p>
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      <div className="card p-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-500">
          <Filter className="h-4 w-4" /> Filters:
        </div>
        <select
          value={projectFilter}
          onChange={(e) => setProjectFilter(e.target.value)}
          className="input-field sm:w-64"
        >
          <option value="">All Authorized Projects</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.project_code} — {p.name}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="input-field sm:w-64"
        >
          <option value="">All Statuses</option>
          <option value="Open">Open</option>
          <option value="Pending Department Response">Pending Department Response</option>
          <option value="In Progress">In Progress</option>
          <option value="Awaiting Department Submissions">Awaiting Department Submissions</option>
          <option value="Under Review">Under Review</option>
          <option value="Changes Requested">Changes Requested</option>
          <option value="On Hold">On Hold</option>
          <option value="Closed">Closed</option>
          <option value="Cancelled">Cancelled</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Task</th>
                <th className="px-4 py-3 text-left">Project</th>
                <th className="px-4 py-3 text-left">Participating Depts</th>
                <th className="px-4 py-3 text-left">Priority</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-left">Target Date</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    Loading tasks...
                  </td>
                </tr>
              ) : tasks.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    No tasks match your current filters. Open a project's Tasks tab to create or view project tasks.
                  </td>
                </tr>
              ) : (
                tasks.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => openTaskModal(t)}
                        className="text-left font-semibold text-navy-800 hover:underline"
                      >
                        {t.task_code} — {t.title}
                      </button>
                      <div className="mt-0.5 flex items-center gap-3 text-xs text-slate-500">
                        <span>By {t.created_by_name}</span>
                        {t.latest_comment && <span className="truncate max-w-xs italic">"{t.latest_comment}"</span>}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <Link
                        to={`/projects/${t.project_id}`}
                        className="inline-flex items-center gap-1 font-medium text-slate-700 hover:text-navy-700"
                      >
                        {t.project_code} <ExternalLink className="h-3 w-3" />
                      </Link>
                      <div className="text-slate-500 truncate max-w-[180px]">{t.project_name}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {t.participations.map((p) => (
                          <span
                            key={p.id}
                            className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700"
                          >
                            {p.department_name}: <strong>{p.status}</strong>
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={t.priority} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={t.status} />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">
                      {t.target_completion_date || "—"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => openTaskModal(t)}
                        className="btn-secondary text-xs"
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <TaskDetailModal
        taskId={activeTaskId}
        projectMembers={activeProjectMembers}
        directory={directory}
        onClose={() => setActiveTaskId(null)}
        onUpdated={loadTasks}
      />
    </div>
  );
}
