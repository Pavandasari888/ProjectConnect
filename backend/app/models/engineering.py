from datetime import date, time
from typing import Optional
from sqlalchemy import Date, Float, ForeignKey, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class ChangeRequest(Base, TimestampMixin):
    """Admin-only Engineering Change Management record."""
    __tablename__ = "change_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ecr_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    requesting_department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    responsible_department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False)
    assigned_admin_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    priority: Mapped[str] = mapped_column(String(30), default="Medium", nullable=False)
    date_raised: Mapped[date] = mapped_column(Date, nullable=False)
    target_completion_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Change Requested", nullable=False, index=True)
    impact_assessment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    affected_deliverables: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    implementation_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    related_document_ids: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    project = relationship("Project")
    requested_by = relationship("User", foreign_keys=[requested_by_id])
    requesting_department = relationship("Department", foreign_keys=[requesting_department_id])
    responsible_department = relationship("Department", foreign_keys=[responsible_department_id])
    assigned_admin = relationship("User", foreign_keys=[assigned_admin_id])
    history = relationship("ChangeRequestHistory", back_populates="change_request", cascade="all, delete-orphan")


class ChangeRequestHistory(Base, TimestampMixin):
    __tablename__ = "change_request_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    change_request_id: Mapped[int] = mapped_column(ForeignKey("change_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    previous_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    supporting_file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    supporting_file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    change_request = relationship("ChangeRequest", back_populates="history")
    changed_by = relationship("User")


class TimeEntry(Base, TimestampMixin):
    __tablename__ = "time_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_id: Mapped[Optional[int]] = mapped_column(ForeignKey("activities.id", ondelete="SET NULL"), nullable=True, index=True)
    document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)
    work_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    break_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_hours: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    user = relationship("User")
    department = relationship("Department")
    project = relationship("Project")
    activity = relationship("Activity")
    document = relationship("Document")


class CustomerInput(Base, TimestampMixin):
    __tablename__ = "customer_inputs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False, index=True)
    title: Mapped[Optional[str]] = mapped_column(String(220), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    client_contact_name: Mapped[str] = mapped_column(String(150), nullable=False)
    requested_date: Mapped[date] = mapped_column(Date, nullable=False)
    required_by_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), default="Requested", nullable=False, index=True)
    follow_up_remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    response_file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    converted_task_id: Mapped[Optional[int]] = mapped_column(ForeignKey("project_tasks.id", ondelete="SET NULL"), nullable=True, index=True)

    project = relationship("Project")
    department = relationship("Department")
    requested_by = relationship("User", foreign_keys=[requested_by_id])
    converted_task = relationship("ProjectTask", foreign_keys=[converted_task_id])


class ProjectEngineeringChange(Base, TimestampMixin):
    """Automatic & task-linked department-wise Project Change Register entry."""
    __tablename__ = "project_engineering_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False, index=True)
    document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)
    revision_id: Mapped[Optional[int]] = mapped_column(ForeignKey("document_revisions.id", ondelete="SET NULL"), nullable=True, index=True)
    task_id: Mapped[Optional[int]] = mapped_column(ForeignKey("project_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    change_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # New Upload | Revision | Submission | Other
    document_name: Mapped[str] = mapped_column(String(220), nullable=False)
    revision_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    event_key: Mapped[Optional[str]] = mapped_column(String(140), unique=True, nullable=True, index=True)

    project = relationship("Project")
    department = relationship("Department")
    document = relationship("Document")
    revision = relationship("DocumentRevision")
    task = relationship("ProjectTask")
    changed_by = relationship("User", foreign_keys=[changed_by_id])
