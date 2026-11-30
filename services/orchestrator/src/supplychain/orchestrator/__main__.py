"""usage: python -m supplychain.orchestrator  (env: LLM_PROVIDER, GATEWAY_URL, OLLAMA_*, OPENAI_*, PORT)"""

from supplychain.orchestrator.main import Settings, create_app

if __name__ == "__main__":
    settings = Settings()
    create_app(settings).run(port=settings.port, host=settings.host)
