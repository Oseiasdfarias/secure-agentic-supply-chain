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
