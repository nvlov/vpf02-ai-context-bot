from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = PROJECT_DIR / "secrets" / ".env"


class ConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    bot_token: str
    proxyapi_api_key: str
    allowed_user_ids: frozenset[int]
    proxyapi_base_url: str = "https://api.proxyapi.ru/openai/v1"
    proxyapi_model: str = "gpt-4o-mini"
    temperature: float = 0.2
    check_max_completion_tokens: int = 350
    unit_max_completion_tokens: int = 1800
    request_timeout_seconds: float = 45.0
    log_level: str = "INFO"
    usage_log_path: Path = PROJECT_DIR / "logs" / "api_usage.jsonl"


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ConfigurationError(
            f"Не заполнено {name} в {DEFAULT_ENV_PATH}. "
            "Скопируйте значения в локальный secrets/.env."
        )
    return value


def _parse_user_ids(raw: str) -> frozenset[int]:
    try:
        values = frozenset(int(part.strip()) for part in raw.split(",") if part.strip())
    except ValueError as exc:
        raise ConfigurationError("ALLOWED_TELEGRAM_USER_IDS должен содержать числа через запятую") from exc
    if not values:
        raise ConfigurationError("Нужно указать хотя бы один ALLOWED_TELEGRAM_USER_IDS")
    return values


def load_settings(env_path: Path = DEFAULT_ENV_PATH) -> Settings:
    load_dotenv(env_path, override=False)
    return Settings(
        bot_token=_required("BOT_TOKEN"),
        proxyapi_api_key=_required("PROXYAPI_API_KEY"),
        allowed_user_ids=_parse_user_ids(_required("ALLOWED_TELEGRAM_USER_IDS")),
        proxyapi_base_url=os.getenv(
            "PROXYAPI_BASE_URL", "https://api.proxyapi.ru/openai/v1"
        ).strip(),
        proxyapi_model=os.getenv("PROXYAPI_MODEL", "gpt-4o-mini").strip(),
        temperature=float(os.getenv("TEMPERATURE", "0.2")),
        check_max_completion_tokens=int(os.getenv("CHECK_MAX_COMPLETION_TOKENS", "350")),
        unit_max_completion_tokens=int(os.getenv("UNIT_MAX_COMPLETION_TOKENS", "1800")),
        request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "45")),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        usage_log_path=PROJECT_DIR / os.getenv(
            "USAGE_LOG_PATH", "logs/api_usage.jsonl"
        ).strip(),
    )

