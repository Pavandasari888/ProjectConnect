from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field


VALID_TASK_STATUSES = {
    "Open",
    "Pending Department Response",
    "In Progress",
    "Awaiting Department Submissions",
    "Under Review",
    "Changes Requested",
    "Closed",
    "On Hold",
    "Cancelled",
}

VALID_PARTICIPATION_STATUSES = {
    "Request Received",
    "Acknowledged",
    "In Progress",
    "Submitted",
    "Changes Requested",
}


class TaskCreateRequest(BaseModel):
    project_id: int
    title: str = Field(min_length=3, max_length=220)
    description: str = Field(min_length=3, max_length=4000)
    department_ids: List[int] = Field(min_length=1)
    priority: str = "Medium"
    target_completion_date: Optional[date] = None


class TaskAssignEngineersRequest(BaseModel):
    engineer_ids: List[int] = Field(default_factory=list)


class TaskCommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=3000)


class TaskSubmitRequest(BaseModel):
    comment: str = Field(min_length=3, max_length=3000)


class TaskRequestChangesRequest(BaseModel):
    department_id: int
    reason: str = Field(min_length=3, max_length=2000)


class TaskCloseRequest(BaseModel):
    closure_comment: str = Field(min_length=3, max_length=3000)


class TaskReassignCreatorRequest(BaseModel):
    new_creator_id: int
    reason: str = Field(min_length=3, max_length=1000)


class TaskStatusUpdateRequest(BaseModel):
    status: str  # On Hold | Cancelled | In Progress
    comment: Optional[str] = Field(default=None, max_length=1000)


class TaskEngineerOut(BaseModel):
    user_id: int
    full_name: str
    email: str


class TaskDepartmentParticipationOut(BaseModel):
    id: int
    department_id: int
    department_code: str
    department_name: str
    dept_manager_id: Optional[int] = None
    dept_manager_name: Optional[str] = None
    status: str
    acknowledged_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    submission_comment: Optional[str] = None
    changes_requested_reason: Optional[str] = None
    assigned_engineers: List[TaskEngineerOut] = Field(default_factory=list)


class TaskAttachmentOut(BaseModel):
    id: int
    file_name: str
    file_size: int
    mime_type: str
    department_name: Optional[str] = None
    uploaded_by_name: str
    notes: Optional[str] = None
    created_at: datetime


class TaskCommentOut(BaseModel):
    id: int
    author_id: int
    author_name: str
    department_name: Optional[str] = None
    body: str
    comment_type: str
    attachments: List[TaskAttachmentOut] = Field(default_factory=list)
    created_at: datetime


class TaskSubmissionOut(BaseModel):
    id: int
    department_id: int
    department_name: str
    submitted_by_name: str
    comment: str
    status_snapshot: str
    is_latest: bool
    created_at: datetime


class TaskStatusHistoryOut(BaseModel):
    id: int
    department_name: Optional[str] = None
    changed_by_name: str
    previous_status: Optional[str] = None
    new_status: str
    comment: Optional[str] = None
    created_at: datetime


class TaskOut(BaseModel):
    id: int
    task_code: str
    project_id: int
    project_code: str
    project_name: str
    created_by_id: int
    created_by_name: str
    original_creator_id: int
    original_creator_name: str
    title: str
    description: str
    status: str
    priority: str
    target_completion_date: Optional[date] = None
    closed_by_name: Optional[str] = None
    closed_at: Optional[datetime] = None
    closure_comment: Optional[str] = None
    source_client_input_id: Optional[int] = None
    latest_comment: Optional[str] = None
    participations: List[TaskDepartmentParticipationOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TaskDetailOut(TaskOut):
    comments: List[TaskCommentOut] = Field(default_factory=list)
    attachments: List[TaskAttachmentOut] = Field(default_factory=list)
    submissions: List[TaskSubmissionOut] = Field(default_factory=list)
    history: List[TaskStatusHistoryOut] = Field(default_factory=list)
