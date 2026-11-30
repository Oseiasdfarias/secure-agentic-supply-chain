# ADR 0010 — No route out except one allowlisting egress proxy

- **Status:** accepted · 2026-11-29

## Context
Lab challenge F puts the agent runtimes in private VPC subnets. There, the only way to reach the model or any AWS service is a VPC interface endpoint (`bedrock-runtime`, …) or a NAT gateway. A compromised or manipulated agent (prompt injection) must not be able to send data anywhere it likes.

## Decision
- **One private network with IP masquerading off** (`com.docker.network.bridge.enable_ip_masquerade=false`).
  - Every service is on it: orchestrator, kb-specialist, tools-gateway, Valkey, OpenSearch and Keycloak.
  - They reach each other by name, and their ports are published on **127.0.0.1** for development.
  - Packets they send to the internet are never source-NATed, so nothing gets out. Unlike `internal: true`, published ports still work.
- **One egress proxy** (tinyproxy, deny by default) is the only service also on a normal network.
  - Its allowlist holds `api.openai.com` (CONNECT 443), the NAT/allowlist analogue, and `host.docker.internal`, the model endpoint.
  - The services use it through `HTTP(S)_PROXY`, and `NO_PROXY` covers every internal name.
- **Model endpoint:** the host's Ollama listens on 127.0.0.1 only. A host-network socat relay exposes it on the Docker gateway address (`172.17.0.1:11435`), and only the proxy is allowed to reach it. This is the local `bedrock-runtime` interface endpoint.
- **Every service runs in a container:**
  - the orchestrator and the kb-specialist got images built like the gateway's;
  - all of them run as non-root, with `read_only` filesystems, `cap_drop: ALL` and `no-new-privileges`;
  - memory lives in a named volume;
  - ingestion runs in the kb-specialist container (`make ingest`).
- **Policy as code:**
  - `tests/attacks/test_network_policy.py` parses `compose.yaml` on every CI run (masquerade off; only the proxy on `egress`; ports on 127.0.0.1; hardening on every service; the exact allowlist);
  - `tests/integration/test_network.py` probes from inside the containers.

## Consequences
- **Verified live:**
  - direct requests from the orchestrator, kb-specialist and gateway fail;
  - through the proxy, `example.com`, `api.openai.com.evil.com` and `1.1.1.1` get 403;
  - the model endpoint answers 200, and OpenAI answers 401 (reached, no key sent);
  - the containerized orchestrator answers a stock question.
- **Containers can still reach other ports on the host** through the gateway address. Production would use `internal: true` (or security groups) for the data stores and give up publishing their ports.
- **The proxy filters by host name, not by content.** An allowed host (OpenAI) is still an exfiltration path for whatever the model is sent. That is why pseudonymization happens before the boundary (ADR 0006).
- **On AWS this becomes:** private subnets; interface endpoints for `bedrock-runtime`, `bedrock-agentcore` and `logs`; no NAT, or a NAT behind a firewall allowlist; and security groups that allow 443 within the VPC.
