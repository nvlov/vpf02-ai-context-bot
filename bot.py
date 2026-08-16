from __future__ import annotations

import asyncio
from html import escape
import logging
from math import ceil
from typing import Any

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from answer_checker import AnswerChecker
from api_client import ProxyAPIClient, ProxyAPIError
from config import ConfigurationError, Settings, load_settings
from context_manager import ContextManager
from lesson_service import LessonService
from models import Exercise, UnitContent


logger = logging.getLogger(__name__)
router = Router()
PAGE_SIZE = 8


class Application:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.contexts = ContextManager()
        self.lessons = LessonService()
        self.api = ProxyAPIClient(settings)
        self.checker = AnswerChecker()

    def allowed(self, user_id: int | None) -> bool:
        return user_id is not None and user_id in self.settings.allowed_user_ids


app: Application | None = None


def current_app() -> Application:
    if app is None:
        raise RuntimeError("Application is not initialized")
    return app


async def ensure_allowed(event: Message | CallbackQuery) -> bool:
    user_id = event.from_user.id if event.from_user else None
    if current_app().allowed(user_id):
        return True
    if isinstance(event, CallbackQuery):
        await event.answer("Этот бот закрыт для личного использования.", show_alert=True)
    else:
        await event.answer("Этот бот закрыт для личного использования.")
    logger.warning("Rejected Telegram user_id=%s", user_id)
    return False


def section_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for index, section in enumerate(current_app().lessons.sections):
        builder.button(text=section, callback_data=f"section:{index}:0")
    builder.adjust(1)
    return builder.as_markup()


def units_keyboard(section_index: int, page: int) -> InlineKeyboardMarkup:
    service = current_app().lessons
    section = service.sections[section_index]
    items = service.units_in_section(section)
    start = page * PAGE_SIZE
    page_items = items[start : start + PAGE_SIZE]
    builder = InlineKeyboardBuilder()
    for item in page_items:
        label = f"{item.id}. {item.title}"
        builder.button(text=label[:60], callback_data=f"unit:{item.id}")
    builder.adjust(1)
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(
            InlineKeyboardButton(
                text="← Назад", callback_data=f"section:{section_index}:{page - 1}"
            )
        )
    if page + 1 < ceil(len(items) / PAGE_SIZE):
        nav.append(
            InlineKeyboardButton(
                text="Далее →", callback_data=f"section:{section_index}:{page + 1}"
            )
        )
    if nav:
        builder.row(*nav)
    builder.row(InlineKeyboardButton(text="Все разделы", callback_data="sections"))
    return builder.as_markup()


def practice_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Начать упражнения", callback_data="practice")],
            [InlineKeyboardButton(text="Выбрать другой Unit", callback_data="sections")],
        ]
    )


def exercise_keyboard(exercise: Exercise, exercise_index: int) -> InlineKeyboardMarkup | None:
    if exercise.exercise_type != "choice":
        return None
    builder = InlineKeyboardBuilder()
    for choice_index, choice in enumerate(exercise.choices):
        builder.button(
            text=choice,
            callback_data=f"choice:{exercise_index}:{choice_index}",
        )
    builder.adjust(1)
    return builder.as_markup()


def render_unit(unit: UnitContent) -> str:
    examples = "\n".join(
        f"• {escape(example.en)}\n  {escape(example.ru)}" for example in unit.examples
    )
    return (
        f"<b>Unit {unit.unit_id}. {escape(unit.title)}</b>\n"
        f"<i>{escape(unit.section)}</i>\n\n"
        f"<b>English</b>\n{escape(unit.explanation_en)}\n\n"
        f"<b>Русский</b>\n{escape(unit.explanation_ru)}\n\n"
        f"<b>Examples / Примеры</b>\n{examples}"
    )


def render_exercise(exercise: Exercise, index: int, total: int) -> str:
    mode = "Выберите вариант" if exercise.exercise_type == "choice" else "Введите ответ"
    return (
        f"<b>Задание {index + 1} из {total}</b>\n\n"
        f"{escape(exercise.prompt_en)}\n"
        f"{escape(exercise.prompt_ru)}\n\n"
        f"<i>{mode}</i>"
    )


@router.message(CommandStart())
async def command_start(message: Message) -> None:
    if not await ensure_allowed(message):
        return
    await message.answer(
        "English Grammar Tutor\n\nВыберите раздел грамматики:",
        reply_markup=section_keyboard(),
    )


@router.message(Command("units"))
async def command_units(message: Message) -> None:
    if not await ensure_allowed(message):
        return
    await message.answer("Выберите раздел:", reply_markup=section_keyboard())


@router.callback_query(F.data == "sections")
async def callback_sections(callback: CallbackQuery) -> None:
    if not await ensure_allowed(callback):
        return
    if callback.message:
        await callback.message.edit_text("Выберите раздел:", reply_markup=section_keyboard())
    await callback.answer()


