from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field


VALID_REVIEW_DECISIONS = {"Approved", "Changes Required", "Rejected", "Revision Required"}
VALID_ACCESS_LEVELS = {"No Access", "View", "Download", "Edit", "Manage"}

VALID_CARD_STATUSES = {
    "Not Started",
    "In Progress",
    "Pending Input",
    "Pending",
    "Not Available",
    "Submitted",
    "Under Review",
    "Changes Required",
    "Approved",
    "Delayed",
    "On Hold",
    "Completed",
    # legacy compatibility
    "Draft",
    "Submitted for Review",
    "Revision Required",
    "Rejected",
}


class DocumentRevisionOut(BaseModel):
    id: int
    document_id: int
    revision_number: str
    file_name: str
    file_size: int
    mime_type: str
    checksum_sha256: str
    uploaded_by_id: int
    uploaded_by_name: str
    change_description: str
    related_change_request_id: Optional[int] = None
    sub_category: Optional[str] = None
    approval_status: str
    created_at: datetime


class DocumentReviewOut(BaseModel):
    id: int
    document_id: int
    revision_id: int
    revision_number: str
    reviewer_id: int
    reviewer_name: str
    decision: str
    remarks: Optional[str] = None
    previous_status: str
    new_status: str
    reviewed_at: datetime


class DocumentStatusHistoryOut(BaseModel):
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


class DocumentPermissionInput(BaseModel):
    department_id: Optional[int] = None
    target_role_level: Optional[int] = None  # 1 = Level 1 Managers, 2 = Level 2 Engineers, None = All in dept
    user_id: Optional[int] = None
    can_view: bool = True
    can_download: bool = True
    can_edit: bool = False
    access_level: Optional[str] = None


class DocumentPermissionOut(BaseModel):
    id: int
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    target_role_level: Optional[int] = None
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    can_view: bool
    can_download: bool = True
    can_edit: bool
    access_level: str = "View"
    granted_by_name: Optional[str] = None


class DocumentOut(BaseModel):
    id: int
    project_id: int
    project_code: str
    project_name: str
    department_id: int
    department_code: str
    department_name: str
    document_number: str
    title: str
    category: str
    description: Optional[str] = None
    status: str
    timeline_state: str = "Pending"
    is_placeholder_card: bool = False
    card_order: int = 0
    missing_input_reason: Optional[str] = None
    waiting_for_department_id: Optional[int] = None
    assigned_engineer_id: Optional[int] = None
    assigned_engineer_name: Optional[str] = None
    responsible_manager_id: Optional[int] = None
    responsible_manager_name: Optional[str] = None
    progress_percent: int = 0
    weight: float = 1.0
    priority: str = "Medium"
    planned_start_date: Optional[date] = None
    expected_completion_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    actual_completion_date: Optional[date] = None
    current_work_description: Optional[str] = None
    latest_progress_update: Optional[str] = None
    dependencies: Optional[str] = None
    blocker_description: Optional[str] = None
    last_updated_by_name: Optional[str] = None
    is_confidential: bool
    shared_with_all_project_depts: bool
    current_revision_id: Optional[int] = None
    current_revision_number: Optional[str] = None
    current_file_name: Optional[str] = None
    current_uploaded_by_name: Optional[str] = None
    current_uploaded_at: Optional[datetime] = None
    revision_count: int = 0
    latest_comment: Optional[str] = None
    created_by_id: int
    created_by_name: str
    updated_at: datetime
    source_document_id: Optional[int] = None
    source_document_title: Optional[str] = None
    revisions: List[DocumentRevisionOut] = Field(default_factory=list)
    reviews: List[DocumentReviewOut] = Field(default_factory=list)
    permissions: List[DocumentPermissionOut] = Field(default_factory=list)
    status_history: List[DocumentStatusHistoryOut] = Field(default_factory=list)
    external_links: List["DocumentExternalLinkOut"] = Field(default_factory=list)


class DocumentExternalLinkCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    url: str = Field(min_length=5, max_length=1000)
    description: Optional[str] = Field(default=None, max_length=2000)
    revision_id: Optional[int] = None


class DocumentExternalLinkOut(BaseModel):
    id: int
    document_id: int
    department_id: int
    department_name: str
    revision_id: Optional[int] = None
    title: str
    url: str
    description: Optional[str] = None
    submitted_by_id: int
    submitted_by_name: str
    created_at: datetime


class DocumentCardCreateRequest(BaseModel):
    project_id: int
    department_id: int
    title: str = Field(min_length=2, max_length=220)
    description: Optional[str] = Field(default=None, max_length=2000)
    source_document_id: Optional[int] = None


class DocumentUpdateCardRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    description: Optional[str] = None
    status: Optional[str] = None
    comment: Optional[str] = Field(default=None, max_length=2000)
    missing_input_reason: Optional[str] = None
    waiting_for_department_id: Optional[int] = None
    notify_department_id: Optional[int] = None
    assigned_engineer_id: Optional[int] = None
    responsible_manager_id: Optional[int] = None
    progress_percent: Optional[int] = Field(default=None, ge=0, le=100)
    weight: Optional[float] = Field(default=None, gt=0, le=100)
    priority: Optional[str] = None
    planned_start_date: Optional[date] = None
    expected_completion_date: Optional[date] = None
    actual_start_date: Optional[date] = None
    actual_completion_date: Optional[date] = None
    current_work_description: Optional[str] = None
    latest_progress_update: Optional[str] = None
    dependencies: Optional[str] = None
    blocker_description: Optional[str] = None


class DocumentReviewRequest(BaseModel):
    decision: str
    remarks: Optional[str] = Field(default=None, max_length=2000)
