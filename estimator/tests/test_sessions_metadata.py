async def _new_session(client) -> str:
    response = await client.post("/sessions")
    assert response.status_code == 201
    return response.json()["session_id"]


async def test_metadata_is_updated_across_two_turns(session_client, fake_llm):
    session_id = await _new_session(session_client)

    first = await session_client.post(
        f"/sessions/{session_id}/estimate",
        data={"transcript": "We want to build Rutas, a delivery routing tool with a FastAPI API."},
    )
    assert first.status_code == 200
    assert first.json()["project_metadata"]["project_name"] == "Rutas"
    assert first.json()["project_metadata"]["mentioned_technologies"] == ["FastAPI"]

    second = await session_client.post(
        f"/sessions/{session_id}/estimate",
        data={"transcript": "Add a React dashboard; the team will be three people."},
    )
    metadata = second.json()["project_metadata"]
    assert metadata["project_name"] == "Rutas"
    assert metadata["mentioned_technologies"] == ["FastAPI", "React"]
    assert metadata["assumed_team_size"] == 3
    assert second.json()["history_turns"] == 2

    second_system_prompt = fake_llm.chat_calls[1][0]["content"]
    assert "- Project name: Rutas" in second_system_prompt
    first_system_prompt = fake_llm.chat_calls[0][0]["content"]
    assert "Project name:" not in first_system_prompt


async def test_get_session_exposes_metadata(session_client):
    session_id = await _new_session(session_client)
    await session_client.post(
        f"/sessions/{session_id}/estimate",
        data={"transcript": "We want to build Rutas, a delivery routing tool."},
    )

    info = (await session_client.get(f"/sessions/{session_id}")).json()

    assert info["project_metadata"]["project_name"] == "Rutas"
    assert info["history_turns"] == 1
    assert info["max_turns"] == 6


async def test_unknown_session_returns_404(session_client):
    response = await session_client.post(
        "/sessions/does-not-exist/estimate",
        data={"transcript": "A transcript long enough to pass validation."},
    )
    assert response.status_code == 404
