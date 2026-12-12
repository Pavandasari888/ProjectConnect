import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  FolderKanban,
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  GitPullRequest,
  MessageSquareWarning,
  Users,
  ShieldAlert,
  ArrowUpRight,
  Milestone,
} from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { StatusBadge } from "../components/StatusBadge";
import { ProgressBar } from "../components/ProgressBar";

interface DashboardResponse {
  role: string;
  department_code: string | null;
  department_name: string | null;
  kpis: Record<string, number>;
  department_coverage?: { code: string; name: string; admin_name: string; user_count: number }[];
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
  }[];
  pending_items?: {
    id: number;
    item_type: string;
    project_id: number;
    project_code: string;
    title: string;
    status: string;
    timeline_state: string;
    priority: string;
    progress_percent: number;
    due_date: string | null;
    assigned_engineer_name: string | null;
    current_work_description: string | null;
    dependencies: string | null;
    is_overdue: boolean;
    link: string;
  }[];
  upcoming_deadlines?: { id: number; project_id: number; project_code: string; title: string; status: string; due_date: string }[];
  overdue_items?: { id: number; project_id: number; project_code: string; title: string; status: string; due_date: string }[];
  docs_awaiting_action?: { id: number; project_id: number; project_code: string; document_number: string; title: string; category: string; status: string }[];
  pending_customer_inputs?: { id: number; project_id: number; project_code: string; description: string; client_contact_name: string; required_by_date: string; status: string }[];
  upcoming_milestones?: { id: number; project_id: number; project_code: string; title: string; due_date: string; status: string }[];
  recent_comments?: { id: number; project_id: number; author_name: string; department_name: string; body: string; created_at: string }[];
  notifications?: { id: number; project_id: number | null; title: string; message: string; is_read: boolean; created_at: string }[];
  recent_activity: { id: number; project_code: string; department_name: string | null; actor_name: string; action: string; details: string; created_at: string }[];
}

const DEPT_THEME: Record<
  string,
  {
    headline: string;
    subtitle: string;
    activitiesTitle: string;
    docsTitle: string;
    kpis: [string, string][];
    terminologyTags: string[];
  }
> = {
  SALES: {
    headline: "Sales & Commercial Handover Dashboard",
    subtitle: "Manage customer requirements, quotations, pending client information, and project handovers.",
    activitiesTitle: "Pending Commercial Deliverables",
    docsTitle: "Commercial & Handover Documents",
    kpis: [
      ["My Sales Projects", "assigned_projects"],
      ["Pending Deliverables", "pending_deliverables"],
      ["Pending Customer Inputs", "pending_customer_inputs"],
      ["Commercial Deliverables", "department_documents"],
    ],
    terminologyTags: ["Customer Requirements", "Proposal & Quotation", "Purchase Order", "Technical Handover", "Order Confirmation"],
  },
  DESIGN: {
    headline: "Engineering Design Dashboard",
    subtitle: "Track P&IDs, GA & electrical drawings, design reviews, revisions, and design freeze milestones.",
    activitiesTitle: "Pending Design Deliverables & IPDS",
    docsTitle: "Drawing Submissions & Revisions",
    kpis: [
      ["My Design Projects", "assigned_projects"],
      ["Pending Design Work", "pending_deliverables"],
      ["Drawings Awaiting Review", "docs_awaiting_action"],
      ["Overdue Design Items", "overdue_deliverables"],
    ],
    terminologyTags: ["P&ID", "General Arrangement Drawings", "Electrical & Instrumentation", "Drawing Revisions", "Design Freeze"],
  },
  DEV: {
    headline: "Development & Implementation Dashboard",
    subtitle: "Coordinate system configuration, software deliverables, internal testing, and technical implementation.",
    activitiesTitle: "Pending Development Deliverables",
    docsTitle: "Development Deliverables & Specs",
    kpis: [
      ["My Development Projects", "assigned_projects"],
      ["Pending Dev Work", "pending_deliverables"],
      ["Dev Deliverables", "department_documents"],
      ["Overdue Dev Work", "overdue_deliverables"],
    ],
    terminologyTags: ["Implementation", "Software Deliverables", "Configuration", "Internal Testing", "Implementation Review"],
  },
  VAL: {
    headline: "Validation & Quality Acceptance Dashboard",
    subtitle: "Execute test plans, test cases, validation reports, defect observations, and final acceptance.",
    activitiesTitle: "Pending Validation Deliverables",
    docsTitle: "Test Plans, Cases & Reports",
    kpis: [
      ["My Validation Projects", "assigned_projects"],
      ["Pending Validation Queue", "pending_deliverables"],
      ["Pending Validation Reviews", "docs_awaiting_action"],
      ["Upcoming Test Deadlines", "upcoming_deadlines"],
    ],
    terminologyTags: ["Test Plan", "Test Cases", "Test Execution", "Observations & Non-Conformities", "Final Acceptance"],
  },
};