@router.callback_query(F.data.startswith("section:"))
async def callback_section(callback: CallbackQuery) -> None:
    if not await ensure_allowed(callback):
        return
    _, section_raw, page_raw = (callback.data or "").split(":")
    section_index, page = int(section_raw), int(page_raw)
    section = current_app().lessons.sections[section_index]
    if callback.message:
        await callback.message.edit_text(
            f"<b>{escape(section)}</b>\nВыберите Unit:",
            reply_markup=units_keyboard(section_index, page),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("unit:"))
async def callback_unit(callback: CallbackQuery) -> None:
    if not await ensure_allowed(callback):
        return
    unit_id = int((callback.data or "").split(":")[1])
    await callback.answer("Готовлю урок...")
    if not callback.message or not callback.from_user:
        return
    await callback.message.answer(f"Загружаю Unit {unit_id}...")
    try:
        unit = await current_app().lessons.get_unit(unit_id, current_app().api)
    except (ProxyAPIError, ValueError) as exc:
        logger.error("Failed to load unit_id=%s error=%s", unit_id, exc)
        await callback.message.answer(
            "Не удалось подготовить урок. Проверьте ключ ProxyAPI, модель и баланс. "
            "Unit 1-3 доступны без API."
        )
        return
    current_app().contexts.start_unit(callback.from_user.id, unit_id)
    await callback.message.answer(render_unit(unit), reply_markup=practice_keyboard())


@router.callback_query(F.data == "practice")
async def callback_practice(callback: CallbackQuery) -> None:
    if not await ensure_allowed(callback):
        return
    await callback.answer()
    if callback.message and callback.from_user:
        await send_current_exercise(callback.message, callback.from_user.id)


async def send_current_exercise(message: Message, user_id: int) -> None:
    session = current_app().contexts.get(user_id)
    if session.unit_id is None:
        await message.answer("Сначала выберите Unit через /units.")
        return
    unit = await current_app().lessons.get_unit(session.unit_id, current_app().api)
    if session.exercise_index >= len(unit.exercises):
        await send_summary(message, user_id, unit)
        return
    exercise = unit.exercises[session.exercise_index]
    await message.answer(
        render_exercise(exercise, session.exercise_index, len(unit.exercises)),
        reply_markup=exercise_keyboard(exercise, session.exercise_index),
    )


@router.callback_query(F.data.startswith("choice:"))
async def callback_choice(callback: CallbackQuery) -> None:
    if not await ensure_allowed(callback):
        return
    if not callback.from_user or not callback.message:
        return
    _, exercise_raw, choice_raw = (callback.data or "").split(":")
    session = current_app().contexts.get(callback.from_user.id)
    if session.exercise_index != int(exercise_raw) or session.unit_id is None:
        await callback.answer("Это задание уже не активно.", show_alert=True)
        return
    unit = await current_app().lessons.get_unit(session.unit_id, current_app().api)
    exercise = unit.exercises[session.exercise_index]
    choice_index = int(choice_raw)
    if choice_index >= len(exercise.choices):
        await callback.answer("Неизвестный вариант.", show_alert=True)
        return
    await callback.answer()
    await process_answer(callback.message, callback.from_user.id, exercise.choices[choice_index])


@router.message(Command("lesson"))
async def command_lesson(message: Message) -> None:
    if not await ensure_allowed(message) or not message.from_user:
        return
    session = current_app().contexts.get(message.from_user.id)
    if session.unit_id is None:
        await message.answer("Сначала выберите Unit через /units.")
        return
    unit = await current_app().lessons.get_unit(session.unit_id, current_app().api)
    await message.answer(render_unit(unit), reply_markup=practice_keyboard())


@router.message(Command("practice"))
async def command_practice(message: Message) -> None:
    if not await ensure_allowed(message) or not message.from_user:
        return
    await send_current_exercise(message, message.from_user.id)


@router.message(Command("hint"))
async def command_hint(message: Message) -> None:
    if not await ensure_allowed(message) or not message.from_user:
        return
    session = current_app().contexts.get(message.from_user.id)
    if session.unit_id is None:
        await message.answer("Сначала выберите Unit через /units.")
        return
    unit = await current_app().lessons.get_unit(session.unit_id, current_app().api)
    if session.exercise_index >= len(unit.exercises):
        await message.answer("Текущий Unit уже завершён.")
        return
    exercise = unit.exercises[session.exercise_index]
    await message.answer(
        f"<b>Hint</b>: {escape(exercise.hint_en)}\n"
        f"<b>Подсказка</b>: {escape(exercise.hint_ru)}"
    )


@router.message(Command("summary"))
async def command_summary(message: Message) -> None:
    if not await ensure_allowed(message) or not message.from_user:
        return
    session = current_app().contexts.get(message.from_user.id)
    if session.unit_id is None:
        await message.answer("Нет активного Unit.")
        return
    unit = await current_app().lessons.get_unit(session.unit_id, current_app().api)
    await send_summary(message, message.from_user.id, unit)


