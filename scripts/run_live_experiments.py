from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any, Awaitable, Callable


PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from api_client import ProxyAPIClient
from config import Settings, load_settings
from lesson_service import LessonService


INPUT_RUB_PER_MILLION = 39.0
OUTPUT_RUB_PER_MILLION = 155.0
RESULT_PATH = PROJECT_DIR / "logs" / "live_experiment_results.json"


def calculate_cost(record: dict[str, Any]) -> float:
    return round(
        record["prompt_tokens"] * INPUT_RUB_PER_MILLION / 1_000_000
        + record["completion_tokens"] * OUTPUT_RUB_PER_MILLION / 1_000_000,
        6,
    )


def usage_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


async def execute_call(
    *,
    run_number: int,
    operation: str,
    settings: Settings,
    max_completion_tokens: int,
    action: Callable[[ProxyAPIClient], Awaitable[Any]],
) -> dict[str, Any]:
    before_count = len(usage_records(settings.usage_log_path))
    client = ProxyAPIClient(settings)
    action_error = ""
    try:
        await action(client)
    except Exception as exc:  # The API usage still matters if content validation fails.
        action_error = f"{type(exc).__name__}: {exc}"
    finally:
        await client.close()
    records = usage_records(settings.usage_log_path)
    if len(records) != before_count + 1:
        raise RuntimeError("Usage record was not written exactly once")
    usage = records[-1]
    return {
        "run": run_number,
        "operation": operation,
        "model": settings.proxyapi_model,
        "temperature": settings.temperature,
        "max_completion_tokens": max_completion_tokens,
        "prompt_tokens": usage["prompt_tokens"],
        "completion_tokens": usage["completion_tokens"],
        "total_tokens": usage["total_tokens"],
        "response_id": usage["response_id"],
        "estimated_cost_rub": calculate_cost(usage),
        "outcome": "success" if not action_error else "failed_validation",
        "error": action_error,
    }


async def main(budget_rub: float) -> None:
    if budget_rub <= 0 or budget_rub > 5:
        raise SystemExit("Budget must be greater than 0 and no more than 5 RUB")

    base_settings = load_settings()
    service = LessonService()
    experiments: list[dict[str, Any]] = []

    async def add_experiment(
        operation: str,
        temperature: float,
        max_tokens: int,
        action_factory: Callable[[ProxyAPIClient], Awaitable[Any]],
    ) -> None:
        spent = sum(item["estimated_cost_rub"] for item in experiments)
        worst_next_call = max_tokens * OUTPUT_RUB_PER_MILLION / 1_000_000 + 0.50
        if spent + worst_next_call > budget_rub:
            raise RuntimeError("The approved budget guard stopped the next request")
        settings = replace(
            base_settings,
            temperature=temperature,
            check_max_completion_tokens=max_tokens,
            unit_max_completion_tokens=max_tokens,
        )
        result = await execute_call(
            run_number=len(experiments) + 1,
            operation=operation,
            settings=settings,
            max_completion_tokens=max_tokens,
            action=action_factory,
        )
        experiments.append(result)
        if sum(item["estimated_cost_rub"] for item in experiments) > budget_rub:
            raise RuntimeError("Actual calculated cost exceeded the approved budget")

    await add_experiment(
        "generate_unit_4",
        0.1,
        1800,
        lambda client: service.get_unit(4, client),
    )
    await add_experiment(
        "generate_unit_5",
        0.5,
        1800,
        lambda client: service.get_unit(5, client),
    )

    checks = (
        (0.1, 180, "I have lived here since 2020."),
        (0.1, 250, "I am living here since 2020."),
        (0.2, 180, "She has just finished her work."),
        (0.2, 350, "She just finish her work."),
        (0.5, 250, "Have you ever visited London?"),
        (0.5, 350, "Did you ever visited London?"),
    )
    for index, (temperature, max_tokens, answer) in enumerate(checks, start=1):
        await add_experiment(
            f"check_answer_{index}",
            temperature,
            max_tokens,
            lambda client, student_answer=answer: client.check_open_answer(
                exercise_prompt_en="Write one sentence using the present perfect correctly.",
                exercise_prompt_ru="Напишите одно предложение, правильно используя Present Perfect.",
                rule_en="Use have/has + past participle when the past is connected to the present.",
                rule_ru="Используйте have/has + третью форму, когда прошлое связано с настоящим.",
                answer=student_answer,
                history=[],
            ),
        )

    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "approved_budget_rub": budget_rub,
        "pricing": {
            "input_rub_per_million": INPUT_RUB_PER_MILLION,
            "output_rub_per_million": OUTPUT_RUB_PER_MILLION,
        },
        "experiments": experiments,
        "total_cost_rub": round(
            sum(item["estimated_cost_rub"] for item in experiments), 6
        ),
    }
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with RESULT_PATH.open("w", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget-rub", type=float, required=True)
    arguments = parser.parse_args()
    asyncio.run(main(arguments.budget_rub))
