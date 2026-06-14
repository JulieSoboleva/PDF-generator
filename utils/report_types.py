"""Типы отчётов."""

from __future__ import annotations

from typing import Literal

ReportType = Literal["standard", "design", "product"]

REPORT_TYPE_LABELS = {
    "standard": "Отчёт по диалогу с клиентом",
    "design": "Отчёт по заказу дизайна сайта",
    "product": "Карточка товара для маркетплейса",
}
