from __future__ import annotations

import asyncio
import sys
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from aiogram import Bot

from config import load_settings


async def main() -> None:
    settings = load_settings()
    user_id = next(iter(settings.allowed_user_ids))
    bot = Bot(settings.bot_token)
    try:
        profile = await bot.get_me()
        message = await bot.send_message(
            user_id,
            "✅ English Grammar Tutor: подключение к Telegram проверено. "
            "Платные AI-тесты выполняются отдельно.",
        )
        print(
            f"TELEGRAM_SMOKE_OK username=@{profile.username} "
            f"recipient_id={user_id} message_id={message.message_id}"
        )
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
