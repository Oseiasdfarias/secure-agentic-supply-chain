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


def test_bad_format_args_never_raise_into_the_caller():
    r = record("bad %s %s", "x")
    assert AnonymizingLogFilter().filter(r)
    assert "bad" in r.getMessage()


def test_service_install_covers_loggers_and_handlers_created_later(capsys):
    from supplychain.security.logging_filter import install_for_service

    install_for_service()
    late = logging.getLogger("created-after-install")
    late.propagate = False
    late.addHandler(logging.StreamHandler())  # stderr at this point is pytest's capture
    try:
        raise ValueError(f"customer {CPF} not found")
    except ValueError:
        late.error("lookup %s failed", CPF, exc_info=True)
    late.error("bad %s %s", CPF)
    err = capsys.readouterr().err
    assert CPF not in err
    assert "[CPF]" in err
    assert logging.raiseExceptions is False  # a failing handler must not print the live exception


def test_numbers_and_split_identifiers_are_masked(capsys):
    from decimal import Decimal

    from supplychain.security.logging_filter import install_for_service

    install_for_service()
    late = logging.getLogger("numbers-after-install")
    late.propagate = False
    late.addHandler(logging.StreamHandler())
    late.error("cpf %s", 52998224725)
    late.error("cnpj %s/%s", "11.222.333", "0001-81")
    late.error("n=%d total=%.2f", Decimal(3), Decimal("1.5"))
    err = capsys.readouterr().err
    assert "52998224725" not in err
    assert "11.222.333/0001-81" not in err
    assert "n=3 total=1.50" in err


def test_uvicorn_access_args_keep_their_shape():
    from supplychain.security.logging_filter import anonymize_record

    r = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4:1", "GET", f"/x?cpf={CPF}", "1.1", 200),
        None,
    )
    anonymize_record(r)
    assert isinstance(r.args, tuple)
    assert len(r.args) == 5
    assert CPF not in r.getMessage()
