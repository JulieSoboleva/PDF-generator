"""Парсинг входных данных для карточки товара."""

from __future__ import annotations

import json
import re
from pathlib import Path

from utils.exceptions import DialogInputError


def parse_product_from_text(text: str) -> tuple[str, str]:
    """Извлекает название и цену из текста или JSON."""
    content = text.strip()
    if not content:
        raise DialogInputError("Данные товара не могут быть пустыми.")

    if content.startswith("{"):
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise DialogInputError("Некорректный JSON с данными товара.") from exc
        name = data.get("product_name") or data.get("name") or data.get("название")
        price = data.get("price") or data.get("cost") or data.get("цена")
        if name and price:
            return str(name).strip(), str(price).strip()
        raise DialogInputError("JSON должен содержать product_name и price.")

    name: str | None = None
    price: str | None = None

    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        name_match = re.match(r"^(?:название|product_name|name)\s*[:：]\s*(.+)$", line, re.I)
        price_match = re.match(r"^(?:цена|price|cost|стоимость)\s*[:：]\s*(.+)$", line, re.I)
        if name_match:
            name = name_match.group(1).strip()
        elif price_match:
            price = price_match.group(1).strip()

    if name and price:
        return name, price

    raise DialogInputError(
        "Укажите товар в формате:\n"
        "Название: ...\n"
        "Цена: ...\n"
        "или передайте --product-name и --price."
    )


def parse_product_file(path: Path) -> tuple[str, str]:
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {path}")
    return parse_product_from_text(path.read_text(encoding="utf-8"))
