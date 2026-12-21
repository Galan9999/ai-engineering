import pytest

from app.sessions import ConversationHistory, ProjectMetadata, SessionNotFound, SessionStore


def test_window_keeps_only_last_n_turns():
    history = ConversationHistory(max_turns=2)
    for i in range(5):
        history.add_turn(f"u{i}", f"a{i}")

    assert [t.user for t in history.turns] == ["u3", "u4"]


def test_messages_list_always_starts_with_system_prompt():
    history = ConversationHistory(max_turns=2)
    history.add_turn("hola", "buenas")

    messages = history.to_messages_list("SYSTEM")

    assert messages == [
        {"role": "system", "content": "SYSTEM"},
        {"role": "user", "content": "hola"},
        {"role": "assistant", "content": "buenas"},
    ]


def test_metadata_merge_keeps_known_facts_and_adds_new_ones():
    current = ProjectMetadata(project_name="Rutas", mentioned_technologies=["FastAPI"])
    update = ProjectMetadata(assumed_team_size=3, mentioned_technologies=["fastapi", "React"])

    merged = current.merge(update)

    assert merged.project_name == "Rutas"
    assert merged.assumed_team_size == 3
    assert merged.mentioned_technologies == ["FastAPI", "React"]


def test_store_creates_and_finds_sessions():
    store = SessionStore(max_turns=4)
    session = store.create()

    assert store.get(session.session_id) is session
    assert session.history.max_turns == 4
    assert session.metadata.is_empty()


def test_store_raises_on_unknown_session():
    with pytest.raises(SessionNotFound):
        SessionStore().get("nope")
