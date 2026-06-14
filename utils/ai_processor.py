"""Взаимодействие с языковой моделью через ProxyAPI (OpenAI / Claude)."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Literal

from dotenv import load_dotenv
from openai import APIConnectionError as OpenAIConnectionError
from openai import APIError as OpenAIAPIError
from openai import AuthenticationError as OpenAIAuthError
from openai import OpenAI
from openai import RateLimitError as OpenAIRateLimitError

from utils.exceptions import AIProcessingError, ConfigurationError, DialogInputError
from utils.logger import get_logger

load_dotenv()

logger = get_logger("ai_processor")

Provider = Literal["openai", "claude"]

SYSTEM_PROMPT = """Ты — аналитик клиентских диалогов. Проанализируй транскрибацию разговора с клиентом
и верни структурированный отчёт строго в формате JSON со следующими полями:
- client_name: имя клиента (если не указано — «Не указано»)
- topic: тема обращения
- main_request: основной запрос или проблема клиента
- mood: эмоциональное состояние клиента (например: спокойный, раздражённый, заинтересованный)
- timeline_and_cost: желаемые сроки и стоимость/бюджет клиента (если не обсуждалось — «Не указано»)
- product_requirements: массив строк — что точно должно быть в финальном продукте, основные пожелания клиента
- next_steps: рекомендуемые следующие шаги для менеджера

