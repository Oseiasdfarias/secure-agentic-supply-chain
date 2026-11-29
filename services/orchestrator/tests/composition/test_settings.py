from supplychain.orchestrator.main import Settings


def test_settings_repr_hides_the_openai_key():
    assert "sk-SECRET" not in repr(Settings(openai_api_key="sk-SECRET"))


def test_settings_read_a_dotenv_file(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    env = tmp_path / ".env"
    env.write_text("LLM_PROVIDER=openai\nOPENAI_API_KEY=sk-from-dotenv\n")
    s = Settings(_env_file=env)
    assert s.llm_provider == "openai"
    assert s.openai_api_key.get_secret_value() == "sk-from-dotenv"


def test_default_dotenv_location():
    assert Settings.model_config.get("env_file") == ".env"


def test_memory_is_wired_with_the_lab_defaults(tmp_path):
    from orchestrator_fakes import FakeTokenVerifier, pseudonymizer

    from supplychain.orchestrator.main import create_app

    s = Settings(memory_db_path=tmp_path / "memory.sqlite3")
    assert s.memory_id == "supply_chain_memory"
    assert s.memory_event_expiry_days == 30
    app = create_app(s, verifier=FakeTokenVerifier(), pseudonymizer=pseudonymizer())
    assert app.state.memory_scheduler is not None
    assert (tmp_path / "memory.sqlite3").exists()


def test_memory_can_be_turned_off(tmp_path):
    from orchestrator_fakes import FakeTokenVerifier, pseudonymizer

    from supplychain.orchestrator.main import create_app

    app = create_app(
        Settings(memory_id="", memory_db_path=tmp_path / "m.sqlite3"),
        verifier=FakeTokenVerifier(),
        pseudonymizer=pseudonymizer(),
    )
    assert app.state.memory_scheduler is None
    assert not (tmp_path / "m.sqlite3").exists()


def test_request_timeout_reaches_the_model():
    from supplychain.orchestrator.main import model_settings

    assert model_settings(Settings(request_timeout=300.0)).request_timeout == 300.0
