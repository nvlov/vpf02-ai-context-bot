from __future__ import annotations

from models import UserSession


class ContextManager:
    def __init__(self, max_history_messages: int = 12) -> None:
        self._sessions: dict[int, UserSession] = {}
        self.max_history_messages = max_history_messages

    def get(self, user_id: int) -> UserSession:
        return self._sessions.setdefault(user_id, UserSession())

    def start_unit(self, user_id: int, unit_id: int) -> UserSession:
        session = UserSession(unit_id=unit_id)
        self._sessions[user_id] = session
        return session

    def reset(self, user_id: int) -> bool:
        return self._sessions.pop(user_id, None) is not None

    def add_history(self, user_id: int, role: str, content: str) -> None:
        session = self.get(user_id)
        session.history.append({"role": role, "content": content})
        if len(session.history) > self.max_history_messages:
            session.history[:] = session.history[-self.max_history_messages :]

    def mark_correct(self, user_id: int) -> UserSession:
        session = self.get(user_id)
        session.correct_exercises += 1
        session.completed_exercises += 1
        session.exercise_index += 1
        session.attempts_current = 0
        return session

    def mark_incorrect(self, user_id: int) -> UserSession:
        session = self.get(user_id)
        session.attempts_current += 1
        return session

    def skip_after_failed_attempts(self, user_id: int) -> UserSession:
        session = self.get(user_id)
        session.completed_exercises += 1
        session.exercise_index += 1
        session.attempts_current = 0
        return session

