from datetime import date, datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.core.deps import (
    assert_document_download_access,
    assert_document_manage_access,
    assert_document_view_access,
    assert_document_write_access,
    assert_involved_dept_admin,
    assert_project_access,
    get_accessible_project_ids,
    get_current_user,
    perm_flag,
)
from app.core.storage import storage_service
from app.db.session import get_db
from app.models import (
    Comment,
    Department,
    DepartmentAdmin,
    Document,
    DocumentExternalLink,
    DocumentPermission,
    DocumentReview,
    DocumentRevision,
    DocumentStatusHistory,
    Project,
    ProjectDepartment,
    ProjectMember,
    ProjectTask,
    User,
)
from app.schemas.document import (
    DocumentCardCreateRequest,
    DocumentExternalLinkCreateRequest,
    DocumentExternalLinkOut,
    DocumentOut,
    DocumentPermissionInput,
    DocumentPermissionOut,
    DocumentReviewOut,
    DocumentReviewRequest,
    DocumentRevisionOut,
    DocumentStatusHistoryOut,
    DocumentUpdateCardRequest,
    VALID_ACCESS_LEVELS,
    VALID_CARD_STATUSES,
    VALID_REVIEW_DECISIONS,
)
from app.schemas.project import CommentCreateRequest, CommentOut
from app.services.audit import log_activity, notify_project_stakeholders, notify_users, record_engineering_change
from app.services.completion import evaluate_timeline_state, recalculate_project_completion


router = APIRouter(prefix="/documents", tags=["Documents"])


def _can_view_silent(db: Session, user: User, doc: Document) -> bool:
    try:
        assert_document_view_access(db, user, doc)
        return True
    except HTTPException:
        return False


def serialize_document(db: Session, doc: Document, include_history: bool = False) -> DocumentOut:
    current_rev = None
    for rev in doc.revisions:
        if rev.id == doc.current_revision_id:
            current_rev = rev
            break
    current_rev_num = current_rev.revision_number if current_rev else None

    latest_comment_obj = (
        db.query(Comment)
        .filter(Comment.entity_type == "document", Comment.entity_id == doc.id)
        .order_by(Comment.created_at.desc())
        .first()
    )

    revs_out: List[DocumentRevisionOut] = []
    reviews_out: List[DocumentReviewOut] = []
    perms_out: List[DocumentPermissionOut] = []
    status_hist_out: List[DocumentStatusHistoryOut] = []
    if include_history:
        revs_out = [
            DocumentRevisionOut(
                id=r.id,
                document_id=r.document_id,
                revision_number=r.revision_number,
                file_name=r.file_name,
                file_size=r.file_size,
                mime_type=r.mime_type,
                checksum_sha256=r.checksum_sha256,
                uploaded_by_id=r.uploaded_by_id,
                uploaded_by_name=r.uploaded_by.full_name if r.uploaded_by else "",
                change_description=r.change_description,
                related_change_request_id=r.related_change_request_id,
                sub_category=r.sub_category,
                approval_status=r.approval_status,
                created_at=r.created_at,
            )
            for r in doc.revisions
        ]
        reviews_out = [
            DocumentReviewOut(
                id=rv.id,
                document_id=rv.document_id,
                revision_id=rv.revision_id,
                revision_number=rv.revision.revision_number if rv.revision else "",
                reviewer_id=rv.reviewer_id,
                reviewer_name=rv.reviewer.full_name if rv.reviewer else "",
                decision=rv.decision,
                remarks=rv.remarks,
                previous_status=rv.previous_status,
                new_status=rv.new_status,
                reviewed_at=rv.reviewed_at,
            )
            for rv in sorted(doc.reviews, key=lambda x: x.reviewed_at, reverse=True)
        ]
        perms_out = [
            DocumentPermissionOut(
                id=p.id,
                department_id=p.department_id,
                department_name=p.department.name if p.department else None,
                target_role_level=p.target_role_level,
                user_id=p.user_id,
                user_name=p.user.full_name if p.user else None,
                can_view=p.can_view,
                can_download=p.can_download,
                can_edit=p.can_edit,
                access_level=p.access_level,
                granted_by_name=p.granted_by.full_name if getattr(p, "granted_by", None) else None,
            )
            for p in doc.permissions
        ]
        status_hist_out = [
            DocumentStatusHistoryOut(
                id=sh.id,
                previous_status=sh.previous_status,
                new_status=sh.new_status,
                previous_progress=sh.previous_progress,
                new_progress=sh.new_progress,
                previous_expected_date=sh.previous_expected_date,
                new_expected_date=sh.new_expected_date,
                comment=sh.comment,
                changed_by_name=sh.changed_by.full_name if sh.changed_by else "",
                created_at=sh.created_at,
            )
            for sh in sorted(doc.status_history, key=lambda x: x.created_at, reverse=True)
        ]

    return DocumentOut(
        id=doc.id,
        project_id=doc.project_id,
        project_code=doc.project.project_code if doc.project else "",
        project_name=doc.project.name if doc.project else "",
        department_id=doc.department_id,
        department_code=doc.department.code if doc.department else "",
        department_name=doc.department.name if doc.department else "",
        document_number=doc.document_number,
        title=doc.title,
        category=doc.category,
        description=doc.description,
        status=doc.status,
        timeline_state=evaluate_timeline_state(doc.status, doc.expected_completion_date),
        is_placeholder_card=doc.is_placeholder_card,
        card_order=doc.card_order,
        missing_input_reason=doc.missing_input_reason,
        waiting_for_department_id=doc.waiting_for_department_id,
        assigned_engineer_id=doc.assigned_engineer_id,
        assigned_engineer_name=doc.assigned_engineer.full_name if doc.assigned_engineer else None,
        responsible_manager_id=doc.responsible_manager_id,
        responsible_manager_name=doc.responsible_manager.full_name if doc.responsible_manager else None,
        progress_percent=doc.progress_percent,
        weight=doc.weight,
        priority=doc.priority,
        planned_start_date=doc.planned_start_date,
        expected_completion_date=doc.expected_completion_date,
        actual_start_date=doc.actual_start_date,
        actual_completion_date=doc.actual_completion_date,
        current_work_description=doc.current_work_description,
        latest_progress_update=doc.latest_progress_update,
        dependencies=doc.dependencies,
        blocker_description=doc.blocker_description,
        last_updated_by_name=doc.last_updated_by.full_name if doc.last_updated_by else None,
        is_confidential=doc.is_confidential,
        shared_with_all_project_depts=doc.shared_with_all_project_depts,
        current_revision_id=doc.current_revision_id,
        current_revision_number=current_rev_num,
        current_file_name=current_rev.file_name if current_rev else None,
        current_uploaded_by_name=(current_rev.uploaded_by.full_name if current_rev and current_rev.uploaded_by else None),
        current_uploaded_at=current_rev.created_at if current_rev else None,
        revision_count=len(doc.revisions),
        latest_comment=latest_comment_obj.body if latest_comment_obj else None,
        created_by_id=doc.created_by_id,
        created_by_name=doc.created_by.full_name if doc.created_by else "",
        updated_at=doc.updated_at,
        source_document_id=doc.source_document_id,
        source_document_title=doc.source_document.title if doc.source_document else None,
        revisions=revs_out,
        reviews=reviews_out,
        permissions=perms_out,
        status_history=status_hist_out,
        external_links=[
            DocumentExternalLinkOut(
                id=lnk.id,
                document_id=lnk.document_id,
                department_id=lnk.department_id,
                department_name=lnk.department.name if lnk.department else "",
                revision_id=lnk.revision_id,
                title=lnk.title,
                url=lnk.url,
                description=lnk.description,
                submitted_by_id=lnk.submitted_by_id,
                submitted_by_name=lnk.submitted_by.full_name if lnk.submitted_by else "",
                created_at=lnk.created_at,
            )
            for lnk in sorted(doc.external_links, key=lambda x: x.created_at, reverse=True)
        ],
    )


