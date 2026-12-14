from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field


VALID_PRIORITIES = {"Low", "Medium", "High", "Critical"}
VALID_PROJECT_STATUSES = {"Planning", "Active", "On Hold", "Delayed", "Completed", "Archived"}
VALID_ACTIVITY_STATUSES = {"Not Started", "In Progress", "Under Review", "On Hold", "Completed"}


class DepartmentAdminOut(BaseModel):
    id: int
    user_id: int
    full_name: str
    email: str
    is_primary: bool


class DepartmentOut(BaseModel):
    id: int
    code: str
    name: str
    description: Optional[str] = None
    is_active: bool
    admin_name: Optional[str] = None
    admin_id: Optional[int] = None
    member_count: int = 0
    open_activities: int = 0
    completed_activities: int = 0
    progress_percent: float = 0.0


class DepartmentAssignAdminRequest(BaseModel):
    user_id: int


class ProjectDepartmentInput(BaseModel):
    department_id: int
    dept_admin_id: Optional[int] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class ProjectMemberInput(BaseModel):
    user_id: int
    project_role: str = "Team Member"
    can_upload_docs: bool = True
    can_view_confidential: bool = False


class ProjectTimelineInput(BaseModel):
    department_id: int
    phase_name: str = Field(min_length=2, max_length=180)
    start_date: date
    end_date: date
    status: str = "Planned"


class ProjectMilestoneInput(BaseModel):
    department_id: int
    title: str = Field(min_length=2, max_length=180)
    description: Optional[str] = None
    due_date: date
    is_project_timeline: bool = False


class ProjectCreateRequest(BaseModel):
    project_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=3, max_length=200)
    client_name: str = Field(min_length=2, max_length=180)
    description: Optional[str] = None
    category: str = "Turnkey Automation"
    start_date: date
    expected_completion_date: date
    priority: str = "Medium"
    status: str = "Active"
    overall_timeline_notes: Optional[str] = None
    departments: List[ProjectDepartmentInput] = Field(default_factory=list)
    members: List[ProjectMemberInput] = Field(default_factory=list)
    timelines: List[ProjectTimelineInput] = Field(default_factory=list)
    milestones: List[ProjectMilestoneInput] = Field(default_factory=list)


class ProjectUpdateRequest(BaseModel):
    project_code: Optional[str] = Field(default=None, min_length=2, max_length=40)
    name: Optional[str] = Field(default=None, min_length=3, max_length=200)
    client_name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    start_date: Optional[date] = None
    expected_completion_date: Optional[date] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    overall_timeline_notes: Optional[str] = None


class ProjectDeleteRequest(BaseModel):
    confirm_project_name: str = Field(min_length=1)
    reason: Optional[str] = Field(default=None, max_length=1000)


class ProjectDepartmentUpdateRequest(BaseModel):
    dept_admin_id: Optional[int] = None
    dept_status: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class ProjectDepartmentOverviewOut(BaseModel):
    department_id: int
    code: str
    name: str
    is_involved: bool
    dept_admin_id: Optional[int] = None
    dept_admin_name: Optional[str] = None
    dept_status: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    assigned_employees: List[dict] = Field(default_factory=list)
    activity_count: int = 0
    completed_activities: int = 0
    milestone_count: int = 0
    document_count: int = 0
    progress_percent: float = 0.0
    completed_at: Optional[datetime] = None
    handover_notes: Optional[str] = None
    handover_acknowledged_at: Optional[datetime] = None


class ProjectMemberOut(BaseModel):
    id: int
    user_id: int
    full_name: str
    email: str
    role: str
    department_id: Optional[int] = None
    department_code: Optional[str] = None
    department_name: Optional[str] = None
    project_role: str
    can_upload_docs: bool
    can_view_confidential: bool


class ProjectTimelineOut(BaseModel):
    id: int
    project_id: int
    department_id: int
    department_code: str
    department_name: str
    phase_name: str
    start_date: date
    end_date: date
    planned_days: int
    status: str
    created_by_name: str


class MilestoneHistoryOut(BaseModel):
    id: int
    previous_status: Optional[str] = None
    new_status: str
    previous_progress: Optional[int] = None
    new_progress: Optional[int] = None
    previous_expected_date: Optional[date] = None
    new_expected_date: Optional[date] = None
    comment: Optional[str] = None
    changed_by_name: str
    created_at: datetime


class MilestoneAttachmentOut(BaseModel):
    id: int
    file_name: str
    file_size: int
    notes: Optional[str] = None
    uploaded_by_name: str
    created_at: datetime


class MilestoneUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=180)
    is_project_timeline: Optional[bool] = None
    status: Optional[str] = None
    progress_percent: Optional[int] = Field(default=None, ge=0, le=100)
    weight: Optional[float] = Field(default=None, gt=0, le=100)
    priority: Optional[str] = None
    assigned_engineer_id: Optional[int] = None
    responsible_manager_id: Optional[int] = None
    start_date: Optional[date] = None
    due_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    current_work_description: Optional[str] = None
    latest_progress_update: Optional[str] = None
    dependencies: Optional[str] = None
    blocker_description: Optional[str] = None
    pending_inputs: Optional[str] = None
    comment: Optional[str] = Field(default=None, max_length=2000)


class ProjectMilestoneOut(BaseModel):
    id: int
    project_id: int
    department_id: int
    department_code: str
    department_name: str
    title: str
    milestone_type: str = "STANDARD"
    is_project_timeline: bool = False
    preceding_department: Optional[str] = None
    description: Optional[str] = None
    start_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    due_date: date
    completed_date: Optional[date] = None
    completed_at: Optional[datetime] = None
    status: str
    timeline_state: str = "Pending"
    progress_percent: int = 0
    weight: float = 1.0
    priority: str = "Medium"
    assigned_engineer_id: Optional[int] = None
    assigned_engineer_name: Optional[str] = None
    responsible_manager_id: Optional[int] = None
    responsible_manager_name: Optional[str] = None
    current_work_description: Optional[str] = None
    latest_progress_update: Optional[str] = None
    dependencies: Optional[str] = None
    blocker_description: Optional[str] = None
    pending_inputs: Optional[str] = None
    last_updated_by_name: Optional[str] = None
    updated_at: Optional[datetime] = None
    is_overdue: bool
    attachments: List[MilestoneAttachmentOut] = Field(default_factory=list)
    history: List[MilestoneHistoryOut] = Field(default_factory=list)


class ProjectOut(BaseModel):
    id: int
    project_code: str
    name: str
    client_name: str
    description: Optional[str] = None
    category: str
    created_by_id: int
    created_by_name: str
    creator_department_id: int
    creator_department_name: str
    created_at: datetime
    start_date: date
    expected_completion_date: date
    priority: str
    status: str
    completion_percentage: float
    overall_timeline_notes: Optional[str] = None
    departments: List[ProjectDepartmentOverviewOut] = Field(default_factory=list)
    involved_department_codes: List[str] = Field(default_factory=list)
    members: List[ProjectMemberOut] = Field(default_factory=list)
    total_activities: int = 0
    overdue_activities: int = 0
    pending_inputs: int = 0
    next_milestone: Optional[ProjectMilestoneOut] = None


class ActivityCreateRequest(BaseModel):
    project_id: int
    department_id: int
    parent_activity_id: Optional[int] = None
    depends_on_activity_id: Optional[int] = None
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = None
    priority: str = "Medium"
    status: str = "Not Started"
    weight: float = Field(default=10.0, gt=0, le=100)
    planned_hours: float = Field(default=8.0, ge=0, le=2000)
    progress_percent: int = Field(default=0, ge=0, le=100)
    start_date: Optional[date] = None
    due_date: date
    assignee_ids: List[int] = Field(default_factory=list)


class ActivityUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    weight: Optional[float] = Field(default=None, gt=0, le=100)
    planned_hours: Optional[float] = Field(default=None, ge=0, le=2000)
    progress_percent: Optional[int] = Field(default=None, ge=0, le=100)
    start_date: Optional[date] = None
    due_date: Optional[date] = None
    depends_on_activity_id: Optional[int] = None
    assignee_ids: Optional[List[int]] = None
    completion_notes: Optional[str] = None
    change_comment: Optional[str] = None


class ActivityHistoryOut(BaseModel):
    id: int
    field_name: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    comment: Optional[str] = None
    changed_by_name: str
    created_at: datetime


class ActivityAttachmentOut(BaseModel):
    id: int
    file_name: str
    file_size: int
    notes: Optional[str] = None
    uploaded_by_name: str
    created_at: datetime


class ActivityOut(BaseModel):
    id: int
    project_id: int
    project_code: str
    project_name: str
    department_id: int
    department_code: str
    department_name: str
    parent_activity_id: Optional[int] = None
    depends_on_activity_id: Optional[int] = None
    title: str
    description: Optional[str] = None
    priority: str
    status: str
    weight: float
    planned_hours: float
    actual_hours: float = 0.0
    progress_percent: int
    start_date: Optional[date] = None
    due_date: date
    is_overdue: bool
    completion_notes: Optional[str] = None
    assignees: List[dict] = Field(default_factory=list)
    attachments: List[ActivityAttachmentOut] = Field(default_factory=list)
    created_at: datetime