function KpiCard({
  label,
  value,
  icon: Icon,
  tone = "navy",
  to,
}: {
  label: string;
  value: string | number;
  icon: React.ElementType;
  tone?: "navy" | "emerald" | "amber" | "rose";
  to?: string;
}) {
  const toneCls = {
    navy: "bg-navy-50 text-navy-700",
    emerald: "bg-emerald-50 text-emerald-700",
    amber: "bg-amber-50 text-amber-700",
    rose: "bg-rose-50 text-rose-700",
  }[tone];

  const card = (
    <div className="card p-4 hover:border-navy-300 transition-colors">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{value}</div>
        </div>
        <div className={`rounded-lg p-2.5 ${toneCls}`}>
          <Icon className="h-5 w-5" />
        </div>
      </div>
    </div>
  );
  return to ? <Link to={to}>{card}</Link> : card;
}

export function DashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest<DashboardResponse>("/dashboard")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load dashboard"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="text-sm text-slate-500">Loading workspace...</div>;
  if (error || !data) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        {error || "Unable to load dashboard"}
      </div>
    );
  }

  // Super Admin System Administration Dashboard
  if (data.role === "super_admin" && !user?.permissions?.can_view_all_projects) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">System Administration Dashboard</h1>
          <p className="text-sm text-slate-500">
            Manage users, department Admins, access permissions, system settings, and global audit logs.
          </p>
        </div>

        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 flex items-start gap-3 text-xs text-amber-900">
          <ShieldAlert className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <span className="font-bold">Strict Separation of Duties Active:</span> Super Admin system access does
            not grant unrestricted access to project files or confidential commercial/engineering documents unless
            explicitly configured in{" "}
            <Link to="/access-control" className="font-bold underline">
              Access Control
            </Link>
            .
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <KpiCard label="Total User Accounts" value={data.kpis.total_users} icon={Users} to="/users" />
          <KpiCard label="Active Accounts" value={data.kpis.active_users} icon={CheckCircle2} tone="emerald" to="/users" />
          <KpiCard label="Departments Configured" value={data.kpis.departments_configured} icon={FolderKanban} to="/departments" />
          <KpiCard label="System Audit Events" value={data.kpis.audit_events} icon={Clock} tone="amber" to="/audit-logs" />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="card p-5">
            <h2 className="text-base font-bold text-slate-900 mb-3">4-Department Admin Coverage</h2>
            <div className="space-y-2.5 text-sm">
              {(data.department_coverage || []).map((d) => (
                <div key={d.code} className="flex items-center justify-between rounded-lg border border-slate-200 p-3">
                  <div>
                    <span className="font-bold text-navy-700">{d.code}</span>{" "}
                    <span className="font-semibold text-slate-900">{d.name}</span>
                    <div className="text-xs text-slate-500">Admin: {d.admin_name}</div>
                  </div>
                  <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
                    {d.user_count} users
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-slate-900">Recent System Audit Logs</h2>
              <Link to="/audit-logs" className="text-xs font-semibold text-navy-700 hover:underline">
                View All
              </Link>
            </div>
            <div className="space-y-2.5 max-h-72 overflow-y-auto">
              {data.recent_activity.map((l) => (
                <div key={l.id} className="border-l-2 border-navy-300 pl-3 text-xs">
                  <div className="font-semibold text-slate-800">{l.details}</div>
                  <div className="text-[11px] text-slate-400">
                    {l.actor_name} • {new Date(l.created_at).toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  // Department-Customized Dashboard (Sales / Design / Development / Validation)
  const theme = DEPT_THEME[data.department_code || "DESIGN"] || DEPT_THEME.DESIGN;
  const { kpis } = data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <span className="rounded bg-navy-100 px-2 py-0.5 text-xs font-bold text-navy-800">
              {data.department_name || "Department"} • {data.role.replace("_", " ").toUpperCase()}
            </span>
          </div>
          <h1 className="mt-1 text-2xl font-bold text-slate-900">{theme.headline}</h1>
          <p className="text-sm text-slate-500">{theme.subtitle}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {data.role === "department_admin" && (
            <Link to="/projects" className="btn-primary text-xs">
              Manage / Create Projects
            </Link>
          )}
          <Link to="/projects" className="btn-secondary text-xs">
            <span>{data.role === "employee" ? "My Projects" : "All Projects"}</span>
            <ArrowUpRight className="h-4 w-4" />
          </Link>
        </div>
      </div>

      {/* Department Terminology Pills */}
      <div className="flex flex-wrap gap-1.5">
        {theme.terminologyTags.map((tag) => (
          <span key={tag} className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-600">
            {tag}
          </span>
        ))}
      </div>

      {/* Department-Specific KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard label={theme.kpis[0][0]} value={kpis[theme.kpis[0][1]] ?? 0} icon={FolderKanban} to="/projects" />
        <KpiCard label={theme.kpis[1][0]} value={kpis[theme.kpis[1][1]] ?? 0} icon={CheckCircle2} tone="amber" to="/pending" />
        <KpiCard
          label={theme.kpis[2][0]}
          value={kpis[theme.kpis[2][1]] ?? 0}
          icon={data.department_code === "SALES" ? MessageSquareWarning : FileText}
          tone="navy"
          to={data.department_code === "SALES" ? "/customer-inputs" : "/documents"}
        />
        <KpiCard
          label={theme.kpis[3][0]}
          value={kpis[theme.kpis[3][1]] ?? 0}
          icon={theme.kpis[3][1] === "overdue_deliverables" ? AlertTriangle : Clock}
          tone={theme.kpis[3][1] === "overdue_deliverables" && (kpis.overdue_deliverables ?? 0) > 0 ? "rose" : "emerald"}
          to="/pending"
        />
      </div>

      {/* Extra Admin KPIs if Department Admin */}
      {data.role === "department_admin" && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <Link to="/change-requests" className="card p-3 flex items-center justify-between hover:border-navy-300">
            <span className="font-semibold text-slate-700">Open Engineering Changes</span>
            <span className="inline-flex items-center gap-1 font-bold text-navy-800">
              <GitPullRequest className="h-3.5 w-3.5" /> {kpis.open_change_requests ?? 0}
            </span>
          </Link>
          <Link to="/pending" className="card p-3 flex items-center justify-between hover:border-navy-300">
            <span className="font-semibold text-slate-700">Completed Dept Deliverables</span>
            <span className="font-bold text-[#16A34A]">{kpis.completed_deliverables ?? 0}</span>
          </Link>
          <Link to="/documents" className="card p-3 flex items-center justify-between hover:border-navy-300">
            <span className="font-semibold text-slate-700">Docs Awaiting Review</span>
            <span className="font-bold text-[#D97706]">{kpis.docs_awaiting_action ?? 0}</span>
          </Link>
        </div>
      )}

      {/* Main 3-Column Project-Centric Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* My Assigned / Involved Projects */}
          <div className="card p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-bold text-slate-900">
                {data.role === "employee" ? "My Assigned Projects (Select to Work)" : "Involved Department Projects"}
              </h2>
              <Link to="/projects" className="text-xs font-semibold text-navy-700 hover:underline">
                Open All
              </Link>
            </div>
            <div className="space-y-3">
              {data.projects.length === 0 ? (
                <p className="text-sm text-slate-500">You are not assigned to any projects yet.</p>
              ) : (
                data.projects.map((p) => (
                  <Link
                    key={p.id}
                    to={`/projects/${p.id}`}
                    className="block rounded-lg border border-slate-200 p-4 hover:border-navy-400 hover:bg-slate-50/70 transition-colors"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs font-bold text-navy-700">{p.project_code}</span>
                        <span className="mx-2 text-slate-300">|</span>
                        <span className="font-semibold text-slate-900">{p.name}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <StatusBadge value={p.priority} />
                        <StatusBadge value={p.status} />
                      </div>
                    </div>
                    <div className="mt-1.5 flex flex-wrap justify-between text-xs text-slate-500">
                      <span>Client: {p.client_name} • Lead Dept: {p.creator_department}</span>
                      <span>Target: {p.expected_completion_date}</span>
                    </div>
                    <div className="mt-3">
                      <ProgressBar value={p.completion_percentage} label="Overall Project Progress" />
                    </div>
                  </Link>
                ))
              )}
            </div>
          </div>

          {/* Department / Employee Pending Deliverables */}
          <div className="card p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-slate-900">{theme.activitiesTitle}</h2>
              <Link to="/pending" className="text-xs font-semibold text-navy-700 hover:underline">
                View All Pending
              </Link>
            </div>
            {(data.pending_items || []).length === 0 ? (
              <p className="text-xs text-slate-500">No pending deliverables right now.</p>
            ) : (
              <div className="space-y-2.5">
                {data.pending_items!.map((a) => (
                  <Link
                    key={`${a.item_type}-${a.id}`}
                    to={`/projects/${a.project_id}`}
                    className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-xs hover:bg-slate-50"
                  >
                    <div>
                      <span className="font-bold text-navy-700">{a.project_code}</span>{" "}
                      <span className="font-semibold text-slate-900">{a.title}</span>
                      {a.current_work_description && (
                        <div className="mt-0.5 text-[11px] text-slate-600 line-clamp-1">{a.current_work_description}</div>
                      )}
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        Progress: {a.progress_percent}% {a.due_date ? "• Due " : ""}
                        {a.due_date && (
                          <span className={a.is_overdue ? "font-bold text-[#DC2626]" : ""}>{a.due_date}</span>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <StatusBadge value={a.timeline_state} />
                      <StatusBadge value={a.status} />
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Contextual Sidebar */}
        <div className="space-y-6">
          {/* Sales: Pending Customer Inputs | Others: Upcoming Milestones & Docs */}
          {data.department_code === "SALES" && (
            <div className="card p-5">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-base font-bold text-slate-900">Pending Customer Inputs</h2>
                <Link to="/customer-inputs" className="text-xs font-semibold text-navy-700 hover:underline">
                  Manage
                </Link>
              </div>
              {(data.pending_customer_inputs || []).length === 0 ? (
                <p className="text-xs text-slate-500">All customer inputs received.</p>
              ) : (
                <div className="space-y-2.5 text-xs">
                  {data.pending_customer_inputs!.map((i) => (
                    <div key={i.id} className="rounded-lg border border-slate-200 p-2.5">
                      <div className="flex justify-between mb-1">
                        <span className="font-bold text-navy-700">{i.project_code}</span>
                        <StatusBadge value={i.status} />
                      </div>
                      <p className="text-slate-700">{i.description}</p>
                      <div className="mt-1 text-[11px] text-slate-400">
                        {i.client_contact_name} • Due {i.required_by_date}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Documents Awaiting Action */}
          <div className="card p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-slate-900">{theme.docsTitle}</h2>
              <Link to="/documents" className="text-xs font-semibold text-navy-700 hover:underline">
                Repository
              </Link>
            </div>
            {(data.docs_awaiting_action || []).length === 0 ? (
              <p className="text-xs text-slate-500">No pending document actions.</p>
            ) : (
              <div className="space-y-2 text-xs">
                {data.docs_awaiting_action!.map((d) => (
                  <Link
                    key={d.id}
                    to={`/documents/${d.id}`}
                    className="block rounded-lg border border-slate-200 p-2.5 hover:bg-slate-50"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-navy-800">{d.document_number}</span>
                      <StatusBadge value={d.status} />
                    </div>
                    <div className="mt-0.5 font-medium text-slate-800 truncate">{d.title}</div>
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* Upcoming Milestones */}
          <div className="card p-5">
            <h2 className="text-base font-bold text-slate-900 mb-3 flex items-center gap-1.5">
              <Milestone className="h-4 w-4 text-navy-700" /> Department Milestones
            </h2>
            {(data.upcoming_milestones || []).length === 0 ? (
              <p className="text-xs text-slate-500">No open milestones.</p>
            ) : (
              <div className="space-y-2 text-xs">
                {data.upcoming_milestones!.map((m) => (
                  <Link
                    key={m.id}
                    to={`/projects/${m.project_id}`}
                    className="flex items-center justify-between border-b border-slate-100 pb-1.5 hover:text-navy-700"
                  >
                    <span className="font-medium truncate">
                      {m.project_code}: {m.title}
                    </span>
                    <span className="text-slate-500 shrink-0 ml-2">{m.due_date}</span>
                  </Link>
                ))}
              </div>
            )}
          </div>

          {/* Recent Comments */}
          <div className="card p-5">
            <h2 className="text-base font-bold text-slate-900 mb-3">Recent Project Comments</h2>
            {(data.recent_comments || []).length === 0 ? (
              <p className="text-xs text-slate-500">No recent comments.</p>
            ) : (
              <div className="space-y-2.5 text-xs">
                {data.recent_comments!.map((c) => (
                  <div key={c.id} className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                    <div className="flex justify-between">
                      <span className="font-bold text-slate-800">{c.author_name}</span>
                      <span className="text-[10px] text-slate-400">{c.department_name}</span>
                    </div>
                    <p className="mt-0.5 text-slate-600">{c.body}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
