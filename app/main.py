import uuid
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from sqlalchemy import select, func, text, or_

from app.aws import client
from app.config import settings
from app.db import SessionDep
from app.demo_context import principal, Principal
from app.rag import chat
from app.guardrails import classify_input
from app.memory import save_turns, list_messages, ChatMessage
from app.models import Document, Feedback, AuditEvent, Approval
from app.observability import initialize
from worker.ingest import process_s3_key

initialize()

Base = Path(__file__).resolve().parent

app = FastAPI(
    title = 'Kairo Enterprise Rag',
    docs_url = "/api/docs"
)

app.mount(
    "/static",
    StaticFiles(directory  = Base / "static"),
    name = "static"
)

templates = Jinja2Templates(directory = Base / "templates")

# --------------------------------------------------
# Request Schemas
# --------------------------------------------------
class Upload(BaseModel):
    filename: str = Field(min_length = 1, max_length = 180)


class Ask(BaseModel):
    question: str = Field(min_length = 3, max_length = 2000)
    conversation_id: uuid.UUID | None = None


class FeedbackRequest(BaseModel):
    document_id: str | None = None
    rating: int = Field(ge = -1, le = 1)
    note: str = Field(default = "", max_length = 500)


class CompleteUpload(BaseModel):
    document_id: uuid.UUID


class ApprovalDecision(BaseModel):
    approve: bool
    

# --------------------------------------------------
# Audit Helper
# --------------------------------------------------
def add_audit(session, actor: str, tenant: str, action: str, detail: dict):
    session.add(
        AuditEvent(actor = actor, tenant_id = tenant, action = action, detail = detail)
    ) 

# --------------------------------------------------
# Home and Health
# --------------------------------------------------

@app.get("/", response_class = HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "region": settings().aws_region,
            "mode": "single-workspace demo",
        },
    )


@app.get("/health/live")
def live():
    return {"status": "alive"}


@app.get("/health/ready")
async def ready(session: SessionDep):
    try:
        await session.execute(text("SELECT 1"))
        return {"status": "ready"}

    except Exception as exc:
        raise HTTPException(503, "Database unavailable") from exc       


