"""usage: python -m supplychain.kb_specialist [serve|ingest]   (env: KNOWLEDGE_BASE_ID, OPENSEARCH_URL, …)"""

import sys

import uvicorn

from supplychain.kb_specialist.main import Settings, create_app, ingest

if __name__ == "__main__":
    settings = Settings()
    if sys.argv[1:] == ["ingest"]:
        print(f"indexed {ingest(settings)} chunks into {settings.knowledge_base_id}")
    else:
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
