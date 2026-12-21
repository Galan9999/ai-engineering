import structlog

from app.prompts import render_metadata_extraction_prompt
from app.services.llm_wrapper import LLMWrapper
from app.sessions.models import ProjectMetadata

log = structlog.get_logger()


class MetadataExtractor:
    def __init__(self, *, llm_wrapper: LLMWrapper, model: str | None = None) -> None:
        self.llm_wrapper = llm_wrapper
        self.model = model

    def update(
        self, current: ProjectMetadata, *, user_message: str, assistant_message: str
    ) -> ProjectMetadata:
        system_prompt, user_prompt = render_metadata_extraction_prompt(
            metadata=current,
            user_message=user_message,
            assistant_message=assistant_message,
        )
        try:
            extracted, meta = self.llm_wrapper.complete_structured(
                system_prompt=system_prompt,
                user_message=user_prompt,
                response_model=ProjectMetadata,
                model_override=self.model,
                max_tokens=800,
                max_retries=2,
            )
        except Exception as exc:
            log.warning(
                "metadata_extraction_failed",
                error_type=type(exc).__name__,
                error=str(exc)[:200],
            )
            return current

        merged = current.merge(extracted)
        log.info(
            "metadata_extracted",
            changed=merged != current,
            technologies=len(merged.mentioned_technologies),
            **meta,
        )
        return merged
