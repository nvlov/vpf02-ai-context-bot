from __future__ import annotations

import asyncio
import json
from pathlib import Path

from lesson_service import LessonService
from models import UnitContent


PROJECT_DIR = Path(__file__).resolve().parents[1]


def test_catalog_contains_all_145_units() -> None:
    service = LessonService()
    assert len(service.units) == 145
    assert [item.id for item in service.units] == list(range(1, 146))
    assert len(service.sections) == 16


def test_static_units_are_valid() -> None:
    service = LessonService()
    assert service.validate_static_units() == (1, 2, 3)


class FakeGenerator:
    def __init__(self) -> None:
        self.calls = 0

    async def generate_unit_content(self, item):
        self.calls += 1
        with (PROJECT_DIR / "content" / "units" / "unit_001.json").open(
            "r", encoding="utf-8"
        ) as stream:
            data = json.load(stream)
        data["unit_id"] = item.id
        data["title"] = item.title
        data["section"] = item.section
        return UnitContent.from_dict(data)


def test_dynamic_unit_is_cached_in_memory() -> None:
    service = LessonService()
    generator = FakeGenerator()

    async def scenario() -> None:
        first = await service.get_unit(4, generator)
        second = await service.get_unit(4, generator)
        assert first is second
        assert first.unit_id == 4

    asyncio.run(scenario())
    assert generator.calls == 1

