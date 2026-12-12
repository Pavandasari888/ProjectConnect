from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    auth,
    customer_inputs,
    dashboard,
    departments,
    documents,
    ecm,
    notifications,
    projects,
    reports,
    system,
    tasks,
    users,
)
from app.core.config import settings
from app.db.base import Base
from app.db.migrations import consolidate_customer_data_cards, ensure_schema_columns
from app.db.seed import seed_database
from app.db.session import SessionLocal, engine
import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.models import Project
from app.services.document_cards import ensure_project_document_cards


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    consolidate_customer_data_cards(engine)
    db = SessionLocal()
    try:
        seed_database(db)
        for p in db.query(Project).filter(Project.is_deleted == False).all():
            ensure_project_document_cards(db, p, p.created_by_id)
        db.commit()
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="2.0.0",
    description="Centralized 4-department enterprise project collaboration platform (Sales, Design, Development, Validation).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["System"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": "2.0.0"}


app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(departments.router, prefix="/api")
app.include_router(system.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(ecm.router, prefix="/api")
app.include_router(customer_inputs.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
