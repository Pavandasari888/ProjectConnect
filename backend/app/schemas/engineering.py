from datetime import date, datetime, time
from typing import List, Optional
from pydantic import BaseModel, Field


ECR_VALID_STATUSES = {
    "Change Requested",
    "Impact Assessment",
    "Under Review",
    "Approved",
    "Rejected",
    "Implementation",
    "Verification",
    "Closed",
}

CUSTOMER_INPUT_STATUSES = {
    "Requested",
    "Awaiting Response",
    "Received",
    "Overdue",
    "Closed",
}


class ChangeRequestHistoryOut(BaseModel):
    id: int
    changed_by_name: str
    previous_status: Optional[str] = None
    new_status: str
    notes: Optional[str] = None
    supporting_file_name: Optional[str] = None
    created_at: datetime


class ChangeRequestOut(BaseModel):
    id: int
    ecr_code: str
    project_id: int
    project_code: str
    project_name: str
    title: str
    description: str
    reason: str
    requested_by_id: int
    requested_by_name: str
    requesting_department_name: Optional[str] = None
    responsible_department_id: int
    responsible_department_name: str
    assigned_admin_id: Optional[int] = None
    assigned_admin_name: Optional[str] = None
    priority: str
    date_raised: date
    target_completion_date: Optional[date] = None
    status: str
    impact_assessment: Optional[str] = None
    affected_deliverables: Optional[str] = None
    implementation_details: Optional[str] = None
    related_document_ids: Optional[str] = None
    history: List[ChangeRequestHistoryOut] = Field(default_factory=list)


class ChangeRequestCreateRequest(BaseModel):
    ecr_code: Optional[str] = None
    project_id: int
    title: str = Field(min_length=3, max_length=220)
    description: str = Field(min_length=3)
    reason: str = Field(min_length=2)
    responsible_department_id: int
    assigned_admin_id: Optional[int] = None
    priority: str = "Medium"
    target_completion_date: Optional[date] = None
    impact_assessment: Optional[str] = None
    affected_deliverables: Optional[str] = None
    related_document_ids: Optional[str] = None


class ChangeRequestTransitionRequest(BaseModel):
    new_status: str
    notes: Optional[str] = None
    responsible_department_id: Optional[int] = None
    assigned_admin_id: Optional[int] = None
    target_completion_date: Optional[date] = None
    impact_assessment: Optional[str] = None
    affected_deliverables: Optional[str] = None
    implementation_details: Optional[str] = None


class TimeEntryCreateRequest(BaseModel):
    project_id: int
    activity_id: Optional[int] = None
    document_id: Optional[int] = None
    work_date: date
    start_time: time
    end_time: time
    break_minutes: int = Field(default=0, ge=0, le=240)
    description: str = Field(min_length=3, max_length=1000)


class TimeEntryOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    project_id: int
    project_code: str
    project_name: str
    activity_id: Optional[int] = None
    document_id: Optional[int] = None
    activity_title: str
    work_date: date
    start_time: time
    end_time: time
    break_minutes: int
    total_hours: float
    description: str
    created_at: datetime


class CustomerInputCreateRequest(BaseModel):
    project_id: int
    department_id: Optional[int] = None
    title: Optional[str] = Field(default=None, max_length=220)
    description: str = Field(min_length=3)
    client_contact_name: Optional[str] = None
    required_by_date: date
    follow_up_remarks: Optional[str] = None


class CustomerInputStatusRequest(BaseModel):
    status: str
    follow_up_remarks: Optional[str] = None


class CustomerInputConvertToTaskRequest(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    description: str = Field(min_length=3, max_length=4000)
    department_ids: List[int] = Field(min_length=1)
    priority: str = "Medium"
    target_completion_date: Optional[date] = None


class CustomerInputOut(BaseModel):
    id: int
    project_id: int
    project_code: str
    project_name: str
    department_id: int
    department_name: str
    title: Optional[str] = None
    description: str
    requested_by_id: int
    requested_by_name: str
    client_contact_name: str
    requested_date: date
    required_by_date: date
    status: str
    follow_up_remarks: Optional[str] = None
    response_text: Optional[str] = None
    response_file_name: Optional[str] = None
    converted_task_id: Optional[int] = None
    converted_task_code: Optional[str] = None
    converted_task_title: Optional[str] = None
    converted_task_status: Optional[str] = None
    converted_task_departments: List[str] = Field(default_factory=list)


class EngineeringChangeDeptCountOut(BaseModel):
    department_id: int
    department_code: str
    department_name: str
    change_count: int


class EngineeringChangeRecordOut(BaseModel):
    id: int
    project_id: int
    project_code: str
    project_name: str
    department_id: int
    department_code: str
    department_name: str
    document_id: Optional[int] = None
    document_name: str
    can_access_document: bool = False
    revision_id: Optional[int] = None
    revision_number: Optional[str] = None
    change_type: str
    comment: str
    changed_by_id: int
    changed_by_name: str
    task_id: Optional[int] = None
    task_code: Optional[str] = None
    task_title: Optional[str] = None
    task_status: Optional[str] = None
    task_departments: List[str] = Field(default_factory=list)
    created_at: datetime


class EngineeringChangeRegisterOut(BaseModel):
    department_counts: List[EngineeringChangeDeptCountOut]
    records: List[EngineeringChangeRecordOut]
