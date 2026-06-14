"""Flask API для генерации PDF-отчётов."""

from __future__ import annotations

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from utils.ai_processor import Provider
from utils.exceptions import (
    AIProcessingError,
    ConfigurationError,
    DialogInputError,
    ReportGeneratorError,
)
from utils.logger import get_logger, setup_logging
from utils.report_service import create_report
from utils.report_types import ReportType

setup_logging()
logger = get_logger("api")

app = Flask(__name__)


@app.errorhandler(ReportGeneratorError)
def handle_report_error(exc: ReportGeneratorError):
    logger.error("Ошибка генерации отчёта: %s", exc)
    status = 400 if isinstance(exc, DialogInputError) else 422
    if isinstance(exc, ConfigurationError):
        status = 500
    return jsonify({"error": str(exc)}), status


@app.errorhandler(HTTPException)
def handle_http_error(exc: HTTPException):
    if exc.code == 404:
        return jsonify({
            "error": "Маршрут не найден.",
            "endpoints": {
                "GET /": "Описание API",
                "GET /health": "Проверка состояния",
                "POST /generate-report": "Генерация PDF-отчёта",
            },
        }), 404
    return jsonify({"error": exc.description or str(exc)}), exc.code


@app.errorhandler(Exception)
def handle_unexpected_error(exc: Exception):
    logger.exception("Непредвиденная ошибка API")
    return jsonify({"error": "Внутренняя ошибка сервера."}), 500


@app.route("/", methods=["GET"])
def index():
    return jsonify({
        "service": "AI Client Report Generator API",
        "endpoints": {
            "GET /health": "Проверка состояния сервера",
            "POST /generate-report": "Создание PDF-отчёта",
        },
        "report_types": ["standard", "design", "product"],
        "examples": {
            "standard": {
                "method": "POST",
                "url": "/generate-report",
                "json": {
                    "report_type": "standard",
                    "dialog": "текст транскрибации...",
                    "provider": "openai",
                },
            },
            "product": {
                "method": "POST",
                "url": "/generate-report",
                "json": {
                    "report_type": "product",
                    "product_name": "Увлажняющий крем SPF 30",
                    "price": "1 290 ₽",
                },
            },
        },
    })


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


def _parse_report_type(value: str | None) -> ReportType:
    if not value or value == "standard":
        return "standard"
    if value in ("design", "product"):
        return value  # type: ignore[return-value]
    raise DialogInputError("report_type должен быть standard, design или product.")


@app.route("/generate-report", methods=["POST"])
def generate_report():
    """
    POST /generate-report

    JSON для product:
    {"report_type": "product", "product_name": "...", "price": "1 290 ₽"}

    JSON для standard/design:
    {"report_type": "standard", "dialog": "..."}
    """
    logger.info("POST /generate-report — получен запрос")

    dialog_text = ""
    provider: Provider | None = None
    report_type: ReportType = "standard"
    product_name: str | None = None
    price: str | None = None

    try:
        if request.is_json:
            payload = request.get_json(silent=True) or {}
            dialog_text = payload.get("dialog", "")
            provider = payload.get("provider")
            report_type = _parse_report_type(payload.get("report_type"))
            product_name = payload.get("product_name")
            price = payload.get("price")
        elif "product_name" in request.form:
            report_type = _parse_report_type(request.form.get("report_type", "product"))
            product_name = request.form.get("product_name")
            price = request.form.get("price")
        elif "dialog" in request.form:
            dialog_text = request.form["dialog"]
            provider = request.form.get("provider")
            report_type = _parse_report_type(request.form.get("report_type"))
        elif "file" in request.files:
            uploaded = request.files["file"]
            if not uploaded.filename:
                raise DialogInputError("Загруженный файл не имеет имени.")
            try:
                dialog_text = uploaded.read().decode("utf-8")
            except UnicodeDecodeError as exc:
                raise DialogInputError("Файл должен быть в кодировке UTF-8.") from exc
            provider = request.form.get("provider")
            report_type = _parse_report_type(request.form.get("report_type"))
            product_name = request.form.get("product_name")
            price = request.form.get("price")
        else:
            raise DialogInputError("Укажите dialog/file или product_name+price.")

        if report_type == "product":
            if not product_name or not price:
                raise DialogInputError("Для product нужны product_name и price.")
            logger.info("Product-запрос: name=%s, price=%s", product_name, price)
            pdf_path = create_report(
                report_type="product",
                product_name=product_name,
                price=str(price),
            )
        else:
            if not dialog_text or not dialog_text.strip():
                raise DialogInputError("Текст диалога не может быть пустым.")
            logger.info(
                "Диалог (%d символов), report_type=%s, provider=%s",
                len(dialog_text),
                report_type,
                provider or "default",
            )
            pdf_path = create_report(dialog_text, report_type=report_type, provider=provider)

        logger.info("Отчёт отправлен клиенту: %s", pdf_path.name)
        return send_file(
            pdf_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=pdf_path.name,
        )

    except ReportGeneratorError:
        raise
    except Exception as exc:
        logger.exception("Сбой обработки запроса /generate-report")
        raise AIProcessingError(f"Ошибка обработки запроса: {exc}") from exc


if __name__ == "__main__":
    logger.info("Запуск Flask API на http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)
