"""The real app's loggers (AgentCore and uvicorn add their own handlers after create_app) mask identifiers."""

import logging

from orchestrator_fakes import FakeTokenVerifier, pseudonymizer

from supplychain.orchestrator.main import Settings, create_app

CPF = "529.982.247-25"


def test_framework_loggers_mask_identifiers(capsys, tmp_path):
    import uvicorn

    app = create_app(
        Settings(memory_db_path=tmp_path / "m.sqlite3"),
        verifier=FakeTokenVerifier(),
        pseudonymizer=pseudonymizer(),
    )
    uvicorn.Config(app, log_config=uvicorn.config.LOGGING_CONFIG).configure_logging()
    for name in ("bedrock_agentcore.app", "uvicorn.error"):
        try:
            raise RuntimeError(f"cpf {CPF}")
        except RuntimeError:
            logging.getLogger(name).error("failed for %s", CPF, exc_info=True)
    access = ("127.0.0.1:5000", "GET", f"/x?cpf={CPF}", "1.1", 200)
    logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d', *access)
    captured = capsys.readouterr()
    out = captured.err + captured.out
    assert CPF not in out
    assert "Logging error" not in out
    assert '"GET /x?cpf=[CPF] HTTP/1.1" 200' in out
