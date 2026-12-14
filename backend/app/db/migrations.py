from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


COLUMN_MIGRATIONS = {
    "roles": [
        ("role_level", "INTEGER NOT NULL DEFAULT 2"),
    ],
    "users": [
        ("is_deleted", "BOOLEAN NOT NULL DEFAULT 0"),
        ("deleted_at", "DATETIME"),
        ("theme_preference", "VARCHAR(20) NOT NULL DEFAULT 'system'"),
    ],
    "projects": [
        ("is_deleted", "BOOLEAN NOT NULL DEFAULT 0"),
        ("deleted_at", "DATETIME"),
        ("deleted_by_id", "INTEGER"),
        ("deletion_reason", "TEXT"),
    ],
    "project_departments": [
        ("completed_at", "DATETIME"),
        ("completed_by_id", "INTEGER"),
        ("handover_notes", "TEXT"),
        ("handover_acknowledged_at", "DATETIME"),
        ("handover_acknowledged_by_id", "INTEGER"),
    ],
    "project_milestones": [
        ("milestone_type", "VARCHAR(40) NOT NULL DEFAULT 'STANDARD'"),
        ("preceding_department", "VARCHAR(80)"),
        ("completed_at", "DATETIME"),
        ("assigned_engineer_id", "INTEGER"),
        ("responsible_manager_id", "INTEGER"),
        ("progress_percent", "INTEGER NOT NULL DEFAULT 0"),
        ("weight", "FLOAT NOT NULL DEFAULT 1.0"),
        ("priority", "VARCHAR(30) NOT NULL DEFAULT 'Medium'"),
        ("start_date", "DATE"),
        ("actual_start_date", "DATE"),
        ("current_work_description", "TEXT"),
        ("latest_progress_update", "TEXT"),
        ("dependencies", "TEXT"),
        ("blocker_description", "TEXT"),
        ("pending_inputs", "TEXT"),
        ("last_updated_by_id", "INTEGER"),
        ("is_project_timeline", "BOOLEAN DEFAULT 0 NOT NULL"),
    ],
    "documents": [
        ("is_placeholder_card", "BOOLEAN NOT NULL DEFAULT 0"),
        ("card_order", "INTEGER NOT NULL DEFAULT 0"),
        ("missing_input_reason", "TEXT"),
        ("waiting_for_department_id", "INTEGER"),
        ("assigned_engineer_id", "INTEGER"),
        ("responsible_manager_id", "INTEGER"),
        ("progress_percent", "INTEGER NOT NULL DEFAULT 0"),
        ("weight", "FLOAT NOT NULL DEFAULT 1.0"),
        ("priority", "VARCHAR(30) NOT NULL DEFAULT 'Medium'"),
        ("planned_start_date", "DATE"),
        ("expected_completion_date", "DATE"),
        ("actual_start_date", "DATE"),
        ("actual_completion_date", "DATE"),
        ("current_work_description", "TEXT"),
        ("latest_progress_update", "TEXT"),
        ("dependencies", "TEXT"),
        ("blocker_description", "TEXT"),
        ("last_updated_by_id", "INTEGER"),
    ],
    "document_revisions": [
        ("sub_category", "VARCHAR(80)"),
    ],
    "document_permissions": [
        ("target_role_level", "INTEGER"),
        ("can_download", "BOOLEAN NOT NULL DEFAULT 1"),
        ("access_level", "VARCHAR(30) NOT NULL DEFAULT 'View'"),
    ],
    "document_status_history": [
        ("previous_progress", "INTEGER"),
        ("new_progress", "INTEGER"),
        ("previous_expected_date", "DATE"),
        ("new_expected_date", "DATE"),
    ],
    "time_entries": [
        ("document_id", "INTEGER"),
    ],
    "activities": [
        ("completion_notes", "TEXT"),
    ],
    "documents": [
        ("source_document_id", "INTEGER"),
    ],
    "customer_inputs": [
        ("title", "VARCHAR(220)"),
        ("converted_task_id", "INTEGER"),
    ],
    "project_tasks": [
        ("source_client_input_id", "INTEGER"),
    ],
}


