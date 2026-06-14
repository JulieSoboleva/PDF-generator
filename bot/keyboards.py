"""Клавиатуры Telegram-бота."""

from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from utils.report_types import REPORT_TYPE_LABELS


def report_type_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(REPORT_TYPE_LABELS["standard"], callback_data="type:standard")],
        [InlineKeyboardButton(REPORT_TYPE_LABELS["design"], callback_data="type:design")],
        [InlineKeyboardButton(REPORT_TYPE_LABELS["product"], callback_data="type:product")],
    ]
    return InlineKeyboardMarkup(buttons)


def provider_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton("OpenAI (GPT)", callback_data="provider:openai"),
            InlineKeyboardButton("Claude", callback_data="provider:claude"),
        ],
        [InlineKeyboardButton("« Назад", callback_data="back:type")],
    ]
    return InlineKeyboardMarkup(buttons)


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="cancel")]])
