"""Запуск Telegram-бота."""

from __future__ import annotations

import os

from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.handlers import (
    cancel,
    cancel_callback,
    choose_provider,
    choose_type,
    help_command,
    receive_dialog,
    receive_product_name,
    receive_product_price,
    start,
)
from bot.states import (
    CHOOSE_PROVIDER,
    CHOOSE_TYPE,
    WAIT_DIALOG,
    WAIT_PRODUCT_NAME,
    WAIT_PRODUCT_PRICE,
)
from utils.exceptions import ConfigurationError
from utils.logger import get_logger, setup_logging

logger = get_logger("telegram_bot")


def _get_bot_token() -> str:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ConfigurationError(
            "TELEGRAM_BOT_TOKEN не найден. Получите токен у @BotFather и добавьте в .env"
        )
    return token


def build_application() -> Application:
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            CHOOSE_TYPE: [
                CallbackQueryHandler(choose_type, pattern=r"^(type:|back:type)"),
                CallbackQueryHandler(cancel_callback, pattern=r"^cancel$"),
            ],
            CHOOSE_PROVIDER: [
                CallbackQueryHandler(choose_provider, pattern=r"^(provider:|back:type)"),
                CallbackQueryHandler(cancel_callback, pattern=r"^cancel$"),
            ],
            WAIT_DIALOG: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_dialog),
                MessageHandler(filters.Document.ALL, receive_dialog),
                CallbackQueryHandler(cancel_callback, pattern=r"^cancel$"),
            ],
            WAIT_PRODUCT_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_product_name),
                CallbackQueryHandler(cancel_callback, pattern=r"^cancel$"),
            ],
            WAIT_PRODUCT_PRICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_product_price),
                CallbackQueryHandler(cancel_callback, pattern=r"^cancel$"),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel), CommandHandler("start", start)],
        allow_reentry=True,
    )

    application = Application.builder().token(_get_bot_token()).build()
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(conv_handler)
    return application


def run_bot() -> None:
    setup_logging()
    logger.info("Запуск Telegram-бота...")
    application = build_application()
    application.run_polling(allowed_updates=["message", "callback_query"])
