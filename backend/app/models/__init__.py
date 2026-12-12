from app.models.identity import Role, Department, DepartmentAdmin, User, UserPermission
from app.models.project import MilestoneAttachment, MilestoneHistory, Project, ProjectAssignmentHistory, ProjectDepartment, ProjectDepartmentInvitation, ProjectMember, ProjectTimeline, ProjectMilestone
from app.models.task import Activity, ActivityAssignment, ActivityAttachment, ActivityHistory, DeadlineChangeRequest
from app.models.document import Document, DocumentExternalLink, DocumentRevision, DocumentPermission, DocumentReview, DocumentStatusHistory, Comment
from app.models.engineering import ChangeRequest, ChangeRequestHistory, TimeEntry, CustomerInput, ProjectEngineeringChange
from app.models.system import Notification, ActivityLog, SystemSetting
from app.models.project_task import (
    ProjectTask,
    TaskAttachment,
    TaskComment,
    TaskDepartmentParticipation,
    TaskEngineerAssignment,
    TaskStatusHistory,
    TaskSubmission,
)

__all__ = [
    "Role",
    "Department",
    "DepartmentAdmin",
    "User",
    "UserPermission",
    "Project",
    "ProjectAssignmentHistory",
    "ProjectDepartment",
    "ProjectDepartmentInvitation",
    "ProjectMember",
    "ProjectTimeline",
    "ProjectMilestone",
    "MilestoneHistory",
    "MilestoneAttachment",
    "Activity",
    "ActivityAssignment",
    "ActivityAttachment",
    "ActivityHistory",
    "DeadlineChangeRequest",
    "Document",
    "DocumentExternalLink",
    "DocumentRevision",
    "DocumentPermission",
    "DocumentReview",
    "DocumentStatusHistory",
    "Comment",
    "ChangeRequest",
    "ChangeRequestHistory",
    "TimeEntry",
    "CustomerInput",
    "ProjectEngineeringChange",
    "Notification",
    "ActivityLog",
    "SystemSetting",
    "ProjectTask",
    "TaskDepartmentParticipation",
    "TaskEngineerAssignment",
    "TaskComment",
    "TaskAttachment",
    "TaskSubmission",
    "TaskStatusHistory",
]
