"""usage: python -m supplychain.tools_gateway  (env: DATA_DIR, HOST, PORT)"""

import uvicorn

from supplychain.tools_gateway.main import Settings, create_app

if __name__ == "__main__":
    settings = Settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
