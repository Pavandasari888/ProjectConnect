from datetime import date, datetime
from typing import Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class ProjectTask(Base, TimestampMixin):
    """Cross-department coordination Task / Ticket independent of document cards."""
    __tablename__ = "project_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    original_creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Open", nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(30), default="Medium", nullable=False)
    target_completion_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    closed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_client_input_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customer_inputs.id", ondelete="SET NULL"), nullable=True, index=True)

    project = relationship("Project")
    created_by = relationship("User", foreign_keys=[created_by_id])
    original_creator = relationship("User", foreign_keys=[original_creator_id])
    closed_by = relationship("User", foreign_keys=[closed_by_id])
    source_client_input = relationship("CustomerInput", foreign_keys=[source_client_input_id])
    participations = relationship("TaskDepartmentParticipation", back_populates="task", cascade="all, delete-orphan")
    comments = relationship("TaskComment", back_populates="task", cascade="all, delete-orphan")
    attachments = relationship("TaskAttachment", back_populates="task", cascade="all, delete-orphan")
    submissions = relationship("TaskSubmission", back_populates="task", cascade="all, delete-orphan")
    history = relationship("TaskStatusHistory", back_populates="task", cascade="all, delete-orphan")


class TaskDepartmentParticipation(Base, TimestampMixin):
    __tablename__ = "task_department_participations"
    __table_args__ = (UniqueConstraint("task_id", "department_id", name="uq_task_dept_participation"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("project_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True)
    dept_manager_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Request Received", nullable=False, index=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changes_requested_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    task = relationship("ProjectTask", back_populates="participations")
    department = relationship("Department")
    dept_manager = relationship("User", foreign_keys=[dept_manager_id])
    assignments = relationship("TaskEngineerAssignment", back_populates="participation", cascade="all, delete-orphan")
    submissions = relationship("TaskSubmission", back_populates="participation", cascade="all, delete-orphan")


class TaskEngineerAssignment(Base, TimestampMixin):
    __tablename__ = "task_engineer_assignments"
    __table_args__ = (UniqueConstraint("participation_id", "user_id", name="uq_task_participation_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("project_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    participation_id: Mapped[int] = mapped_column(ForeignKey("task_department_participations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    participation = relationship("TaskDepartmentParticipation", back_populates="assignments")
    user = relationship("User", foreign_keys=[user_id])
    assigned_by = relationship("User", foreign_keys=[assigned_by_id])


class TaskComment(Base, TimestampMixin):
    __tablename__ = "task_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("project_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    comment_type: Mapped[str] = mapped_column(String(30), default="comment", nullable=False)

    task = relationship("ProjectTask", back_populates="comments")
    department = relationship("Department")
    author = relationship("User")
    attachments = relationship("TaskAttachment", back_populates="comment")


class TaskAttachment(Base, TimestampMixin):
    __tablename__ = "task_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("project_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    comment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("task_comments.id", ondelete="SET NULL"), nullable=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    task = relationship("ProjectTask", back_populates="attachments")
    comment = relationship("TaskComment", back_populates="attachments")
    department = relationship("Department")
    uploaded_by = relationship("User")


class TaskSubmission(Base, TimestampMixin):
    __tablename__ = "task_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("project_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    participation_id: Mapped[int] = mapped_column(ForeignKey("task_department_participations.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False)
    submitted_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    status_snapshot: Mapped[str] = mapped_column(String(40), default="Submitted", nullable=False)
    is_latest: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    task = relationship("ProjectTask", back_populates="submissions")
    participation = relationship("TaskDepartmentParticipation", back_populates="submissions")
    department = relationship("Department")
    submitted_by = relationship("User")


class TaskStatusHistory(Base, TimestampMixin):
    __tablename__ = "task_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("project_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    previous_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    new_status: Mapped[str] = mapped_column(String(50), nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    task = relationship("ProjectTask", back_populates="history")
    department = relationship("Department")
    changed_by = relationship("User")
