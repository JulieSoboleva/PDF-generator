"""Генерация PDF-отчётов из HTML-шаблонов."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, TemplateNotFound, select_autoescape
from weasyprint import HTML

from utils.exceptions import PDFGenerationError
from utils.logger import get_logger
from utils.report_types import ReportType

logger = get_logger("pdf_generator")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = PROJECT_ROOT / "templates"
REPORTS_DIR = PROJECT_ROOT / "reports"

REPORT_TEMPLATES: dict[ReportType, str] = {
    "standard": "report_template.html",
    "design": "design_report_template.html",
    "product": "product_card_template.html",
}

REPORT_FILENAME_PREFIX: dict[ReportType, str] = {
    "standard": "report",
    "design": "design_report",
    "product": "product_card",
}


def _ensure_reports_dir() -> Path:
    try:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PDFGenerationError(f"Не удалось создать папку reports/: {exc}") from exc
    return REPORTS_DIR


def _build_filename(report_type: ReportType) -> str:
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    prefix = REPORT_FILENAME_PREFIX[report_type]
    return f"{prefix}_{timestamp}.pdf"


def generate_pdf_report(
    report_data: dict[str, Any],
    report_type: ReportType = "standard",
) -> Path:
    """
    Подставляет данные в HTML-шаблон и сохраняет PDF в папку reports/.

    Args:
        report_data: Структурированные данные от ИИ.
        report_type: Тип отчёта (standard или design).

    Returns:
        Путь к созданному PDF-файлу.
    """
    template_name = REPORT_TEMPLATES[report_type]
    label = report_data.get("client_name") or report_data.get("product_name", "—")
    logger.info(
        "Старт генерации PDF (%s): %s",
        report_type,
        label,
    )

    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html", "xml"]),
    )

    try:
        template = env.get_template(template_name)
    except TemplateNotFound as exc:
        logger.error("Шаблон не найден: %s", template_name)
        raise PDFGenerationError(f"HTML-шаблон не найден: {template_name}") from exc

    try:
        html_content = template.render(
            **report_data,
            generated_at=datetime.now().strftime("%d.%m.%Y %H:%M"),
        )
        logger.debug("HTML-шаблон успешно отрендерен (%d символов)", len(html_content))
    except Exception as exc:
        logger.exception("Ошибка рендеринга HTML-шаблона")
        raise PDFGenerationError(f"Ошибка рендеринга шаблона: {exc}") from exc

    output_dir = _ensure_reports_dir()
    output_path = output_dir / _build_filename(report_type)

    try:
        HTML(string=html_content, base_url=str(TEMPLATES_DIR)).write_pdf(output_path)
    except Exception as exc:
        logger.exception("Ошибка конвертации HTML в PDF")
        raise PDFGenerationError(f"Не удалось создать PDF: {exc}") from exc

    logger.info("PDF успешно сохранён: %s", output_path.name)
    return output_path
