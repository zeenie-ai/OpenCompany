"""An exception logged through structlog shows its traceback once.

The processors render the traceback into the message. Since structlog 24.1
the stock ``BoundLogger.exception()`` calls ``logging.Logger.exception``,
whose record carries ``exc_info`` too, and the handler's ``"%(message)s"``
formatter printed the traceback again: twice on the console, and after the
JSON line in JSON mode.
"""

import io
import json
import logging
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import structlog

import core.logging as logging_module

LOGGER = "tests.exception_logging"


@pytest.fixture
def output(monkeypatch):
    """What the app's logging configuration writes for one logger, through a
    handler formatted as ``configure_logging`` formats the root's. structlog's
    configuration and the loggers it touches are put back afterwards."""
    saved = structlog.get_config()
    monkeypatch.setattr(logging_module.logging, "basicConfig", Mock())
    for name in ("temporalio.activity", "temporalio.worker._workflow_instance"):
        monkeypatch.setattr(logging.getLogger(name), "filters", [])
    for name in ("httpx", "httpcore"):
        monkeypatch.setattr(logging.getLogger(name), "level", logging.NOTSET)
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(message)s"))
    target = logging.getLogger(LOGGER)
    monkeypatch.setattr(target, "handlers", [handler])
    monkeypatch.setattr(target, "propagate", False)
    monkeypatch.setattr(target, "level", logging.INFO)
    yield stream
    structlog.configure(**saved)


def log_a_failure(log_format):
    logging_module.configure_logging(SimpleNamespace(log_level="INFO", log_file=None, log_format=log_format))
    log = logging_module.get_logger(LOGGER)
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        log.exception("operation failed")


def test_the_console_shows_the_traceback_once(output):
    log_a_failure("text")

    text = output.getvalue()
    assert text.count("Traceback (most recent call last)") == 1
    assert "RuntimeError: boom" in text
    assert "error" in text.splitlines()[0]


def test_json_mode_writes_one_json_line_with_the_traceback_in_it(output):
    log_a_failure("json")

    record = json.loads(output.getvalue())
    assert record["level"] == "error"
    assert record["event"] == "operation failed"
    assert record["exception"].startswith("Traceback (most recent call last)")
