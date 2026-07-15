import logging
from pathlib import Path

from app.core import logging as app_logging


def test_configure_logging_does_not_duplicate_handlers(monkeypatch, tmp_path: Path) -> None:
    loggers = [logging.getLogger()]
    loggers.extend(logging.getLogger(logger_name) for logger_name, _, _ in app_logging.SERVICE_LOGGERS.values())
    original_handlers = {logger: list(logger.handlers) for logger in loggers}

    monkeypatch.setattr(app_logging.settings, "log_file", str(tmp_path / "backend.log"))
    monkeypatch.setattr(app_logging.settings, "log_file_api", str(tmp_path / "api.log"))
    monkeypatch.setattr(app_logging.settings, "log_file_ingestion", str(tmp_path / "ingestion.log"))
    monkeypatch.setattr(app_logging.settings, "log_file_retrieval", str(tmp_path / "retrieval.log"))
    monkeypatch.setattr(app_logging.settings, "log_file_llm", str(tmp_path / "llm.log"))
    monkeypatch.setattr(app_logging.settings, "log_file_embedding", str(tmp_path / "embedding.log"))
    monkeypatch.setattr(app_logging.settings, "log_file_reranker", str(tmp_path / "reranker.log"))

    try:
        app_logging.configure_logging()
        app_logging.configure_logging()

        assert _count_marked_handlers(logging.getLogger(), "backend_console") == 1
        assert _count_marked_handlers(logging.getLogger(), "backend_file") == 1
        for service, (logger_name, _, _) in app_logging.SERVICE_LOGGERS.items():
            assert _count_marked_handlers(logging.getLogger(logger_name), f"{service}_file") == 1
    finally:
        for logger, handlers in original_handlers.items():
            for handler in logger.handlers:
                if handler not in handlers:
                    handler.close()
            logger.handlers = handlers


def test_configure_logging_uses_plain_append_files(monkeypatch, tmp_path: Path) -> None:
    root_logger = logging.getLogger()
    original_handlers = list(root_logger.handlers)
    backend_log = tmp_path / "backend.log"

    monkeypatch.setattr(app_logging.settings, "log_file", str(backend_log))
    monkeypatch.setattr(app_logging.settings, "log_file_api", "")
    monkeypatch.setattr(app_logging.settings, "log_file_ingestion", "")
    monkeypatch.setattr(app_logging.settings, "log_file_retrieval", "")
    monkeypatch.setattr(app_logging.settings, "log_file_llm", "")
    monkeypatch.setattr(app_logging.settings, "log_file_embedding", "")
    monkeypatch.setattr(app_logging.settings, "log_file_reranker", "")

    try:
        app_logging.configure_logging()
        logging.getLogger("test_logging").info("event=test_log_written")

        assert backend_log.exists()
        assert not list(tmp_path.glob("backend.log.*"))
        assert not list(tmp_path.glob("*.zip"))
    finally:
        for handler in root_logger.handlers:
            if handler not in original_handlers:
                handler.close()
        root_logger.handlers = original_handlers


def test_configure_logging_suppresses_watchfiles_logs(monkeypatch, tmp_path: Path) -> None:
    root_logger = logging.getLogger()
    original_handlers = list(root_logger.handlers)
    backend_log = tmp_path / "backend.log"

    monkeypatch.setattr(app_logging.settings, "log_file", str(backend_log))
    monkeypatch.setattr(app_logging.settings, "log_file_api", "")
    monkeypatch.setattr(app_logging.settings, "log_file_ingestion", "")
    monkeypatch.setattr(app_logging.settings, "log_file_retrieval", "")
    monkeypatch.setattr(app_logging.settings, "log_file_llm", "")
    monkeypatch.setattr(app_logging.settings, "log_file_embedding", "")
    monkeypatch.setattr(app_logging.settings, "log_file_reranker", "")

    try:
        app_logging.configure_logging()
        logging.getLogger("watchfiles.main").info("1 change detected")
        logging.getLogger("app.test").info("event=kept")

        log_text = backend_log.read_text(encoding="utf-8")
        assert "change detected" not in log_text
        assert "event=kept" in log_text
    finally:
        for handler in root_logger.handlers:
            if handler not in original_handlers:
                handler.close()
        root_logger.handlers = original_handlers


def _count_marked_handlers(logger: logging.Logger, marker: str) -> int:
    return sum(1 for handler in logger.handlers if getattr(handler, "_backend_marker", None) == marker)
