MAX_TURNS = 6


async def test_history_sent_to_llm_never_exceeds_max_turns(session_client, fake_llm):
    session_id = (await session_client.post("/sessions")).json()["session_id"]

    for turn in range(8):
        response = await session_client.post(
            f"/sessions/{session_id}/estimate",
            data={"transcript": f"Turn {turn}: refine the scope of the routing portal."},
        )
        assert response.status_code == 200

    for messages in fake_llm.chat_calls:
        previous_turns = (len(messages) - 2) // 2
        assert messages[0]["role"] == "system"
        assert previous_turns <= MAX_TURNS

    last_call = fake_llm.chat_calls[-1]
    assert len(last_call) == 1 + 2 * MAX_TURNS + 1
    assert "Turn 1:" in last_call[1]["content"]
    assert all("Turn 0:" not in m["content"] for m in last_call)
    assert response.json()["history_turns"] == MAX_TURNS
