import logging

from supplychain.security.logging_filter import (
    AnonymizingFormatter,
    AnonymizingLogFilter,
    install_log_anonymizer,
)

CPF = "529.982.247-25"


def record(msg: str, *args: object, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord("t", logging.INFO, __file__, 1, msg, args, exc_info)


def test_message_and_args_are_masked():
    r = record(
        "cliente %s, cpf %s, email %s, tel %s, cupom %s",
        "Ana",
        CPF,
        "ana@example.com",
        "(51) 99876-5432",
        "DISC-ABC-1234",
    )
    assert AnonymizingLogFilter().filter(r)
    text = r.getMessage()
    for raw in (CPF, "ana@example.com", "99876-5432", "DISC-ABC-1234"):
        assert raw not in text
    assert "[CPF]" in text
    assert "[EMAIL]" in text


def test_exception_text_is_masked():
    try:
        raise ValueError(f"customer {CPF} not found")
    except ValueError:
        import sys

        r = record("failed", exc_info=sys.exc_info())
    formatted = AnonymizingFormatter("%(message)s").format(r)
    assert CPF not in formatted
    assert "[CPF]" in formatted


def test_install_is_idempotent():
    logger = logging.getLogger("test-anonymizer")
    logger.addHandler(logging.StreamHandler())
    install_log_anonymizer(logger)
    install_log_anonymizer(logger)
    handler = logger.handlers[0]
    assert sum(isinstance(f, AnonymizingLogFilter) for f in handler.filters) == 1
    assert isinstance(handler.formatter, AnonymizingFormatter)