def ensure_schema_columns(engine: Engine) -> None:
    """Safely add new columns to existing tables without losing existing data."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    is_pg = engine.dialect.name == "postgresql"

    with engine.begin() as conn:
        for table_name, cols in COLUMN_MIGRATIONS.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, col_type in cols:
                if col_name in existing_cols:
                    continue
                ddl_type = col_type
                if is_pg:
                    ddl_type = (
                        col_type.replace("DATETIME", "TIMESTAMP WITH TIME ZONE")
                        .replace("DEFAULT 0", "DEFAULT FALSE")
                    )
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {ddl_type}"))

        if "roles" in existing_tables:
            conn.execute(text("UPDATE roles SET role_level = 0 WHERE name = 'super_admin'"))
            conn.execute(text("UPDATE roles SET role_level = 1 WHERE name = 'department_admin'"))
            conn.execute(text("UPDATE roles SET role_level = 2 WHERE name = 'employee'"))


def consolidate_customer_data_cards(engine: Engine) -> None:
    """
    Safely migrate existing 'BOM – Automation', 'BOM – Mechanical', and 'I/O Budget'
    Sales cards into a single consolidated 'Customer Data' card per project while
    preserving all uploaded files, revisions, comments, reviews, and status history.
    """
    inspector = inspect(engine)
    if "documents" not in set(inspector.get_table_names()) or "departments" not in set(inspector.get_table_names()):
        return

    legacy_titles = ("BOM – Automation", "BOM – Mechanical", "I/O Budget")
    with engine.begin() as conn:
        sales_row = conn.execute(text("SELECT id FROM departments WHERE code = 'SALES'")).fetchone()
        if not sales_row:
            return
        sales_dept_id = sales_row[0]

        proj_rows = conn.execute(
            text(
                "SELECT DISTINCT project_id FROM documents WHERE department_id = :dept_id "
                "AND title IN ('BOM – Automation', 'BOM – Mechanical', 'I/O Budget')"
            ),
            {"dept_id": sales_dept_id},
        ).fetchall()

        for (project_id,) in proj_rows:
            cdata = conn.execute(
                text(
                    "SELECT id, current_revision_id, status FROM documents "
                    "WHERE project_id = :pid AND department_id = :dept_id AND title = 'Customer Data'"
                ),
                {"pid": project_id, "dept_id": sales_dept_id},
            ).fetchone()

            legacy_docs = conn.execute(
                text(
                    "SELECT id, title, document_number, created_by_id, current_revision_id, status "
                    "FROM documents WHERE project_id = :pid AND department_id = :dept_id "
                    "AND title IN ('BOM – Automation', 'BOM – Mechanical', 'I/O Budget') "
                    "ORDER BY id ASC"
                ),
                {"pid": project_id, "dept_id": sales_dept_id},
            ).fetchall()

            if not legacy_docs:
                continue

            if not cdata:
                first_id, first_title, first_num, created_by_id, cur_rev_id, cur_status = legacy_docs[0]
                code_row = conn.execute(
                    text("SELECT project_code FROM projects WHERE id = :pid"),
                    {"pid": project_id},
                ).fetchone()
                slug = (code_row[0] if code_row else str(project_id)).replace("PRJ-", "").replace("-", "")
                cdata_num = f"SLS-{slug}-CDATA"
                conn.execute(
                    text(
                        "UPDATE documents SET title = 'Customer Data', category = 'Customer Data', "
                        "document_number = :num, card_order = 4 WHERE id = :id"
                    ),
                    {"num": cdata_num, "id": first_id},
                )
                conn.execute(
                    text(
                        "UPDATE document_revisions SET sub_category = :sub "
                        "WHERE document_id = :id AND (sub_category IS NULL OR sub_category = '')"
                    ),
                    {"sub": first_title, "id": first_id},
                )
                target_id = first_id
                to_merge = legacy_docs[1:]
            else:
                target_id = cdata[0]
                to_merge = legacy_docs

            for old_id, old_title, _, _, old_rev_id, old_status in to_merge:
                conn.execute(
                    text(
                        "UPDATE document_revisions SET sub_category = COALESCE(NULLIF(sub_category, ''), :sub) "
                        "WHERE document_id = :old_id"
                    ),
                    {"sub": old_title, "old_id": old_id},
                )
                # Ensure unique revision numbers inside consolidated Customer Data card
                old_revs = conn.execute(
                    text("SELECT id, revision_number FROM document_revisions WHERE document_id = :old_id"),
                    {"old_id": old_id},
                ).fetchall()
                existing_revs = {
                    r[0]
                    for r in conn.execute(
                        text("SELECT revision_number FROM document_revisions WHERE document_id = :tid"),
                        {"tid": target_id},
                    ).fetchall()
                }
                tag = "BOMA" if "Automation" in old_title else ("BOMM" if "Mechanical" in old_title else "IOB")
                for rev_id, rev_num in old_revs:
                    new_rev_num = rev_num
                    if new_rev_num in existing_revs:
                        new_rev_num = f"{tag}-{rev_num}"
                    while new_rev_num in existing_revs:
                        new_rev_num = f"{new_rev_num}*"
                    existing_revs.add(new_rev_num)
                    conn.execute(
                        text("UPDATE document_revisions SET document_id = :tid, revision_number = :rnum WHERE id = :rid"),
                        {"tid": target_id, "rnum": new_rev_num, "rid": rev_id},
                    )

                for tbl in ("document_reviews", "document_status_history", "document_permissions"):
                    if tbl in set(inspector.get_table_names()):
                        conn.execute(
                            text(f"UPDATE {tbl} SET document_id = :tid WHERE document_id = :old_id"),
                            {"tid": target_id, "old_id": old_id},
                        )
                if "comments" in set(inspector.get_table_names()):
                    conn.execute(
                        text("UPDATE comments SET entity_id = :tid WHERE entity_type = 'document' AND entity_id = :old_id"),
                        {"tid": target_id, "old_id": old_id},
                    )
                if "time_entries" in set(inspector.get_table_names()):
                    conn.execute(
                        text("UPDATE time_entries SET document_id = :tid WHERE document_id = :old_id"),
                        {"tid": target_id, "old_id": old_id},
                    )

                if old_rev_id:
                    conn.execute(
                        text(
                            "UPDATE documents SET current_revision_id = COALESCE(current_revision_id, :rev_id) "
                            "WHERE id = :tid"
                        ),
                        {"rev_id": old_rev_id, "tid": target_id},
                    )

                conn.execute(text("DELETE FROM documents WHERE id = :old_id"), {"old_id": old_id})
