import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRightLeft,
  Building2,
  CalendarRange,
  CheckCircle2,
  ClipboardList,
  Download,
  ExternalLink,
  FileText,
  Lock,
  MessageSquare,
  Milestone,
  Pencil,
  Plus,
  ScrollText,
  Send,
  Settings,
  Shield,
  Trash2,
  Upload,
  UserPlus,
} from "lucide-react";
import { apiRequest, downloadProtectedFile } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  DEPARTMENT_DOC_CATEGORIES,
  type ActivityLogItem,
  type CommentItem,
  type CustomerInputItem,
  type Department,
  type DocumentItem,
  type Project,
  type ProjectDepartmentInvitationItem,
  type ProjectJourneyOut,
  type ProjectMilestone,
  type ProjectOverviewSummaryOut,
  type ProjectTaskItem,
  type ProjectTimeline,
  type User,
} from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { ProgressBar } from "../components/ProgressBar";
import { Modal } from "../components/Modal";
import { DocumentCardModal } from "../components/DocumentCardModal";
import { DocumentPermissionModal } from "../components/DocumentPermissionModal";
import { MilestoneWorkModal } from "../components/MilestoneWorkModal";
import { TaskDetailModal } from "../components/TaskDetailModal";
import { getDepartmentColor } from "../utils/theme";

