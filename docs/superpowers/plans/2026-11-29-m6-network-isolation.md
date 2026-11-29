# M6 — Isolated networks and a single egress proxy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** lab challenge F (the one the user did not finish in the exam). Every service runs in a container that **cannot reach the internet**. The only way out is an egress proxy with a domain allowlist, the local stand-in for the lab's private subnets plus NAT and VPC endpoints.

**Architecture:**
- `private` network: a bridge with IP masquerading **off**. Containers talk to each other by name, and their ports are published on 127.0.0.1 for local development, but nothing they send can leave the machine.
- `egress` network: a normal bridge. Only `egress-proxy` (tinyproxy, allowlist `FilterDefaultDeny`) joins both.
- `model-endpoint`: a host-network socat relay from the Docker gateway to the host's Ollama (which only listens on 127.0.0.1). It plays the role of the lab's `bedrock-runtime` interface endpoint, and it is reachable only through the proxy's allowlist.
- The orchestrator and the kb-specialist get images (same hardening as the gateway) and `HTTP(S)_PROXY=http://egress-proxy:8888` with `NO_PROXY` for internal names.

**Tech Stack:** Docker Compose networks (`com.docker.network.bridge.enable_ip_masquerade=false`), tinyproxy on Alpine, alpine/socat.

**Spec:** `docs/design.md` §5.1 (`egress-proxy` row), §5.3 ("Network exfiltration" row); lab doc `01_desafios/F_vpc-runtimes.md`.

## Global Constraints
- The egress allowlist holds exactly `api.openai.com` (port 443, CONNECT) and the model endpoint (`host.docker.internal:11435`).
- Every published port binds `127.0.0.1`.
- Every app container: `no-new-privileges`, `cap_drop: [ALL]`, a non-root user, `read_only` where the app allows it.
- Secrets only from `.env`.

## Review Focus
1. **Direct internet from any app container** (orchestrator, kb-specialist, gateway, stores): it fails. *Test:* Task 3 `test_containers_cannot_reach_the_internet_directly`.
2. **Through the proxy to a domain not on the list** (`example.com`, an IP literal, `api.openai.com.evil.com`): denied. *Test:* Task 3 `test_proxy_denies_unlisted_destinations`.
3. **Compose drift:** a new service attached to `egress`, a port bound to 0.0.0.0, masquerading turned back on. *Test:* Task 1 static compose tests, run in CI.
4. **The stack still works end to end in containers:** a question answered through orchestrator → gateway / kb-specialist, with the model reached via the proxy. *Test:* Task 3 `test_containerized_orchestrator_answers`.
5. **NO_PROXY gaps:** internal calls (Keycloak JWKS, Valkey, gateway, kb-specialist, OpenSearch) must not go through the proxy, where they would be denied. *Test:* Task 3 end-to-end.

### Task 1: Networks, egress proxy, model endpoint, static compose tests
`compose.yaml` networks and services; `infra/egress-proxy/{Dockerfile,tinyproxy.conf,allowlist}`; `tests/attacks/test_network_policy.py`, which parses `compose.yaml` (masquerading off on `private`; only `egress-proxy` on `egress`; ports on 127.0.0.1; hardening keys); the threat row `test_internal_services_cannot_reach_the_internet` becomes the static check.

### Task 2: Images for the orchestrator and the kb-specialist
`services/orchestrator/Dockerfile`, `services/kb-specialist/Dockerfile` (the gateway's pattern, with the spaCy model included), compose services with proxy env vars, healthchecks and depends_on. Ingestion runs as `docker compose run --rm kb-specialist ingest`, and `make ingest` uses it.

### Task 3: Live isolation tests, ADR 0010, journal, README
`tests/integration/test_network.py` (`docker compose exec` probes, plus an answer from the containerized orchestrator on 127.0.0.1:8080); ADR 0010; journal m6/01; README (M6 done, M7 next, threat table, getting started).
