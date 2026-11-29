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


class AnonymizingLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = anonymize(record.getMessage())
        record.args = ()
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


SERVICE_LOGGERS = ("", "uvicorn", "uvicorn.error", "uvicorn.access")


def install_for_service() -> None:
    """Root logger plus uvicorn's own handlers (they don't propagate to the root)."""
    for name in SERVICE_LOGGERS:
        logger = logging.getLogger(name)
        if name and not logger.handlers:
            continue
        install_log_anonymizer(logger)