Отвечай только валидным JSON без markdown-разметки и пояснений."""

REQUIRED_FIELDS = (
    "client_name",
    "topic",
    "main_request",
    "mood",
    "timeline_and_cost",
    "product_requirements",
    "next_steps",
)


def _get_api_key() -> str:
    api_key = os.getenv("PROXYAPI_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ConfigurationError(
            "API-ключ не найден. Укажите PROXYAPI_KEY (или OPENAI_API_KEY) в файле .env."
        )
    return api_key


def _get_provider(provider: Provider | None = None) -> Provider:
    selected = (provider or os.getenv("AI_PROVIDER", "openai")).strip().lower()
    if selected in ("claude", "anthropic"):
        return "claude"
    if selected == "openai":
        return "openai"
    raise ConfigurationError(f"Неизвестный провайдер: {selected}. Используйте openai или claude.")


def _normalize_product_requirements(value: Any) -> list[str]:
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
        return items or ["Не указано"]
    if isinstance(value, str) and value.strip():
        lines = [
            line.strip().lstrip("-•").strip()
            for line in re.split(r"[\n;]+", value)
            if line.strip()
        ]
        return lines or [value.strip()]
    return ["Не указано"]


def _validate_report(data: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in REQUIRED_FIELDS if field not in data]
    if missing:
        raise AIProcessingError(f"ИИ вернул неполный JSON. Отсутствуют поля: {', '.join(missing)}")

    report: dict[str, Any] = {
        field: str(data[field]).strip() for field in REQUIRED_FIELDS if field != "product_requirements"
    }
    report["product_requirements"] = _normalize_product_requirements(data["product_requirements"])
    return report


def _parse_json_response(raw_content: str) -> dict[str, Any]:
    content = raw_content.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL | re.IGNORECASE)
    if fence_match:
        content = fence_match.group(1).strip()

    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        logger.error("Не удалось разобрать JSON от модели: %s", raw_content[:200])
        raise AIProcessingError("Не удалось разобрать JSON-ответ от модели.") from exc


def _handle_openai_error(exc: Exception) -> AIProcessingError:
    if isinstance(exc, OpenAIAuthError):
        return AIProcessingError("Ошибка авторизации OpenAI. Проверьте PROXYAPI_KEY в .env.")
    if isinstance(exc, OpenAIRateLimitError):
        return AIProcessingError("Превышен лимит запросов OpenAI. Попробуйте позже.")
    if isinstance(exc, OpenAIConnectionError):
        return AIProcessingError("Не удалось подключиться к OpenAI через ProxyAPI.")
    if isinstance(exc, OpenAIAPIError):
        return AIProcessingError(f"Ошибка OpenAI API: {exc.message}")
    return AIProcessingError(f"Неожиданная ошибка OpenAI: {exc}")


def _handle_claude_error(exc: Exception) -> AIProcessingError:
    try:
        import anthropic
    except ImportError:
        return AIProcessingError(f"Неожиданная ошибка Claude: {exc}")

    if isinstance(exc, anthropic.AuthenticationError):
        return AIProcessingError("Ошибка авторизации Claude. Проверьте PROXYAPI_KEY в .env.")
    if isinstance(exc, anthropic.RateLimitError):
        return AIProcessingError("Превышен лимит запросов Claude. Попробуйте позже.")
    if isinstance(exc, anthropic.APIConnectionError):
        return AIProcessingError("Не удалось подключиться к Claude через ProxyAPI.")
    if isinstance(exc, anthropic.APIError):
        return AIProcessingError(f"Ошибка Claude API: {exc.message}")
    return AIProcessingError(f"Неожиданная ошибка Claude: {exc}")


def _process_with_openai(dialog_text: str) -> dict[str, Any]:
    api_key = _get_api_key()
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.proxyapi.ru/openai/v1")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    logger.info("Запрос к OpenAI: model=%s, символов=%d", model, len(dialog_text))

    client = OpenAI(api_key=api_key, base_url=base_url)

    try:
        response = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Транскрибация диалога:\n\n{dialog_text.strip()}"},
            ],
            temperature=0.3,
        )
    except Exception as exc:
        logger.exception("Сбой запроса к OpenAI")
        raise _handle_openai_error(exc) from exc

    raw_content = response.choices[0].message.content
    if not raw_content:
        raise AIProcessingError("OpenAI вернул пустой ответ.")

    logger.debug("Получен ответ OpenAI (%d символов)", len(raw_content))
    report = _validate_report(_parse_json_response(raw_content))
    logger.info("OpenAI успешно обработал диалог: client=%s", report["client_name"])
    return report


def _process_with_claude(dialog_text: str) -> dict[str, Any]:
    try:
        import anthropic
    except ImportError as exc:
        raise AIProcessingError(
            "Для Claude установите пакет anthropic: pip install anthropic"
        ) from exc

    api_key = _get_api_key()
    base_url = os.getenv("ANTHROPIC_BASE_URL", "https://api.proxyapi.ru/anthropic")
    model = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
    logger.info("Запрос к Claude: model=%s, символов=%d", model, len(dialog_text))

    client = anthropic.Anthropic(api_key=api_key, base_url=base_url)

    try:
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[
                {"role": "user", "content": f"Транскрибация диалога:\n\n{dialog_text.strip()}"},
            ],
            temperature=0.3,
        )
    except Exception as exc:
        logger.exception("Сбой запроса к Claude")
        raise _handle_claude_error(exc) from exc

    text_blocks = [block.text for block in response.content if block.type == "text"]
    raw_content = "\n".join(text_blocks).strip()
    if not raw_content:
        raise AIProcessingError("Claude вернул пустой ответ.")

    logger.debug("Получен ответ Claude (%d символов)", len(raw_content))
    report = _validate_report(_parse_json_response(raw_content))
    logger.info("Claude успешно обработал диалог: client=%s", report["client_name"])
    return report


def process_dialog_with_ai(
    dialog_text: str,
    provider: Provider | None = None,
) -> dict[str, Any]:
    """
    Анализирует транскрибацию диалога и возвращает структурированные данные.

    Args:
        dialog_text: Текст транскрибации разговора с клиентом.
        provider: Провайдер ИИ (openai или claude). По умолчанию — из AI_PROVIDER.

    Returns:
        Словарь с полями client_name, topic, main_request, mood,
        timeline_and_cost, product_requirements, next_steps.
    """
    if not dialog_text or not dialog_text.strip():
        raise DialogInputError("Текст диалога не может быть пустым.")

    selected_provider = _get_provider(provider)
    logger.info("Старт анализа диалога через провайдер: %s", selected_provider)

    if selected_provider == "claude":
        return _process_with_claude(dialog_text)
    return _process_with_openai(dialog_text)
