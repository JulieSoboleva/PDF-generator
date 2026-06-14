"""Генерация mockup-изображений через OpenAI (ProxyAPI)."""

from __future__ import annotations

import base64
import os
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import BadRequestError, OpenAI

from utils.ai_processor import _get_api_key, _handle_openai_error
from utils.exceptions import ImageGenerationError
from utils.logger import get_logger

load_dotenv()

logger = get_logger("image_generator")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
IMAGES_DIR = PROJECT_ROOT / "reports" / "images"

# Модели, поддерживаемые ProxyAPI (https://proxyapi.ru/docs/openai-image-generation)
PROXYAPI_IMAGE_MODELS = (
    "gpt-image-1.5",
    "gpt-image-1-mini",
    "gpt-image-1",
    "gpt-image-2",
)


def _get_openai_client() -> OpenAI:
    api_key = _get_api_key()
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.proxyapi.ru/openai/v1")
    return OpenAI(api_key=api_key, base_url=base_url)


def _ensure_images_dir() -> Path:
    try:
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ImageGenerationError(f"Не удалось создать папку images/: {exc}") from exc
    return IMAGES_DIR


def _build_image_filename(prefix: str = "mockup") -> str:
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return f"{prefix}_{timestamp}.png"


def _save_image_bytes(image_bytes: bytes, output_path: Path) -> Path:
    try:
        output_path.write_bytes(image_bytes)
    except OSError as exc:
        raise ImageGenerationError(f"Не удалось сохранить изображение: {exc}") from exc
    return output_path


def _download_image(url: str, output_path: Path) -> Path:
    try:
        urllib.request.urlretrieve(url, output_path)
    except Exception as exc:
        raise ImageGenerationError(f"Не удалось скачать изображение: {exc}") from exc
    return output_path


def _is_gpt_image_model(model: str) -> bool:
    return model.startswith("gpt-image")


def _build_generate_kwargs(model: str, prompt: str) -> dict[str, Any]:
    """Формирует параметры запроса с учётом типа модели."""
    kwargs: dict[str, Any] = {
        "model": model,
        "prompt": prompt.strip(),
        "n": 1,
    }

    size = os.getenv("OPENAI_IMAGE_SIZE", "1024x1024")
    if size:
        kwargs["size"] = size

    quality = os.getenv("OPENAI_IMAGE_QUALITY")
    if _is_gpt_image_model(model):
        kwargs["quality"] = quality or "auto"
    elif quality:
        kwargs["quality"] = quality

    return kwargs


def _model_candidates(preferred_model: str | None = None) -> list[str]:
    configured = preferred_model or os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1.5")
    candidates = [configured, *PROXYAPI_IMAGE_MODELS]
    unique: list[str] = []
    for model in candidates:
        if model and model not in unique:
            unique.append(model)
    return unique


def _generate_with_model(client: OpenAI, model: str, prompt: str):
    kwargs = _build_generate_kwargs(model, prompt)
    logger.info("Запрос images.generate: model=%s, size=%s", model, kwargs.get("size"))
    return client.images.generate(**kwargs)


def generate_image(
    image_prompt: str,
    *,
    model: str | None = None,
    filename_prefix: str = "mockup",
    fallback: bool = True,
) -> Path:
    """
    Генерирует изображение по промпту через OpenAI Images API.

    Args:
        image_prompt: Промпт для генерации.
        model: Модель (если None — из OPENAI_IMAGE_MODEL).
        filename_prefix: Префикс имени файла.
        fallback: Перебирать другие модели при ошибке «Model not supported».
    """
    if not image_prompt or not image_prompt.strip():
        raise ImageGenerationError("Промпт для генерации изображения не может быть пустым.")

    client = _get_openai_client()
    output_dir = _ensure_images_dir()
    output_path = output_dir / _build_image_filename(filename_prefix)

    models = _model_candidates(model) if fallback else [model or os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1.5")]
    last_error: Exception | None = None
    response = None

    for current_model in models:
        try:
            response = _generate_with_model(client, current_model, image_prompt)
            logger.info("Изображение сгенерировано моделью: %s", current_model)
            break
        except BadRequestError as exc:
            last_error = exc
            if fallback and ("not supported" in str(exc).lower() or "model" in str(exc).lower()):
                logger.warning("Модель %s не поддерживается ProxyAPI, пробуем следующую", current_model)
                continue
            logger.exception("Ошибка запроса images.generate для модели %s", current_model)
            raise ImageGenerationError(str(_handle_openai_error(exc))) from exc
        except Exception as exc:
            logger.exception("Сбой генерации изображения OpenAI")
            raise ImageGenerationError(str(_handle_openai_error(exc))) from exc

    if response is None:
        supported = ", ".join(PROXYAPI_IMAGE_MODELS)
        hint = (
            f"Ни одна модель не подошла. ProxyAPI поддерживает: {supported}. "
            f"Укажите OPENAI_IMAGE_MODEL=gpt-image-1.5 в .env"
        )
        if last_error:
            raise ImageGenerationError(f"{hint}. Последняя ошибка: {last_error}") from last_error
        raise ImageGenerationError(hint)

    if not response.data:
        raise ImageGenerationError("OpenAI не вернул данные изображения.")

    image_item = response.data[0]

    if image_item.b64_json:
        image_bytes = base64.b64decode(image_item.b64_json)
        _save_image_bytes(image_bytes, output_path)
    elif image_item.url:
        _download_image(image_item.url, output_path)
    else:
        raise ImageGenerationError("OpenAI вернул изображение без url и b64_json.")

    logger.info("Изображение сохранено: %s", output_path.name)
    return output_path


def generate_design_mockup(image_prompt: str) -> Path:
    """Генерирует mockup сайта (design-отчёт)."""
    return generate_image(image_prompt, filename_prefix="mockup")


def generate_product_image(image_prompt: str) -> Path:
    """Генерирует фоновое изображение для карточки товара (gpt-image-1)."""
    product_model = os.getenv("OPENAI_PRODUCT_IMAGE_MODEL", "gpt-image-1")
    return generate_image(
        image_prompt,
        model=product_model,
        filename_prefix="product",
        fallback=False,
    )


def image_to_data_uri(image_path: Path) -> str:
    """Конвертирует PNG в data URI для встраивания в PDF."""
    suffix = image_path.suffix.lower().lstrip(".")
    mime = "image/png" if suffix == "png" else f"image/{suffix}"
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"
