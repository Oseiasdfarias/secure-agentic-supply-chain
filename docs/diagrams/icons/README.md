# Icons

Logos and icons used in the architecture diagrams, for nominative use only. Each logo is a trademark of its owner.

- `aws-*.png`: AWS Architecture Icons, plus `generic-*`, `onprem-*` and `programming-*` icons (React, FastAPI, Python, Envoy, users, storage, document). These are taken from the [`diagrams`](https://github.com/mingrammer/diagrams) package (MIT), v0.25.1.
- `brand-*.png`: the official GitHub organization avatar of each project (`https://github.com/<org>.png?size=256`), downloaded on 2026-11-29.

| File | Component | Source org |
|---|---|---|
| brand-keycloak.png | Keycloak | github.com/keycloak |
| brand-opensearch.png | OpenSearch | github.com/opensearch-project |
| brand-valkey.png | Valkey | github.com/valkey-io |
| brand-ollama.png | Ollama | github.com/ollama |
| brand-openai.png | OpenAI API | github.com/openai |
| brand-mcp.png | Model Context Protocol | github.com/modelcontextprotocol |

Amazon Bedrock AgentCore has no icon of its own here, so it uses the AWS Bedrock icon.

These icons are used by the documentation site's pages (`{{logo:…}}`). The diagrams no longer use them: the Mermaid diagrams in `site/diagrams/` have no icons, and the AWS diagram (`docs/diagrams/aws-architecture.drawio`) uses draw.io's official AWS icon set. See ADR 0013.
