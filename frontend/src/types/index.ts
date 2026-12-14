export type UserRole = "super_admin" | "department_admin" | "employee";
export type DepartmentCode = "SALES" | "DESIGN" | "DEV" | "VAL";

export interface UserPermissions {
  can_view_all_projects: boolean;
  can_view_confidential_docs: boolean;
  can_access_ecm: boolean;
  can_view_all_manhours: boolean;
  can_view_all_reports: boolean;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  role_level?: number;
  department_id: number | null;
  department_code: DepartmentCode | null;
  department_name: string | null;
  job_title: string | null;
  phone: string | null;
  is_active: boolean;
  theme_preference?: "light" | "dark" | "system";
  last_login_at: string | null;
  created_at: string;
  permissions: UserPermissions;
}

export interface Department {
  id: number;
  code: DepartmentCode;
  name: string;
  description: string | null;
  is_active: boolean;
  admin_id: number | null;
  admin_name: string | null;
  member_count: number;
  open_activities: number;
  completed_activities: number;
  progress_percent: number;
}

export interface ProjectDepartmentOverview {
  department_id: number;
  code: DepartmentCode;
  name: string;
  is_involved: boolean;
  dept_admin_id: number | null;
  dept_admin_name: string | null;
  dept_status: string;
  start_date: string | null;
  end_date: string | null;
  assigned_employees: { user_id: number; full_name: string; job_title: string | null; project_role: string }[];
  activity_count: number;
  completed_activities: number;
  milestone_count: number;
  document_count: number;
  progress_percent: number;
  completed_at: string | null;
  handover_notes: string | null;
  handover_acknowledged_at: string | null;
}

export interface ProjectMember {
  id: number;
  user_id: number;
  full_name: string;
  email: string;
  role: string;
  department_id: number | null;
  department_code: string | null;
  department_name: string | null;
  project_role: string;
  can_upload_docs: boolean;
  can_view_confidential: boolean;
}

export interface ProjectTimeline {
  id: number;
  project_id: number;
  department_id: number;
  department_code: string;
  department_name: string;
  phase_name: string;
  start_date: string;
  end_date: string;
  planned_days: number;
  status: string;
  created_by_name: string;
}

export interface MilestoneHistoryItem {
  id: number;
  previous_status: string | null;
  new_status: string;
  previous_progress: number | null;
  new_progress: number | null;
  previous_expected_date: string | null;
  new_expected_date: string | null;
  comment: string | null;
  changed_by_name: string;
  created_at: string;
}

export interface MilestoneAttachmentItem {
  id: number;
  file_name: string;
  file_size: number;
  notes: string | null;
  uploaded_by_name: string;
  created_at: string;
}

export interface ProjectMilestone {
  id: number;
  project_id: number;
  department_id: number;
  department_code: string;
  department_name: string;
  title: string;
  milestone_type: string;
  is_project_timeline?: boolean;
  preceding_department: string | null;
  description: string | null;
  start_date: string | null;
  actual_start_date: string | null;
  due_date: string;
  completed_date: string | null;
  completed_at: string | null;
  status: string;
  timeline_state: string;
  progress_percent: number;
  weight: number;
  priority: string;
  assigned_engineer_id: number | null;
  assigned_engineer_name: string | null;
  responsible_manager_id: number | null;
  responsible_manager_name: string | null;
  current_work_description: string | null;
  latest_progress_update: string | null;
  dependencies: string | null;
  blocker_description: string | null;
  pending_inputs: string | null;
  last_updated_by_name: string | null;
  updated_at: string | null;
  is_overdue: boolean;
  attachments?: MilestoneAttachmentItem[];
  history?: MilestoneHistoryItem[];
}

export interface Project {
  id: number;
  project_code: string;
  name: string;
  client_name: string;
  description: string | null;
  category: string;
  created_by_id: number;
  created_by_name: string;
  creator_department_id: number;
  creator_department_name: string;
  created_at: string;
  start_date: string;
  expected_completion_date: string;
  priority: string;
  status: string;
  completion_percentage: number;
  overall_timeline_notes: string | null;
  departments: ProjectDepartmentOverview[];
  involved_department_codes: string[];
  members: ProjectMember[];
  total_activities: number;
  overdue_activities: number;
  pending_inputs: number;
  next_milestone: ProjectMilestone | null;
}

export interface ActivityHistoryItem {
  id: number;
  field_name: string;
  old_value: string | null;
  new_value: string | null;
  comment: string | null;
  changed_by_name: string;
  created_at: string;
}

export interface ActivityAttachmentItem {
  id: number;
  file_name: string;
  file_size: number;
  notes: string | null;
  uploaded_by_name: string;
  created_at: string;
}

