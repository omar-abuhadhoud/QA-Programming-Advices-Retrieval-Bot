import atexit
import logging
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from queue import Queue
import sys

from backend.core.config import settings

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s - %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
SERVICE_LOGGERS = {
    "api": ("backend.api", "log_level_api", "log_file_api"),
    "ingestion": ("backend.business.ingestion", "log_level_ingestion", "log_file_ingestion"),
    "retrieval": ("backend.business.retrieval", "log_level_retrieval", "log_file_retrieval"),
    "llm": ("backend.business.llm_classifier", "log_level_llm", "log_file_llm"),
    "embedding": ("backend.business.embeddings", "log_level_embedding", "log_file_embedding"),
    "reranker": ("backend.business.reranker", "log_level_reranker", "log_file_reranker"),
}
SUPPRESSED_LOGGER_PREFIXES = ("watchfiles.",)
ASYNC_HANDLER_MARKER = "async_queue"

_log_queue: Queue | None = None
_queue_listener: QueueListener | None = None


def configure_logging() -> None:
    global _log_queue, _queue_listener

    shutdown_logging()
    root_logger = logging.getLogger()
    root_logger.setLevel(_log_level(settings.log_level))
    _remove_async_handlers(root_logger)

    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)
    output_handlers: list[logging.Handler] = []

    console = _console_handler(formatter, settings.log_level)
    output_handlers.append(console)
    if settings.log_file:
        output_handlers.append(_file_handler(formatter, settings.log_file, settings.log_level))

    for _, (logger_name, level_setting, file_setting) in SERVICE_LOGGERS.items():
        logger = logging.getLogger(logger_name)
        level_name = getattr(settings, level_setting) or settings.log_level
        logger.setLevel(_log_level(level_name))
        logger.propagate = True
        log_file = getattr(settings, file_setting)
        if log_file:
            handler = _file_handler(formatter, log_file, level_name)
            handler.addFilter(_OnlyLoggerFilter(logger_name))
            output_handlers.append(handler)

    _log_queue = Queue()
    queue_handler = QueueHandler(_log_queue)
    setattr(queue_handler, "_backend_marker", ASYNC_HANDLER_MARKER)
    queue_handler.addFilter(_SuppressNoisyLoggersFilter())
    root_logger.addHandler(queue_handler)

    _queue_listener = QueueListener(_log_queue, *output_handlers, respect_handler_level=True)
    _queue_listener.start()


def flush_logging() -> None:
    if _log_queue is not None:
        _log_queue.join()


def shutdown_logging() -> None:
    global _log_queue, _queue_listener

    if _queue_listener is not None:
        _queue_listener.stop()
        for handler in _queue_listener.handlers:
            handler.close()
    _queue_listener = None
    _log_queue = None


def _remove_async_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        if getattr(handler, "_backend_marker", None) == ASYNC_HANDLER_MARKER:
            logger.removeHandler(handler)
            handler.close()


def _log_level(level_name: str | None) -> int:
    if not level_name:
        return logging.INFO
    return getattr(logging, level_name.upper(), logging.INFO)


def _console_handler(formatter: logging.Formatter, level_name: str | None) -> logging.Handler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handler.setLevel(_log_level(level_name))
    return handler


def _file_handler(formatter: logging.Formatter, file_path: str, level_name: str | None) -> logging.Handler:
    log_path = Path(file_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(formatter)
    handler.setLevel(_log_level(level_name))
    return handler


class _OnlyLoggerFilter(logging.Filter):
    def __init__(self, logger_name: str) -> None:
        super().__init__()
        self.logger_name = logger_name

    def filter(self, record: logging.LogRecord) -> bool:
        return record.name == self.logger_name or record.name.startswith(f"{self.logger_name}.")


class _SuppressNoisyLoggersFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not any(
            record.name == prefix.rstrip(".") or record.name.startswith(prefix)
            for prefix in SUPPRESSED_LOGGER_PREFIXES
        )


atexit.register(shutdown_logging)
