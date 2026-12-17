---
hide:

  - navigation
---

# Technologies

Each piece was chosen for one of two reasons: it behaves like the AWS service it stands in for, so the code moves to AWS without a rewrite, or it is the standard tool for the job.

## Agents and AI

<div class="mn-rows">
<div>{{icon:material/robot-outline}}<b>Strands Agents</b><span>The agent loop for the orchestrator and the specialist. Model-agnostic: Ollama, OpenAI or Bedrock.</span></div>
<div>{{icon:fontawesome/brands/aws}}<b>bedrock-agentcore SDK</b><span>The orchestrator speaks the AgentCore Runtime contract: <code>/invocations</code> and <code>/ping</code> on port 8080.</span></div>
<div>{{icon:simple/modelcontextprotocol}}<b>Model Context Protocol</b><span>The business tools are an MCP server; the agent discovers and calls them over HTTP.</span></div>
<div>{{icon:material/swap-horizontal}}<b>A2A protocol</b><span>Agent-to-agent delegation: the specialist publishes an agent card and accepts JSON-RPC tasks.</span></div>
<div>{{icon:material/router-network}}<b>LiteLLM proxy</b><span>One gateway for every model alias, with per-persona cost reports; it refuses to send pseudonymized conversations to the external alias.</span></div>
<div>{{icon:material/gavel}}<b>Guardrail judge</b><span>When switched on, qwen2.5:3b on Ollama reads what the cheap heuristics let through; on AWS, Bedrock <code>ApplyGuardrail</code> takes its place.</span></div>
<div>{{icon:simple/ollama}}<b>Ollama</b><span>The default local models: qwen2.5:3b for chat, bge-m3 for embeddings. No data leaves the machine.</span></div>
<div>{{icon:material/creation-outline}}<b>OpenAI (optional)</b><span>For demos, through the egress proxy, with synthetic data only.</span></div>
</div>

## Security and privacy

<div class="mn-rows">
<div>{{icon:simple/spacy}}<b>Presidio · spaCy</b><span>Personal-data detection with a Portuguese model, plus recognizers that validate CPF, CNPJ and CNH check digits.</span></div>
<div>{{icon:material/database-lock-outline}}<b>Valkey</b><span>The pseudonym vault: AES-GCM values looked up by HMAC, with an access-control user per service.</span></div>
<div>{{icon:simple/keycloak}}<b>Keycloak</b><span>OAuth2 client credentials, the <code>read</code> and <code>write</code> scopes, JWT signing keys.</span></div>
<div>{{icon:material/shield-check-outline}}<b>Guardrail pipeline</b><span>Steps configured with the fields of Bedrock <code>CreateGuardrail</code>, each adding to the security trace.</span></div>
<div>{{icon:material/transit-connection-variant}}<b>tinyproxy</b><span>The egress proxy: deny by default, two destinations pinned by host and port.</span></div>
<div>{{icon:material/key-chain-variant}}<b>PyJWT · cryptography</b><span>Token verification against the published keys; AES-GCM and HMAC for the vault.</span></div>
</div>

## Data and retrieval

<div class="mn-rows">
<div>{{icon:simple/opensearch}}<b>OpenSearch k-NN</b><span>The vector store, with the same index mapping as the lab's Bedrock knowledge base.</span></div>
<div>{{icon:material/magnify}}<b>BM25 · RRF</b><span>Hybrid search: lexical and vector results fused by reciprocal rank, so codes like SKU-0013 are found exactly.</span></div>
<div>{{icon:simple/sqlite}}<b>SQLite</b><span>Memory events and records, behind the AgentCore Memory interface, with bge-m3 vectors for semantic recall and consolidation.</span></div>
<div>{{icon:material/file-document-outline}}<b>Synthetic data</b><span>A fictitious Brazilian supply chain with valid check digits, and two poisoned documents.</span></div>
</div>

## Services and interface

<div class="mn-rows">
<div>{{icon:simple/python}}<b>Python 3.12 · uv</b><span>One workspace for every service and the shared security package.</span></div>
<div>{{icon:simple/fastapi}}<b>FastAPI · Starlette</b><span>The BFF, and the middleware that verifies tokens in every service.</span></div>
<div>{{icon:simple/react}}<b>React · Vite · TypeScript</b><span>The panel, built to static files and served by the BFF on the same origin.</span></div>
<div>{{icon:simple/docker}}<b>Docker Compose</b><span>Every service in a container: non-root, read-only, all capabilities dropped.</span></div>
</div>

## Quality

<div class="mn-rows">
<div>{{icon:simple/pytest}}<b>pytest</b><span>About 1,040 unit, contract and attack tests, plus integration tests against the running stack.</span></div>
<div>{{icon:material/check-decagram-outline}}<b>ruff · mypy --strict</b><span>Lint, format and static types on every commit.</span></div>
<div>{{icon:material/layers-triple-outline}}<b>import-linter</b><span>Architecture as tests: use cases never import a framework; services never import each other.</span></div>
<div>{{icon:material/chart-timeline-variant}}<b>OpenTelemetry · Langfuse</b><span>Traces across the services; eval scores attached to the traces in Langfuse, self-hosted.</span></div>
<div>{{icon:material/clipboard-check-outline}}<b>Evals with gates</b><span>Agent, retrieval, memory, guardrail and PII suites; thresholds in <code>evals/thresholds.yaml</code> fail the build.</span></div>
<div>{{icon:simple/terraform}}<b>Terraform</b><span>The AWS side as code, validated and policy-tested locally, never applied from here.</span></div>
<div>{{icon:simple/githubactions}}<b>GitHub Actions</b><span>CI on every push; this site is published with GitHub Pages.</span></div>
</div>
