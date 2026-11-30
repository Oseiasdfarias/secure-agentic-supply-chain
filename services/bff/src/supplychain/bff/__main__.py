"""usage: python -m supplychain.bff  (env: ORCHESTRATOR_URL, KEYCLOAK_*, *_CLIENT_SECRET, VALKEY_*)"""

import uvicorn

from supplychain.bff.main import Settings, create_app

if __name__ == "__main__":
    settings = Settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
