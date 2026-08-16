from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


VALID_EXERCISE_TYPES = {"choice", "fill_gap", "open"}


@dataclass(frozen=True)
class UnitCatalogItem:
    id: int
    title: str
    section: str
    source_reference: str
    content_mode: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UnitCatalogItem":
        item = cls(
            id=int(data["id"]),
            title=str(data["title"]).strip(),
            section=str(data["section"]).strip(),
            source_reference=str(data["source_reference"]).strip(),
            content_mode=str(data["content_mode"]).strip(),
        )
        if item.id < 1 or not item.title or not item.section:
            raise ValueError("Invalid catalog item")
        if item.content_mode not in {"static", "proxyapi_on_demand"}:
            raise ValueError(f"Unsupported content mode: {item.content_mode}")
        return item


@dataclass(frozen=True)
class ExamplePair:
    en: str
    ru: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExamplePair":
        example = cls(en=str(data["en"]).strip(), ru=str(data["ru"]).strip())
        if not example.en or not example.ru:
            raise ValueError("Both example languages are required")
        return example


@dataclass(frozen=True)
class Exercise:
    id: str
    exercise_type: str
    prompt_en: str
    prompt_ru: str
    choices: tuple[str, ...] = ()
    accepted_answers: tuple[str, ...] = ()
    hint_en: str = ""
    hint_ru: str = ""
    rule_en: str = ""
    rule_ru: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Exercise":
        exercise = cls(
            id=str(data["id"]).strip(),
            exercise_type=str(data["type"]).strip(),
            prompt_en=str(data["prompt_en"]).strip(),
            prompt_ru=str(data["prompt_ru"]).strip(),
            choices=tuple(str(value).strip() for value in data.get("choices", [])),
            accepted_answers=tuple(
                str(value).strip() for value in data.get("accepted_answers", [])
            ),
            hint_en=str(data.get("hint_en", "")).strip(),
            hint_ru=str(data.get("hint_ru", "")).strip(),
            rule_en=str(data.get("rule_en", "")).strip(),
            rule_ru=str(data.get("rule_ru", "")).strip(),
        )
        if exercise.exercise_type not in VALID_EXERCISE_TYPES:
            raise ValueError(f"Unsupported exercise type: {exercise.exercise_type}")
        if not exercise.id or not exercise.prompt_en or not exercise.prompt_ru:
            raise ValueError("Exercise id and bilingual prompts are required")
        if exercise.exercise_type == "choice" and len(exercise.choices) < 2:
            raise ValueError("Choice exercise requires at least two choices")
        if exercise.exercise_type != "open" and not exercise.accepted_answers:
            raise ValueError("Closed exercise requires accepted answers")
        return exercise


@dataclass(frozen=True)
class UnitContent:
    unit_id: int
    title: str
    section: str
    explanation_en: str
    explanation_ru: str
    examples: tuple[ExamplePair, ...]
    exercises: tuple[Exercise, ...]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UnitContent":
        unit = cls(
            unit_id=int(data["unit_id"]),
            title=str(data["title"]).strip(),
            section=str(data["section"]).strip(),
            explanation_en=str(data["explanation_en"]).strip(),
            explanation_ru=str(data["explanation_ru"]).strip(),
            examples=tuple(ExamplePair.from_dict(value) for value in data["examples"]),
            exercises=tuple(Exercise.from_dict(value) for value in data["exercises"]),
        )
        if not unit.explanation_en or not unit.explanation_ru:
            raise ValueError("Bilingual explanations are required")
        if len(unit.examples) < 2:
            raise ValueError("At least two examples are required")
        if len(unit.exercises) < 3:
            raise ValueError("At least three exercises are required")
        exercise_ids = [exercise.id for exercise in unit.exercises]
        if len(exercise_ids) != len(set(exercise_ids)):
            raise ValueError("Exercise ids must be unique within a unit")
        return unit


@dataclass(frozen=True)
class CheckResult:
    correct: bool
    feedback_en: str
    feedback_ru: str
    corrected_answer: str = ""


@dataclass(frozen=True)
class UsageRecord:
    operation: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    response_id: str


@dataclass
class UserSession:
    unit_id: int | None = None
    exercise_index: int = 0
    attempts_current: int = 0
    completed_exercises: int = 0
    correct_exercises: int = 0
    history: list[dict[str, str]] = field(default_factory=list)

