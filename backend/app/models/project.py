from datetime import date, datetime
from typing import Optional
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    client_name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(80), default="Turnkey Automation", nullable=False)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    creator_department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_completion_date: Mapped[date] = mapped_column(Date, nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="Medium", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="Active", nullable=False, index=True)
    completion_percentage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    overall_timeline_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    deletion_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_by = relationship("User", foreign_keys=[created_by_id])
    creator_department = relationship("Department", foreign_keys=[creator_department_id])
    departments = relationship("ProjectDepartment", back_populates="project", cascade="all, delete-orphan")
    members = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")
    timelines = relationship("ProjectTimeline", back_populates="project", cascade="all, delete-orphan")
    milestones = relationship("ProjectMilestone", back_populates="project", cascade="all, delete-orphan")
    activities = relationship("Activity", back_populates="project", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="project", cascade="all, delete-orphan")


class ProjectDepartment(Base, TimestampMixin):
    __tablename__ = "project_departments"
    __table_args__ = (UniqueConstraint("project_id", "department_id", name="uq_project_department"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True)
    dept_admin_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    dept_status: Mapped[str] = mapped_column(String(40), default="Active", nullable=False)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    added_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    handover_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handover_acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    handover_acknowledged_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)

    project = relationship("Project", back_populates="departments")
    department = relationship("Department", back_populates="project_departments")
    dept_admin = relationship("User", foreign_keys=[dept_admin_id])


class ProjectMember(Base, TimestampMixin):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_role: Mapped[str] = mapped_column(String(80), default="Team Member", nullable=False)
    can_upload_docs: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_view_confidential: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assigned_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)

    project = relationship("Project", back_populates="members")
    user = relationship("User", foreign_keys=[user_id], back_populates="project_memberships")


class ProjectAssignmentHistory(Base, TimestampMixin):
    """Audit trail for adding, removing, or replacing engineers on ongoing projects."""
    __tablename__ = "project_assignment_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    action_type: Mapped[str] = mapped_column(String(30), nullable=False)  # Added | Removed | Replaced
    engineer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    replaced_engineer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    project = relationship("Project")
    department = relationship("Department")
    engineer = relationship("User", foreign_keys=[engineer_id])
    replaced_engineer = relationship("User", foreign_keys=[replaced_engineer_id])
    changed_by = relationship("User", foreign_keys=[changed_by_id])


class ProjectDepartmentInvitation(Base, TimestampMixin):
    """Department participation invitation requiring approval from the invited Department Manager."""
    __tablename__ = "project_department_invitations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True)
    invited_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="Pending", nullable=False, index=True)  # Pending | Approved | Rejected
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    project = relationship("Project")
    department = relationship("Department")
    invited_by = relationship("User", foreign_keys=[invited_by_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_id])


class ProjectTimeline(Base, TimestampMixin):
    __tablename__ = "project_timelines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False, index=True)
    phase_name: Mapped[str] = mapped_column(String(180), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    planned_days: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="Planned", nullable=False)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    project = relationship("Project", back_populates="timelines")
    department = relationship("Department")
    created_by = relationship("User", foreign_keys=[created_by_id])


class ProjectMilestone(Base, TimestampMixin):
    __tablename__ = "project_milestones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    milestone_type: Mapped[str] = mapped_column(String(40), default="STANDARD", nullable=False)
    is_project_timeline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    preceding_department: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    completed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Pending", nullable=False)
    assigned_engineer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    responsible_manager_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="Medium", nullable=False)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    actual_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    current_work_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latest_progress_update: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dependencies: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    blocker_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pending_inputs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_updated_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    project = relationship("Project", back_populates="milestones")
    department = relationship("Department")
    created_by = relationship("User", foreign_keys=[created_by_id])
    assigned_engineer = relationship("User", foreign_keys=[assigned_engineer_id])
    responsible_manager = relationship("User", foreign_keys=[responsible_manager_id])
    last_updated_by = relationship("User", foreign_keys=[last_updated_by_id])
    history = relationship("MilestoneHistory", back_populates="milestone", cascade="all, delete-orphan")
    attachments = relationship("MilestoneAttachment", back_populates="milestone", cascade="all, delete-orphan")


class MilestoneHistory(Base, TimestampMixin):
    __tablename__ = "milestone_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    milestone_id: Mapped[int] = mapped_column(ForeignKey("project_milestones.id", ondelete="CASCADE"), nullable=False, index=True)
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    previous_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_progress: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    new_progress: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    previous_expected_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    new_expected_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    milestone = relationship("ProjectMilestone", back_populates="history")
    changed_by = relationship("User")


class MilestoneAttachment(Base, TimestampMixin):
    __tablename__ = "milestone_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    milestone_id: Mapped[int] = mapped_column(ForeignKey("project_milestones.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    milestone = relationship("ProjectMilestone", back_populates="attachments")
    uploaded_by = relationship("User")
