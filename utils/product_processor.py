"""Обработка данных карточки товара для маркетплейса через OpenAI."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from utils.ai_processor import (
    _get_api_key,
    _handle_openai_error,
    _parse_json_response,
)
from utils.exceptions import AIProcessingError, DialogInputError
from utils.logger import get_logger

load_dotenv()

logger = get_logger("product_processor")

PRODUCT_SYSTEM_PROMPT = """Ты — маркетолог маркетплейса (Ozon, Wildberries). На основе названия и цены товара
сформируй данные для карточки товара. Верни строго JSON:
- description: продающее описание товара для карточки (2–4 предложения, на русском)
- image_prompt: подробный промпт НА АНГЛИЙСКОМ для генерации фонового изображения товара.
  Это должно быть профессиональное product photography / lifestyle photo для маркетплейса:
  товар в центре, чистый или lifestyle-фон, студийный свет, без текста и водяных знаков на изображении.
  Не включай цену и название в промпт — только визуал товара.

Отвечай только валидным JSON без markdown."""

PRODUCT_REQUIRED_FIELDS = ("description", "image_prompt")


def _get_openai_client() -> OpenAI:
    api_key = _get_api_key()
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.proxyapi.ru/openai/v1")
    return OpenAI(api_key=api_key, base_url=base_url)


def _validate_product_data(data: dict[str, Any]) -> dict[str, str]:
    missing = [field for field in PRODUCT_REQUIRED_FIELDS if field not in data]
    if missing:
        raise AIProcessingError(f"ИИ вернул неполный JSON. Отсутствуют поля: {', '.join(missing)}")

    result = {field: str(data[field]).strip() for field in PRODUCT_REQUIRED_FIELDS}
    if not result["description"]:
        raise AIProcessingError("Описание товара не может быть пустым.")
    if not result["image_prompt"]:
        raise AIProcessingError("Промпт для изображения не может быть пустым.")
    return result


def process_product_card(product_name: str, price: str) -> dict[str, str]:
    """
    Генерирует описание и промпт для изображения карточки товара.

    Args:
        product_name: Название товара.
        price: Стоимость (строка, как отображать на карточке).

    Returns:
        Словарь с product_name, price, description, image_prompt.
    """
    if not product_name or not product_name.strip():
        raise DialogInputError("Название товара не может быть пустым.")
    if not price or not str(price).strip():
        raise DialogInputError("Цена товара не может быть пустой.")

    product_name = product_name.strip()
    price = str(price).strip()

    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    logger.info("Генерация карточки товара: name=%s, price=%s, model=%s", product_name, price, model)

    client = _get_openai_client()
    user_message = (
        f"Название товара: {product_name}\n"
        f"Цена: {price}\n\n"
        "Подготовь описание и промпт для фонового изображения карточки маркетплейса."
    )

    try:
        response = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": PRODUCT_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.5,
        )
    except Exception as exc:
        logger.exception("Сбой генерации данных карточки товара")
        raise _handle_openai_error(exc) from exc

    raw_content = response.choices[0].message.content
    if not raw_content:
        raise AIProcessingError("OpenAI вернул пустой ответ.")

    ai_data = _validate_product_data(_parse_json_response(raw_content))
    logger.info("Данные карточки сгенерированы (%d символов описания)", len(ai_data["description"]))

    return {
        "product_name": product_name,
        "price": price,
        "description": ai_data["description"],
        "image_prompt": ai_data["image_prompt"],
    }
