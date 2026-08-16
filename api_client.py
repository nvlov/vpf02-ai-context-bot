from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from openai import APIConnectionError, APIStatusError, AsyncOpenAI

from config import Settings
from models import CheckResult, UnitCatalogItem, UnitContent, UsageRecord


logger = logging.getLogger(__name__)


class ProxyAPIError(RuntimeError):
    pass


class ProxyAPIClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = AsyncOpenAI(
            api_key=settings.proxyapi_api_key,
            base_url=settings.proxyapi_base_url,
            timeout=settings.request_timeout_seconds,
        )

    async def close(self) -> None:
        await self.client.close()

    async def generate_unit_content(self, item: UnitCatalogItem) -> UnitContent:
        system_prompt = (
            "You are an English grammar course editor. Return JSON only. "
            "Create original bilingual teaching material; do not quote or imitate a textbook passage. "
            "Target B1-B2 learners. Keep explanations precise and exercises unambiguous."
        )
        user_prompt = f"""
Create one grammar unit from this curriculum specification:
- unit_id: {item.id}
- title: {item.title}
- section: {item.section}

Return one JSON object with exactly these fields:
unit_id, title, section, explanation_en, explanation_ru, examples, exercises.
examples: 3 objects with fields en and ru.
exercises: exactly 5 objects:
- two type=choice with 3 choices and one accepted answer;
- two type=fill_gap with no choices and one or more accepted answers;
- one type=open with no choices and no accepted answers.
Every exercise must contain id, type, prompt_en, prompt_ru, choices,
accepted_answers, hint_en, hint_ru, rule_en, rule_ru.
Use ids in the form {item.id}-01 through {item.id}-05.
All examples and exercises must be newly written and must test the grammar named in the title.
Keep each explanation under 900 characters and each example, prompt, hint, and rule under
240 characters so the complete lesson fits comfortably in Telegram messages.
""".strip()
        response = await self._chat_json(
            operation="generate_unit",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_completion_tokens=self.settings.unit_max_completion_tokens,
        )
        response["unit_id"] = item.id
        response["title"] = item.title
        response["section"] = item.section
        try:
            return UnitContent.from_dict(response)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProxyAPIError(f"ProxyAPI вернул некорректную структуру Unit {item.id}: {exc}") from exc

    async def check_open_answer(
        self,
        exercise_prompt_en: str,
        exercise_prompt_ru: str,
        rule_en: str,
        rule_ru: str,
        answer: str,
        history: list[dict[str, str]],
    ) -> CheckResult:
        system_prompt = (
            "You are a careful English grammar teacher. Evaluate only the requested grammar point. "
            "Return JSON only and never invent errors."
        )
        recent_context = history[-6:]
        user_prompt = json.dumps(
            {
                "task_en": exercise_prompt_en,
                "task_ru": exercise_prompt_ru,
                "rule_en": rule_en,
                "rule_ru": rule_ru,
                "student_answer": answer,
                "recent_context": recent_context,
                "required_output": {
                    "correct": "boolean",
                    "feedback_en": "short explanation",
                    "feedback_ru": "short explanation",
                    "corrected_answer": "empty if correct, otherwise a corrected example",
                },
            },
            ensure_ascii=False,
        )
        data = await self._chat_json(
            operation="check_answer",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_completion_tokens=self.settings.check_max_completion_tokens,
        )
        try:
            correct = data["correct"]
            if not isinstance(correct, bool):
                raise TypeError("correct must be a boolean")
            return CheckResult(
                correct=correct,
                feedback_en=str(data["feedback_en"]).strip(),
                feedback_ru=str(data["feedback_ru"]).strip(),
                corrected_answer=str(data.get("corrected_answer", "")).strip(),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProxyAPIError(f"ProxyAPI вернул некорректную проверку: {exc}") from exc

    async def answer_grammar_question(
        self,
        question: str,
        history: list[dict[str, str]],
    ) -> tuple[str, str]:
        data = await self._chat_json(
            operation="grammar_question",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a concise English grammar tutor. Answer the learner's "
                        "question in English and Russian. Return JSON only with string fields "
                        "answer_en and answer_ru. Do not quote any textbook."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {"question": question, "recent_context": history[-6:]},
                        ensure_ascii=False,
                    ),
                },
            ],
            max_completion_tokens=self.settings.check_max_completion_tokens,
        )
        try:
            answer_en = str(data["answer_en"]).strip()
            answer_ru = str(data["answer_ru"]).strip()
            if not answer_en or not answer_ru:
                raise ValueError("empty bilingual answer")
            return answer_en, answer_ru
        except (KeyError, TypeError, ValueError) as exc:
            raise ProxyAPIError(f"ProxyAPI вернул некорректный ответ на вопрос: {exc}") from exc

    async def _chat_json(
        self,
        operation: str,
        messages: list[dict[str, str]],
        max_completion_tokens: int,
    ) -> dict[str, Any]:
        logger.info(
            "ProxyAPI request operation=%s model=%s temperature=%s max_completion_tokens=%s",
            operation,
            self.settings.proxyapi_model,
            self.settings.temperature,
            max_completion_tokens,
        )
        try:
            response = await self.client.chat.completions.create(
                model=self.settings.proxyapi_model,
                messages=messages,
                temperature=self.settings.temperature,
                max_completion_tokens=max_completion_tokens,
                response_format={"type": "json_object"},
            )
        except APIStatusError as exc:
            logger.error("ProxyAPI status error operation=%s status=%s", operation, exc.status_code)
            raise ProxyAPIError(f"ProxyAPI вернул HTTP {exc.status_code}") from exc
        except APIConnectionError as exc:
            logger.error("ProxyAPI connection error operation=%s", operation)
            raise ProxyAPIError("Нет соединения с ProxyAPI") from exc

        if not response.choices or not response.choices[0].message.content:
            raise ProxyAPIError("ProxyAPI вернул пустой ответ")
        self._write_usage(operation, response)
        try:
            return json.loads(response.choices[0].message.content)
        except json.JSONDecodeError as exc:
            raise ProxyAPIError("ProxyAPI вернул невалидный JSON") from exc

    def _write_usage(self, operation: str, response: Any) -> None:
        usage = response.usage
        record = UsageRecord(
            operation=operation,
            model=self.settings.proxyapi_model,
            prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            total_tokens=int(getattr(usage, "total_tokens", 0) or 0),
            response_id=str(getattr(response, "id", "")),
        )
        path: Path = self.settings.usage_log_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record.__dict__, ensure_ascii=False) + "\n")
