from datetime import date, datetime
from typing import Optional
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utcnow


class Document(Base, TimestampMixin):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("project_id", "document_number", name="uq_project_doc_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False, index=True)
    document_number: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Not Started", nullable=False, index=True)
    is_placeholder_card: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    card_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_input_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    waiting_for_department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    assigned_engineer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    responsible_manager_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    priority: Mapped[str] = mapped_column(String(30), default="Medium", nullable=False)
    planned_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expected_completion_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    actual_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    actual_completion_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    current_work_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latest_progress_update: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dependencies: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    blocker_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_updated_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_confidential: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    shared_with_all_project_depts: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    current_revision_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("document_revisions.id", use_alter=True, name="fk_documents_current_revision"),
        nullable=True,
    )
    source_document_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    project = relationship("Project", back_populates="documents")
    department = relationship("Department", foreign_keys=[department_id])
    waiting_for_department = relationship("Department", foreign_keys=[waiting_for_department_id])
    source_document = relationship("Document", remote_side=[id], foreign_keys=[source_document_id])
    created_by = relationship("User", foreign_keys=[created_by_id])
    assigned_engineer = relationship("User", foreign_keys=[assigned_engineer_id])
    responsible_manager = relationship("User", foreign_keys=[responsible_manager_id])
    last_updated_by = relationship("User", foreign_keys=[last_updated_by_id])
    revisions = relationship(
        "DocumentRevision",
        back_populates="document",
        foreign_keys="DocumentRevision.document_id",
        cascade="all, delete-orphan",
        order_by="DocumentRevision.id.asc()",
    )
    reviews = relationship("DocumentReview", back_populates="document", cascade="all, delete-orphan")
    permissions = relationship("DocumentPermission", back_populates="document", cascade="all, delete-orphan")
    status_history = relationship("DocumentStatusHistory", back_populates="document", cascade="all, delete-orphan")
    external_links = relationship("DocumentExternalLink", back_populates="document", cascade="all, delete-orphan")


class DocumentStatusHistory(Base, TimestampMixin):
    __tablename__ = "document_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    changed_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    previous_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_progress: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    new_progress: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    previous_expected_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    new_expected_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    document = relationship("Document", back_populates="status_history")
    changed_by = relationship("User")


class DocumentRevision(Base, TimestampMixin):
    __tablename__ = "document_revisions"
    __table_args__ = (UniqueConstraint("document_id", "revision_number", name="uq_document_revision"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number: Mapped[str] = mapped_column(String(20), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    change_description: Mapped[str] = mapped_column(Text, nullable=False)
    related_change_request_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("change_requests.id", ondelete="SET NULL"), nullable=True
    )
    sub_category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(40), default="Draft", nullable=False)

    document = relationship("Document", back_populates="revisions", foreign_keys=[document_id])
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])


class DocumentPermission(Base, TimestampMixin):
    __tablename__ = "document_permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), nullable=True)
    target_role_level: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    can_view: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_download: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_edit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    access_level: Mapped[str] = mapped_column(String(30), default="View", nullable=False)
    granted_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    document = relationship("Document", back_populates="permissions")
    department = relationship("Department", foreign_keys=[department_id])
    user = relationship("User", foreign_keys=[user_id])
    granted_by = relationship("User", foreign_keys=[granted_by_id])


class DocumentReview(Base, TimestampMixin):
    __tablename__ = "document_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("document_revisions.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(40), nullable=False)
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    previous_status: Mapped[str] = mapped_column(String(40), nullable=False)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    document = relationship("Document", back_populates="reviews")
    revision = relationship("DocumentRevision")
    reviewer = relationship("User")


class Comment(Base, TimestampMixin):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    author = relationship("User")
    department = relationship("Department", foreign_keys=[department_id])


class DocumentExternalLink(Base, TimestampMixin):
    """External backup or shared storage link (e.g., OneDrive, SharePoint) attached to a document card."""
    __tablename__ = "document_external_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False)
    revision_id: Mapped[Optional[int]] = mapped_column(ForeignKey("document_revisions.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    submitted_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    document = relationship("Document", back_populates="external_links")
    department = relationship("Department")
    submitted_by = relationship("User", foreign_keys=[submitted_by_id])