export interface ActivityItem {
  id: number;
  project_id: number;
  project_code: string;
  project_name: string;
  department_id: number;
  department_code: string;
  department_name: string;
  parent_activity_id: number | null;
  depends_on_activity_id: number | null;
  title: string;
  description: string | null;
  priority: string;
  status: "Not Started" | "In Progress" | "Under Review" | "On Hold" | "Completed";
  weight: number;
  planned_hours: number;
  actual_hours: number;
  progress_percent: number;
  start_date: string | null;
  due_date: string;
  is_overdue: boolean;
  completion_notes: string | null;
  assignees: { id: number; full_name: string; email: string }[];
  attachments: ActivityAttachmentItem[];
  created_at: string;
}

export interface DeadlineChangeItem {
  id: number;
  project_id: number;
  activity_id: number | null;
  document_id?: number | null;
  activity_title: string;
  requested_by_id: number;
  requested_by_name: string;
  current_due_date: string;
  requested_due_date: string;
  reason: string;
  status: string;
  reviewed_by_name: string | null;
  review_notes: string | null;
  created_at: string;
}

export interface DocumentRevision {
  id: number;
  document_id: number;
  revision_number: string;
  file_name: string;
  file_size: number;
  mime_type: string;
  checksum_sha256: string;
  uploaded_by_id: number;
  uploaded_by_name: string;
  change_description: string;
  related_change_request_id: number | null;
  sub_category?: string | null;
  approval_status: string;
  created_at: string;
}

export interface DocumentReview {
  id: number;
  document_id: number;
  revision_id: number;
  revision_number: string;
  reviewer_id: number;
  reviewer_name: string;
  decision: string;
  remarks: string | null;
  previous_status: string;
  new_status: string;
  reviewed_at: string;
}

export interface DocumentPermissionItem {
  id: number;
  department_id: number | null;
  department_name: string | null;
  target_role_level?: number | null;
  user_id: number | null;
  user_name: string | null;
  can_view: boolean;
  can_download?: boolean;
  can_edit: boolean;
  access_level?: string;
  granted_by_name?: string | null;
}

export interface DocumentStatusHistoryItem {
  id: number;
  previous_status: string | null;
  new_status: string;
  previous_progress: number | null;
  new_progress: number | null;
  previous_expected_date: string | null;
  new_expected_date: string | null;
  comment: string | null;
  changed_by_name: string;
  created_at: string;
}

export interface DocumentItem {
  id: number;
  project_id: number;
  project_code: string;
  project_name: string;
  department_id: number;
  department_code: string;
  department_name: string;
  document_number: string;
  title: string;
  category: string;
  description: string | null;
  status: string;
  timeline_state?: string;
  is_placeholder_card: boolean;
  card_order: number;
  missing_input_reason: string | null;
  waiting_for_department_id: number | null;
  assigned_engineer_id: number | null;
  assigned_engineer_name: string | null;
  responsible_manager_id: number | null;
  responsible_manager_name: string | null;
  progress_percent: number;
  weight: number;
  priority: string;
  planned_start_date: string | null;
  expected_completion_date: string | null;
  actual_start_date: string | null;
  actual_completion_date: string | null;
  current_work_description: string | null;
  latest_progress_update: string | null;
  dependencies: string | null;
  blocker_description: string | null;
  last_updated_by_name: string | null;
  is_confidential: boolean;
  shared_with_all_project_depts: boolean;
  current_revision_id: number | null;
  current_revision_number: string | null;
  current_file_name: string | null;
  current_uploaded_by_name: string | null;
  current_uploaded_at: string | null;
  revision_count: number;
  latest_comment: string | null;
  created_by_id: number;
  created_by_name: string;
  updated_at: string;
  source_document_id?: number | null;
  source_document_title?: string | null;
  revisions?: DocumentRevision[];
  reviews?: DocumentReview[];
  permissions?: DocumentPermissionItem[];
  status_history?: DocumentStatusHistoryItem[];
  external_links?: DocumentExternalLinkItem[];
}

export interface DocumentExternalLinkItem {
  id: number;
  document_id: number;
  department_id: number;
  department_name: string;
  revision_id: number | null;
  title: string;
  url: string;
  description: string | null;
  submitted_by_id: number;
  submitted_by_name: string;
  created_at: string;
}

