from __future__ import annotations

import asyncio
from types import SimpleNamespace

import bot
from context_manager import ContextManager


class FakeAPI:
    def __init__(self) -> None:
        self.received_history: list[dict[str, str]] = []

    async def answer_grammar_question(self, question, history):
        self.received_history = list(history)
        return "Use have or has plus a past participle.", "Используйте have или has и третью форму."


class FakeMessage:
    def __init__(self) -> None:
        self.answers: list[str] = []

    async def answer(self, text, **kwargs):
        self.answers.append(text)


def test_dialog_message_uses_memory_and_reset(monkeypatch) -> None:
    contexts = ContextManager()
    api = FakeAPI()
    monkeypatch.setattr(bot, "app", SimpleNamespace(contexts=contexts, api=api))
    message = FakeMessage()

    asyncio.run(bot.send_dialog_answer(message, 42, "How do I form Present Perfect?"))

    assert api.received_history == [
        {"role": "user", "content": "How do I form Present Perfect?"}
    ]
    assert contexts.get(42).history == [
        {"role": "user", "content": "How do I form Present Perfect?"},
        {"role": "assistant", "content": "Use have or has plus a past participle."},
    ]
    assert "English" in message.answers[0]
    assert "Русский" in message.answers[0]

    assert contexts.reset(42) is True
    assert contexts.get(42).history == []
