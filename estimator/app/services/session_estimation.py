import structlog
from pydantic import BaseModel

from app.attachments import ExtractedAttachment, render_attachments
from app.guardrails.input import check_input
from app.guardrails.output import enforce_scope_response
from app.prompts import render_session_estimation_prompt
from app.schemas.estimation import EstimationDraft, EstimationRequest, EstimationResult
from app.services.llm_wrapper import LLMWrapper
from app.sessions.metadata_extractor import MetadataExtractor
from app.sessions.models import ProjectMetadata, Session

log = structlog.get_logger()


class SessionEstimationResponse(BaseModel):
    session_id: str
    result: EstimationResult
    prompt_version: str
    project_metadata: ProjectMetadata
    history_turns: int
    attachments: list[str]


class SessionEstimationService:
    def __init__(
        self,
        *,
        llm_wrapper: LLMWrapper,
        metadata_extractor: MetadataExtractor,
        openai_client=None,
        prompt_version: str = "v2",
    ) -> None:
        self.llm_wrapper = llm_wrapper
        self.metadata_extractor = metadata_extractor
        self.openai_client = openai_client
        self.prompt_version = prompt_version

    def estimate(
        self,
        session: Session,
        request: EstimationRequest,
        attachments: list[ExtractedAttachment],
    ) -> SessionEstimationResponse:
        attachments_text = render_attachments(attachments)
        check_input(
            "\n\n".join(filter(None, [request.description, attachments_text])),
            openai_client=self.openai_client,
        )

        system_prompt, user_message = render_session_estimation_prompt(
            request,
            metadata=session.metadata,
            attachments=attachments_text,
            version=self.prompt_version,
        )
        messages = session.history.to_messages_list(system_prompt)
        messages.append({"role": "user", "content": user_message})

        draft, meta = self.llm_wrapper.complete_structured_chat(
            messages=messages, response_model=EstimationDraft
        )
        result = enforce_scope_response(draft.to_result())
        assistant_message = result.model_dump_json()

        session.history.add_turn(
            user=_history_user_message(request.description, attachments),
            assistant=assistant_message,
        )
        session.metadata = self.metadata_extractor.update(
            session.metadata, user_message=user_message, assistant_message=assistant_message
        )

        log.info(
            "session_estimation_generated",
            session_id=session.session_id,
            history_turns=len(session.history),
            messages_sent=len(messages),
            attachments=len(attachments),
            total_cost_eur=result.total_cost_eur,
            **meta,
        )
        return SessionEstimationResponse(
            session_id=session.session_id,
            result=result,
            prompt_version=self.prompt_version,
            project_metadata=session.metadata,
            history_turns=len(session.history),
            attachments=[a.filename for a in attachments],
        )


def _history_user_message(transcript: str, attachments: list[ExtractedAttachment]) -> str:
    if not attachments:
        return transcript
    names = ", ".join(a.filename for a in attachments)
    return f"{transcript}\n\n[attachments sent in this turn: {names}]"
