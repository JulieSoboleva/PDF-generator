"""
AI Client Report Generator — PDF-отчёты через Telegram-бот.

Использование:
    python main.py                          # Telegram-бот (по умолчанию)
    python main.py --cli -f dialog.txt      # CLI
    python main.py --api                    # Flask API
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from utils.ai_processor import Provider
from utils.exceptions import DialogInputError, ReportGeneratorError
from utils.logger import get_logger, setup_logging
from utils.product_input import parse_product_file
from utils.report_service import create_report
from utils.report_types import ReportType

logger = get_logger("main")


def read_dialog(source: Path | None) -> str:
    if source:
        logger.info("Чтение транскрибации из файла: %s", source)
        if not source.exists():
            raise FileNotFoundError(f"Файл не найден: {source}")
        try:
            text = source.read_text(encoding="utf-8")
        except OSError as exc:
            raise DialogInputError(f"Не удалось прочитать файл {source}: {exc}") from exc
        if not text.strip():
            raise DialogInputError(f"Файл пуст: {source}")
        logger.info("Файл прочитан: %d символов", len(text))
        return text

    logger.info("Ожидание ручного ввода транскрибации")
    print("Введите транскрибацию диалога (завершите ввод пустой строкой или Ctrl+Z + Enter):\n")
    lines: list[str] = []
    try:
        while True:
            line = input()
            lines.append(line)
    except EOFError:
        pass

    text = "\n".join(lines).strip()
    if not text:
        raise DialogInputError("Транскрибация не может быть пустой.")
    logger.info("Ввод получен: %d символов", len(text))
    return text


def _resolve_product_input(args: argparse.Namespace) -> tuple[str, str]:
    if args.product_name and args.price:
        return args.product_name.strip(), str(args.price).strip()
    if args.file:
        return parse_product_file(args.file)
    raise DialogInputError(
        "Для product-отчёта укажите --product-name и --price или файл с полями «Название» и «Цена»."
    )


def run_cli(args: argparse.Namespace) -> None:
    report_type: ReportType = args.report_type

    if report_type == "product":
        product_name, price = _resolve_product_input(args)
        pdf_path = create_report(
            report_type="product",
            product_name=product_name,
            price=price,
        )
    else:
        dialog_text = read_dialog(args.file)
        pdf_path = create_report(
            dialog_text,
            report_type=report_type,
            provider=args.provider,
        )

    print(f"Отчёт успешно создан: {pdf_path.as_posix()}")


def run_api() -> None:
    from app import app

    logger.info("Запуск Flask API на http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)


def run_bot() -> None:
    from bot.runner import run_bot as start_bot

    start_bot()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AI Client Report Generator — PDF-отчёты через Telegram-бот"
    )
    parser.add_argument(
        "-f", "--file",
        type=Path,
        help="Путь к файлу (только для --cli)",
    )
    parser.add_argument(
        "-t", "--report-type",
        choices=["standard", "design", "product"],
        default="standard",
        help="Тип отчёта (только для --cli)",
    )
    parser.add_argument(
        "--product-name",
        help="Название товара (только для --cli -t product)",
    )
    parser.add_argument(
        "--price",
        help="Цена товара (только для --cli -t product)",
    )
    parser.add_argument(
        "--provider",
        choices=["openai", "claude"],
        help="Провайдер ИИ (только для --cli standard)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Уровень логирования",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Запустить в режиме CLI вместо Telegram-бота",
    )
    parser.add_argument(
        "--api",
        action="store_true",
        help="Запустить Flask API",
    )
    args = parser.parse_args()

    setup_logging(args.log_level)
    logger.info("=== AI Client Report Generator ===")

    try:
        if args.api:
            run_api()
        elif args.cli:
            run_cli(args)
        else:
            run_bot()
    except FileNotFoundError as exc:
        logger.error("%s", exc)
        print(f"Ошибка: {exc}", file=sys.stderr)
        sys.exit(1)
    except ReportGeneratorError as exc:
        logger.error("%s", exc)
        print(f"Ошибка: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        logger.warning("Прервано пользователем")
        print("\nПрервано пользователем.", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        logger.exception("Непредвиденная ошибка")
        print(f"Непредвиденная ошибка: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
