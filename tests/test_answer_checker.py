from __future__ import annotations

import asyncio

from answer_checker import AnswerChecker, normalize_answer
from models import CheckResult, Exercise


class FakeOpenChecker:
    async def check_open_answer(self, **kwargs):
        return CheckResult(
            correct=True,
            feedback_en="Good sentence.",
            feedback_ru="Хорошее предложение.",
        )


def test_normalize_answer() -> None:
    assert normalize_answer("  I’m   working. ") == "i'm working"


def test_closed_answer_is_checked_without_api() -> None:
    exercise = Exercise(
        id="x",
        exercise_type="fill_gap",
        prompt_en="Complete",
        prompt_ru="Заполните",
        accepted_answers=("am working", "I'm working"),
    )

    async def scenario() -> None:
        result = await AnswerChecker().check(exercise, "AM WORKING!", FakeOpenChecker(), [])
        assert result.correct is True

    asyncio.run(scenario())


def test_open_answer_uses_api_checker() -> None:
    exercise = Exercise(
        id="x",
        exercise_type="open",
        prompt_en="Write a sentence",
        prompt_ru="Напишите предложение",
    )

    async def scenario() -> None:
        result = await AnswerChecker().check(exercise, "I am reading.", FakeOpenChecker(), [])
        assert result.correct is True

    asyncio.run(scenario())

