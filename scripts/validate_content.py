from __future__ import annotations

import sys
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from lesson_service import LessonService


def main() -> None:
    service = LessonService()
    static_units = service.validate_static_units()
    print(f"CATALOG_OK units={len(service.units)} sections={len(service.sections)}")
    print(f"STATIC_UNITS_OK ids={','.join(map(str, static_units))}")


if __name__ == "__main__":
    main()
