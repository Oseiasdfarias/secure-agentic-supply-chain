"""Log anonymization: personal data and discount codes never reach a log line (messages, args, tracebacks).

Uses fast regexes, not Presidio, so logging stays cheap. Names cannot be found this way; the code logs
types and counts, never values, and this filter is the safety net for identifiers.
"""

from __future__ import annotations

import logging
import re

MASKS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}"), "[EMAIL]"),
    (re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)"), "[CNPJ]"),
    (re.compile(r"(?<!\d)\d{3}[.\s-]?\d{3}[.\s-]?\d{3}[.\s-]?\d{2}(?!\d)"), "[CPF]"),
    (re.compile(r"(?<![\w+])(?:\+55\s?)?(?:\(?\d{2}\)?\s?)?(?:9\d{4}|\d{4})[-\s]\d{4}(?![\w-])"), "[PHONE]"),
    (re.compile(r"DISC-[A-Z]{3}-\d{4}"), "[DISCOUNT_CODE]"),
)


def anonymize(text: str) -> str:
    for pattern, placeholder in MASKS:
        text = pattern.sub(placeholder, text)
    return text


def _mask_arg(value: object) -> object:
    return value if isinstance(value, int | float | bool | None) else anonymize(str(value))


def anonymize_record(record: logging.LogRecord) -> logging.LogRecord:
    """Mask message, arguments, traceback and stack text of a record, in place (idempotent)."""
    if record.name == "uvicorn.access" and isinstance(record.args, tuple):
        # uvicorn's access formatter unpacks the args: keep their shape, mask the text ones
        record.args = tuple(_mask_arg(a) for a in record.args)
        record.msg = anonymize(str(record.msg))
    else:
        # mask the formatted line, so numbers and values split across arguments are caught too
        try:
            message = record.getMessage()
        except Exception:  # bad format args must never raise into the code that logs
            message = f"{record.msg} [unformattable arguments]"
        record.msg, record.args = anonymize(message), ()
    if record.exc_info and not record.exc_text:
        record.exc_text = logging.Formatter().formatException(record.exc_info)
    if record.exc_text:
        record.exc_text = anonymize(record.exc_text)
    record.exc_info = None  # formatters that read the live exception (AgentCore's JSON one) can't leak it
    if record.stack_info:
        record.stack_info = anonymize(record.stack_info)
    return record


class AnonymizingLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        anonymize_record(record)
        return True


class AnonymizingFormatter(logging.Formatter):
    """Masks the whole formatted line, including exception tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        return anonymize(super().format(record))


def install_log_anonymizer(logger: logging.Logger | None = None) -> None:
    """Attach the filter and formatter to every handler of ``logger`` (the root logger by default)."""
    target = logger or logging.getLogger()
    if not target.handlers:
        logging.basicConfig(level=logging.INFO)
    for handler in target.handlers:
        if not any(isinstance(f, AnonymizingLogFilter) for f in handler.filters):
            handler.addFilter(AnonymizingLogFilter())
        if not isinstance(handler.formatter, AnonymizingFormatter):
            fmt = handler.formatter._fmt if handler.formatter else None
            handler.setFormatter(AnonymizingFormatter(fmt))


_factory_installed = False


def install_record_factory() -> None:
    """Anonymize every record when it is created: covers loggers and handlers added later by frameworks
    (AgentCore's JSON handler, uvicorn's dictConfig), which a per-handler filter would miss."""
    global _factory_installed  # noqa: PLW0603 - process-wide logging state, installed once
    if _factory_installed:
        return
    base = logging.getLogRecordFactory()

    def factory(*args: object, **kwargs: object) -> logging.LogRecord:
        return anonymize_record(base(*args, **kwargs))

    logging.setLogRecordFactory(factory)
    _factory_installed = True


SERVICE_LOGGERS = ("", "uvicorn", "uvicorn.error", "uvicorn.access", "bedrock_agentcore")


def install_for_service() -> None:
    """Record factory (every record, any handler) plus formatters on the handlers that exist now."""
    install_record_factory()
    logging.raiseExceptions = False  # "--- Logging error ---" would print the live exception, unmasked
    for name in SERVICE_LOGGERS:
        logger = logging.getLogger(name)
        if name and not logger.handlers:
            continue
        install_log_anonymizer(logger)
