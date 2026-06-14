"""Оркестрация генерации отчётов разных типов."""

from __future__ import annotations

from pathlib import Path

from utils.ai_processor import Provider, process_dialog_with_ai
from utils.design_processor import process_design_order
from utils.image_generator import generate_design_mockup, generate_product_image, image_to_data_uri
from utils.logger import get_logger
from utils.pdf_generator import generate_pdf_report
from utils.product_processor import process_product_card
from utils.report_types import ReportType

logger = get_logger("report_service")


def create_report(
    dialog_text: str = "",
    report_type: ReportType = "standard",
    provider: Provider | None = None,
    product_name: str | None = None,
    price: str | None = None,
) -> Path:
    """
    Создаёт PDF-отчёт выбранного типа.

    Args:
        dialog_text: Транскрибация диалога (standard / design).
        report_type: standard | design | product.
        provider: Провайдер для standard-отчёта.
        product_name: Название товара (product).
        price: Цена товара (product).
    """
    logger.info("Запуск пайплайна: report_type=%s", report_type)

    if report_type == "product":
        if not product_name or not price:
            from utils.exceptions import DialogInputError
            raise DialogInputError("Для product-отчёта укажите product_name и price.")

        report_data = process_product_card(product_name, price)
        image_path = generate_product_image(report_data["image_prompt"])
        report_data["background_image_uri"] = image_to_data_uri(image_path)
        report_data["background_image_path"] = str(image_path)
        return generate_pdf_report(report_data, report_type="product")

    if report_type == "design":
        if provider and provider != "openai":
            logger.warning(
                "Для design-отчёта используется только OpenAI, provider=%s проигнорирован",
                provider,
            )

        report_data = process_design_order(dialog_text)
        image_path = generate_design_mockup(report_data["image_prompt"])
        report_data["mockup_image_uri"] = image_to_data_uri(image_path)
        report_data["mockup_image_path"] = str(image_path)
        return generate_pdf_report(report_data, report_type="design")

    report_data = process_dialog_with_ai(dialog_text, provider=provider)
    return generate_pdf_report(report_data, report_type="standard")