export interface ProjectDepartmentInvitationItem {
  id: number;
  project_id: number;
  project_code?: string;
  project_name?: string;
  client_name?: string;
  department_id: number;
  department_name: string;
  invited_by_name: string;
  status: "Pending" | "Approved" | "Rejected";
  notes: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export interface CommentItem {
  id: number;
  entity_type: string;
  entity_id: number;
  project_id: number;
  department_name: string | null;
  author_id: number;
  author_name: string;
  author_role: string;
  body: string;
  created_at: string;
}

export interface ChangeRequestHistoryItem {
  id: number;
  changed_by_name: string;
  previous_status: string | null;
  new_status: string;
  notes: string | null;
  supporting_file_name: string | null;
  created_at: string;
}

export interface ChangeRequestItem {
  id: number;
  ecr_code: string;
  project_id: number;
  project_code: string;
  project_name: string;
  title: string;
  description: string;
  reason: string;
  requested_by_id: number;
  requested_by_name: string;
  requesting_department_name: string | null;
  responsible_department_id: number;
  responsible_department_name: string;
  assigned_admin_id: number | null;
  assigned_admin_name: string | null;
  priority: string;
  date_raised: string;
  target_completion_date: string | null;
  status: string;
  impact_assessment: string | null;
  affected_deliverables: string | null;
  implementation_details: string | null;
  related_document_ids: string | null;
  history?: ChangeRequestHistoryItem[];
}

export interface TimeEntryItem {
  id: number;
  user_id: number;
  user_name: string;
  department_id: number | null;
  department_name: string | null;
  project_id: number;
  project_code: string;
  project_name: string;
  activity_id: number | null;
  document_id?: number | null;
  activity_title: string;
  work_date: string;
  start_time: string;
  end_time: string;
  break_minutes: number;
  total_hours: number;
  description: string;
  created_at: string;
}

export interface EngineeringChangeDeptCount {
  department_id: number;
  department_code: string;
  department_name: string;
  change_count: number;
}

export interface EngineeringChangeRecord {
  id: number;
  project_id: number;
  project_code: string;
  project_name: string;
  department_id: number;
  department_code: string;
  department_name: string;
  document_id: number | null;
  document_name: string;
  can_access_document: boolean;
  revision_id: number | null;
  revision_number: string | null;
  change_type: string;
  comment: string;
  changed_by_id: number;
  changed_by_name: string;
  task_id: number | null;
  task_code: string | null;
  task_title: string | null;
  task_status: string | null;
  task_departments: string[];
  created_at: string;
}

export interface EngineeringChangeRegisterOut {
  department_counts: EngineeringChangeDeptCount[];
  records: EngineeringChangeRecord[];
}

export interface CustomerInputItem {
  id: number;
  project_id: number;
  project_code: string;
  project_name: string;
  department_id: number;
  department_name: string;
  title: string | null;
  description: string;
  requested_by_id: number;
  requested_by_name: string;
  client_name: string;
  requested_date: string;
  required_by_date: string;
  status: string;
  follow_up_remarks: string | null;
  response_text: string | null;
  response_file_name: string | null;
  converted_task_id: number | null;
  converted_task_code: string | null;
  converted_task_title: string | null;
  converted_task_status: string | null;
  converted_task_departments: string[];
}

export interface NotificationItem {
  id: number;
  project_id: number | null;
  event_type: string;
  title: string;
  message: string;
  entity_type: string | null;
  entity_id: number | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface ActivityLogItem {
  id: number;
  project_id?: number | null;
  project_code: string | null;
  department_name?: string | null;
  actor_id?: number;
  actor_name: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: number | null;
  details: string;
  created_at: string;
}

export interface ProjectInvitationPreview {
  project_id: number;
  project_code: string;
  name: string;
  client_name: string;
  description: string | null;
  created_by_name: string;
  creator_department_name: string;
  created_at: string;
  start_date: string;
  expected_completion_date: string;
  assigned_departments: string[];
  already_participating: boolean;
  my_department_name: string;
  my_department_employees: { id: number; full_name: string; job_title: string | null }[];
}

export interface ProjectJourneyEvent {
  id: string;
  title: string;
  stage_type: "project" | "department" | "document" | "activity" | "milestone" | "handover";
  department_name: string | null;
  responsible_person: string;
  timestamp: string;
  status: "Completed" | "Active" | "Pending" | "Delayed" | "Handover";
  comment: string | null;
  link: string | null;
}

export interface ProjectJourneyOut {
  project_id: number;
  project_code: string;
  current_responsible_department: string;
  ipds_reached: boolean;
  ipds_timestamp: string | null;
  events: ProjectJourneyEvent[];
}

export const DOCUMENT_CARD_STATUS_OPTIONS = [
  "Not Started",
  "In Progress",
  "Pending Input",
  "Under Review",
  "Changes Required",
  "Submitted",
  "Approved",
  "Completed",
  "Delayed",
  "On Hold",
  "Not Available",
];

export interface DeliverableWorkItem {
  id: number;
  item_type: "document" | "milestone";
  document_number: string | null;
  title: string;
  department_id: number;
  department_code: string;
  department_name: string;
  responsible_person: string | null;
  responsible_manager: string | null;
  status: string;
  timeline_state: string;
  progress_percent: number;
  weight: number;
  priority: string;
  current_work_description: string | null;
  planned_start_date: string | null;
  actual_start_date: string | null;
  expected_completion_date: string | null;
  actual_completion_date: string | null;
  dependency: string | null;
  blocker: string | null;
  latest_update: string | null;
  last_updated_by: string | null;
  last_updated_at: string | null;
  is_confidential: boolean;
  link: string | null;
}

export interface DepartmentProgressSummary {
  department_id: number;
  code: string;
  name: string;
  is_involved: boolean;
  dept_manager: string | null;
  assigned_engineers: string[];
  total_deliverables: number;
  completed_deliverables: number;
  in_progress_deliverables: number;
  pending_deliverables: number;
  delayed_deliverables: number;
  progress_percent: number;
  current_stage: string;
  latest_update: string | null;
  deliverables: DeliverableWorkItem[];
}

export interface ProjectBriefingItem {
  title: string;
  department_name: string;
  responsible_person: string | null;
  status: string;
  timeline_state: string;
  expected_date: string | null;
  reason_or_note: string | null;
  link: string | null;
}

export interface ProjectBriefingOut {
  completed: ProjectBriefingItem[];
  in_progress: ProjectBriefingItem[];
  pending_and_blocked: ProjectBriefingItem[];
  upcoming: ProjectBriefingItem[];
}

export interface ProjectOverviewSummaryOut {
  project_id: number;
  project_code: string;
  name: string;
  client_name: string;
  creator_name: string;
  project_manager: string | null;
  start_date: string;
  expected_completion_date: string;
  current_stage: string;
  overall_progress_percent: number;
  overall_status: string;
  calculation_method: string;
  last_updated_at: string;
  involved_departments: string[];
  departments: DepartmentProgressSummary[];
  briefing: ProjectBriefingOut;
}

export const DEPARTMENT_DOC_CATEGORIES: Record<string, string[]> = {
  SALES: [
    "Quotations",
    "Customer Requirements",
    "Commercial Documents",
    "Purchase Orders",
    "Project Handover Documents",
  ],
  DESIGN: [
    "P&ID",
    "Technical Drawings",
    "Electrical Drawings",
    "Instrumentation Documents",
    "Technical Specifications",
  ],
  DEV: [
    "Development Documents",
    "Software Deliverables",
    "Configuration Documents",
    "Implementation Reports",
  ],
  VAL: [
    "Test Plans",
    "Test Cases",
    "Test Reports",
    "Validation Records",
    "Final Acceptance Reports",
  ],
};

export interface TaskEngineerItem {
  user_id: number;
  full_name: string;
  email: string;
}

export interface TaskDepartmentParticipation {
  id: number;
  department_id: number;
  department_code: string;
  department_name: string;
  dept_manager_id: number | null;
  dept_manager_name: string | null;
  status: string;
  acknowledged_at: string | null;
  submitted_at: string | null;
  submission_comment: string | null;
  changes_requested_reason: string | null;
  assigned_engineers: TaskEngineerItem[];
}

export interface TaskAttachmentItem {
  id: number;
  file_name: string;
  file_size: number;
  mime_type: string;
  department_name: string | null;
  uploaded_by_name: string;
  notes: string | null;
  created_at: string;
}

export interface TaskCommentItem {
  id: number;
  author_id: number;
  author_name: string;
  department_name: string | null;
  body: string;
  comment_type: string;
  attachments: TaskAttachmentItem[];
  created_at: string;
}

export interface TaskSubmissionItem {
  id: number;
  department_id: number;
  department_name: string;
  submitted_by_name: string;
  comment: string;
  status_snapshot: string;
  is_latest: boolean;
  created_at: string;
}

export interface TaskStatusHistoryItem {
  id: number;
  department_name: string | null;
  changed_by_name: string;
  previous_status: string | null;
  new_status: string;
  comment: string | null;
  created_at: string;
}

export interface ProjectTaskItem {
  id: number;
  task_code: string;
  project_id: number;
  project_code: string;
  project_name: string;
  title: string;
  description: string;
  priority: string;
  status: string;
  target_completion_date: string | null;
  created_by_id: number;
  created_by_name: string;
  original_creator_id: number;
  original_creator_name: string;
  closed_by_name: string | null;
  closed_at: string | null;
  closure_comment: string | null;
  source_client_input_id?: number | null;
  latest_comment: string | null;
  created_at: string;
  updated_at: string;
  participations: TaskDepartmentParticipation[];
}

export interface ProjectTaskDetail extends ProjectTaskItem {
  comments: TaskCommentItem[];
  attachments: TaskAttachmentItem[];
  submissions: TaskSubmissionItem[];
  history: TaskStatusHistoryItem[];
}
