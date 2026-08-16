from __future__ import annotations

import re
import unicodedata
from typing import Protocol

from models import CheckResult, Exercise


class OpenAnswerChecker(Protocol):
    async def check_open_answer(
        self,
        exercise_prompt_en: str,
        exercise_prompt_ru: str,
        rule_en: str,
        rule_ru: str,
        answer: str,
        history: list[dict[str, str]],
    ) -> CheckResult: ...


def normalize_answer(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    normalized = normalized.replace("’", "'").replace("‘", "'")
    normalized = re.sub(r"\s+", " ", normalized.strip().lower())
    return normalized.rstrip(".!?")


class AnswerChecker:
    async def check(
        self,
        exercise: Exercise,
        answer: str,
        api_client: OpenAnswerChecker,
        history: list[dict[str, str]],
    ) -> CheckResult:
        if exercise.exercise_type == "open":
            return await api_client.check_open_answer(
                exercise_prompt_en=exercise.prompt_en,
                exercise_prompt_ru=exercise.prompt_ru,
                rule_en=exercise.rule_en,
                rule_ru=exercise.rule_ru,
                answer=answer,
                history=history,
            )

        normalized = normalize_answer(answer)
        accepted = {normalize_answer(value) for value in exercise.accepted_answers}
        if normalized in accepted:
            return CheckResult(
                correct=True,
                feedback_en="Correct. The target form is used appropriately.",
                feedback_ru="Верно. Нужная грамматическая форма использована правильно.",
            )
        return CheckResult(
            correct=False,
            feedback_en=exercise.rule_en or "Review the target rule and try again.",
            feedback_ru=exercise.rule_ru or "Повторите правило и попробуйте ещё раз.",
            corrected_answer=exercise.accepted_answers[0],
        )