def _load_doc(db: Session, document_id: int) -> Document:
    doc = (
        db.query(Document)
        .options(
            joinedload(Document.project),
            joinedload(Document.department),
            joinedload(Document.created_by),
            joinedload(Document.assigned_engineer),
            joinedload(Document.responsible_manager),
            joinedload(Document.last_updated_by),
            joinedload(Document.revisions).joinedload(DocumentRevision.uploaded_by),
            joinedload(Document.reviews).joinedload(DocumentReview.reviewer),
            joinedload(Document.reviews).joinedload(DocumentReview.revision),
            joinedload(Document.permissions).joinedload(DocumentPermission.department),
            joinedload(Document.permissions).joinedload(DocumentPermission.user),
            joinedload(Document.permissions).joinedload(DocumentPermission.granted_by),
            joinedload(Document.status_history).joinedload(DocumentStatusHistory.changed_by),
            joinedload(Document.source_document),
            joinedload(Document.external_links).joinedload(DocumentExternalLink.department),
            joinedload(Document.external_links).joinedload(DocumentExternalLink.submitted_by),
        )
        .filter(Document.id == document_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


@router.get("", response_model=List[DocumentOut])
def list_documents(
    project_id: Optional[int] = Query(default=None),
    department_id: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible_ids = get_accessible_project_ids(db, current_user)
    query = db.query(Document).options(
        joinedload(Document.project),
        joinedload(Document.department),
        joinedload(Document.created_by),
        joinedload(Document.assigned_engineer),
        joinedload(Document.responsible_manager),
        joinedload(Document.last_updated_by),
        joinedload(Document.revisions).joinedload(DocumentRevision.uploaded_by),
    )

    if project_id is not None:
        assert_project_access(db, current_user, project_id)
        query = query.filter(Document.project_id == project_id)
    elif accessible_ids is not None:
        if not accessible_ids:
            return []
        query = query.filter(Document.project_id.in_(accessible_ids))

    if department_id is not None:
        query = query.filter(Document.department_id == department_id)
    if category:
        query = query.filter(Document.category == category)
    if status_filter:
        query = query.filter(Document.status == status_filter)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter((Document.document_number.ilike(term)) | (Document.title.ilike(term)))

    docs = query.order_by(Document.card_order.asc(), Document.updated_at.desc(), Document.id.desc()).all()
    visible = [d for d in docs if _can_view_silent(db, current_user, d)]
    return [serialize_document(db, d, include_history=False) for d in visible]


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_new_document(
    project_id: int = Form(...),
    department_id: int = Form(...),
    document_number: str = Form(...),
    title: str = Form(...),
    category: str = Form(...),
    description: Optional[str] = Form(default=None),
    revision_number: str = Form(default="A"),
    change_description: str = Form(default="Initial submission"),
    is_confidential: bool = Form(default=False),
    shared_with_all_project_depts: bool = Form(default=True),
    related_task_id: Optional[int] = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_document_write_access(db, current_user, project_id, department_id)

    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == project_id, ProjectDepartment.department_id == department_id)
        .first()
    )
    if not pd:
        raise HTTPException(status_code=400, detail="This department is not assigned to the project.")

    if not change_description or len(change_description.strip()) < 3:
        raise HTTPException(
            status_code=400,
            detail="A mandatory comment (at least 3 characters) explaining the upload is required.",
        )

    doc_num = document_number.strip().upper()
    if db.query(Document).filter(Document.project_id == project_id, Document.document_number == doc_num).first():
        raise HTTPException(status_code=400, detail=f"Document number '{doc_num}' already exists in this project.")

    stored = storage_service.save_upload(file, f"projects/{project_id}/dept_{department_id}")

    doc = Document(
        project_id=project_id,
        department_id=department_id,
        document_number=doc_num,
        title=title.strip(),
        category=category.strip(),
        description=description,
        status="Submitted",
        is_confidential=is_confidential,
        shared_with_all_project_depts=False if is_confidential else shared_with_all_project_depts,
        created_by_id=current_user.id,
    )
    db.add(doc)
    db.flush()

    rev = DocumentRevision(
        document_id=doc.id,
        revision_number=revision_number.strip().upper() or "A",
        file_name=stored.original_filename,
        file_path=stored.storage_key,
        file_size=stored.file_size,
        mime_type=stored.mime_type,
        checksum_sha256=stored.checksum_sha256,
        uploaded_by_id=current_user.id,
        change_description=change_description.strip(),
        approval_status="Submitted",
    )
    db.add(rev)
    db.flush()

    doc.current_revision_id = rev.id
    db.add(Comment(entity_type="document", entity_id=doc.id, project_id=project_id, department_id=department_id, author_id=current_user.id, body=change_description.strip()))
    db.add(DocumentStatusHistory(document_id=doc.id, changed_by_id=current_user.id, previous_status=None, new_status="Submitted", comment=change_description.strip()))
    valid_task_id = None
    if related_task_id is not None:
        t_obj = db.query(ProjectTask).filter(ProjectTask.id == related_task_id, ProjectTask.project_id == project_id).first()
        if t_obj:
            valid_task_id = t_obj.id
    record_engineering_change(
        db,
        project_id=project_id,
        department_id=department_id,
        document_id=doc.id,
        revision_id=rev.id,
        task_id=valid_task_id,
        change_type="New Upload",
        document_name=doc.title,
        revision_number=rev.revision_number,
        comment=change_description.strip(),
        changed_by_id=current_user.id,
        event_key=f"doc_rev:{rev.id}",
    )
    notify_project_stakeholders(
        db=db,
        project_id=project_id,
        event_type="DOC_UPLOADED",
        title=f"New Document: {doc.title} ({doc.document_number})",
        message=f"{current_user.full_name} uploaded {doc.document_number} Rev {rev.revision_number}: {change_description.strip()}",
        exclude_user_id=current_user.id,
        entity_type="document",
        entity_id=doc.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=project_id,
        department_id=department_id,
        action="DOCUMENT_UPLOADED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} uploaded {doc.document_number} ({doc.category}) Rev {rev.revision_number}: {change_description.strip()}",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.post("/cards", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_additional_document_card(
    payload: DocumentCardCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a custom additional document card inside a department (Manager / Super Admin Project Manager)."""
    role_name = current_user.role.name if current_user.role else ""
    if role_name == "employee":
        raise HTTPException(status_code=403, detail="Only Department Managers or Project Managers can create additional document cards.")
    if role_name == "department_admin" and current_user.department_id != payload.department_id:
        raise HTTPException(status_code=403, detail="Department Managers can only create document cards for their own department.")

    project = db.query(Project).filter(Project.id == payload.project_id, Project.is_deleted == False).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    pd = (
        db.query(ProjectDepartment)
        .filter(ProjectDepartment.project_id == payload.project_id, ProjectDepartment.department_id == payload.department_id)
        .first()
    )
    if not pd:
        raise HTTPException(status_code=400, detail="This department is not active in the selected project.")

    clean_title = payload.title.strip()
    dup = (
        db.query(Document)
        .filter(
            Document.project_id == payload.project_id,
            Document.department_id == payload.department_id,
            (Document.title == clean_title) | (Document.category == clean_title),
        )
        .first()
    )
    if dup:
        raise HTTPException(status_code=400, detail=f"Document card '{clean_title}' already exists in this department.")

    if payload.source_document_id is not None:
        src = db.query(Document).filter(Document.id == payload.source_document_id, Document.project_id == payload.project_id).first()
        if not src:
            raise HTTPException(status_code=400, detail="Referenced source document not found in this project.")

    dept = db.query(Department).filter(Department.id == payload.department_id).first()
    prefix = dept.code[:4] if dept else "DOC"
    code_slug = project.project_code.replace("PRJ-", "").replace("-", "")
    existing_count = (
        db.query(Document)
        .filter(Document.project_id == payload.project_id, Document.department_id == payload.department_id)
        .count()
    )
    doc_num = f"{prefix}-{code_slug}-C{existing_count + 1}"
    while db.query(Document).filter(Document.project_id == payload.project_id, Document.document_number == doc_num).first():
        existing_count += 1
        doc_num = f"{prefix}-{code_slug}-C{existing_count + 1}"

    doc = Document(
        project_id=payload.project_id,
        department_id=payload.department_id,
        document_number=doc_num,
        title=clean_title,
        category=clean_title,
        description=payload.description.strip() if payload.description else None,
        status="Not Started",
        progress_percent=0,
        weight=1.0,
        priority=project.priority or "Medium",
        planned_start_date=project.start_date,
        expected_completion_date=project.expected_completion_date,
        is_placeholder_card=True,
        card_order=existing_count + 1,
        is_confidential=False,
        shared_with_all_project_depts=True,
        source_document_id=payload.source_document_id,
        created_by_id=current_user.id,
    )
    db.add(doc)
    db.flush()
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=payload.project_id,
        department_id=payload.department_id,
        action="DOCUMENT_CARD_CREATED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} added custom document card '{clean_title}' ({doc.document_number}).",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.get("/{document_id}/external-links", response_model=List[DocumentExternalLinkOut])
def list_external_links(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_view_access(db, current_user, doc)
    return [
        DocumentExternalLinkOut(
            id=lnk.id,
            document_id=lnk.document_id,
            department_id=lnk.department_id,
            department_name=lnk.department.name if lnk.department else "",
            revision_id=lnk.revision_id,
            title=lnk.title,
            url=lnk.url,
            description=lnk.description,
            submitted_by_id=lnk.submitted_by_id,
            submitted_by_name=lnk.submitted_by.full_name if lnk.submitted_by else "",
            created_at=lnk.created_at,
        )
        for lnk in sorted(doc.external_links, key=lambda x: x.created_at, reverse=True)
    ]


@router.post("/{document_id}/external-links", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def add_external_link(
    document_id: int,
    payload: DocumentExternalLinkCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Attach an external storage link (e.g., OneDrive, SharePoint) to a document card."""
    doc = _load_doc(db, document_id)
    assert_document_write_access(db, current_user, doc.project_id, doc.department_id, doc=doc)

    url_clean = payload.url.strip()
    if not (url_clean.startswith("http://") or url_clean.startswith("https://")):
        raise HTTPException(status_code=400, detail="External link URL must start with http:// or https://.")

    lnk = DocumentExternalLink(
        document_id=doc.id,
        department_id=doc.department_id,
        revision_id=payload.revision_id,
        title=payload.title.strip(),
        url=url_clean,
        description=payload.description.strip() if payload.description else None,
        submitted_by_id=current_user.id,
    )
    db.add(lnk)
    db.flush()

    if doc.status == "Not Started":
        doc.status = "In Progress"
        if not doc.actual_start_date:
            doc.actual_start_date = date.today()
    doc.last_updated_by_id = current_user.id
    doc.latest_progress_update = f"Added external link '{lnk.title}'"

    record_engineering_change(
        db,
        project_id=doc.project_id,
        department_id=doc.department_id,
        document_id=doc.id,
        revision_id=payload.revision_id,
        task_id=None,
        change_type="Other",
        document_name=doc.title,
        revision_number=None,
        comment=f"External link added: {lnk.title} — {lnk.description or url_clean}",
        changed_by_id=current_user.id,
        event_key=f"doc_ext_link:{lnk.id}",
    )
    notify_project_stakeholders(
        db=db,
        project_id=doc.project_id,
        event_type="DOC_EXTERNAL_LINK_ADDED",
        title=f"External Link Added: {doc.title}",
        message=f"{current_user.full_name} attached external link '{lnk.title}' to {doc.title}.",
        exclude_user_id=current_user.id,
        entity_type="document",
        entity_id=doc.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_EXTERNAL_LINK_ADDED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} added external link '{lnk.title}' to {doc.document_number}.",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document_detail(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_view_access(db, current_user, doc)
    return serialize_document(db, doc, include_history=True)


def _next_revision_label(existing_revs: List[DocumentRevision]) -> str:
    if not existing_revs:
        return "A"
    last = existing_revs[-1].revision_number.strip().upper()
    if len(last) == 1 and "A" <= last < "Z":
        return chr(ord(last) + 1)
    return f"R{len(existing_revs) + 1}"


@router.post("/{document_id}/upload", response_model=DocumentOut)
def upload_to_document_card(
    document_id: int,
    comment: str = Form(...),
    revision_number: Optional[str] = Form(default=None),
    status_value: str = Form(default="Submitted"),
    description: Optional[str] = Form(default=None),
    related_change_request_id: Optional[int] = Form(default=None),
    related_task_id: Optional[int] = Form(default=None),
    sub_category: Optional[str] = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload initial file or new revision onto an existing document card with mandatory comment."""
    doc = _load_doc(db, document_id)
    assert_document_write_access(db, current_user, doc.project_id, doc.department_id, doc=doc)

    clean_comment = (comment or "").strip()
    if len(clean_comment) < 3:
        raise HTTPException(
            status_code=400,
            detail="A mandatory comment (at least 3 characters) explaining what is uploaded or changed is required.",
        )
    if status_value not in VALID_CARD_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid document status '{status_value}'.")

    rev_num = (revision_number or "").strip().upper() or _next_revision_label(doc.revisions)
    if db.query(DocumentRevision).filter(DocumentRevision.document_id == doc.id, DocumentRevision.revision_number == rev_num).first():
        raise HTTPException(
            status_code=400,
            detail=f"Revision '{rev_num}' already exists. Previous revisions are preserved and cannot be overwritten.",
        )

    is_first = len(doc.revisions) == 0
    stored = storage_service.save_upload(file, f"projects/{doc.project_id}/dept_{doc.department_id}")

    rev = DocumentRevision(
        document_id=doc.id,
        revision_number=rev_num,
        file_name=stored.original_filename,
        file_path=stored.storage_key,
        file_size=stored.file_size,
        mime_type=stored.mime_type,
        checksum_sha256=stored.checksum_sha256,
        uploaded_by_id=current_user.id,
        change_description=clean_comment,
        related_change_request_id=related_change_request_id,
        sub_category=sub_category.strip() if sub_category and sub_category.strip() else None,
        approval_status=status_value,
    )
    db.add(rev)
    db.flush()

    prev_status = doc.status
    prev_progress = doc.progress_percent
    doc.current_revision_id = rev.id
    doc.status = status_value
    doc.last_updated_by_id = current_user.id
    doc.latest_progress_update = clean_comment
    if not doc.actual_start_date:
        doc.actual_start_date = date.today()
    if status_value in ("Approved", "Completed"):
        doc.progress_percent = 100
        doc.actual_completion_date = doc.actual_completion_date or date.today()
    elif status_value == "Submitted" and doc.progress_percent < 80:
        doc.progress_percent = 80
    doc.missing_input_reason = None
    doc.waiting_for_department_id = None
    if description is not None:
        doc.description = description

    db.add(
        Comment(
            entity_type="document",
            entity_id=doc.id,
            project_id=doc.project_id,
            department_id=doc.department_id,
            author_id=current_user.id,
            body=clean_comment,
        )
    )
    db.add(
        DocumentStatusHistory(
            document_id=doc.id,
            changed_by_id=current_user.id,
            previous_status=prev_status,
            new_status=status_value,
            previous_progress=prev_progress,
            new_progress=doc.progress_percent,
            previous_expected_date=doc.expected_completion_date,
            new_expected_date=doc.expected_completion_date,
            comment=clean_comment,
        )
    )
    recalculate_project_completion(db, doc.project_id)
    valid_task_id = None
    if related_task_id is not None:
        t_obj = db.query(ProjectTask).filter(ProjectTask.id == related_task_id, ProjectTask.project_id == doc.project_id).first()
        if t_obj:
            valid_task_id = t_obj.id
    record_engineering_change(
        db,
        project_id=doc.project_id,
        department_id=doc.department_id,
        document_id=doc.id,
        revision_id=rev.id,
        task_id=valid_task_id,
        change_type="New Upload" if is_first else "Revision",
        document_name=doc.title,
        revision_number=rev_num,
        comment=clean_comment,
        changed_by_id=current_user.id,
        event_key=f"doc_rev:{rev.id}",
    )
    notify_project_stakeholders(
        db=db,
        project_id=doc.project_id,
        event_type="DOC_UPLOADED" if is_first else "DOC_REVISED",
        title=f"{doc.title} — Rev {rev_num}",
        message=f"{current_user.full_name} uploaded Rev {rev_num} ({status_value}): {clean_comment}",
        exclude_user_id=current_user.id,
        entity_type="document",
        entity_id=doc.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_UPLOADED" if is_first else "DOCUMENT_REVISION_UPLOADED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} uploaded {doc.document_number} ({doc.title}) Rev {rev_num}: {clean_comment}",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.patch("/{document_id}", response_model=DocumentOut)
def update_document_card(
    document_id: int,
    payload: DocumentUpdateCardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Update document details, status, missing-input flags, or explanatory comments
    WITHOUT requiring a file upload.
    """
    doc = _load_doc(db, document_id)
    assert_document_write_access(db, current_user, doc.project_id, doc.department_id, doc=doc)

    if payload.status is not None and payload.status not in VALID_CARD_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid document status '{payload.status}'.")

    clean_comment = payload.comment.strip() if payload.comment else ""
    update_note = (payload.latest_progress_update or "").strip()
    effective_comment = clean_comment or update_note

    if payload.status in ("Not Available", "Pending", "Pending Input", "Delayed", "On Hold") and not effective_comment and not payload.missing_input_reason and not payload.blocker_description:
        raise HTTPException(
            status_code=400,
            detail=f"An explanatory comment or blocker reason is required when setting status to '{payload.status}'.",
        )

    is_admin = current_user.role.name == "department_admin"
    if (payload.weight is not None or payload.responsible_manager_id is not None) and not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Only Department Managers can configure deliverable weights or responsible managers.",
        )

    prev_status = doc.status
    prev_progress = doc.progress_percent
    prev_expected = doc.expected_completion_date

    if payload.title is not None:
        doc.title = payload.title.strip()
    if payload.description is not None:
        doc.description = payload.description
    if payload.missing_input_reason is not None:
        doc.missing_input_reason = payload.missing_input_reason.strip() or None
    if payload.waiting_for_department_id is not None:
        doc.waiting_for_department_id = payload.waiting_for_department_id or None
    if payload.assigned_engineer_id is not None:
        doc.assigned_engineer_id = payload.assigned_engineer_id or None
    if payload.responsible_manager_id is not None and is_admin:
        doc.responsible_manager_id = payload.responsible_manager_id or None
    if payload.weight is not None and is_admin:
        doc.weight = payload.weight
    if payload.priority is not None:
        doc.priority = payload.priority
    if payload.planned_start_date is not None:
        doc.planned_start_date = payload.planned_start_date
    if payload.expected_completion_date is not None:
        doc.expected_completion_date = payload.expected_completion_date
    if payload.actual_start_date is not None:
        doc.actual_start_date = payload.actual_start_date
    if payload.actual_completion_date is not None:
        doc.actual_completion_date = payload.actual_completion_date
    if payload.current_work_description is not None:
        doc.current_work_description = payload.current_work_description.strip() or None
    if payload.latest_progress_update is not None:
        doc.latest_progress_update = payload.latest_progress_update.strip() or None
    elif clean_comment:
        doc.latest_progress_update = clean_comment
    if payload.dependencies is not None:
        doc.dependencies = payload.dependencies.strip() or None
    if payload.blocker_description is not None:
        doc.blocker_description = payload.blocker_description.strip() or None

    if payload.progress_percent is not None:
        doc.progress_percent = payload.progress_percent
    if payload.status is not None:
        doc.status = payload.status
        if payload.status == "In Progress" and not doc.actual_start_date:
            doc.actual_start_date = date.today()
        elif payload.status in ("Completed", "Approved"):
            doc.progress_percent = 100
            if not doc.actual_completion_date:
                doc.actual_completion_date = date.today()
        elif payload.status == "Not Started":
            doc.progress_percent = 0

    doc.last_updated_by_id = current_user.id

    status_changed = doc.status != prev_status
    progress_changed = doc.progress_percent != prev_progress
    date_changed = doc.expected_completion_date != prev_expected

    if status_changed or progress_changed or date_changed:
        db.add(
            DocumentStatusHistory(
                document_id=doc.id,
                changed_by_id=current_user.id,
                previous_status=prev_status,
                new_status=doc.status,
                previous_progress=prev_progress,
                new_progress=doc.progress_percent,
                previous_expected_date=prev_expected,
                new_expected_date=doc.expected_completion_date,
                comment=effective_comment or payload.missing_input_reason or payload.blocker_description or f"Updated deliverable ({doc.status}, {doc.progress_percent}%)",
            )
        )
        action_name = "DOCUMENT_STATUS_UPDATED"
        if doc.status in ("Not Available", "Pending", "Pending Input"):
            action_name = "DOCUMENT_MISSING_INPUT"
        elif doc.status == "Delayed":
            action_name = "DOCUMENT_DELAYED"
        elif progress_changed and not status_changed:
            action_name = "DELIVERABLE_PROGRESS_UPDATED"
        log_activity(
            db=db,
            actor_id=current_user.id,
            project_id=doc.project_id,
            department_id=doc.department_id,
            action=action_name,
            entity_type="document",
            entity_id=doc.id,
            details=f"{current_user.full_name} updated {doc.title}: {doc.status} ({doc.progress_percent}%). {effective_comment}".strip(),
        )
        notify_project_stakeholders(
            db=db,
            project_id=doc.project_id,
            event_type="DELIVERABLE_DELAYED" if doc.status == "Delayed" else "DELIVERABLE_UPDATED",
            title=f"{doc.title}: {doc.status} ({doc.progress_percent}%)",
            message=f"{current_user.full_name} updated {doc.title} -> {doc.status} ({doc.progress_percent}%). {effective_comment}".strip(),
            exclude_user_id=current_user.id,
            entity_type="document",
            entity_id=doc.id,
        )

    recalculate_project_completion(db, doc.project_id)

    if clean_comment:
        db.add(
            Comment(
                entity_type="document",
                entity_id=doc.id,
                project_id=doc.project_id,
                department_id=current_user.department_id,
                author_id=current_user.id,
                body=clean_comment,
            )
        )
        if not (status_changed or progress_changed or date_changed):
            log_activity(
                db=db,
                actor_id=current_user.id,
                project_id=doc.project_id,
                department_id=doc.department_id,
                action="DOCUMENT_COMMENT_ADDED",
                entity_type="document",
                entity_id=doc.id,
                details=f"{current_user.full_name} commented on {doc.title}: {clean_comment}",
            )

    # Notify target department if flagged (e.g., Design flags missing Sales input)
    notify_dept_id = payload.notify_department_id or payload.waiting_for_department_id
    if notify_dept_id:
        pd = (
            db.query(ProjectDepartment)
            .filter(ProjectDepartment.project_id == doc.project_id, ProjectDepartment.department_id == notify_dept_id)
            .first()
        )
        dept_admins = [
            da.user_id
            for da in db.query(DepartmentAdmin).filter(DepartmentAdmin.department_id == notify_dept_id).all()
        ]
        dept_members = [
            pm.user_id
            for pm in db.query(ProjectMember)
            .join(User, ProjectMember.user_id == User.id)
            .filter(ProjectMember.project_id == doc.project_id, User.department_id == notify_dept_id)
            .all()
        ]
        targets = set(dept_admins) | set(dept_members)
        if pd and pd.dept_admin_id:
            targets.add(pd.dept_admin_id)
        notify_users(
            db=db,
            user_ids=targets,
            event_type="MISSING_INPUT_FLAGGED",
            title=f"Input Requested for {doc.title}",
            message=f"{current_user.full_name} ({doc.department.name if doc.department else ''}): {clean_comment or payload.missing_input_reason or 'Required input pending.'}",
            exclude_user_id=current_user.id,
            project_id=doc.project_id,
            entity_type="document",
            entity_id=doc.id,
        )

    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.post("/{document_id}/revisions", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_new_revision(
    document_id: int,
    revision_number: str = Form(...),
    change_description: str = Form(...),
    related_change_request_id: Optional[int] = Form(default=None),
    related_task_id: Optional[int] = Form(default=None),
    sub_category: Optional[str] = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_write_access(db, current_user, doc.project_id, doc.department_id, doc=doc)

    clean_comment = (change_description or "").strip()
    if len(clean_comment) < 3:
        raise HTTPException(status_code=400, detail="A mandatory comment (at least 3 characters) explaining the revision is required.")

    rev_num = revision_number.strip().upper()
    if db.query(DocumentRevision).filter(DocumentRevision.document_id == doc.id, DocumentRevision.revision_number == rev_num).first():
        raise HTTPException(
            status_code=400,
            detail=f"Revision '{rev_num}' already exists. Previous revisions are preserved and cannot be overwritten.",
        )

    stored = storage_service.save_upload(file, f"projects/{doc.project_id}/dept_{doc.department_id}")
    rev = DocumentRevision(
        document_id=doc.id,
        revision_number=rev_num,
        file_name=stored.original_filename,
        file_path=stored.storage_key,
        file_size=stored.file_size,
        mime_type=stored.mime_type,
        checksum_sha256=stored.checksum_sha256,
        uploaded_by_id=current_user.id,
        change_description=clean_comment,
        related_change_request_id=related_change_request_id,
        sub_category=sub_category.strip() if sub_category and sub_category.strip() else None,
        approval_status="Submitted",
    )
    db.add(rev)
    db.flush()

    prev_status = doc.status
    prev_progress = doc.progress_percent
    doc.current_revision_id = rev.id
    doc.status = "Submitted"
    doc.last_updated_by_id = current_user.id
    doc.latest_progress_update = clean_comment
    if not doc.actual_start_date:
        doc.actual_start_date = date.today()
    if doc.progress_percent < 80:
        doc.progress_percent = 80
    db.add(Comment(entity_type="document", entity_id=doc.id, project_id=doc.project_id, department_id=doc.department_id, author_id=current_user.id, body=clean_comment))
    db.add(DocumentStatusHistory(document_id=doc.id, changed_by_id=current_user.id, previous_status=prev_status, new_status="Submitted", previous_progress=prev_progress, new_progress=doc.progress_percent, previous_expected_date=doc.expected_completion_date, new_expected_date=doc.expected_completion_date, comment=clean_comment))
    recalculate_project_completion(db, doc.project_id)
    valid_task_id = None
    if related_task_id is not None:
        t_obj = db.query(ProjectTask).filter(ProjectTask.id == related_task_id, ProjectTask.project_id == doc.project_id).first()
        if t_obj:
            valid_task_id = t_obj.id
    record_engineering_change(
        db,
        project_id=doc.project_id,
        department_id=doc.department_id,
        document_id=doc.id,
        revision_id=rev.id,
        task_id=valid_task_id,
        change_type="Revision",
        document_name=doc.title,
        revision_number=rev.revision_number,
        comment=clean_comment,
        changed_by_id=current_user.id,
        event_key=f"doc_rev:{rev.id}",
    )
    notify_project_stakeholders(
        db=db,
        project_id=doc.project_id,
        event_type="DOC_REVISED",
        title=f"{doc.title} — Rev {rev.revision_number}",
        message=f"{current_user.full_name} uploaded Rev {rev.revision_number}: {clean_comment}",
        exclude_user_id=current_user.id,
        entity_type="document",
        entity_id=doc.id,
    )

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_REVISION_UPLOADED",
        entity_type="document",
        entity_id=doc.id,
        details=f"Uploaded {doc.document_number} Rev {rev.revision_number}: {rev.change_description}",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.get("/{document_id}/permissions", response_model=List[DocumentPermissionOut])
def list_document_permissions(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_manage_access(db, current_user, doc)
    return [
        DocumentPermissionOut(
            id=p.id,
            department_id=p.department_id,
            department_name=p.department.name if p.department else None,
            target_role_level=p.target_role_level,
            user_id=p.user_id,
            user_name=p.user.full_name if p.user else None,
            can_view=p.can_view,
            can_download=p.can_download,
            can_edit=p.can_edit,
            access_level=p.access_level,
            granted_by_name=p.granted_by.full_name if p.granted_by else None,
        )
        for p in doc.permissions
    ]


@router.post("/{document_id}/permissions", response_model=DocumentOut)
def grant_document_permission(
    document_id: int,
    payload: DocumentPermissionInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_manage_access(db, current_user, doc)

    if not payload.department_id and not payload.user_id:
        raise HTTPException(status_code=400, detail="Specify either department_id or user_id.")
    if payload.department_id and payload.user_id:
        raise HTTPException(status_code=400, detail="Specify either department_id OR user_id, not both.")
    if payload.target_role_level is not None and payload.target_role_level not in (1, 2):
        raise HTTPException(status_code=400, detail="target_role_level must be 1 (Managers) or 2 (Engineers).")

    level = payload.access_level
    if level:
        if level not in VALID_ACCESS_LEVELS:
            raise HTTPException(status_code=400, detail=f"Invalid access_level '{level}'.")
        can_view = level != "No Access"
        can_download = level in ("Download", "Edit", "Manage")
        can_edit = level in ("Edit", "Manage")
    else:
        can_view = payload.can_view
        can_download = payload.can_download if payload.can_view else False
        can_edit = payload.can_edit if payload.can_view else False
        level = "No Access" if not can_view else ("Edit" if can_edit else ("Download" if can_download else "View"))

    existing_q = db.query(DocumentPermission).filter(DocumentPermission.document_id == doc.id)
    if payload.user_id:
        existing_q = existing_q.filter(DocumentPermission.user_id == payload.user_id)
    else:
        existing_q = existing_q.filter(
            DocumentPermission.department_id == payload.department_id,
            DocumentPermission.user_id.is_(None),
            DocumentPermission.target_role_level == payload.target_role_level
            if payload.target_role_level is not None
            else DocumentPermission.target_role_level.is_(None),
        )
    perm = existing_q.first()

    if perm:
        perm.can_view = can_view
        perm.can_download = can_download
        perm.can_edit = can_edit
        perm.access_level = level
        perm.target_role_level = payload.target_role_level
        perm.granted_by_id = current_user.id
    else:
        perm = DocumentPermission(
            document_id=doc.id,
            department_id=payload.department_id,
            target_role_level=payload.target_role_level,
            user_id=payload.user_id,
            can_view=can_view,
            can_download=can_download,
            can_edit=can_edit,
            access_level=level,
            granted_by_id=current_user.id,
        )
        db.add(perm)

    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_PERMISSION_GRANTED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} set access '{level}' on {doc.document_number}.",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.delete("/{document_id}/permissions/{permission_id}", response_model=DocumentOut)
def revoke_document_permission(
    document_id: int,
    permission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_manage_access(db, current_user, doc)
    perm = (
        db.query(DocumentPermission)
        .filter(DocumentPermission.id == permission_id, DocumentPermission.document_id == doc.id)
        .first()
    )
    if not perm:
        raise HTTPException(status_code=404, detail="Permission entry not found.")
    db.delete(perm)
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_PERMISSION_REVOKED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} revoked access permission #{permission_id} on {doc.document_number}.",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.post("/{document_id}/submit-review", response_model=DocumentOut)
def submit_for_review(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_write_access(db, current_user, doc.project_id, doc.department_id, doc=doc)
    if not doc.current_revision_id:
        raise HTTPException(status_code=400, detail="Document has no uploaded revision.")

    current_rev = db.query(DocumentRevision).filter(DocumentRevision.id == doc.current_revision_id).first()
    prev_status = doc.status
    doc.status = "Under Review"
    if current_rev:
        current_rev.approval_status = "Under Review"
    db.add(DocumentStatusHistory(document_id=doc.id, changed_by_id=current_user.id, previous_status=prev_status, new_status="Under Review", comment="Submitted for review"))
    record_engineering_change(
        db,
        project_id=doc.project_id,
        department_id=doc.department_id,
        document_id=doc.id,
        revision_id=current_rev.id if current_rev else None,
        task_id=None,
        change_type="Submission",
        document_name=doc.title,
        revision_number=current_rev.revision_number if current_rev else None,
        comment=f"Submitted {doc.document_number} for review.",
        changed_by_id=current_user.id,
        event_key=f"doc_submit:{doc.id}:{current_rev.id if current_rev else 0}",
    )

    notify_project_stakeholders(
        db=db,
        project_id=doc.project_id,
        event_type="DOC_SUBMITTED",
        title=f"Document Submitted: {doc.document_number}",
        message=f"{current_user.full_name} submitted '{doc.title}' (Rev {current_rev.revision_number if current_rev else ''}) for review.",
        exclude_user_id=current_user.id,
        entity_type="document",
        entity_id=doc.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_SUBMITTED",
        entity_type="document",
        entity_id=doc.id,
        details=f"Submitted {doc.document_number} Rev {current_rev.revision_number if current_rev else ''} for review.",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.post("/{document_id}/review", response_model=DocumentOut)
def review_document(
    document_id: int,
    payload: DocumentReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_involved_dept_admin(db, current_user, doc.project_id, oversight_flag="can_view_confidential_docs")
    assert_document_view_access(db, current_user, doc)

    if payload.decision not in VALID_REVIEW_DECISIONS:
        raise HTTPException(status_code=400, detail="Invalid review decision.")
    if payload.decision in ("Rejected", "Revision Required", "Changes Required") and not (payload.remarks and payload.remarks.strip()):
        raise HTTPException(status_code=400, detail="Remarks are required when rejecting or requesting changes.")
    if not doc.current_revision_id:
        raise HTTPException(status_code=400, detail="No active revision to review.")

    current_rev = db.query(DocumentRevision).filter(DocumentRevision.id == doc.current_revision_id).first()
    prev_status = doc.status
    prev_progress = doc.progress_percent
    new_status = payload.decision

    review = DocumentReview(
        document_id=doc.id,
        revision_id=current_rev.id,
        reviewer_id=current_user.id,
        decision=payload.decision,
        remarks=payload.remarks.strip() if payload.remarks else None,
        previous_status=prev_status,
        new_status=new_status,
        reviewed_at=datetime.now(timezone.utc),
    )
    db.add(review)

    doc.status = new_status
    doc.last_updated_by_id = current_user.id
    if new_status == "Approved":
        doc.progress_percent = 100
        doc.actual_completion_date = doc.actual_completion_date or date.today()
    current_rev.approval_status = new_status
    db.add(DocumentStatusHistory(document_id=doc.id, changed_by_id=current_user.id, previous_status=prev_status, new_status=new_status, previous_progress=prev_progress, new_progress=doc.progress_percent, previous_expected_date=doc.expected_completion_date, new_expected_date=doc.expected_completion_date, comment=review.remarks))
    recalculate_project_completion(db, doc.project_id)

    notify_users(
        db=db,
        user_ids=[doc.created_by_id, current_rev.uploaded_by_id],
        event_type=f"DOC_{new_status.upper().replace(' ', '_')}",
        title=f"{doc.document_number} Rev {current_rev.revision_number}: {new_status}",
        message=f"{current_user.full_name} marked '{doc.title}' as {new_status}. Remarks: {review.remarks or 'None'}",
        exclude_user_id=current_user.id,
        project_id=doc.project_id,
        entity_type="document",
        entity_id=doc.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_REVIEWED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} set {doc.document_number} Rev {current_rev.revision_number} -> {new_status}.",
    )
    db.commit()
    return serialize_document(db, _load_doc(db, doc.id), include_history=True)


@router.get("/{document_id}/revisions/{revision_id}/download")
def download_revision(
    document_id: int,
    revision_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_download_access(db, current_user, doc)

    rev = (
        db.query(DocumentRevision)
        .filter(DocumentRevision.id == revision_id, DocumentRevision.document_id == document_id)
        .first()
    )
    if not rev:
        raise HTTPException(status_code=404, detail="Document revision not found.")

    file_path = storage_service.resolve_path(rev.file_path)
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored revision file not found.")

    return FileResponse(
        path=str(file_path),
        filename=rev.file_name,
        media_type=rev.mime_type or "application/octet-stream",
    )


@router.get("/{document_id}/comments", response_model=List[CommentOut])
def list_document_comments(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_download_access(db, current_user, doc)

    comments = (
        db.query(Comment)
        .options(joinedload(Comment.author).joinedload(User.role), joinedload(Comment.department))
        .filter(Comment.entity_type == "document", Comment.entity_id == document_id)
        .order_by(Comment.created_at.asc())
        .all()
    )
    return [
        CommentOut(
            id=c.id,
            entity_type=c.entity_type,
            entity_id=c.entity_id,
            project_id=c.project_id,
            department_name=c.department.name if c.department else None,
            author_id=c.author_id,
            author_name=c.author.full_name if c.author else "",
            author_role=c.author.role.name if c.author and c.author.role else "",
            body=c.body,
            created_at=c.created_at,
        )
        for c in comments
    ]


@router.post("/{document_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_document_comment(
    document_id: int,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _load_doc(db, document_id)
    assert_document_download_access(db, current_user, doc)

    comment = Comment(
        entity_type="document",
        entity_id=document_id,
        project_id=doc.project_id,
        department_id=current_user.department_id,
        author_id=current_user.id,
        body=payload.body.strip(),
    )
    db.add(comment)
    db.flush()

    notify_users(
        db=db,
        user_ids=[doc.created_by_id],
        event_type="DOCUMENT_COMMENT",
        title=f"Comment on {doc.document_number}",
        message=f"{current_user.full_name}: {comment.body[:140]}",
        exclude_user_id=current_user.id,
        project_id=doc.project_id,
        entity_type="document",
        entity_id=doc.id,
    )
    log_activity(
        db=db,
        actor_id=current_user.id,
        project_id=doc.project_id,
        department_id=doc.department_id,
        action="DOCUMENT_COMMENT_ADDED",
        entity_type="document",
        entity_id=doc.id,
        details=f"{current_user.full_name} commented on {doc.document_number}.",
    )
    db.commit()
    return CommentOut(
        id=comment.id,
        entity_type=comment.entity_type,
        entity_id=comment.entity_id,
        project_id=comment.project_id,
        department_name=current_user.department.name if current_user.department else None,
        author_id=current_user.id,
        author_name=current_user.full_name,
        author_role=current_user.role.name if current_user.role else "",
        body=comment.body,
        created_at=comment.created_at,
    )