@router.message(Command("ask"))
async def command_ask(message: Message) -> None:
    if not await ensure_allowed(message) or not message.from_user:
        return
    question = (message.text or "").partition(" ")[2].strip()
    if not question:
        await message.answer("Напишите вопрос после команды: /ask Когда используется Present Perfect?")
        return
    await send_dialog_answer(message, message.from_user.id, question)


async def send_dialog_answer(message: Message, user_id: int, question: str) -> None:
    session = current_app().contexts.get(user_id)
    current_app().contexts.add_history(user_id, "user", question)
    try:
        answer_en, answer_ru = await current_app().api.answer_grammar_question(
            question, session.history
        )
    except ProxyAPIError as exc:
        logger.error("Grammar question failed error=%s", exc)
        await message.answer("Не удалось получить ответ через ProxyAPI. Попробуйте позже.")
        return
    current_app().contexts.add_history(user_id, "assistant", answer_en)
    await message.answer(
        f"<b>English</b>\n{escape(answer_en)}\n\n<b>Русский</b>\n{escape(answer_ru)}"
    )


@router.message(Command("reset"))
async def command_reset(message: Message) -> None:
    if not await ensure_allowed(message) or not message.from_user:
        return
    current_app().contexts.reset(message.from_user.id)
    await message.answer("Контекст очищен. Выберите новый Unit:", reply_markup=section_keyboard())


@router.message(F.text.casefold() == "очистить контекст")
async def text_reset(message: Message) -> None:
    await command_reset(message)


@router.message(F.text)
async def text_answer(message: Message) -> None:
    if not await ensure_allowed(message) or not message.from_user or not message.text:
        return
    session = current_app().contexts.get(message.from_user.id)
    if session.unit_id is None:
        await send_dialog_answer(message, message.from_user.id, message.text)
        return
    unit = await current_app().lessons.get_unit(session.unit_id, current_app().api)
    if session.exercise_index >= len(unit.exercises):
        await send_summary(message, message.from_user.id, unit)
        return
    exercise = unit.exercises[session.exercise_index]
    if exercise.exercise_type == "choice":
        await message.answer("Для этого задания выберите один из вариантов кнопкой.")
        return
    await process_answer(message, message.from_user.id, message.text)


async def process_answer(message: Message, user_id: int, answer: str) -> None:
    session = current_app().contexts.get(user_id)
    if session.unit_id is None:
        return
    unit = await current_app().lessons.get_unit(session.unit_id, current_app().api)
    exercise = unit.exercises[session.exercise_index]
    current_app().contexts.add_history(user_id, "user", answer)
    try:
        result = await current_app().checker.check(
            exercise=exercise,
            answer=answer,
            api_client=current_app().api,
            history=session.history,
        )
    except ProxyAPIError as exc:
        logger.error("Answer check failed unit=%s exercise=%s error=%s", unit.unit_id, exercise.id, exc)
        await message.answer("Не удалось проверить ответ через ProxyAPI. Попробуйте позже.")
        return

    current_app().contexts.add_history(user_id, "assistant", result.feedback_en)
    if result.correct:
        current_app().contexts.mark_correct(user_id)
        await message.answer(
            f"<b>Correct / Верно</b>\n{escape(result.feedback_en)}\n{escape(result.feedback_ru)}"
        )
        await send_current_exercise(message, user_id)
        return

    session = current_app().contexts.mark_incorrect(user_id)
    if session.attempts_current < 2:
        await message.answer(
            f"<b>Try again / Попробуйте ещё раз</b>\n"
            f"{escape(result.feedback_en)}\n{escape(result.feedback_ru)}"
        )
        return

    correction = result.corrected_answer or (
        exercise.accepted_answers[0] if exercise.accepted_answers else ""
    )
    current_app().contexts.skip_after_failed_attempts(user_id)
    await message.answer(
        f"<b>Answer / Ответ</b>: {escape(correction)}\n"
        f"{escape(result.feedback_en)}\n{escape(result.feedback_ru)}"
    )
    await send_current_exercise(message, user_id)


async def send_summary(message: Message, user_id: int, unit: UnitContent) -> None:
    session = current_app().contexts.get(user_id)
    total = len(unit.exercises)
    await message.answer(
        f"<b>Unit {unit.unit_id} завершён</b>\n"
        f"Правильно с первой/повторной попытки: {session.correct_exercises} из {total}.\n\n"
        "Выберите следующий Unit. Чтобы повторить текущий с начала, выберите его снова через /units.",
        reply_markup=section_keyboard(),
    )


async def main() -> None:
    global app
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from exc
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    app = Application(settings)
    logger.info(
        "Starting closed bot allowed_users=%s catalog_units=%s static_units=%s",
        len(settings.allowed_user_ids),
        len(app.lessons.units),
        app.lessons.validate_static_units(),
    )
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    try:
        await dispatcher.start_polling(bot)
    finally:
        await app.api.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
