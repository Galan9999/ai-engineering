from tests.conftest import make_pdf


TRANSCRIPT = "Internal portal for a logistics company to track delivery routes."


async def test_pdf_attachment_changes_the_estimation(session_client, fake_llm):
    plain_id = (await session_client.post("/sessions")).json()["session_id"]
    with_pdf_id = (await session_client.post("/sessions")).json()["session_id"]
    pdf = make_pdf("Technical spec. The client requires a SOC 2 compliance audit before launch.")

    plain = await session_client.post(
        f"/sessions/{plain_id}/estimate", data={"transcript": TRANSCRIPT}
    )
    with_pdf = await session_client.post(
        f"/sessions/{with_pdf_id}/estimate",
        data={"transcript": TRANSCRIPT},
        files=[("attachments", ("spec.pdf", pdf, "application/pdf"))],
    )

    assert with_pdf.status_code == 200
    assert with_pdf.json()["attachments"] == ["spec.pdf"]
    assert "--- attachment: spec.pdf ---" in fake_llm.chat_calls[1][-1]["content"]
    assert "SOC 2 compliance audit" in fake_llm.chat_calls[1][-1]["content"]
    assert with_pdf.json()["result"]["total_cost_eur"] > plain.json()["result"]["total_cost_eur"]


async def test_unsupported_attachment_is_rejected(session_client):
    session_id = (await session_client.post("/sessions")).json()["session_id"]

    response = await session_client.post(
        f"/sessions/{session_id}/estimate",
        data={"transcript": TRANSCRIPT},
        files=[("attachments", ("notes.txt", b"hello", "text/plain"))],
    )

    assert response.status_code == 415
    assert response.json()["detail"]["filename"] == "notes.txt"
