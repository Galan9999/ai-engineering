import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ValidationError

from app.attachments import AttachmentError, extract_attachment
from app.dependencies import get_session_estimation_service, get_session_store
from app.guardrails.input import InputGuardrailViolation
from app.schemas.estimation import DetailLevel, EstimationRequest, OutputFormat, ProjectType
from app.services.session_estimation import SessionEstimationResponse, SessionEstimationService
from app.sessions import ProjectMetadata, SessionNotFound, SessionStore

log = structlog.get_logger()

router = APIRouter(prefix="/sessions", tags=["sessions"])


class CreateSessionResponse(BaseModel):
    session_id: str


class SessionInfoResponse(BaseModel):
    session_id: str
    project_metadata: ProjectMetadata
    history_turns: int
    max_turns: int


@router.post("", response_model=CreateSessionResponse, status_code=201)
def create_session(store: SessionStore = Depends(get_session_store)) -> CreateSessionResponse:
    session = store.create()
    log.info("session_created", session_id=session.session_id)
    return CreateSessionResponse(session_id=session.session_id)


@router.get("/{session_id}", response_model=SessionInfoResponse)
def get_session(
    session_id: str, store: SessionStore = Depends(get_session_store)
) -> SessionInfoResponse:
    try:
        session = store.get(session_id)
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc
    return SessionInfoResponse(
        session_id=session.session_id,
        project_metadata=session.metadata,
        history_turns=len(session.history),
        max_turns=session.history.max_turns,
    )


@router.post("/{session_id}/estimate", response_model=SessionEstimationResponse)
async def estimate_in_session(
    session_id: str,
    transcript: str = Form(...),
    attachments: list[UploadFile] = File(default_factory=list),
    project_type: ProjectType = Form(ProjectType.WEB_SAAS),
    detail_level: DetailLevel = Form(DetailLevel.MEDIUM),
    output_format: OutputFormat = Form(OutputFormat.PHASES_TABLE),
    store: SessionStore = Depends(get_session_store),
    service: SessionEstimationService = Depends(get_session_estimation_service),
) -> SessionEstimationResponse:
    try:
        session = store.get(session_id)
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail="Session not found") from exc

    try:
        request = EstimationRequest(
            description=transcript,
            project_type=project_type,
            detail_level=detail_level,
            output_format=output_format,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_url=False)) from exc

    try:
        extracted = [
            extract_attachment(upload.filename or "attachment", await upload.read())
            for upload in attachments
        ]
    except AttachmentError as exc:
        raise HTTPException(
            status_code=415, detail={"filename": exc.filename, "reason": exc.reason}
        ) from exc

    try:
        return service.estimate(session, request, extracted)
    except InputGuardrailViolation as exc:
        raise HTTPException(
            status_code=400, detail={"reason": exc.reason, "message": exc.message}
        ) from exc
    except Exception as exc:
        log.error(
            "session_estimation_error",
            session_id=session_id,
            error_type=type(exc).__name__,
            error=str(exc)[:400],
        )
        raise HTTPException(status_code=502, detail="Upstream LLM call failed") from exc
