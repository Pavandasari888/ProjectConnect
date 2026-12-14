import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, CheckCheck, RefreshCw, Activity, Building2, ArrowRight, X } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { ActivityLogItem, NotificationItem, ProjectInvitationPreview } from "../types";
import { StatusBadge } from "../components/StatusBadge";

export function NotificationsPage({ onUnreadChange }: { onUnreadChange?: () => void }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState<"notifications" | "activity">("notifications");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [activity, setActivity] = useState<ActivityLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  // Invitation Review & Department Participation Modal
  const [preview, setPreview] = useState<ProjectInvitationPreview | null>(null);
  const [selectedEmployees, setSelectedEmployees] = useState<number[]>([]);
  const [participating, setParticipating] = useState(false);
  const [previewNotifId, setPreviewNotifId] = useState<number | null>(null);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [notifRes, feed] = await Promise.all([
        apiRequest<{ unread_count: number; items: NotificationItem[] }>(
          `/notifications?unread_only=${unreadOnly}`
        ),
        apiRequest<ActivityLogItem[]>("/notifications/activity-feed"),
      ]);
      setItems(notifRes.items);
      setUnreadCount(notifRes.unread_count);
      setActivity(feed);
      onUnreadChange?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load notifications");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [unreadOnly]);

  const markRead = async (id: number) => {
    await apiRequest(`/notifications/${id}/read`, { method: "POST" });
    await load();
  };

  const resolveNotificationRoute = (n: NotificationItem): string | null => {
    const et = (n.entity_type || "").toLowerCase();
    const ev = (n.event_type || "").toUpperCase();
    if (ev === "DEPARTMENT_INVITATION") return "/projects";
    if (et === "task" && n.project_id && n.entity_id) {
      return `/projects/${n.project_id}?tab=tasks&taskId=${n.entity_id}`;
    }
    if (et === "document" && n.entity_id) {
      return `/documents/${n.entity_id}`;
    }
    if (et === "customer_input" && n.project_id) {
      return `/customer-inputs?project_id=${n.project_id}${n.entity_id ? `&inputId=${n.entity_id}` : ""}`;
    }
    if (et === "milestone" && n.project_id) {
      return `/projects/${n.project_id}?tab=milestones${n.entity_id ? `&milestoneId=${n.entity_id}` : ""}`;
    }
    if (et === "change_request" || ev.includes("ENGINEERING_CHANGE")) {
      return `/change-requests${n.project_id ? `?project_id=${n.project_id}` : ""}`;
    }
    if (ev.includes("EMPLOYEE_ASSIGNED") || ev.includes("MEMBER_REMOVED") || ev.includes("MEMBER_REPLACED")) {
      return n.project_id ? `/projects/${n.project_id}?tab=departments` : "/projects";
    }
    if (n.project_id) return `/projects/${n.project_id}`;
    return null;
  };

  const handleOpenNotification = async (n: NotificationItem) => {
    setError("");
    if (!n.is_read) {
      try {
        await apiRequest(`/notifications/${n.id}/read`, { method: "POST" });
        onUnreadChange?.();
      } catch {
        // continue navigation
      }
    }
    if (n.event_type === "PROJECT_CREATED_OPPORTUNITY" && n.project_id && user?.role === "department_admin") {
      await openInvitationPreview(n);
      return;
    }
    const target = resolveNotificationRoute(n);
    if (target) {
      navigate(target);
    } else {
      await load();
    }
  };

  const markAllRead = async () => {
    await apiRequest("/notifications/mark-all-read", { method: "POST" });
    await load();
  };

  const scanDeadlines = async () => {
    setMsg("");
    const res = await apiRequest<{ notifications_generated: number }>("/notifications/scan-deadlines", {
      method: "POST",
    });
    setMsg(`Deadline check completed (${res.notifications_generated} new notification(s) generated).`);
    await load();
  };

  const openInvitationPreview = async (n: NotificationItem) => {
    if (!n.project_id) return;
    setError("");
    try {
      const data = await apiRequest<ProjectInvitationPreview>(`/projects/${n.project_id}/invitation-preview`);
      setPreview(data);
      setSelectedEmployees([]);
      setPreviewNotifId(n.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load project invitation preview");
    }
  };

  const submitParticipation = async () => {
    if (!preview) return;
    setParticipating(true);
    setError("");
    try {
      await apiRequest(`/projects/${preview.project_id}/participate`, {
        method: "POST",
        body: JSON.stringify({ employee_ids: selectedEmployees }),
      });
      if (previewNotifId) {
        await apiRequest(`/notifications/${previewNotifId}/read`, { method: "POST" });
      }
      setMsg(`${preview.my_department_name} department added to ${preview.project_code} (${preview.name}).`);
      setPreview(null);
      setPreviewNotifId(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to join project");
    } finally {
      setParticipating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Notifications & Activity Feed</h1>
          <p className="text-sm text-slate-500">
            Real-time alerts generated from project assignments, document reviews, ECRs, deadlines, and customer inputs.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={scanDeadlines} className="btn-secondary text-xs">
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Check Deadlines</span>
          </button>
          {unreadCount > 0 && (
            <button onClick={markAllRead} className="btn-primary text-xs">
              <CheckCheck className="h-3.5 w-3.5" />
              <span>Mark All Read ({unreadCount})</span>
            </button>
          )}
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}

      <div className="flex items-center justify-between border-b border-slate-200">
        <div className="flex gap-4">
          <button
            onClick={() => setTab("notifications")}
            className={`pb-2.5 text-sm font-semibold border-b-2 transition-colors ${
              tab === "notifications"
                ? "border-navy-800 text-navy-800"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <span className="inline-flex items-center gap-1.5">
              <Bell className="h-4 w-4" /> My Notifications ({unreadCount} unread)
            </span>
          </button>
          <button
            onClick={() => setTab("activity")}
            className={`pb-2.5 text-sm font-semibold border-b-2 transition-colors ${
              tab === "activity"
                ? "border-navy-800 text-navy-800"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <span className="inline-flex items-center gap-1.5">
              <Activity className="h-4 w-4" /> Project Activity Feed
            </span>
          </button>
        </div>

        {tab === "notifications" && (
          <label className="flex items-center gap-2 text-xs font-medium text-slate-600 pb-2 cursor-pointer">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => setUnreadOnly(e.target.checked)}
            />
            <span>Unread only</span>
          </label>
        )}
      </div>

      {loading ? (
        <div className="text-sm text-slate-500">Loading...</div>
      ) : tab === "notifications" ? (
        <div className="space-y-3">
          {items.length === 0 ? (
            <div className="card p-8 text-center text-sm text-slate-500">No notifications to display.</div>
          ) : (
            items.map((n) => {
              const targetRoute = resolveNotificationRoute(n);
              return (
              <div
                key={n.id}
                onClick={() => handleOpenNotification(n)}
                className={`card p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 cursor-pointer hover:border-navy-400 transition-colors ${
                  !n.is_read ? "border-navy-300 bg-navy-50/30" : ""
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    {!n.is_read && <span className="h-2 w-2 rounded-full bg-navy-700" />}
                    <span className="font-bold text-sm text-slate-900">{n.title}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                      {n.event_type}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-700">{n.message}</p>
                  <div className="mt-1 text-[11px] text-slate-400">
                    {new Date(n.created_at).toLocaleString()}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 shrink-0" onClick={(e) => e.stopPropagation()}>
                  {n.event_type === "PROJECT_CREATED_OPPORTUNITY" && n.project_id && user?.role === "department_admin" ? (
                    <button onClick={() => openInvitationPreview(n)} className="btn-primary text-xs">
                      <Building2 className="h-3.5 w-3.5" />
                      <span>Review &amp; Participate</span>
                    </button>
                  ) : targetRoute ? (
                    <button onClick={() => handleOpenNotification(n)} className="btn-primary text-xs">
                      <span>Open Record</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  ) : null}
                  {!n.is_read && (
                    <button onClick={() => markRead(n.id)} className="btn-secondary text-xs">
                      Mark Read
                    </button>
                  )}
                </div>
              </div>
              );
            })
          )}
        </div>
      ) : (
        <div className="card p-5 space-y-4">
          {activity.length === 0 ? (
            <p className="text-sm text-slate-500">No project activities recorded.</p>
          ) : (
            activity.map((a) => (
              <div key={a.id} className="flex flex-col sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-3 last:border-b-0 text-xs gap-1">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-navy-700">{a.project_code}</span>
                    <span className="font-semibold text-slate-900">{a.actor_name}</span>
                    <StatusBadge value={a.actor_role} />
                  </div>
                  <p className="mt-1 text-slate-700">{a.details}</p>
                </div>
                <span className="text-[11px] text-slate-400 shrink-0">
                  {new Date(a.created_at).toLocaleString()}
                </span>
              </div>
            ))
          )}
        </div>
      )}

      {preview && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-xl rounded-xl bg-white shadow-xl border border-slate-200 overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5 bg-slate-50">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Project Participation Review — {preview.project_code}
                </h2>
                <p className="text-xs text-slate-500">
                  Review project summary before adding {preview.my_department_name} Department
                </p>
              </div>
              <button onClick={() => setPreview(null)} className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-5 space-y-4 max-h-[75vh] overflow-y-auto text-sm">
              <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                <div><span className="text-slate-500">Project ID:</span> <span className="font-semibold">{preview.project_code}</span></div>
                <div><span className="text-slate-500">Customer:</span> <span className="font-semibold">{preview.client_name}</span></div>
                <div className="col-span-2"><span className="text-slate-500">Project Name:</span> <span className="font-semibold text-slate-900">{preview.name}</span></div>
                <div><span className="text-slate-500">Created By:</span> <span className="font-medium">{preview.created_by_name} ({preview.creator_department_name})</span></div>
                <div><span className="text-slate-500">Created On:</span> <span className="font-medium">{new Date(preview.created_at).toLocaleDateString()}</span></div>
                <div><span className="text-slate-500">Start Date:</span> <span className="font-medium">{preview.start_date}</span></div>
                <div><span className="text-slate-500">Expected End:</span> <span className="font-medium">{preview.expected_completion_date}</span></div>
                <div className="col-span-2">
                  <span className="text-slate-500">Currently Assigned Departments:</span>{" "}
                  <span className="font-semibold text-navy-800">{preview.assigned_departments.join(", ") || "None"}</span>
                </div>
              </div>

              {preview.description && (
                <div className="text-xs text-slate-700 bg-white border border-slate-200 rounded-lg p-3">
                  <div className="font-semibold text-slate-800 mb-1">Scope / Summary</div>
                  {preview.description}
                </div>
              )}

              {preview.already_participating ? (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 flex items-center justify-between">
                  <span>Your department ({preview.my_department_name}) is already participating in this project.</span>
                  <button
                    onClick={() => {
                      const pid = preview.project_id;
                      setPreview(null);
                      navigate(`/projects/${pid}`);
                    }}
                    className="btn-primary text-xs"
                  >
                    <span>Open Project</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-slate-800">
                    Assign {preview.my_department_name} Engineers (optional, you can also assign later):
                  </div>
                  {preview.my_department_employees.length === 0 ? (
                    <p className="text-xs text-slate-500">No active engineers in your department.</p>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-40 overflow-y-auto border border-slate-200 rounded-lg p-2.5">
                      {preview.my_department_employees.map((emp) => {
                        const checked = selectedEmployees.includes(emp.id);
                        return (
                          <label key={emp.id} className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() =>
                                setSelectedEmployees((prev) =>
                                  checked ? prev.filter((id) => id !== emp.id) : [...prev, emp.id]
                                )
                              }
                            />
                            <span>
                              <span className="font-medium">{emp.full_name}</span>
                              {emp.job_title ? <span className="text-slate-400"> · {emp.job_title}</span> : null}
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
            <div className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3 bg-slate-50">
              <button onClick={() => setPreview(null)} className="btn-secondary text-xs">
                Close
              </button>
              {!preview.already_participating && (
                <button
                  onClick={submitParticipation}
                  disabled={participating}
                  className="btn-primary text-xs"
                >
                  <Building2 className="h-3.5 w-3.5" />
                  <span>{participating ? "Adding..." : `Add ${preview.my_department_name} to Project`}</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
