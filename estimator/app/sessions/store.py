from app.sessions.models import DEFAULT_MAX_TURNS, ConversationHistory, Session


class SessionNotFound(KeyError):
    pass


class SessionStore:
    def __init__(self, max_turns: int = DEFAULT_MAX_TURNS) -> None:
        self.max_turns = max_turns
        self._sessions: dict[str, Session] = {}

    def create(self) -> Session:
        session = Session(history=ConversationHistory(max_turns=self.max_turns))
        self._sessions[session.session_id] = session
        return session

    def get(self, session_id: str) -> Session:
        try:
            return self._sessions[session_id]
        except KeyError as exc:
            raise SessionNotFound(session_id) from exc