class DeadlineChangeCreateRequest(BaseModel):
    activity_id: int
    requested_due_date: date
    reason: str = Field(min_length=3, max_length=1000)


class DeadlineChangeReviewRequest(BaseModel):
    status: str  # Approved | Rejected
    review_notes: Optional[str] = None


class DeadlineChangeOut(BaseModel):
    id: int
    project_id: int
    activity_id: int
    activity_title: str
    requested_by_id: int
    requested_by_name: str
    current_due_date: date
    requested_due_date: date
    reason: str
    status: str
    reviewed_by_name: Optional[str] = None
    review_notes: Optional[str] = None
    created_at: datetime


class CommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    department_id: Optional[int] = None


class CommentOut(BaseModel):
    id: int
    entity_type: str
    entity_id: int
    project_id: int
    department_name: Optional[str] = None
    author_id: int
    author_name: str
    author_role: str
    body: str
    created_at: datetime


class SalesHandoverRequest(BaseModel):
    handover_comment: str = Field(min_length=3, max_length=2000)


class ProjectParticipateRequest(BaseModel):
    employee_ids: List[int] = Field(default_factory=list)


class ProjectJourneyEventOut(BaseModel):
    id: str
    title: str
    stage_type: str  # project | department | document | activity | milestone | handover
    department_name: Optional[str] = None
    responsible_person: str
    timestamp: datetime
    status: str  # Completed | Active | Pending | Delayed | Handover
    comment: Optional[str] = None
    link: Optional[str] = None


class ProjectJourneyOut(BaseModel):
    project_id: int
    project_code: str
    current_responsible_department: str
    ipds_reached: bool
    ipds_timestamp: Optional[datetime] = None
    events: List[ProjectJourneyEventOut] = Field(default_factory=list)


class DeliverableWorkItemOut(BaseModel):
    id: int
    item_type: str  # document | milestone
    document_number: Optional[str] = None
    title: str
    department_id: int
    department_code: str
    department_name: str
    responsible_person: Optional[str] = None
    responsible_manager: Optional[str] = None
    status: str
    timeline_state: str
    progress_percent: int
    weight: float
    priority: str
    current_work_description: Optional[str] = None
    planned_start_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    expected_completion_date: Optional[date] = None
    actual_completion_date: Optional[date] = None
    dependency: Optional[str] = None
    blocker: Optional[str] = None
    latest_update: Optional[str] = None
    last_updated_by: Optional[str] = None
    last_updated_at: Optional[datetime] = None
    is_confidential: bool = False
    link: Optional[str] = None


class DepartmentProgressSummaryOut(BaseModel):
    department_id: int
    code: str
    name: str
    is_involved: bool
    dept_manager: Optional[str] = None
    assigned_engineers: List[str] = Field(default_factory=list)
    total_deliverables: int = 0
    completed_deliverables: int = 0
    in_progress_deliverables: int = 0
    pending_deliverables: int = 0
    delayed_deliverables: int = 0
    progress_percent: float = 0.0
    current_stage: str = "Not Started"
    latest_update: Optional[str] = None
    deliverables: List[DeliverableWorkItemOut] = Field(default_factory=list)


class ProjectBriefingItemOut(BaseModel):
    title: str
    department_name: str
    responsible_person: Optional[str] = None
    status: str
    timeline_state: str
    expected_date: Optional[date] = None
    reason_or_note: Optional[str] = None
    link: Optional[str] = None


class ProjectBriefingOut(BaseModel):
    completed: List[ProjectBriefingItemOut] = Field(default_factory=list)
    in_progress: List[ProjectBriefingItemOut] = Field(default_factory=list)
    pending_and_blocked: List[ProjectBriefingItemOut] = Field(default_factory=list)
    upcoming: List[ProjectBriefingItemOut] = Field(default_factory=list)


class ProjectOverviewSummaryOut(BaseModel):
    project_id: int
    project_code: str
    name: str
    client_name: str
    creator_name: str
    project_manager: Optional[str] = None
    start_date: date
    expected_completion_date: date
    current_stage: str
    overall_progress_percent: float
    overall_status: str
    calculation_method: str
    last_updated_at: datetime
    involved_departments: List[str] = Field(default_factory=list)
    departments: List[DepartmentProgressSummaryOut] = Field(default_factory=list)
    briefing: ProjectBriefingOut
