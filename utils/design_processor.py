"""Обработка заказа на дизайн сайта через OpenAI."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from utils.ai_processor import (
    _get_api_key,
    _handle_openai_error,
    _normalize_product_requirements,
    _parse_json_response,
)
from utils.exceptions import AIProcessingError, DialogInputError
from utils.logger import get_logger

load_dotenv()

logger = get_logger("design_processor")

DESIGN_SYSTEM_PROMPT = """Ты — аналитик заказов на дизайн сайтов. Проанализируй транскрибацию разговора с клиентом
и верни структурированный отчёт строго в формате JSON со следующими полями:
- client_name: имя клиента (если не указано — «Не указано»)
- topic: тема проекта / тип сайта
- main_request: основной запрос клиента по дизайну
- timeline_and_cost: желаемые сроки и бюджет (если не обсуждалось — «Не указано»)
- product_requirements: массив строк — что должно быть на сайте, ключевые блоки и функции
- design_style: описание визуального стиля (цвета, настроение, референсы)
- image_prompt: подробный промпт НА АНГЛИЙСКОМ для генерации mockup главной страницы сайта.
  Опиши layout, цвета, типографику, секции (hero, навигация, CTA и т.д.). Без текста на кириллице в промпте.
- next_steps: рекомендуемые следующие шаги для дизайнера/менеджера

Отвечай только валидным JSON без markdown-разметки и пояснений."""

DESIGN_REQUIRED_FIELDS = (
    "client_name",
    "topic",
    "main_request",
    "timeline_and_cost",
    "product_requirements",
    "design_style",
    "image_prompt",
    "next_steps",
)


def _validate_design_report(data: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in DESIGN_REQUIRED_FIELDS if field not in data]
    if missing:
        raise AIProcessingError(f"ИИ вернул неполный JSON. Отсутствуют поля: {', '.join(missing)}")

    report: dict[str, Any] = {
        field: str(data[field]).strip()
        for field in DESIGN_REQUIRED_FIELDS
        if field not in ("product_requirements",)
    }
    report["product_requirements"] = _normalize_product_requirements(data["product_requirements"])

    if not report["image_prompt"]:
        raise AIProcessingError("Поле image_prompt не может быть пустым.")

    return report


def _get_openai_client() -> OpenAI:
    api_key = _get_api_key()
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.proxyapi.ru/openai/v1")
    return OpenAI(api_key=api_key, base_url=base_url)


def process_design_order(dialog_text: str) -> dict[str, Any]:
    """
    Анализирует транскрибацию заказа на дизайн и формирует промпт для mockup.

    Всегда использует OpenAI через ProxyAPI.
    """
    if not dialog_text or not dialog_text.strip():
        raise DialogInputError("Текст диалога не может быть пустым.")

    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    logger.info("Анализ заказа на дизайн через OpenAI: model=%s", model)

    client = _get_openai_client()

    try:
        response = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": DESIGN_SYSTEM_PROMPT},
                {"role": "user", "content": f"Транскрибация диалога:\n\n{dialog_text.strip()}"},
            ],
            temperature=0.4,
        )
    except Exception as exc:
        logger.exception("Сбой анализа заказа на дизайн")
        raise _handle_openai_error(exc) from exc

    raw_content = response.choices[0].message.content
    if not raw_content:
        raise AIProcessingError("OpenAI вернул пустой ответ.")

    report = _validate_design_report(_parse_json_response(raw_content))
    logger.info(
        "Заказ на дизайн обработан: client=%s, prompt_len=%d",
        report["client_name"],
        len(report["image_prompt"]),
    )
    return report
