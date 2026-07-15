import logging
from pathlib import Path
import sys

from app.core.config import settings

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s - %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
SERVICE_LOGGERS = {
    "api": ("app.api", "log_level_api", "log_file_api"),
    "ingestion": ("app.services.ingestion", "log_level_ingestion", "log_file_ingestion"),
    "retrieval": ("app.services.retrieval", "log_level_retrieval", "log_file_retrieval"),
    "llm": ("app.services.llm_classifier", "log_level_llm", "log_file_llm"),
    "embedding": ("app.services.embeddings", "log_level_embedding", "log_file_embedding"),
    "reranker": ("app.services.reranker", "log_level_reranker", "log_file_reranker"),
}
SUPPRESSED_LOGGER_PREFIXES = ("watchfiles.",)


def configure_logging() -> None:
    root_logger = logging.getLogger()
    root_logger.setLevel(_log_level(settings.log_level))

    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)

    _add_handler_once(root_logger, _console_handler(formatter, settings.log_level), "backend_console")
    if settings.log_file:
        _add_handler_once(root_logger, _file_handler(formatter, settings.log_file, settings.log_level), "backend_file")

    for service, (logger_name, level_setting, file_setting) in SERVICE_LOGGERS.items():
        logger = logging.getLogger(logger_name)
        level_name = getattr(settings, level_setting) or settings.log_level
        logger.setLevel(_log_level(level_name))
        logger.propagate = True
        log_file = getattr(settings, file_setting)
        if log_file:
            _add_handler_once(logger, _file_handler(formatter, log_file, level_name), f"{service}_file")


def _log_level(level_name: str | None) -> int:
    if not level_name:
        return logging.INFO
    return getattr(logging, level_name.upper(), logging.INFO)


def _console_handler(formatter: logging.Formatter, level_name: str | None) -> logging.Handler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handler.setLevel(_log_level(level_name))
    handler.addFilter(_SuppressNoisyLoggersFilter())
    return handler


def _file_handler(formatter: logging.Formatter, file_path: str, level_name: str | None) -> logging.Handler:
    log_path = Path(file_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(formatter)
    handler.setLevel(_log_level(level_name))
    handler.addFilter(_SuppressNoisyLoggersFilter())
    return handler


def _add_handler_once(logger: logging.Logger, handler: logging.Handler, marker: str) -> None:
    for existing in logger.handlers:
        if getattr(existing, "_backend_marker", None) == marker:
            existing.setLevel(handler.level)
            handler.close()
            return

    setattr(handler, "_backend_marker", marker)
    logger.addHandler(handler)


class _SuppressNoisyLoggersFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not any(
            record.name == prefix.rstrip(".") or record.name.startswith(prefix)
            for prefix in SUPPRESSED_LOGGER_PREFIXES
        )
