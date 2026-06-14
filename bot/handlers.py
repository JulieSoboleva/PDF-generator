"""Обработчики Telegram-бота."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.keyboards import cancel_keyboard, provider_keyboard, report_type_keyboard
from bot.states import (
    CHOOSE_PROVIDER,
    CHOOSE_TYPE,
    WAIT_DIALOG,
    WAIT_PRODUCT_NAME,
    WAIT_PRODUCT_PRICE,
)
from utils.exceptions import ReportGeneratorError
from utils.logger import get_logger
from utils.report_service import create_report
from utils.report_types import ReportType

logger = get_logger("telegram_bot")

HELP_TEXT = """
<b>AI Client Report Generator</b>

Генерация PDF-отчётов через ИИ (ProxyAPI).

<b>Команды:</b>
/start — выбрать тип отчёта
/help — справка
/cancel — отменить текущее действие

<b>Типы отчётов:</b>
📋 <b>Диалог</b> — отчёт по транскрибации (GPT или Claude)
🎨 <b>Дизайн</b> — заказ дизайна сайта + AI mockup
🛒 <b>Товар</b> — карточка для маркетплейса с AI-фоном
"""


def _clear_user_data(context: ContextTypes.DEFAULT_TYPE) -> None:
    for key in ("report_type", "provider", "product_name"):
        context.user_data.pop(key, None)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _clear_user_data(context)
    await update.effective_message.reply_text(
        "Привет! Я помогу сформировать PDF-отчёт.\n\nВыберите тип отчёта:",
        reply_markup=report_type_keyboard(),
    )
    return CHOOSE_TYPE


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(HELP_TEXT, parse_mode="HTML")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _clear_user_data(context)
    await update.effective_message.reply_text(
        "Действие отменено. Нажмите /start для нового отчёта.",
    )
    return ConversationHandler.END


async def cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    _clear_user_data(context)
    await query.edit_message_text("Действие отменено. Нажмите /start для нового отчёта.")
    return ConversationHandler.END


async def choose_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "back:type":
        _clear_user_data(context)
        await query.edit_message_text(
            "Выберите тип отчёта:",
            reply_markup=report_type_keyboard(),
        )
        return CHOOSE_TYPE

    if not query.data or not query.data.startswith("type:"):
        await query.edit_message_text("Неизвестный выбор. Нажмите /start.")
        return ConversationHandler.END

    report_type: ReportType = query.data.split(":", 1)[1]  # type: ignore[assignment]
    context.user_data["report_type"] = report_type

    if report_type == "standard":
        await query.edit_message_text(
            "Отчёт по диалогу.\n\nВыберите провайдер ИИ:",
            reply_markup=provider_keyboard(),
        )
        return CHOOSE_PROVIDER

    if report_type == "design":
        await query.edit_message_text(
            "Отчёт по заказу дизайна сайта.\n\n"
            "Отправьте транскрибацию диалога текстом или .txt файлом.\n"
            "Генерация mockup может занять 1–2 минуты.",
            reply_markup=cancel_keyboard(),
        )
        return WAIT_DIALOG

    await query.edit_message_text(
        "Карточка товара для маркетплейса.\n\n"
        "Введите <b>название товара</b>:",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )
    return WAIT_PRODUCT_NAME


async def choose_provider(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "back:type":
        await query.edit_message_text(
            "Выберите тип отчёта:",
            reply_markup=report_type_keyboard(),
        )
        return CHOOSE_TYPE

    if not query.data or not query.data.startswith("provider:"):
        await query.edit_message_text("Неизвестный выбор. Нажмите /start.")
        return ConversationHandler.END

    context.user_data["provider"] = query.data.split(":", 1)[1]
    await query.edit_message_text(
        f"Провайдер: <b>{context.user_data['provider']}</b>\n\n"
        "Отправьте транскрибацию диалога текстом или .txt файлом.",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )
    return WAIT_DIALOG


async def _extract_dialog_text(update: Update) -> str:
    message = update.effective_message
    if not message:
        raise ValueError("Пустое сообщение.")

    if message.text:
        text = message.text.strip()
        if text:
            return text

    if message.document:
        doc = message.document
        if doc.file_name and not doc.file_name.lower().endswith(".txt"):
            raise ValueError("Поддерживаются только .txt файлы с транскрибацией.")
        tg_file = await doc.get_file()
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp:
            tmp_path = Path(tmp.name)
            await tg_file.download_to_drive(custom_path=str(tmp_path))
        try:
            text = tmp_path.read_text(encoding="utf-8").strip()
        finally:
            tmp_path.unlink(missing_ok=True)
        if not text:
            raise ValueError("Файл пуст.")
        return text

    raise ValueError("Отправьте текст транскрибации или .txt файл.")


async def _send_pdf(update: Update, pdf_path: Path, caption: str) -> None:
    message = update.effective_message
    with pdf_path.open("rb") as pdf_file:
        await message.reply_document(
            document=pdf_file,
            filename=pdf_path.name,
            caption=caption,
        )


async def _generate_and_send(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    dialog_text: str = "",
    product_name: str | None = None,
    price: str | None = None,
) -> int:
    report_type: ReportType = context.user_data.get("report_type", "standard")
    provider = context.user_data.get("provider")
    status_msg = await update.effective_message.reply_text("⏳ Генерирую отчёт, подождите...")

    try:
        pdf_path = await asyncio.to_thread(
            create_report,
            dialog_text,
            report_type=report_type,
            provider=provider,
            product_name=product_name,
            price=price,
        )
        await _send_pdf(update, pdf_path, f"✅ Отчёт готов: {pdf_path.name}")
        await status_msg.delete()
        logger.info("Отчёт отправлен в Telegram: %s", pdf_path.name)
    except ReportGeneratorError as exc:
        logger.error("Ошибка генерации для TG: %s", exc)
        await status_msg.edit_text(f"❌ Ошибка: {exc}")
    except Exception as exc:
        logger.exception("Непредвиденная ошибка TG-бота")
        await status_msg.edit_text(f"❌ Непредвиденная ошибка: {exc}")

    _clear_user_data(context)
    await update.effective_message.reply_text(
        "Хотите создать ещё один отчёт? Нажмите /start",
    )
    return ConversationHandler.END


async def receive_dialog(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        dialog_text = await _extract_dialog_text(update)
    except ValueError as exc:
        await update.effective_message.reply_text(
            f"⚠️ {exc}",
            reply_markup=cancel_keyboard(),
        )
        return WAIT_DIALOG

    return await _generate_and_send(update, context, dialog_text=dialog_text)


async def receive_product_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = (update.effective_message.text or "").strip()
    if not name:
        await update.effective_message.reply_text(
            "Введите название товара:",
            reply_markup=cancel_keyboard(),
        )
        return WAIT_PRODUCT_NAME

    context.user_data["product_name"] = name
    await update.effective_message.reply_text(
        f"Название: <b>{name}</b>\n\nТеперь введите <b>цену</b> (например: 1 290 ₽):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard(),
    )
    return WAIT_PRODUCT_PRICE


async def receive_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    price = (update.effective_message.text or "").strip()
    product_name = context.user_data.get("product_name")

    if not price:
        await update.effective_message.reply_text(
            "Введите цену товара:",
            reply_markup=cancel_keyboard(),
        )
        return WAIT_PRODUCT_PRICE

    if not product_name:
        await update.effective_message.reply_text("Сессия сброшена. Нажмите /start.")
        return ConversationHandler.END

    return await _generate_and_send(
        update,
        context,
        product_name=product_name,
        price=price,
    )
