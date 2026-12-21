from io import BytesIO

import httpx
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from fpdf import FPDF

from app.dependencies import get_session_estimation_service, get_session_store
from app.main import app
from app.schemas.estimation import EstimationDraft
from app.services.session_estimation import SessionEstimationService
from app.sessions import ProjectMetadata, SessionStore
from app.sessions.metadata_extractor import MetadataExtractor


@pytest.fixture
def client() -> TestClient:
    """Provide a FastAPI test client configured with the application."""
    return TestClient(app)


COMPLIANCE_MARKER = "SOC 2"


def _phase(name: str, cost: int) -> dict:
    return {
        "name": name,
        "duration_weeks": 2,
        "cost_eur": cost,
        "summary": f"{name} work for the project.",
    }


class FakeLLM:
    primary_model = "fake-model"

    def __init__(self) -> None:
        self.chat_calls: list[list[dict[str, str]]] = []

    def complete_structured_chat(self, *, messages, response_model, **_):
        self.chat_calls.append(messages)
        phases = [_phase("Discovery", 5_000), _phase("Implementation", 20_000)]
        if COMPLIANCE_MARKER in messages[-1]["content"]:
            phases.append(_phase("Compliance audit", 8_000))
        result = EstimationDraft(
            summary="Estimation for the project in progress.",
            confidence_pct=70,
            phases=phases,
        )
        return result, {"model": "fake-model", "provider": "fake", "latency_ms": 1}

    def complete_structured(self, *, user_message, response_model, **_):
        client_turn = user_message.split("<client_turn>")[1].split("</client_turn>")[0]
        facts = ProjectMetadata(
            project_name="Rutas" if "Rutas" in client_turn else None,
            mentioned_technologies=[t for t in ("FastAPI", "React") if t in client_turn],
            assumed_team_size=3 if "three people" in client_turn else None,
        )
        return facts, {"model": "fake-model", "provider": "fake", "latency_ms": 1}


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest_asyncio.fixture
async def session_client(fake_llm: FakeLLM):
    store = SessionStore(max_turns=6)
    service = SessionEstimationService(
        llm_wrapper=fake_llm,
        metadata_extractor=MetadataExtractor(llm_wrapper=fake_llm),
        openai_client=None,
    )
    app.dependency_overrides[get_session_store] = lambda: store
    app.dependency_overrides[get_session_estimation_service] = lambda: service
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.pop(get_session_store, None)
    app.dependency_overrides.pop(get_session_estimation_service, None)


def make_pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 8, text)
    return bytes(pdf.output())


def make_docx(text: str) -> bytes:
    from docx import Document

    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