type TabKey =
  | "overview"
  | "departments"
  | "timeline"
  | "pending"
  | "tasks"
  | "documents"
  | "communication"
  | "milestones"
  | "history"
  | "settings";

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const isDeptAdmin = user?.role === "department_admin";

  const [tab, setTab] = useState<TabKey>(() => {
    const t = searchParams.get("tab") as TabKey | null;
    return t || "overview";
  });
  const [project, setProject] = useState<Project | null>(null);
  const isProjectCreator = Boolean(project && user && (project.created_by_id === user.id || user.role === "super_admin"));
  const [overview, setOverview] = useState<ProjectOverviewSummaryOut | null>(null);
  const [timelines, setTimelines] = useState<ProjectTimeline[]>([]);
  const [milestones, setMilestones] = useState<ProjectMilestone[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [tasks, setTasks] = useState<ProjectTaskItem[]>([]);
  const [taskStatusFilter, setTaskStatusFilter] = useState("");
  const [activeTaskId, setActiveTaskId] = useState<number | null>(() => {
    const tid = searchParams.get("taskId");
    return tid ? Number(tid) : null;
  });
  const [createTaskOpen, setCreateTaskOpen] = useState(false);
  const [taskForm, setTaskForm] = useState({
    title: "",
    description: "",
    priority: "Medium",
    target_completion_date: "",
    department_ids: [] as number[],
  });
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [customerInputs, setCustomerInputs] = useState<CustomerInputItem[]>([]);
  const [history, setHistory] = useState<ActivityLogItem[]>([]);
  const [assignmentHistory, setAssignmentHistory] = useState<
    {
      id: number;
      action_type: string;
      department_name: string | null;
      engineer_id: number;
      engineer_name: string;
      replaced_engineer_id: number | null;
      replaced_engineer_name: string | null;
      changed_by_name: string;
      reason: string | null;
      created_at: string;
    }[]
  >([]);
  const [replaceTarget, setReplaceTarget] = useState<{ user_id: number; full_name: string; department_id: number } | null>(null);
  const [replaceNewUserId, setReplaceNewUserId] = useState("");
  const [replaceReason, setReplaceReason] = useState("");
  const [deptInvitations, setDeptInvitations] = useState<ProjectDepartmentInvitationItem[]>([]);
  const [addCardDeptId, setAddCardDeptId] = useState<number | null>(null);
  const [addCardForm, setAddCardForm] = useState({ title: "", description: "", source_document_id: "" });
  const [inviteDeptId, setInviteDeptId] = useState("");
  const [inviteNotes, setInviteNotes] = useState("");
  const [inviteOpen, setInviteOpen] = useState(false);
  const [journey, setJourney] = useState<ProjectJourneyOut | null>(null);
  const [allDepts, setAllDepts] = useState<Department[]>([]);
  const [directory, setDirectory] = useState<User[]>([]);
  const [expandedDepts, setExpandedDepts] = useState<Record<string, boolean>>({
    SALES: true,
    DESIGN: true,
    DEV: true,
    VAL: true,
  });

  const [selectedDeptFilter, setSelectedDeptFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  // Modals & forms
  const [addDeptOpen, setAddDeptOpen] = useState(false);
  const [addDeptId, setAddDeptId] = useState("");
  const [assignMemberOpen, setAssignMemberOpen] = useState(false);
  const [batchEngineerIds, setBatchEngineerIds] = useState<number[]>([]);
  const [assignRole, setAssignRole] = useState("Department Engineer");

  const [tlOpen, setTlOpen] = useState(false);
  const [tlForm, setTlForm] = useState({ department_id: "", phase_name: "", start_date: "", end_date: "", status: "Planned" });

  const [msOpen, setMsOpen] = useState(false);
  const [msForm, setMsForm] = useState({ department_id: "", title: "", description: "", due_date: "" });
  const [editMilestone, setEditMilestone] = useState<ProjectMilestone | null>(null);

  const [docOpen, setDocOpen] = useState(false);
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docForm, setDocForm] = useState({
    document_number: "",
    title: "",
    category: "",
    description: "",
    revision_number: "A",
    change_description: "",
    is_confidential: false,
    shared_with_all_project_depts: true,
  });

  const [cardTarget, setCardTarget] = useState<{ doc: DocumentItem; mode: "upload" | "status" } | null>(null);
  const [permTarget, setPermTarget] = useState<DocumentItem | null>(null);
  const [handoverOpen, setHandoverOpen] = useState(false);
  const [handoverComment, setHandoverComment] = useState("");
  const [commentBody, setCommentBody] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteConfirmName, setDeleteConfirmName] = useState("");
  const [deleteReason, setDeleteReason] = useState("");
  const [settingsForm, setSettingsForm] = useState({
    project_code: "",
    name: "",
    client_name: "",
    category: "",
    priority: "Medium",
    status: "Active",
    start_date: "",
    expected_completion_date: "",
    description: "",
    overall_timeline_notes: "",
  });

  const loadAll = async () => {
    if (!projectId) return;
    setLoading(true);
    setError("");
    try {
      const [p, ov, tl, ms, docs, taskList, comms, inputs, logs, assignHist, invs, jrn] = await Promise.all([
        apiRequest<Project>(`/projects/${projectId}`),
        apiRequest<ProjectOverviewSummaryOut>(`/projects/${projectId}/overview-summary`),
        apiRequest<ProjectTimeline[]>(`/projects/${projectId}/timelines`),
        apiRequest<ProjectMilestone[]>(`/projects/${projectId}/milestones`),
        apiRequest<DocumentItem[]>(`/documents?project_id=${projectId}`),
        apiRequest<ProjectTaskItem[]>(`/tasks?project_id=${projectId}`),
        apiRequest<CommentItem[]>(`/projects/${projectId}/comments`),
        apiRequest<CustomerInputItem[]>(`/customer-inputs?project_id=${projectId}`),
        apiRequest<ActivityLogItem[]>(`/projects/${projectId}/activity`),
        apiRequest<typeof assignmentHistory>(`/projects/${projectId}/assignment-history`),
        apiRequest<ProjectDepartmentInvitationItem[]>(`/projects/${projectId}/department-invitations`),
        apiRequest<ProjectJourneyOut>(`/projects/${projectId}/journey`),
      ]);
      setProject(p);
      setSettingsForm({
        project_code: p.project_code,
        name: p.name,
        client_name: p.client_name,
        category: p.category,
        priority: p.priority,
        status: p.status,
        start_date: p.start_date,
        expected_completion_date: p.expected_completion_date,
        description: p.description || "",
        overall_timeline_notes: p.overall_timeline_notes || "",
      });
      setOverview(ov);
      setTimelines(tl);
      setMilestones(ms);
      setDocuments(docs);
      setTasks(taskList);
      setComments(comms);
      setCustomerInputs(inputs);
      setHistory(logs);
      setAssignmentHistory(assignHist);
      setDeptInvitations(invs);
      setJourney(jrn);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load project workspace");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
    if (isDeptAdmin) {
      Promise.all([apiRequest<Department[]>("/departments"), apiRequest<User[]>("/users/directory")])
        .then(([d, u]) => {
          setAllDepts(d);
          setDirectory(u);
        })
        .catch(() => {});
    }
  }, [projectId, isDeptAdmin]);

  if (loading) return <div className="text-sm text-slate-500">Loading project workspace...</div>;
  if (!project) {
    return (
      <div className="space-y-3">
        <Link to="/projects" className="inline-flex items-center gap-1 text-sm font-semibold text-navy-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Projects
        </Link>
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error || "Project not found"}
        </div>
      </div>
    );
  }

  const handleAddDepartment = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/departments`, {
        method: "POST",
        body: JSON.stringify({ department_id: Number(addDeptId) }),
      });
      setAddDeptOpen(false);
      setMsg("Department formally added to project and Department Admin notified.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add department");
    }
  };

  const handleCreateTimeline = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/timelines`, {
        method: "POST",
        body: JSON.stringify({ ...tlForm, department_id: Number(tlForm.department_id) }),
      });
      setTlOpen(false);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add timeline phase");
    }
  };

  const handleCreateMilestone = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/milestones`, {
        method: "POST",
        body: JSON.stringify({ ...msForm, department_id: Number(msForm.department_id) }),
      });
      setMsOpen(false);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create milestone");
    }
  };

  const handleCompleteMilestone = async (msId: number) => {
    try {
      await apiRequest(`/projects/${project.id}/milestones/${msId}/complete`, { method: "PATCH" });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to complete milestone");
    }
  };

  const handleConfirmProjectCompletion = async () => {
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/complete`, { method: "POST" });
      setMsg("Project marked Completed.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot complete project yet");
    }
  };

  const handleUploadDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docFile || !user?.department_id) return;
    if (docForm.change_description.trim().length < 3) {
      setError("A mandatory upload comment (at least 3 characters) is required.");
      return;
    }
    setError("");
    try {
      const fd = new FormData();
      fd.append("project_id", String(project.id));
      fd.append("department_id", String(user.department_id));
      fd.append("document_number", docForm.document_number);
      fd.append("title", docForm.title);
      fd.append("category", docForm.category);
      if (docForm.description) fd.append("description", docForm.description);
      fd.append("revision_number", docForm.revision_number);
      fd.append("change_description", docForm.change_description.trim());
      fd.append("is_confidential", String(docForm.is_confidential));
      fd.append("shared_with_all_project_depts", String(docForm.shared_with_all_project_depts));
      fd.append("file", docFile);
      await apiRequest("/documents", { method: "POST", body: fd });
      setDocOpen(false);
      setDocFile(null);
      setMsg("Document uploaded to your department repository.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  };

  const handleSalesHandover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (handoverComment.trim().length < 3) {
      setError("A final Sales handover comment (at least 3 characters) is required.");
      return;
    }
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/sales-handover`, {
        method: "POST",
        body: JSON.stringify({ handover_comment: handoverComment.trim() }),
      });
      setHandoverOpen(false);
      setHandoverComment("");
      setMsg("Sales stage completed! IPDS milestone recorded and Design team notified.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sales handover failed");
    }
  };

  const handleDesignAcknowledge = async () => {
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/design-acknowledge-handover`, {
        method: "POST",
      });
      setMsg("Design department acknowledged the Sales handover (IPDS).");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Acknowledgement failed");
    }
  };

  const handlePostComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentBody.trim()) return;
    try {
      const added = await apiRequest<CommentItem>(`/projects/${project.id}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: commentBody }),
      });
      setComments((prev) => [...prev, added]);
      setCommentBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to post comment");
    }
  };

  const handleSaveProjectSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      await apiRequest(`/projects/${project.id}`, {
        method: "PATCH",
        body: JSON.stringify(settingsForm),
      });
      setMsg("Project settings updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update project settings");
    }
  };

  const handleRemoveDepartment = async (deptId: number, deptName: string) => {
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/departments/${deptId}`, { method: "DELETE" });
      setMsg(`${deptName} removed from active project participation. Historical records preserved.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove department");
    }
  };

  const handleUpdateDepartmentManager = async (deptId: number, deptAdminId: number) => {
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/departments/${deptId}`, {
        method: "PATCH",
        body: JSON.stringify({ dept_admin_id: deptAdminId }),
      });
      setMsg("Department manager updated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update department manager");
    }
  };

  const handleRemoveMember = async (userId: number, fullName: string) => {
    setError("");
    try {
      await apiRequest(`/projects/${project.id}/members/${userId}`, { method: "DELETE" });
      setMsg(`Removed ${fullName} from active project participation.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove member");
    }
  };

  const handleDeleteProject = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest(`/projects/${project.id}`, {
        method: "DELETE",
        body: JSON.stringify({
          confirm_project_name: deleteConfirmName,
          reason: deleteReason,
        }),
      });
      navigate("/projects");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete project");
    }
  };

  const myDeptCode = user?.department_code || "DESIGN";
  const myDocCategories = DEPARTMENT_DOC_CATEGORIES[myDeptCode] || DEPARTMENT_DOC_CATEGORIES.DESIGN;

  // Gantt chart bounds calculation
  const projStartMs = new Date(project.start_date).getTime();
  const projEndMs = Math.max(projStartMs + 86400000, new Date(project.expected_completion_date).getTime());
  const totalSpan = projEndMs - projStartMs;

  const pendingDeliverables = documents.filter(
    (d) => d.status !== "Completed" && d.status !== "Approved" && d.status !== "Not Available"
  );

  const tabs: { key: TabKey; label: string }[] = [
    { key: "overview", label: "Project Status Overview" },
    { key: "departments", label: "Departments" },
    { key: "timeline", label: "Timeline & Gantt" },
    { key: "pending", label: `Pending (${pendingDeliverables.length})` },
    { key: "tasks", label: `Tasks (${tasks.length})` },
    { key: "documents", label: `Documents (${documents.length})` },
    { key: "communication", label: "Communication" },
    { key: "milestones", label: `Milestones (${milestones.length})` },
    { key: "history", label: "Audit History" },
    ...(isProjectCreator ? [{ key: "settings" as TabKey, label: "Project Settings" }] : []),
  ];

  const uninvolvedDepts = allDepts.filter((d) => !project.involved_department_codes.includes(d.code));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/projects" className="inline-flex items-center gap-1 text-xs font-semibold text-navy-700 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Projects
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2.5">
            <span className="font-mono rounded bg-navy-100 px-2.5 py-0.5 text-xs font-bold text-navy-800">
              {project.project_code}
            </span>
            <h1 className="text-2xl font-bold text-slate-900">{project.name}</h1>
            <StatusBadge value={project.status} />
            <StatusBadge value={project.priority} />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Client: <strong>{project.client_name}</strong> • Created by {project.created_by_name} ({project.creator_department_name})
          </p>
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}

      {/* 8-Tab Bar */}
      <div className="flex gap-1 overflow-x-auto border-b border-slate-200">
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`whitespace-nowrap px-4 py-2.5 text-xs font-semibold border-b-2 transition-colors ${
              tab === t.key
                ? "border-navy-800 text-navy-800 bg-white"
                : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: CENTRAL PROJECT STATUS OVERVIEW */}
      {tab === "overview" && (
        <div className="space-y-6">
          {/* 1A. Central Project Summary Card */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 card p-5 space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">Central Project Status Overview</h2>
                  {project.description && <p className="mt-1 text-sm text-slate-600">{project.description}</p>}
                </div>
                <div className="flex items-center gap-2">
                  {overview && <StatusBadge value={overview.overall_status} />}
                  {isDeptAdmin && project.status !== "Completed" && (
                    <button onClick={handleConfirmProjectCompletion} className="btn-secondary text-xs">
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A]" /> Confirm Project Completion
                    </button>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
                <div>
                  <div className="text-slate-400 uppercase font-semibold">Project ID</div>
                  <div className="mt-1 font-mono font-bold text-slate-900">{project.project_code}</div>
                </div>
                <div>
                  <div className="text-slate-400 uppercase font-semibold">Creator &amp; Manager</div>
                  <div className="mt-1 font-semibold text-slate-900">{overview?.project_manager || project.created_by_name}</div>
                  <div className="text-slate-500">{project.creator_department_name}</div>
                </div>
                <div>
                  <div className="text-slate-400 uppercase font-semibold">Window</div>
                  <div className="mt-1 font-semibold text-slate-900">{project.start_date} → {project.expected_completion_date}</div>
                </div>
                <div>
                  <div className="text-slate-400 uppercase font-semibold">Current Stage</div>
                  <div className="mt-1 font-bold text-navy-800">{overview?.current_stage || project.status}</div>
                  {overview && (
                    <div className="text-[11px] text-slate-400">
                      Updated {new Date(overview.last_updated_at).toLocaleDateString()}
                    </div>
                  )}
                </div>
              </div>

              <div>
                <ProgressBar
                  value={overview ? overview.overall_progress_percent : project.completion_percentage}
                  label={`Weighted Deliverable Progress (${overview?.calculation_method || "Weighted by deliverable progress & configured weights"})`}
                  colorClass={overview?.overall_status === "Delayed" ? "bg-[#DC2626]" : "bg-[#2563EB]"}
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="rounded-lg border border-slate-200 p-3">
                  <div className="text-slate-400 font-semibold uppercase">Next Milestone</div>
                  <div className="mt-1 font-bold text-slate-900">
                    {project.next_milestone ? project.next_milestone.title : "All milestones completed"}
                  </div>
                  {project.next_milestone && (
                    <div className="text-slate-500">Due {project.next_milestone.due_date}</div>
                  )}
                </div>
                <div className="rounded-lg border border-slate-200 p-3">
                  <div className="text-slate-400 font-semibold uppercase">Pending Deliverables</div>
                  <div className="mt-1 text-lg font-bold text-[#DC8A24]">
                    {pendingDeliverables.length}
                  </div>
                  <div className="text-[#DC2626] font-semibold">{project.overdue_activities} overdue</div>
                </div>
                <div className="rounded-lg border border-slate-200 p-3">
                  <div className="text-slate-400 font-semibold uppercase">Involved Departments</div>
                  <div className="mt-1 font-bold text-slate-900">
                    {project.involved_department_codes.join(", ")}
                  </div>
                </div>
              </div>
            </div>

            <div className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">Assigned Team ({project.members.length})</h2>
                {isDeptAdmin && (
                  <button
                    onClick={() => {
                      setBatchEngineerIds([]);
                      setAssignMemberOpen(true);
                    }}
                    className="text-xs font-semibold text-navy-700 hover:underline inline-flex items-center gap-1"
                  >
                    <UserPlus className="h-3.5 w-3.5" /> Assign
                  </button>
                )}
              </div>
              <div className="space-y-2 max-h-72 overflow-y-auto text-xs">
                {project.members.map((m) => (
                  <div key={m.id} className="flex items-center justify-between border-b border-slate-100 pb-1.5">
                    <div>
                      <div className="font-semibold text-slate-900">{m.full_name}</div>
                      <div className="text-[11px] text-slate-500">
                        {m.department_name || "System"} • {m.project_role}
                      </div>
                    </div>
                    <StatusBadge value={m.role} />
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* 1B. All Four Departments Progress Summary */}
          {overview && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {overview.departments.map((ds) => {
                const clr = getDepartmentColor(ds.code);
                return (
                  <div
                    key={ds.department_id}
                    className="card p-4 space-y-3 border-t-4"
                    style={{ borderTopColor: clr.hex }}
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <span className="text-sm font-bold" style={{ color: clr.hex }}>{ds.name}</span>
                        <div className="text-[11px] text-slate-500">Mgr: {ds.dept_manager || "Unassigned"}</div>
                      </div>
                      <StatusBadge value={ds.is_involved ? ds.current_stage : "Not Assigned"} />
                    </div>
                    <ProgressBar value={ds.progress_percent} label="Department Progress" />
                    <div className="grid grid-cols-4 gap-1 text-center text-[11px] bg-slate-50 rounded p-2">
                      <div><div className="font-bold text-slate-900">{ds.total_deliverables}</div><div className="text-slate-400">Total</div></div>
                      <div><div className="font-bold text-[#16A34A]">{ds.completed_deliverables}</div><div className="text-slate-400">Done</div></div>
                      <div><div className="font-bold text-[#2563EB]">{ds.in_progress_deliverables}</div><div className="text-slate-400">Active</div></div>
                      <div><div className="font-bold text-[#DC2626]">{ds.delayed_deliverables}</div><div className="text-slate-400">Late</div></div>
                    </div>
                    {ds.latest_update && (
                      <div className="text-[11px] text-slate-600 line-clamp-2">
                        <span className="font-semibold">Latest:</span> {ds.latest_update}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* 1C. Structured 4-Part Project Briefing */}
          {overview && (
            <div className="card p-5 space-y-4">
              <div>
                <h2 className="text-base font-bold text-slate-900">Project Briefing — What Happened &amp; What Happens Next</h2>
                <p className="text-xs text-slate-500">Live summary generated from project deliverables, milestones, dependencies, and customer inputs.</p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
                <div className="rounded-lg border border-[#16A34A]/30 bg-[#16A34A]/5 p-3 space-y-2">
                  <div className="font-bold text-[#16A34A]">A. Completed ({overview.briefing.completed.length})</div>
                  {overview.briefing.completed.length === 0 ? (
                    <p className="text-slate-500">No items completed yet.</p>
                  ) : (
                    overview.briefing.completed.slice(0, 6).map((b, i) => (
                      <div key={i} className="rounded bg-white border border-slate-200 p-2">
                        <div className="font-semibold text-slate-900">{b.title}</div>
                        <div className="text-[11px] text-slate-500">{b.department_name} {b.responsible_person ? `• ${b.responsible_person}` : ""}</div>
                      </div>
                    ))
                  )}
                </div>

                <div className="rounded-lg border border-[#2563EB]/30 bg-[#2563EB]/5 p-3 space-y-2">
                  <div className="font-bold text-[#2563EB]">B. Currently in Progress ({overview.briefing.in_progress.length})</div>
                  {overview.briefing.in_progress.length === 0 ? (
                    <p className="text-slate-500">No work actively in progress.</p>
                  ) : (
                    overview.briefing.in_progress.slice(0, 6).map((b, i) => (
                      <div key={i} className="rounded bg-white border border-slate-200 p-2">
                        <div className="font-semibold text-slate-900">{b.title}</div>
                        <div className="text-[11px] text-slate-500">
                          {b.department_name} • {b.responsible_person || "Unassigned"} {b.expected_date ? `• Target ${b.expected_date}` : ""}
                        </div>
                        {b.reason_or_note && <div className="text-[11px] text-slate-600 mt-0.5 line-clamp-2">{b.reason_or_note}</div>}
                      </div>
                    ))
                  )}
                </div>

                <div className="rounded-lg border border-[#DC2626]/30 bg-[#DC2626]/5 p-3 space-y-2">
                  <div className="font-bold text-[#DC2626]">C. Pending &amp; Blocked ({overview.briefing.pending_and_blocked.length})</div>
                  {overview.briefing.pending_and_blocked.length === 0 ? (
                    <p className="text-slate-500">No pending or blocked items.</p>
                  ) : (
                    overview.briefing.pending_and_blocked.slice(0, 6).map((b, i) => (
                      <div key={i} className="rounded bg-white border border-slate-200 p-2">
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-semibold text-slate-900">{b.title}</span>
                          <StatusBadge value={b.timeline_state} />
                        </div>
                        <div className="text-[11px] text-slate-500">{b.department_name}</div>
                        {b.reason_or_note && <div className="text-[11px] text-[#DC2626] mt-0.5">{b.reason_or_note}</div>}
                      </div>
                    ))
                  )}
                </div>

                <div className="rounded-lg border border-[#DC8A24]/30 bg-[#DC8A24]/5 p-3 space-y-2">
                  <div className="font-bold text-[#DC8A24]">D. Upcoming ({overview.briefing.upcoming.length})</div>
                  {overview.briefing.upcoming.length === 0 ? (
                    <p className="text-slate-500">No upcoming deliverables.</p>
                  ) : (
                    overview.briefing.upcoming.slice(0, 6).map((b, i) => (
                      <div key={i} className="rounded bg-white border border-slate-200 p-2">
                        <div className="font-semibold text-slate-900">{b.title}</div>
                        <div className="text-[11px] text-slate-500">
                          {b.department_name} {b.expected_date ? `• Due ${b.expected_date}` : ""}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          {/* 1D. Department Progress & Work Updates (Cross-Department Visibility) */}
          {overview && (
            <div className="space-y-4">
              <div>
                <h2 className="text-base font-bold text-slate-900">Department Progress &amp; Work Updates</h2>
                <p className="text-xs text-slate-500">Cross-department work visibility across Sales, Design, Development, and Validation.</p>
              </div>
              {overview.departments.map((ds) => {
                const clr = getDepartmentColor(ds.code);
                const isOpen = Boolean(expandedDepts[ds.code]);
                return (
                  <div key={ds.department_id} className="card overflow-hidden">
                    <button
                      type="button"
                      onClick={() => setExpandedDepts((prev) => ({ ...prev, [ds.code]: !isOpen }))}
                      className="w-full px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 text-left"
                    >
                      <div className="flex items-center gap-3">
                        <span className="h-3 w-3 rounded-full" style={{ backgroundColor: clr.hex }} />
                        <span className="font-bold text-sm" style={{ color: clr.hex }}>{ds.name}</span>
                        <StatusBadge value={ds.is_involved ? ds.current_stage : "Not Assigned"} />
                        <span className="text-xs text-slate-500">{ds.progress_percent}% • {ds.completed_deliverables}/{ds.total_deliverables} deliverables</span>
                      </div>
                      <span className="text-xs font-semibold text-navy-700">{isOpen ? "Collapse" : "Expand"}</span>
                    </button>
                    {isOpen && (
                      <div className="overflow-x-auto">
                        {ds.deliverables.length === 0 ? (
                          <div className="p-4 text-xs text-slate-500">
                            {ds.is_involved ? "No deliverables created for this department yet." : "Department not yet assigned to this project."}
                          </div>
                        ) : (
                          <table className="min-w-full divide-y divide-slate-200 text-xs">
                            <thead className="bg-slate-50/70 text-[11px] uppercase font-semibold text-slate-500">
                              <tr>
                                <th className="px-3 py-2.5 text-left">Deliverable</th>
                                <th className="px-3 py-2.5 text-left">Responsible</th>
                                <th className="px-3 py-2.5 text-left">Status</th>
                                <th className="px-3 py-2.5 text-left">Progress</th>
                                <th className="px-3 py-2.5 text-left">Current Work</th>
                                <th className="px-3 py-2.5 text-left">Started On</th>
                                <th className="px-3 py-2.5 text-left">Expected Date</th>
                                <th className="px-3 py-2.5 text-left">Dependency</th>
                                <th className="px-3 py-2.5 text-left">Latest Update</th>
                                <th className="px-3 py-2.5 text-left">Last Updated</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100 bg-white">
                              {ds.deliverables.map((item) => (
                                <tr key={`${item.item_type}-${item.id}`} className="hover:bg-slate-50">
                                  <td className="px-3 py-2.5 font-semibold text-slate-900">
                                    {item.link ? <Link to={item.link} className="hover:text-navy-700 hover:underline">{item.title}</Link> : item.title}
                                  </td>
                                  <td className="px-3 py-2.5 text-slate-700">{item.responsible_person || "Unassigned"}</td>
                                  <td className="px-3 py-2.5"><StatusBadge value={item.status} /></td>
                                  <td className="px-3 py-2.5 font-semibold">{item.progress_percent}%</td>
                                  <td className="px-3 py-2.5 text-slate-600 max-w-[200px]">{item.current_work_description || "—"}</td>
                                  <td className="px-3 py-2.5 text-slate-500">{item.actual_start_date || "—"}</td>
                                  <td className={`px-3 py-2.5 ${item.timeline_state === "Overdue" ? "font-bold text-[#DC2626]" : "text-slate-600"}`}>
                                    {item.expected_completion_date || "—"}
                                  </td>
                                  <td className="px-3 py-2.5 text-[#DC8A24] max-w-[160px]">{item.dependency || item.blocker || "—"}</td>
                                  <td className="px-3 py-2.5 text-slate-600 max-w-[180px]">{item.latest_update || "—"}</td>
                                  <td className="px-3 py-2.5 text-[11px] text-slate-400">
                                    {item.last_updated_at ? new Date(item.last_updated_at).toLocaleString() : "—"}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: ALL 4 DEPARTMENTS */}
      {tab === "departments" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-sm text-slate-600">
              All four departments are visible for project-wide coordination. Only involved departments can manage their files.
            </p>
            {isProjectCreator && uninvolvedDepts.length > 0 && (
              <button
                onClick={() => {
                  setAddDeptId(String(uninvolvedDepts[0].id));
                  setAddDeptOpen(true);
                }}
                className="btn-primary text-xs"
              >
                <Plus className="h-3.5 w-3.5" /> Add Department to Project
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {project.departments.map((d) => (
              <div
                key={d.department_id}
                className={`card p-5 space-y-4 ${!d.is_involved ? "opacity-75 bg-slate-50/70" : ""}`}
              >
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="rounded-lg bg-navy-800 p-2 text-white">
                      <Building2 className="h-4 w-4" />
                    </div>
                    <div>
                      <span className="text-xs font-bold text-navy-700">{d.code}</span>
                      <h3 className="text-base font-bold text-slate-900">{d.name}</h3>
                    </div>
                  </div>
                  <StatusBadge value={d.is_involved ? d.dept_status : "On Hold"} />
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs text-slate-600">
                  <div>
                    <span className="font-semibold">Department Admin:</span> {d.dept_admin_name || "—"}
                  </div>
                  <div>
                    <span className="font-semibold">Status:</span> {d.is_involved ? "Involved" : "Not Yet Assigned"}
                  </div>
                  <div>
                    <span className="font-semibold">Activities:</span> {d.completed_activities}/{d.activity_count}
                  </div>
                  <div>
                    <span className="font-semibold">Documents:</span> {d.document_count}
                  </div>
                </div>

                {d.assigned_employees.length > 0 && (
                  <div className="text-xs">
                    <span className="font-semibold text-slate-700">Assigned Employees: </span>
                    <span className="text-slate-600">
                      {d.assigned_employees.map((e) => e.full_name).join(", ")}
                    </span>
                  </div>
                )}

                <ProgressBar value={d.progress_percent} label={`${d.name} Progress`} />

                {d.is_involved && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      onClick={() => {
                        setSelectedDeptFilter(String(d.department_id));
                        setTab("documents");
                      }}
                      className="btn-secondary text-xs py-1 px-2.5"
                    >
                      View {d.name} Documents
                    </button>
                    {isDeptAdmin && d.department_id === user?.department_id && (
                      <button
                        type="button"
                        onClick={() => {
                          setBatchEngineerIds([]);
                          setAssignMemberOpen(true);
                        }}
                        className="btn-primary text-xs py-1 px-2.5"
                      >
                        <UserPlus className="h-3.5 w-3.5" /> Add Engineers
                      </button>
                    )}
                  </div>
                )}
                {isDeptAdmin && d.is_involved && d.department_id === user?.department_id && d.assigned_employees.length > 0 && (
                  <div className="space-y-1 border-t border-slate-100 pt-2 text-xs">
                    <div className="font-semibold text-slate-700">Manage {d.name} Team:</div>
                    {d.assigned_employees.map((m) => (
                      <div key={m.user_id} className="flex items-center justify-between rounded bg-slate-50 px-2.5 py-1">
                        <span>{m.full_name} <span className="text-slate-400">• {m.project_role}</span></span>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              const candidates = directory.filter(
                                (u) =>
                                  u.role === "employee" &&
                                  u.department_id === d.department_id &&
                                  u.id !== m.user_id &&
                                  !project.members.some((pm) => pm.user_id === u.id)
                              );
                              setReplaceTarget({
                                user_id: m.user_id,
                                full_name: m.full_name,
                                department_id: d.department_id,
                              });
                              setReplaceNewUserId(candidates[0] ? String(candidates[0].id) : "");
                              setReplaceReason("");
                            }}
                            className="text-navy-700 hover:underline font-semibold"
                          >
                            Replace
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRemoveMember(m.user_id, m.full_name)}
                            className="text-rose-600 hover:underline font-semibold"
                          >
                            Remove
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 3: TIMELINE & VISUAL GANTT */}
      {tab === "timeline" && (
        <div className="space-y-5">
          {/* Chronological Project Journey (Amazon-style tracking timeline) */}
          <div className="card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
              <div>
                <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <ArrowRightLeft className="h-4 w-4 text-navy-700" /> Chronological Project Journey
                </h2>
                <p className="text-xs text-slate-500">
                  End-to-end project progression generated dynamically from project, document, milestone, and handover records.
                </p>
              </div>
              {journey && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-full bg-navy-50 border border-navy-200 px-3 py-1 font-semibold text-navy-800">
                    Current Lead: {journey.current_responsible_department}
                  </span>
                  {journey.ipds_reached && (
                    <span className="rounded-full bg-teal-50 border border-teal-300 px-3 py-1 font-bold text-teal-800">
                      IPDS Handover Complete
                    </span>
                  )}
                </div>
              )}
            </div>

            {!journey || journey.events.length === 0 ? (
              <p className="text-xs text-slate-500">No chronological journey events recorded yet.</p>
            ) : (
              <div className="relative pl-6 space-y-4 before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
                {journey.events.map((ev) => {
                  const dotCls =
                    ev.status === "Completed"
                      ? "bg-emerald-500 border-emerald-200"
                      : ev.status === "Handover"
                      ? "bg-teal-600 border-teal-200"
                      : ev.status === "Delayed"
                      ? "bg-rose-500 border-rose-200"
                      : ev.status === "Active"
                      ? "bg-sky-500 border-sky-200"
                      : "bg-slate-300 border-slate-100";
                  return (
                    <div key={ev.id} className="relative">
                      <span className={`absolute -left-6 top-1 h-4 w-4 rounded-full border-4 ${dotCls}`} />
                      <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs space-y-1">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-bold text-slate-900">{ev.title}</span>
                            {ev.department_name && (
                              <span className="rounded bg-white border border-slate-200 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                                {ev.department_name}
                              </span>
                            )}
                            <StatusBadge value={ev.status} />
                          </div>
                          <span className="text-[11px] text-slate-400">
                            {new Date(ev.timestamp).toLocaleString()}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-600">
                          Responsible: <span className="font-medium text-slate-800">{ev.responsible_person}</span>
                          {ev.link && (
                            <Link to={ev.link} className="ml-3 inline-flex items-center gap-1 font-semibold text-navy-700 hover:underline">
                              Open <ExternalLink className="h-3 w-3" />
                            </Link>
                          )}
                        </div>
                        {ev.comment && <p className="text-slate-700 italic">{ev.comment}</p>}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <CalendarRange className="h-4 w-4 text-navy-700" /> Department Timeline & Gantt Chart
              </h2>
              <p className="text-xs text-slate-500">
                Project Window: {project.start_date} to {project.expected_completion_date}. Official timelines are controlled by Department Admins.
              </p>
            </div>
            {isDeptAdmin && (
              <button
                onClick={() => {
                  setTlForm({
                    department_id: String(user?.department_id || project.creator_department_id),
                    phase_name: "",
                    start_date: project.start_date,
                    end_date: project.expected_completion_date,
                    status: "Planned",
                  });
                  setTlOpen(true);
                }}
                className="btn-primary text-xs"
              >
                <Plus className="h-3.5 w-3.5" /> Add Timeline Phase
              </button>
            )}
          </div>

          <div className="card p-5 space-y-3">
            {timelines.length === 0 ? (
              <p className="text-sm text-slate-500">No timeline phases defined yet.</p>
            ) : (
              timelines.map((tl) => {
                const sMs = new Date(tl.start_date).getTime();
                const eMs = new Date(tl.end_date).getTime();
                const leftPct = Math.max(0, Math.min(95, ((sMs - projStartMs) / totalSpan) * 100));
                const widthPct = Math.max(5, Math.min(100 - leftPct, ((eMs - sMs + 86400000) / totalSpan) * 100));
                return (
                  <div key={tl.id} className="space-y-1">
                    <div className="flex flex-wrap items-center justify-between text-xs">
                      <div>
                        <span className="font-bold text-navy-800">{tl.department_name}</span> —{" "}
                        <span className="font-semibold text-slate-900">{tl.phase_name}</span>
                      </div>
                      <div className="flex items-center gap-2 text-slate-500">
                        <span>{tl.start_date} → {tl.end_date} ({tl.planned_days}d)</span>
                        <StatusBadge value={tl.status} />
                      </div>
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
              })
            )}
          </div>
        </div>
      )}

      {/* TAB 4: PENDING DELIVERABLES */}
      {tab === "pending" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <select
              value={selectedDeptFilter}
              onChange={(e) => setSelectedDeptFilter(e.target.value)}
              className="input-field sm:w-60"
            >
              <option value="">All Project Departments</option>
              {project.departments
                .filter((d) => d.is_involved)
                .map((d) => (
                  <option key={d.department_id} value={d.department_id}>
                    {d.name}
                  </option>
                ))}
            </select>
          </div>

          <div className="card overflow-hidden">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 uppercase font-semibold text-slate-500">
                <tr>
                  <th className="px-4 py-3 text-left">Deliverable</th>
                  <th className="px-4 py-3 text-left">Department</th>
                  <th className="px-4 py-3 text-left">Responsible</th>
                  <th className="px-4 py-3 text-left">Target Date</th>
                  <th className="px-4 py-3 text-left">Timeline State</th>
                  <th className="px-4 py-3 text-left">Work Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 bg-white">
                {pendingDeliverables
                  .filter((d) => !selectedDeptFilter || String(d.department_id) === selectedDeptFilter)
                  .map((d) => {
                    const editable = user?.role !== "super_admin" && user?.department_id === d.department_id;
                    return (
                      <tr key={d.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{d.title}</div>
                          <div className="text-slate-400">Progress {d.progress_percent}% • Weight {d.weight}</div>
                        </td>
                        <td className="px-4 py-3">{d.department_name}</td>
                        <td className="px-4 py-3">{d.assigned_engineer_name || d.responsible_manager_name || "Unassigned"}</td>
                        <td className={`px-4 py-3 ${d.timeline_state === "Overdue" ? "font-bold text-[#DC2626]" : ""}`}>
                          {d.expected_completion_date || "—"}
                        </td>
                        <td className="px-4 py-3"><StatusBadge value={d.timeline_state || "Pending"} /></td>
                        <td className="px-4 py-3"><StatusBadge value={d.status} /></td>
                        <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                          {editable && (
                            <button
                              onClick={() => setCardTarget({ doc: d, mode: "status" })}
                              className="inline-flex items-center gap-1 rounded border border-navy-200 bg-navy-50 px-2 py-1 text-[11px] font-semibold text-navy-800 hover:bg-navy-100"
                            >
                              <Pencil className="h-3 w-3" /> Update Work
                            </button>
                          )}
                          <Link to={`/documents/${d.id}`} className="rounded border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100">
                            Open
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 4B: TASKS / TICKETS (INDEPENDENT OF DELIVERABLE CARDS) */}
      {tab === "tasks" && (() => {
        const filteredTasks = taskStatusFilter
          ? tasks.filter((t) => t.status === taskStatusFilter)
          : tasks;
        const involvedDepts = project.departments.filter((d) => d.is_involved);

        return (
          <div className="space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
                  <ClipboardList className="h-5 w-5 text-navy-700" />
                  <span>Cross-Department Tasks &amp; Tickets</span>
                </h2>
                <p className="text-xs text-slate-500">
                  Independent of document deliverables. Only Level 1 Managers can create tasks; only the creator can close a task after all participating departments submit.
                </p>
              </div>
              {isDeptAdmin && (
                <button
                  type="button"
                  onClick={() => {
                    setTaskForm({
                      title: "",
                      description: "",
                      priority: "Medium",
                      target_completion_date: "",
                      department_ids: involvedDepts.map((d) => d.department_id),
                    });
                    setCreateTaskOpen(true);
                  }}
                  className="btn-primary text-xs shrink-0"
                >
                  <Plus className="h-4 w-4" /> Create Task
                </button>
              )}
            </div>

            <div className="flex flex-wrap gap-1.5">
              {[
                "",
                "Open",
                "Pending Department Response",
                "In Progress",
                "Awaiting Department Submissions",
                "Changes Requested",
                "Closed",
              ].map((st) => (
                <button
                  key={st || "all"}
                  type="button"
                  onClick={() => setTaskStatusFilter(st)}
                  className={`rounded-full px-3 py-1 text-xs font-semibold border ${
                    taskStatusFilter === st
                      ? "bg-navy-800 text-white border-navy-800"
                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {st || `All (${tasks.length})`}
                </button>
              ))}
            </div>

            <div className="card overflow-hidden">
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3 text-left">Task</th>
                      <th className="px-4 py-3 text-left">Participating Departments</th>
                      <th className="px-4 py-3 text-left">Priority</th>
                      <th className="px-4 py-3 text-left">Status</th>
                      <th className="px-4 py-3 text-left">Target Date</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 bg-white">
                    {filteredTasks.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                          No tasks found for this project{taskStatusFilter ? ` with status "${taskStatusFilter}"` : ""}.
                        </td>
                      </tr>
                    ) : (
                      filteredTasks.map((t) => (
                        <tr key={t.id} className="hover:bg-slate-50">
                          <td className="px-4 py-3">
                            <button
                              type="button"
                              onClick={() => setActiveTaskId(t.id)}
                              className="text-left font-bold text-navy-800 hover:underline"
                            >
                              {t.task_code} — {t.title}
                            </button>
                            <div className="text-[11px] text-slate-500 mt-0.5">
                              Created by {t.created_by_name}
                              {t.latest_comment ? ` • "${t.latest_comment}"` : ""}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {t.participations.map((p) => (
                                <span
                                  key={p.id}
                                  className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px]"
                                >
                                  {p.department_name}: <strong>{p.status}</strong>
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="px-4 py-3"><StatusBadge value={t.priority} /></td>
                          <td className="px-4 py-3"><StatusBadge value={t.status} /></td>
                          <td className="px-4 py-3 text-slate-600">{t.target_completion_date || "—"}</td>
                          <td className="px-4 py-3 text-right">
                            <button
                              type="button"
                              onClick={() => setActiveTaskId(t.id)}
                              className="btn-secondary text-xs"
                            >
                              Open Task
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        );
      })()}

      {/* TAB 5: DOCUMENTS */}
      {tab === "documents" && (() => {
        const salesDept = project.departments.find((d) => d.code === "SALES");
        const designDept = project.departments.find((d) => d.code === "DESIGN");
        const devDept = project.departments.find((d) => d.code === "DEV");
        const valDept = project.departments.find((d) => d.code === "VAL");
        const salesCards = documents
          .filter((d) => d.department_code === "SALES" && d.is_placeholder_card)
          .sort((a, b) => a.card_order - b.card_order);
        const designCards = documents
          .filter((d) => d.department_code === "DESIGN" && d.is_placeholder_card)
          .sort((a, b) => a.card_order - b.card_order);
        const devCards = documents
          .filter((d) => d.department_code === "DEV" && d.is_placeholder_card)
          .sort((a, b) => a.card_order - b.card_order);
        const valCards = documents
          .filter((d) => d.department_code === "VAL" && d.is_placeholder_card)
          .sort((a, b) => a.card_order - b.card_order);
        const canEditDept = (deptId: number) =>
          user?.role !== "super_admin" &&
          user?.department_id === deptId &&
          project.departments.some((d) => d.department_id === deptId && d.is_involved);

        const renderDeliverableGrid = (title: string, subtitle: string, cards: DocumentItem[], accent: string, headerActions?: React.ReactNode) => (
          <div className="card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
              <div>
                <h3 className={`text-base font-bold ${accent}`}>{title}</h3>
                <p className="text-xs text-slate-500">{subtitle}</p>
              </div>
              {headerActions}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {cards.map((d) => {
                const editable = canEditDept(d.department_id);
                return (
                  <div
                    key={d.id}
                    className={`rounded-xl border p-4 flex flex-col justify-between gap-3 ${
                      d.missing_input_reason
                        ? "border-amber-300 bg-amber-50/40"
                        : d.current_revision_id
                        ? "border-slate-200 bg-white"
                        : "border-dashed border-slate-300 bg-slate-50/70"
                    }`}
                  >
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="font-mono text-[10px] font-bold text-slate-400">{d.document_number}</div>
                          <div className="font-bold text-sm text-slate-900">{d.title}</div>
                        </div>
                        <StatusBadge value={d.status} />
                      </div>

                      {d.title === "Customer Data" && (
                        <div className="inline-block rounded bg-[#D97706]/10 border border-[#D97706]/30 px-2 py-0.5 text-[10px] font-semibold text-[#D97706]">
                          Unified BOM &amp; I/O Budget Repository
                        </div>
                      )}
                      {d.source_document_title && (
                        <div className="inline-block rounded bg-purple-50 border border-purple-200 px-2 py-0.5 text-[10px] font-semibold text-purple-800">
                          Ref: {d.source_document_title}
                        </div>
                      )}
                      {(d.external_links?.length || 0) > 0 && (
                        <div className="inline-block rounded bg-blue-50 border border-blue-200 px-2 py-0.5 text-[10px] font-semibold text-blue-800 ml-1">
                          {d.external_links!.length} External Link(s)
                        </div>
                      )}

                      {d.current_revision_id ? (
                        <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 text-[11px] space-y-0.5">
                          <div className="font-semibold text-slate-800 truncate">
                            Rev {d.current_revision_number}: {d.current_file_name}
                          </div>
                          <div className="text-slate-500">
                            By {d.current_uploaded_by_name} • {d.revision_count} rev(s)
                          </div>
                        </div>
                      ) : (
                        <div className="rounded-lg border border-dashed border-slate-300 bg-white px-2.5 py-2 text-[11px] text-slate-400 italic">
                          Empty card — no file uploaded yet
                        </div>
                      )}

                      <div className="text-[11px] text-slate-600 space-y-0.5">
                        <div className="flex justify-between">
                          <span>Progress: <strong>{d.progress_percent ?? 0}%</strong></span>
                          <span>Due: <strong>{d.expected_completion_date || "—"}</strong></span>
                        </div>
                        {d.current_work_description && (
                          <div className="text-slate-600 line-clamp-2">{d.current_work_description}</div>
                        )}
                      </div>

                      {d.latest_comment && (
                        <div className="text-[11px] text-slate-600 line-clamp-2">
                          <span className="font-semibold text-slate-700">Latest note:</span> {d.latest_comment}
                        </div>
                      )}

                      {d.missing_input_reason && (
                        <div className="flex items-start gap-1.5 rounded bg-amber-100/80 px-2 py-1.5 text-[11px] font-medium text-amber-900">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                          <span>Waiting on Sales: {d.missing_input_reason}</span>
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-100 text-[11px]">
                      {editable && (
                        <>
                          <button
                            onClick={() => setCardTarget({ doc: d, mode: "upload" })}
                            className="inline-flex items-center gap-1 rounded bg-navy-800 px-2 py-1 font-semibold text-white hover:bg-navy-900"
                          >
                            <Upload className="h-3 w-3" /> {d.current_revision_id ? "Revise" : "Upload"}
                          </button>
                          <button
                            onClick={() => setCardTarget({ doc: d, mode: "status" })}
                            className="rounded border border-slate-300 bg-white px-2 py-1 font-semibold text-slate-700 hover:bg-slate-100"
                          >
                            Update Work
                          </button>
                        </>
                      )}
                      {d.current_revision_id && (
                        <button
                          onClick={() =>
                            downloadProtectedFile(
                              `/documents/${d.id}/revisions/${d.current_revision_id}/download`,
                              d.current_file_name || `${d.document_number}_Rev${d.current_revision_number}`
                            ).catch((err) => setError(err.message))
                          }
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Download className="h-3 w-3" /> Download
                        </button>
                      )}
                      {isDeptAdmin && user?.department_id === d.department_id && (
                        <button
                          onClick={() => setPermTarget(d)}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 font-semibold text-slate-700 hover:bg-slate-100"
                          title="Manage Department Document Permissions"
                        >
                          <Shield className="h-3 w-3 text-[#2563EB]" /> Permissions
                        </button>
                      )}
                      <Link
                        to={`/documents/${d.id}`}
                        className="ml-auto rounded border border-navy-200 bg-navy-50 px-2 py-1 font-semibold text-navy-800 hover:bg-navy-100"
                      >
                        Details
                      </Link>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        );

        const ipdsMilestone = milestones.find((m) => m.milestone_type === "IPDS");

        return (
        <div className="space-y-5">
          {salesCards.length > 0 &&
            renderDeliverableGrid(
              "Sales Department Deliverables",
              salesDept?.completed_at
                ? `Sales completed & handed over to Design on ${new Date(salesDept.completed_at).toLocaleString()} — "${salesDept.handover_notes || ""}"`
                : "Required Sales deliverables. Each card starts empty and tracks independent work progress, revisions, and comments.",
              salesCards,
              "text-[#2563EB]",
              <div className="flex flex-wrap items-center gap-2">
                {salesDept && <StatusBadge value={salesDept.dept_status} />}
                {isDeptAdmin && user?.department_code === "SALES" && salesDept?.is_involved && salesDept.dept_status !== "Completed" && (
                  <button
                    onClick={() => {
                      setHandoverComment("");
                      setHandoverOpen(true);
                    }}
                    className="btn-primary text-xs"
                  >
                    <Send className="h-3.5 w-3.5" /> Complete Sales &amp; Handover to Design
                  </button>
                )}
              </div>
            )}

          {(designCards.length > 0 || ipdsMilestone) && (
            <div className="space-y-4">
              {ipdsMilestone && (
                <div className="card p-5 border-l-4 border-l-[#7C3AED] space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-[#7C3AED]/10 px-2 py-0.5 text-[10px] font-bold text-[#7C3AED]">
                          DESIGN MILESTONE #1 — IPDS
                        </span>
                        <StatusBadge value={ipdsMilestone.status} />
                      </div>
                      <h3 className="mt-1 text-base font-bold text-slate-900">{ipdsMilestone.title}</h3>
                      <p className="text-xs text-slate-500">
                        {ipdsMilestone.current_work_description || ipdsMilestone.description}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {isDeptAdmin &&
                        user?.department_code === "DESIGN" &&
                        salesDept?.dept_status === "Completed" &&
                        !designDept?.handover_acknowledged_at && (
                          <button onClick={handleDesignAcknowledge} className="btn-primary text-xs">
                            <CheckCircle2 className="h-3.5 w-3.5" /> Acknowledge Handover &amp; Start IPDS
                          </button>
                        )}
                      {designDept && canEditDept(designDept.department_id) && (
                        <button onClick={() => setEditMilestone(ipdsMilestone)} className="btn-secondary text-xs">
                          <Pencil className="h-3.5 w-3.5" /> Update IPDS / Attachments ({ipdsMilestone.attachments?.length || 0})
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs bg-slate-50 rounded-lg p-3">
                    <div><span className="text-slate-400">Progress:</span> <strong>{ipdsMilestone.progress_percent}%</strong></div>
                    <div><span className="text-slate-400">Responsible:</span> <strong>{ipdsMilestone.assigned_engineer_name || ipdsMilestone.responsible_manager_name || "Design Manager"}</strong></div>
                    <div><span className="text-slate-400">Start:</span> <strong>{ipdsMilestone.actual_start_date || ipdsMilestone.start_date || "—"}</strong></div>
                    <div><span className="text-slate-400">Expected:</span> <strong>{ipdsMilestone.due_date}</strong></div>
                    <div><span className="text-slate-400">Completed:</span> <strong>{ipdsMilestone.completed_date || "—"}</strong></div>
                  </div>
                </div>
              )}

              {designCards.length > 0 &&
                renderDeliverableGrid(
                  "Design Department Deliverables",
                  designDept?.handover_acknowledged_at
                    ? `Design acknowledged handover on ${new Date(designDept.handover_acknowledged_at).toLocaleString()}.`
                    : "Detailed engineering deliverables following IPDS. Missing Sales inputs can be flagged directly from any card.",
                  designCards,
                  "text-[#7C3AED]",
                  isDeptAdmin && designDept && user?.department_id === designDept.department_id ? (
                    <button
                      type="button"
                      onClick={() => {
                        setAddCardForm({ title: "", description: "", source_document_id: "" });
                        setAddCardDeptId(designDept.department_id);
                      }}
                      className="btn-secondary text-xs"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add Document Card
                    </button>
                  ) : undefined
                )}

              {devCards.length > 0 &&
                renderDeliverableGrid(
                  "Development Department Deliverables",
                  "Program Backups, HMI/SCADA Backups (.zip, .rar, TIA Portal, etc.), External OneDrive/SharePoint Links, and custom engineering deliverables.",
                  devCards,
                  "text-[#0891B2]",
                  isDeptAdmin && devDept && user?.department_id === devDept.department_id ? (
                    <button
                      type="button"
                      onClick={() => {
                        setAddCardForm({ title: "", description: "", source_document_id: "" });
                        setAddCardDeptId(devDept.department_id);
                      }}
                      className="btn-secondary text-xs"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add Document Card
                    </button>
                  ) : undefined
                )}

              {valCards.length > 0 &&
                renderDeliverableGrid(
                  "Validation Department Deliverables",
                  "DQ, IQ, OQ qualification documents, Site File references, PowerPoint presentations, and test reports.",
                  valCards,
                  "text-[#16A34A]",
                  isDeptAdmin && valDept && user?.department_id === valDept.department_id ? (
                    <button
                      type="button"
                      onClick={() => {
                        setAddCardForm({ title: "", description: "", source_document_id: "" });
                        setAddCardDeptId(valDept.department_id);
                      }}
                      className="btn-secondary text-xs"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add Document Card
                    </button>
                  ) : undefined
                )}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <select
              value={selectedDeptFilter}
              onChange={(e) => setSelectedDeptFilter(e.target.value)}
              className="input-field sm:w-60"
            >
              <option value="">All Accessible Departments</option>
              {project.departments
                .filter((d) => d.is_involved)
                .map((d) => (
                  <option key={d.department_id} value={d.department_id}>
                    {d.name}
                  </option>
                ))}
            </select>
            {user?.department_id && project.departments.some((d) => d.department_id === user.department_id && d.is_involved) && (
              <button
                onClick={() => {
                  setDocForm({
                    document_number: "",
                    title: "",
                    category: myDocCategories[0],
                    description: "",
                    revision_number: "A",
                    change_description: "",
                    is_confidential: false,
                    shared_with_all_project_depts: true,
                  });
                  setDocFile(null);
                  setDocOpen(true);
                }}
                className="btn-primary text-xs"
              >
                <Upload className="h-3.5 w-3.5" /> Upload to {user.department_name}
              </button>
            )}
          </div>

          <div className="card overflow-hidden">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 uppercase font-semibold text-slate-500">
                <tr>
                  <th className="px-4 py-3 text-left">Doc No. & Title</th>
                  <th className="px-4 py-3 text-left">Department & Category</th>
                  <th className="px-4 py-3 text-left">Rev</th>
                  <th className="px-4 py-3 text-left">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 bg-white">
                {documents
                  .filter((d) => !selectedDeptFilter || String(d.department_id) === selectedDeptFilter)
                  .map((d) => (
                    <tr key={d.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1.5">
                          <FileText className="h-3.5 w-3.5 text-navy-700" />
                          <span className="font-mono font-bold text-navy-800">{d.document_number}</span>
                          {d.is_confidential && (
                            <span className="inline-flex items-center gap-0.5 rounded bg-rose-50 px-1.5 py-0.5 text-[10px] font-bold text-rose-700">
                              <Lock className="h-2.5 w-2.5" /> Confidential
                            </span>
                          )}
                        </div>
                        <Link to={`/documents/${d.id}`} className="font-semibold text-slate-900 hover:text-navy-700">
                          {d.title}
                        </Link>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-semibold">{d.department_name}</div>
                        <div className="text-slate-500">{d.category}</div>
                      </td>
                      <td className="px-4 py-3 font-mono font-bold">
                        {d.current_revision_number ? `Rev ${d.current_revision_number}` : "Empty"}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge value={d.status} />
                      </td>
                      <td className="px-4 py-3 text-right space-x-2">
                        {d.current_revision_id && (
                          <button
                            onClick={() =>
                              downloadProtectedFile(
                                `/documents/${d.id}/revisions/${d.current_revision_id}/download`,
                                `${d.document_number}_Rev${d.current_revision_number}`
                              ).catch((err) => setError(err.message))
                            }
                            className="rounded border border-slate-200 px-2 py-1 font-medium text-slate-700 hover:bg-slate-100"
                          >
                            Download
                          </button>
                        )}
                        <Link to={`/documents/${d.id}`} className="rounded border border-navy-200 bg-navy-50 px-2 py-1 font-semibold text-navy-800">
                          Revisions & Review
                        </Link>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
        );
      })()}

      {/* TAB 6: COMMUNICATION & CUSTOMER INPUTS */}
      {tab === "communication" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="card p-5 flex flex-col justify-between">
            <div>
              <h2 className="text-base font-bold text-slate-900 mb-3 flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-navy-700" /> Cross-Department Communication
              </h2>
              <div className="space-y-2.5 max-h-80 overflow-y-auto">
                {comments.length === 0 ? (
                  <p className="text-xs text-slate-500">No project messages yet.</p>
                ) : (
                  comments.map((c) => (
                    <div key={c.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                      <div className="flex justify-between">
                        <span className="font-bold text-slate-900">
                          {c.author_name} ({c.department_name || c.author_role})
                        </span>
                        <span className="text-[11px] text-slate-400">{new Date(c.created_at).toLocaleString()}</span>
                      </div>
                      <p className="mt-1 text-slate-700">{c.body}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
            <form onSubmit={handlePostComment} className="mt-4 flex gap-2 border-t border-slate-200 pt-3">
              <input
                type="text"
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
                placeholder="Post project update to involved departments..."
                className="input-field"
              />
              <button type="submit" className="btn-primary whitespace-nowrap">
                Send
              </button>
            </form>
          </div>

          <div className="card p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-slate-900">Customer Inputs & Clarifications</h2>
              <Link to="/customer-inputs" className="text-xs font-semibold text-navy-700 hover:underline">
                Manage Inputs
              </Link>
            </div>
            {customerInputs.length === 0 ? (
              <p className="text-xs text-slate-500">No customer input requests on this project.</p>
            ) : (
              <div className="space-y-3 text-xs">
                {customerInputs.map((ci) => (
                  <div key={ci.id} className="rounded-lg border border-slate-200 p-3">
                    <div className="flex justify-between mb-1">
                      <span className="font-semibold text-navy-700">{ci.department_name}</span>
                      <StatusBadge value={ci.status} />
                    </div>
                    <p className="text-slate-800">{ci.description}</p>
                    <div className="mt-1 text-[11px] text-slate-400">
                      Client: {ci.client_name} • Required by {ci.required_by_date}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 7: MILESTONES */}
      {tab === "milestones" && (
        <div className="space-y-4">
          <div className="flex justify-between items-center">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Milestone className="h-4 w-4 text-navy-700" /> Project & Department Milestones
            </h2>
            {isDeptAdmin && (
              <button
                onClick={() => {
                  setMsForm({
                    department_id: String(user?.department_id || project.creator_department_id),
                    title: "",
                    description: "",
                    due_date: project.expected_completion_date,
                  });
                  setMsOpen(true);
                }}
                className="btn-primary text-xs"
              >
                <Plus className="h-3.5 w-3.5" /> Add Milestone
              </button>
            )}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {milestones.map((m) => (
              <div key={m.id} className="card p-4 flex items-center justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-bold text-navy-700">{m.department_name}</span>
                    {m.milestone_type === "IPDS" && (
                      <span className="rounded bg-teal-100 px-2 py-0.5 text-[10px] font-bold text-teal-800">
                        IPDS Handover
                      </span>
                    )}
                    <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${m.is_project_timeline ? "bg-blue-100 text-blue-800" : "bg-slate-100 text-slate-600"}`}>
                      {m.is_project_timeline ? "In Project Timeline" : "Dept-Private"}
                    </span>
                    <StatusBadge value={m.is_overdue ? "Overdue" : m.status} />
                  </div>
                  <div className="mt-1 font-bold text-slate-900">{m.title}</div>
                  {m.preceding_department && (
                    <div className="text-[11px] text-teal-700 font-medium">
                      Preceding Stage: {m.preceding_department} → Handover Target: {m.department_name}
                    </div>
                  )}
                  <div className="text-xs text-slate-500">
                    Due: {m.due_date} {m.completed_date ? `• Completed: ${m.completed_date}` : ""}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {isProjectCreator && m.milestone_type !== "IPDS" && (
                    <button
                      type="button"
                      onClick={async () => {
                        await apiRequest(
                          `/projects/${project.id}/milestones/${m.id}/promote-timeline?include=${!m.is_project_timeline}`,
                          { method: "POST" }
                        );
                        await loadAll();
                      }}
                      className="btn-secondary text-xs"
                    >
                      {m.is_project_timeline ? "Remove from Timeline" : "Include in Project Timeline"}
                    </button>
                  )}
                  {isDeptAdmin && m.status !== "Completed" && (
                    <button onClick={() => handleCompleteMilestone(m.id)} className="btn-secondary text-xs">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Complete
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 8: ACTIVITY HISTORY */}
      {tab === "history" && (
        <div className="card p-5">
          <h2 className="text-base font-bold text-slate-900 mb-4 flex items-center gap-2">
            <ScrollText className="h-4 w-4 text-navy-700" /> Project Audit & Activity History
          </h2>
          <div className="space-y-3">
            {history.map((h) => (
              <div key={h.id} className="border-l-2 border-navy-400 pl-3 text-xs">
                <div className="font-semibold text-slate-900">{h.details}</div>
                <div className="text-[11px] text-slate-400">
                  {h.actor_name} ({h.department_name || h.actor_role}) • {new Date(h.created_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Modals */}
      <Modal open={addDeptOpen} onClose={() => setAddDeptOpen(false)} title="Add Department to Project">
        <form onSubmit={handleAddDepartment} className="space-y-4">
          <select value={addDeptId} onChange={(e) => setAddDeptId(e.target.value)} className="input-field">
            {uninvolvedDepts.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.admin_name || "Admin"})
              </option>
            ))}
          </select>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAddDeptOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Grant Department Access</button>
          </div>
        </form>
      </Modal>

      <Modal open={assignMemberOpen} onClose={() => setAssignMemberOpen(false)} title={`Add ${user?.department_name || ""} Engineers to Project`}>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (batchEngineerIds.length === 0) {
              setError("Select at least one engineer.");
              return;
            }
            setError("");
            try {
              await apiRequest(`/projects/${project.id}/members/batch`, {
                method: "POST",
                body: JSON.stringify({
                  user_ids: batchEngineerIds,
                  project_role: assignRole || "Team Member",
                }),
              });
              setAssignMemberOpen(false);
              setBatchEngineerIds([]);
              setMsg("Engineers added to project.");
              await loadAll();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Failed to add engineers");
            }
          }}
          className="space-y-4 text-xs"
        >
          <div>
            <label className="label-text">Select Engineers from {user?.department_name || "Your Department"} (Multi-Select)</label>
            <div className="max-h-48 overflow-y-auto space-y-1.5 rounded-lg border border-slate-200 p-2.5 bg-slate-50">
              {directory
                .filter(
                  (u) =>
                    u.role === "employee" &&
                    u.department_id === user?.department_id &&
                    !project.members.some((pm) => pm.user_id === u.id)
                )
                .map((u) => {
                  const checked = batchEngineerIds.includes(u.id);
                  return (
                    <label key={u.id} className="flex items-center gap-2 rounded bg-white border border-slate-200 px-2.5 py-1.5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setBatchEngineerIds((prev) =>
                            checked ? prev.filter((id) => id !== u.id) : [...prev, u.id]
                          )
                        }
                      />
                      <span className="font-semibold text-slate-800">{u.full_name}</span>
                      <span className="text-slate-400">{u.job_title || "Engineer"}</span>
                    </label>
                  );
                })}
            </div>
          </div>
          <div>
            <label className="label-text">Project Role</label>
            <input type="text" required value={assignRole} onChange={(e) => setAssignRole(e.target.value)} className="input-field" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAssignMemberOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Add Selected Engineers</button>
          </div>
        </form>
      </Modal>

      <Modal open={tlOpen} onClose={() => setTlOpen(false)} title="Add Timeline Phase">
        <form onSubmit={handleCreateTimeline} className="space-y-3">
          <select value={tlForm.department_id} onChange={(e) => setTlForm({ ...tlForm, department_id: e.target.value })} className="input-field">
            {project.departments.filter((d) => d.is_involved).map((d) => (
              <option key={d.department_id} value={d.department_id}>{d.name}</option>
            ))}
          </select>
          <input type="text" required placeholder="Phase name (e.g., P&ID Preparation)" value={tlForm.phase_name} onChange={(e) => setTlForm({ ...tlForm, phase_name: e.target.value })} className="input-field" />
          <div className="grid grid-cols-2 gap-3">
            <input type="date" required value={tlForm.start_date} onChange={(e) => setTlForm({ ...tlForm, start_date: e.target.value })} className="input-field" />
            <input type="date" required value={tlForm.end_date} onChange={(e) => setTlForm({ ...tlForm, end_date: e.target.value })} className="input-field" />
          </div>
          <select value={tlForm.status} onChange={(e) => setTlForm({ ...tlForm, status: e.target.value })} className="input-field">
            <option value="Planned">Planned</option>
            <option value="In Progress">In Progress</option>
            <option value="Completed">Completed</option>
          </select>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setTlOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Phase</button>
          </div>
        </form>
      </Modal>

      <Modal open={msOpen} onClose={() => setMsOpen(false)} title="Create Milestone">
        <form onSubmit={handleCreateMilestone} className="space-y-3">
          <select value={msForm.department_id} onChange={(e) => setMsForm({ ...msForm, department_id: e.target.value })} className="input-field">
            {project.departments.filter((d) => d.is_involved).map((d) => (
              <option key={d.department_id} value={d.department_id}>{d.name}</option>
            ))}
          </select>
          <input type="text" required placeholder="Milestone title" value={msForm.title} onChange={(e) => setMsForm({ ...msForm, title: e.target.value })} className="input-field" />
          <input type="date" required value={msForm.due_date} onChange={(e) => setMsForm({ ...msForm, due_date: e.target.value })} className="input-field" />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setMsOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Milestone</button>
          </div>
        </form>
      </Modal>

      <Modal open={docOpen} onClose={() => setDocOpen(false)} title={`Upload Document to ${user?.department_name}`}>
        <form onSubmit={handleUploadDoc} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <input type="text" required placeholder="Doc No. (e.g., DSN-001-02)" value={docForm.document_number} onChange={(e) => setDocForm({ ...docForm, document_number: e.target.value })} className="input-field" />
            <select value={docForm.category} onChange={(e) => setDocForm({ ...docForm, category: e.target.value })} className="input-field">
              {myDocCategories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </div>
          <input type="text" required placeholder="Document Title" value={docForm.title} onChange={(e) => setDocForm({ ...docForm, title: e.target.value })} className="input-field" />
          <textarea rows={2} required minLength={3} placeholder="Mandatory Upload Comment (min 3 characters)..." value={docForm.change_description} onChange={(e) => setDocForm({ ...docForm, change_description: e.target.value })} className="input-field" />
          <input type="file" required onChange={(e) => setDocFile(e.target.files?.[0] || null)} className="input-field py-1.5" />
          <label className="flex items-center gap-2 text-xs">
            <input type="checkbox" checked={docForm.is_confidential} onChange={(e) => setDocForm({ ...docForm, is_confidential: e.target.checked })} />
            <span>Mark as Confidential (restrict to {user?.department_name} department)</span>
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setDocOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Upload Document</button>
          </div>
        </form>
      </Modal>

      <Modal open={handoverOpen} onClose={() => setHandoverOpen(false)} title="Complete Sales & Handover to Design">
        <form onSubmit={handleSalesHandover} className="space-y-3 text-xs">
          <p className="text-slate-600">
            All Sales deliverables must have an uploaded file &amp; completed/approved status, or be explicitly marked as Not Available. Recording this handover completes the Sales stage and notifies the Design Manager to acknowledge handover and initiate IPDS.
          </p>
          <div>
            <label className="label-text">Final Sales Handover Comment *</label>
            <textarea
              rows={3}
              required
              minLength={3}
              placeholder="Summarize Sales handover readiness, commercial clarifications, or Design notes..."
              value={handoverComment}
              onChange={(e) => setHandoverComment(e.target.value)}
              className="input-field"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setHandoverOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">
              <Send className="h-3.5 w-3.5" /> Confirm Sales Handover
            </button>
          </div>
        </form>
      </Modal>

      <DocumentCardModal
        doc={cardTarget?.doc || null}
        mode={cardTarget?.mode || null}
        salesDepartmentId={project.departments.find((d) => d.code === "SALES")?.department_id ?? null}
        members={project.members}
        tasks={tasks}
        isAdmin={isDeptAdmin}
        onClose={() => setCardTarget(null)}
        onSaved={loadAll}
      />

      {/* TAB 9: PROJECT SETTINGS (Project Creator Only) */}
      {tab === "settings" && isProjectCreator && (
        <div className="space-y-6">
          {/* 9A. Edit Project Metadata & Dates */}
          <form onSubmit={handleSaveProjectSettings} className="card p-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <Settings className="h-4 w-4 text-navy-700" /> Project Configuration &amp; Dates
                </h2>
                <p className="text-xs text-slate-500">
                  Changes update dashboards, timelines, Pending calculations, and reports immediately.
                </p>
              </div>
              <button type="submit" className="btn-primary text-xs">Save Project Settings</button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="label-text">Project Code</label>
                <input type="text" required value={settingsForm.project_code} onChange={(e) => setSettingsForm({ ...settingsForm, project_code: e.target.value })} className="input-field" />
              </div>
              <div className="sm:col-span-2">
                <label className="label-text">Project Name</label>
                <input type="text" required value={settingsForm.name} onChange={(e) => setSettingsForm({ ...settingsForm, name: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Customer / Client</label>
                <input type="text" required value={settingsForm.client_name} onChange={(e) => setSettingsForm({ ...settingsForm, client_name: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Category</label>
                <input type="text" value={settingsForm.category} onChange={(e) => setSettingsForm({ ...settingsForm, category: e.target.value })} className="input-field" />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="label-text">Priority</label>
                  <select value={settingsForm.priority} onChange={(e) => setSettingsForm({ ...settingsForm, priority: e.target.value })} className="input-field">
                    {["Low", "Medium", "High", "Critical"].map((p) => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <div>
                  <label className="label-text">Status</label>
                  <select value={settingsForm.status} onChange={(e) => setSettingsForm({ ...settingsForm, status: e.target.value })} className="input-field">
                    {["Active", "On Hold", "Delayed", "Completed", "Archived"].map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label className="label-text">Start Date</label>
                <input type="date" required value={settingsForm.start_date} onChange={(e) => setSettingsForm({ ...settingsForm, start_date: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Expected Completion</label>
                <input type="date" required value={settingsForm.expected_completion_date} onChange={(e) => setSettingsForm({ ...settingsForm, expected_completion_date: e.target.value })} className="input-field" />
              </div>
              <div>
                <label className="label-text">Timeline Notes</label>
                <input type="text" value={settingsForm.overall_timeline_notes} onChange={(e) => setSettingsForm({ ...settingsForm, overall_timeline_notes: e.target.value })} className="input-field" />
              </div>
              <div className="sm:col-span-3">
                <label className="label-text">Project Description</label>
                <textarea rows={2} value={settingsForm.description} onChange={(e) => setSettingsForm({ ...settingsForm, description: e.target.value })} className="input-field" />
              </div>
            </div>
          </form>

          {/* 9B. Department & Participation Management */}
          <div className="card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
              <div>
                <h2 className="text-base font-bold text-slate-900">Department Participation &amp; Access Management</h2>
                <p className="text-xs text-slate-500">
                  Add or remove departments, change department managers, and manage assigned engineers. Removing a department revokes access immediately while preserving history.
                </p>
              </div>
              <button
                onClick={() => {
                  setBatchEngineerIds([]);
                  setAssignMemberOpen(true);
                }}
                className="btn-secondary text-xs"
              >
                <UserPlus className="h-3.5 w-3.5" /> Add Engineer
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              {project.departments.map((d) => {
                const clr = getDepartmentColor(d.code);
                const deptAdmins = directory.filter((u) => u.role === "department_admin" && u.department_id === d.department_id);
                const deptMembers = project.members.filter((m) => m.department_id === d.department_id);
                return (
                  <div key={d.department_id} className="rounded-lg border border-slate-200 p-4 space-y-3 bg-white">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="h-3 w-3 rounded-full" style={{ backgroundColor: clr.hex }} />
                        <span className="font-bold text-sm" style={{ color: clr.hex }}>{d.name}</span>
                        <StatusBadge value={d.is_involved ? d.dept_status : "Not Assigned"} />
                      </div>
                      {d.is_involved ? (
                        <button
                          type="button"
                          onClick={() => handleRemoveDepartment(d.department_id, d.name)}
                          className="rounded border border-rose-200 bg-rose-50 px-2 py-1 font-semibold text-rose-700 hover:bg-rose-100"
                        >
                          Remove Dept
                        </button>
                      ) : (
                        <div className="flex items-center gap-1.5">
                          {user?.role === "super_admin" ? (
                            <button
                              type="button"
                              onClick={async () => {
                                await apiRequest(`/projects/${project.id}/departments`, {
                                  method: "POST",
                                  body: JSON.stringify({ department_id: d.department_id }),
                                });
                                await loadAll();
                              }}
                              className="rounded border border-navy-200 bg-navy-50 px-2 py-1 font-semibold text-navy-800 hover:bg-navy-100"
                            >
                              + Add Dept
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setInviteDeptId(String(d.department_id));
                                setInviteNotes("");
                                setInviteOpen(true);
                              }}
                              className="rounded border border-amber-200 bg-amber-50 px-2 py-1 font-semibold text-amber-800 hover:bg-amber-100"
                            >
                              Invite Dept
                            </button>
                          )}
                        </div>
                      )}
                    </div>

                    {d.is_involved && (
                      <>
                        <div>
                          <label className="label-text">Department Manager</label>
                          <select
                            value={d.dept_admin_id ? String(d.dept_admin_id) : ""}
                            onChange={(e) => e.target.value && handleUpdateDepartmentManager(d.department_id, Number(e.target.value))}
                            className="input-field"
                          >
                            <option value="">Select Manager...</option>
                            {deptAdmins.map((a) => (
                              <option key={a.id} value={a.id}>{a.full_name}</option>
                            ))}
                          </select>
                        </div>
                        <div className="space-y-1.5">
                          <div className="font-semibold text-slate-700">Assigned Members ({deptMembers.length})</div>
                          {deptMembers.length === 0 ? (
                            <p className="text-slate-400 italic">No members assigned yet.</p>
                          ) : (
                            deptMembers.map((m) => (
                              <div key={m.user_id} className="flex items-center justify-between rounded bg-slate-50 px-2.5 py-1.5">
                                <span>{m.full_name} <span className="text-slate-400">• {m.project_role}</span></span>
                                {d.department_id === user?.department_id && (
                                  <div className="flex items-center gap-2">
                                    <button
                                      type="button"
                                      onClick={() => {
                                        const candidates = directory.filter(
                                          (u) =>
                                            u.role === "employee" &&
                                            u.department_id === d.department_id &&
                                            u.id !== m.user_id &&
                                            !project.members.some((pm) => pm.user_id === u.id)
                                        );
                                        setReplaceTarget({
                                          user_id: m.user_id,
                                          full_name: m.full_name,
                                          department_id: d.department_id,
                                        });
                                        setReplaceNewUserId(candidates[0] ? String(candidates[0].id) : "");
                                        setReplaceReason("");
                                      }}
                                      className="text-navy-700 hover:underline font-semibold"
                                    >
                                      Replace
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => handleRemoveMember(m.user_id, m.full_name)}
                                      className="text-rose-600 hover:underline font-semibold"
                                    >
                                      Remove
                                    </button>
                                  </div>
                                )}
                              </div>
                            ))
                          )}
                        </div>
                      </>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Department Invitations */}
            {deptInvitations.length > 0 && (
              <div className="border-t border-slate-200 pt-4 space-y-2">
                <h3 className="text-sm font-bold text-slate-900">Department Participation Invitations ({deptInvitations.length})</h3>
                <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white text-xs">
                  {deptInvitations.map((inv) => (
                    <div key={inv.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                      <div>
                        <strong className="text-slate-900">{inv.department_name}</strong>{" "}
                        <StatusBadge value={inv.status} />
                        <span className="text-slate-500 ml-2">Invited by {inv.invited_by_name}</span>
                        {inv.notes && <span className="text-slate-600 ml-2">— {inv.notes}</span>}
                      </div>
                      <span className="text-[11px] text-slate-400">
                        {inv.reviewed_by_name ? `Reviewed by ${inv.reviewed_by_name}` : "Awaiting Dept Manager approval"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Assignment History */}
            <div className="border-t border-slate-200 pt-4 space-y-2">
              <h3 className="text-sm font-bold text-slate-900">Engineer Assignment History ({assignmentHistory.length})</h3>
              {assignmentHistory.length === 0 ? (
                <p className="text-xs text-slate-400 italic">No engineer assignment changes recorded yet.</p>
              ) : (
                <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white text-xs">
                  {assignmentHistory.map((ah) => (
                    <div key={ah.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                      <div>
                        <StatusBadge value={ah.action_type} />{" "}
                        <strong className="text-slate-900">{ah.engineer_name}</strong>
                        {ah.replaced_engineer_name && (
                          <span className="text-slate-600"> (replacing <strong>{ah.replaced_engineer_name}</strong>)</span>
                        )}
                        {ah.department_name && <span className="text-slate-500"> • {ah.department_name}</span>}
                        {ah.reason && <span className="text-slate-600"> — {ah.reason}</span>}
                      </div>
                      <span className="text-[11px] text-slate-400">
                        By {ah.changed_by_name} • {new Date(ah.created_at).toLocaleString()}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* 9C. Danger Zone — Delete Project */}
          <div className="card p-5 border-[#DC2626]/40 bg-[#DC2626]/5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h3 className="text-sm font-bold text-[#DC2626]">Delete Project</h3>
              <p className="text-xs text-slate-600">
                Soft-deletes the project from active views while preserving audit records and document revisions.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setDeleteConfirmName("");
                setDeleteReason("");
                setDeleteOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#DC2626] px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-700"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete Project
            </button>
          </div>
        </div>
      )}

      <Modal open={deleteOpen} onClose={() => setDeleteOpen(false)} title={`Confirm Project Deletion — ${project.project_code}`}>
        <form onSubmit={handleDeleteProject} className="space-y-3 text-xs">
          <div className="rounded-lg border border-[#DC2626]/30 bg-rose-50 p-3 text-rose-900">
            You are about to delete <strong>{project.name}</strong> ({project.project_code}). Historical records and audit logs will be preserved.
          </div>
          <div>
            <label className="label-text">Type exact project name to confirm: <strong>{project.name}</strong></label>
            <input
              type="text"
              required
              placeholder={project.name}
              value={deleteConfirmName}
              onChange={(e) => setDeleteConfirmName(e.target.value)}
              className="input-field"
            />
          </div>
          <div>
            <label className="label-text">Deletion Reason (recorded in Audit Log)</label>
            <textarea
              rows={2}
              placeholder="Optional reason..."
              value={deleteReason}
              onChange={(e) => setDeleteReason(e.target.value)}
              className="input-field"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setDeleteOpen(false)} className="btn-secondary">Cancel</button>
            <button
              type="submit"
              disabled={deleteConfirmName.trim() !== project.name.trim()}
              className="rounded-lg bg-[#DC2626] px-3.5 py-2 font-semibold text-white disabled:opacity-40"
            >
              Confirm Delete
            </button>
          </div>
        </form>
      </Modal>

      <DocumentPermissionModal
        doc={permTarget}
        departments={allDepts}
        directory={directory}
        onClose={() => setPermTarget(null)}
        onUpdated={loadAll}
      />

      <MilestoneWorkModal
        milestone={editMilestone}
        projectId={project.id}
        members={project.members}
        isAdmin={isDeptAdmin}
        onClose={() => setEditMilestone(null)}
        onSaved={loadAll}
      />

      {/* Create Task Modal (Level 1 Manager Only) */}
      <Modal
        open={createTaskOpen}
        onClose={() => setCreateTaskOpen(false)}
        title={`Create Task — ${project.project_code}`}
        maxWidth="max-w-xl"
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (taskForm.department_ids.length === 0) {
              setError("Select at least one participating department.");
              return;
            }
            setError("");
            try {
              await apiRequest("/tasks", {
                method: "POST",
                body: JSON.stringify({
                  project_id: project.id,
                  title: taskForm.title,
                  description: taskForm.description,
                  priority: taskForm.priority,
                  target_completion_date: taskForm.target_completion_date || null,
                  department_ids: taskForm.department_ids,
                }),
              });
              setCreateTaskOpen(false);
              setMsg("Cross-department task created.");
              await loadAll();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Failed to create task");
            }
          }}
          className="space-y-4 text-xs"
        >
          <div>
            <label className="label-text">Project (Locked)</label>
            <input
              type="text"
              disabled
              value={`${project.project_code} — ${project.name}`}
              className="input-field bg-slate-100"
            />
          </div>
          <div>
            <label className="label-text">Task Title *</label>
            <input
              type="text"
              required
              minLength={3}
              placeholder="e.g., Clarify valve actuation spec with Design & Validation"
              value={taskForm.title}
              onChange={(e) => setTaskForm({ ...taskForm, title: e.target.value })}
              className="input-field"
            />
          </div>
          <div>
            <label className="label-text">Description / Initial Comment *</label>
            <textarea
              rows={3}
              required
              minLength={3}
              placeholder="Explain what is needed from the participating departments..."
              value={taskForm.description}
              onChange={(e) => setTaskForm({ ...taskForm, description: e.target.value })}
              className="input-field"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="label-text">Priority</label>
              <select
                value={taskForm.priority}
                onChange={(e) => setTaskForm({ ...taskForm, priority: e.target.value })}
                className="input-field"
              >
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
                <option value="Critical">Critical</option>
              </select>
            </div>
            <div>
              <label className="label-text">Target Completion Date</label>
              <input
                type="date"
                value={taskForm.target_completion_date}
                onChange={(e) => setTaskForm({ ...taskForm, target_completion_date: e.target.value })}
                className="input-field"
              />
            </div>
          </div>
          <div>
            <label className="label-text">Participating Departments (from Project) *</label>
            <div className="grid grid-cols-2 gap-2 mt-1">
              {project.departments
                .filter((d) => d.is_involved)
                .map((d) => {
                  const checked = taskForm.department_ids.includes(d.department_id);
                  return (
                    <label
                      key={d.department_id}
                      className="flex items-center gap-2 rounded border border-slate-200 px-2.5 py-2 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setTaskForm((prev) => ({
                            ...prev,
                            department_ids: checked
                              ? prev.department_ids.filter((id) => id !== d.department_id)
                              : [...prev.department_ids, d.department_id],
                          }))
                        }
                      />
                      <span className="font-semibold text-slate-800">{d.name}</span>
                    </label>
                  );
                })}
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCreateTaskOpen(false)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary">
              Create Task
            </button>
          </div>
        </form>
      </Modal>

      <TaskDetailModal
        taskId={activeTaskId}
        projectMembers={project.members}
        directory={directory}
        onClose={() => setActiveTaskId(null)}
        onUpdated={loadAll}
      />

      {/* Replace Engineer Modal */}
      <Modal
        open={Boolean(replaceTarget)}
        onClose={() => setReplaceTarget(null)}
        title={`Replace Engineer — ${replaceTarget?.full_name || ""}`}
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!replaceTarget || !replaceNewUserId) return;
            setError("");
            try {
              await apiRequest(`/projects/${project.id}/members/replace`, {
                method: "POST",
                body: JSON.stringify({
                  old_user_id: replaceTarget.user_id,
                  new_user_id: Number(replaceNewUserId),
                  reason: replaceReason || null,
                }),
              });
              setReplaceTarget(null);
              setMsg("Engineer replaced. Historical records preserved.");
              await loadAll();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Failed to replace engineer");
            }
          }}
          className="space-y-4 text-xs"
        >
          <p className="text-slate-600">
            Replacing <strong>{replaceTarget?.full_name}</strong> revokes their active project access while preserving all their historical uploads, revisions, comments, and task discussions.
          </p>
          <div>
            <label className="label-text">Replacement Engineer *</label>
            <select
              required
              value={replaceNewUserId}
              onChange={(e) => setReplaceNewUserId(e.target.value)}
              className="input-field"
            >
              <option value="">Select replacement engineer...</option>
              {directory
                .filter(
                  (u) =>
                    u.role === "employee" &&
                    u.department_id === replaceTarget?.department_id &&
                    u.id !== replaceTarget?.user_id &&
                    !project.members.some((pm) => pm.user_id === u.id)
                )
                .map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} ({u.job_title || "Engineer"})
                  </option>
                ))}
            </select>
          </div>
          <div>
            <label className="label-text">Reason for Replacement (optional)</label>
            <input
              type="text"
              placeholder="e.g., Reallocated to another project"
              value={replaceReason}
              onChange={(e) => setReplaceReason(e.target.value)}
              className="input-field"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setReplaceTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Confirm Replacement</button>
          </div>
        </form>
      </Modal>

      {/* Add Additional Document Card Modal */}
      <Modal
        open={addCardDeptId !== null}
        onClose={() => setAddCardDeptId(null)}
        title="Add Additional Document Card"
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!addCardDeptId) return;
            setError("");
            try {
              await apiRequest("/documents/cards", {
                method: "POST",
                body: JSON.stringify({
                  project_id: project.id,
                  department_id: addCardDeptId,
                  title: addCardForm.title,
                  description: addCardForm.description || null,
                  source_document_id: addCardForm.source_document_id ? Number(addCardForm.source_document_id) : null,
                }),
              });
              setAddCardDeptId(null);
              setMsg("Additional document card created.");
              await loadAll();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Failed to create document card");
            }
          }}
          className="space-y-4 text-xs"
        >
          <div>
            <label className="label-text">Document Card Name *</label>
            <input
              type="text"
              required
              minLength={2}
              placeholder="e.g., Site File, Validation Report, SCADA Faceplate Backup"
              value={addCardForm.title}
              onChange={(e) => setAddCardForm({ ...addCardForm, title: e.target.value })}
              className="input-field"
            />
          </div>
          <div>
            <label className="label-text">Description (optional)</label>
            <textarea
              rows={2}
              value={addCardForm.description}
              onChange={(e) => setAddCardForm({ ...addCardForm, description: e.target.value })}
              className="input-field"
            />
          </div>
          <div>
            <label className="label-text">Source Design Document Reference (optional)</label>
            <select
              value={addCardForm.source_document_id}
              onChange={(e) => setAddCardForm({ ...addCardForm, source_document_id: e.target.value })}
              className="input-field"
            >
              <option value="">None</option>
              {documents
                .filter((doc) => doc.department_code === "DESIGN")
                .map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.document_number} — {doc.title}
                  </option>
                ))}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAddCardDeptId(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Card</button>
          </div>
        </form>
      </Modal>

      {/* Invite Department Modal */}
      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite Department to Project"
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!inviteDeptId) return;
            setError("");
            try {
              await apiRequest(`/projects/${project.id}/department-invitations`, {
                method: "POST",
                body: JSON.stringify({
                  department_id: Number(inviteDeptId),
                  notes: inviteNotes || null,
                }),
              });
              setInviteOpen(false);
              setMsg("Department invitation sent. Access will be granted after the invited Department Manager approves.");
              await loadAll();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Failed to send department invitation");
            }
          }}
          className="space-y-4 text-xs"
        >
          <p className="text-slate-600">
            Sending an invitation notifies the target Department Manager. They must explicitly approve the invitation before their department gains project access.
          </p>
          <div>
            <label className="label-text">Invitation Notes (optional)</label>
            <textarea
              rows={2}
              placeholder="Explain why this department is needed on the project..."
              value={inviteNotes}
              onChange={(e) => setInviteNotes(e.target.value)}
              className="input-field"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setInviteOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Send Invitation</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
