"""Пользовательские исключения проекта."""


class ReportGeneratorError(Exception):
    """Базовая ошибка генератора отчётов."""


class ConfigurationError(ReportGeneratorError):
    """Ошибка конфигурации (.env, провайдер, ключ API)."""


class DialogInputError(ReportGeneratorError):
    """Ошибка входных данных (пустой или некорректный диалог)."""


class AIProcessingError(ReportGeneratorError):
    """Ошибка при обращении к ИИ или разборе ответа."""


class PDFGenerationError(ReportGeneratorError):
    """Ошибка при генерации PDF."""


class ImageGenerationError(ReportGeneratorError):
    """Ошибка при генерации изображения."""
