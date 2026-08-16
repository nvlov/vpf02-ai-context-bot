from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from models import UnitCatalogItem, UnitContent


PROJECT_DIR = Path(__file__).resolve().parent


class UnitGenerator(Protocol):
    async def generate_unit_content(self, item: UnitCatalogItem) -> UnitContent: ...


class LessonService:
    def __init__(
        self,
        catalog_path: Path = PROJECT_DIR / "content" / "catalog.json",
        units_dir: Path = PROJECT_DIR / "content" / "units",
    ) -> None:
        self.catalog_path = catalog_path
        self.units_dir = units_dir
        self._catalog = self._load_catalog()
        self._by_id = {item.id: item for item in self._catalog}
        self._cache: dict[int, UnitContent] = {}

    @property
    def units(self) -> tuple[UnitCatalogItem, ...]:
        return self._catalog

    @property
    def sections(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(item.section for item in self._catalog))

    def get_catalog_item(self, unit_id: int) -> UnitCatalogItem:
        try:
            return self._by_id[unit_id]
        except KeyError as exc:
            raise KeyError(f"Unknown unit id: {unit_id}") from exc

    def units_in_section(self, section: str) -> tuple[UnitCatalogItem, ...]:
        return tuple(item for item in self._catalog if item.section == section)

    async def get_unit(self, unit_id: int, generator: UnitGenerator) -> UnitContent:
        if unit_id in self._cache:
            return self._cache[unit_id]
        item = self.get_catalog_item(unit_id)
        static_path = self.units_dir / f"unit_{unit_id:03}.json"
        if static_path.exists():
            with static_path.open("r", encoding="utf-8") as stream:
                unit = UnitContent.from_dict(json.load(stream))
        else:
            unit = await generator.generate_unit_content(item)
        if unit.unit_id != item.id or unit.title != item.title:
            raise ValueError(f"Unit content does not match catalog item {item.id}")
        self._cache[unit_id] = unit
        return unit

    def cached_unit(self, unit_id: int) -> UnitContent | None:
        return self._cache.get(unit_id)

    def validate_static_units(self) -> tuple[int, ...]:
        validated: list[int] = []
        for path in sorted(self.units_dir.glob("unit_*.json")):
            with path.open("r", encoding="utf-8") as stream:
                unit = UnitContent.from_dict(json.load(stream))
            item = self.get_catalog_item(unit.unit_id)
            if unit.title != item.title:
                raise ValueError(f"Title mismatch for {path.name}")
            validated.append(unit.unit_id)
        return tuple(validated)

    def _load_catalog(self) -> tuple[UnitCatalogItem, ...]:
        with self.catalog_path.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
        items = tuple(UnitCatalogItem.from_dict(value) for value in data["units"])
        ids = [item.id for item in items]
        if ids != list(range(1, 146)):
            raise ValueError("Catalog must contain every unit from 1 to 145 exactly once")
        return items

