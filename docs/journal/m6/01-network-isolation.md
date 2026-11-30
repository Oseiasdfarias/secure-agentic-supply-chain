# M6 · 01 — Nothing leaves except through one door

- **Date:** 2026-11-29
- **Commits:** `M6 Task 1..HEAD`
- **Lab challenge:** F (the one left unfinished in the exam)

## Context
Every layer so far assumed an honest network. Challenge F takes away a manipulated agent's way out.

## What was built
- `private` network (masquerade off), `egress` network, `egress-proxy` (tinyproxy, allowlist), `model-endpoint` (socat relay to the host's Ollama).
- Images for the orchestrator and the kb-specialist; the whole stack runs with `make up`.
- Static policy tests (CI) and live probes (integration).

## How it works
```
orchestrator ──X──▶ example.com                     (no NAT on `private`: no route out)
orchestrator ──▶ egress-proxy ──X──▶ example.com     (403, not on the allowlist)
orchestrator ──▶ egress-proxy ──▶ host.docker.internal:11435 ──▶ model-endpoint ──▶ Ollama (127.0.0.1)
orchestrator ──▶ egress-proxy ──▶ api.openai.com:443 (only when LLM_PROVIDER=openai)
```

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Masquerade off on one bridge | `internal: true` everywhere | Keeps 127.0.0.1 ports for development while blocking egress |
| tinyproxy, deny by default | squid | 8 MB image, one config file, domain filter for CONNECT |
| socat relay to the host's Ollama | Ollama in a container | No second copy of the models (GBs) and no system changes |
| Compose policy tests in CI | Only live probes | Drift (a new service on `egress`, a 0.0.0.0 port) fails the build |

## Problems and fixes
- `BedrockAgentCoreApp.run` picks its bind host itself: `HOST` is now passed explicitly (0.0.0.0 inside the container).
- A read-only root filesystem needs `HOME=/tmp`, and the memory volume directory must be owned by the app user.

## Verification
- `tests/attacks/test_network_policy.py` (static, CI), plus the threat row `test_internal_services_cannot_reach_the_internet`.
- `tests/integration/test_network.py`, live:
  - from 3 services, direct requests fail;
  - through the proxy, unlisted destinations get 403;
  - the model endpoint and OpenAI are reachable;
  - the containerized orchestrator answers "8 units of SKU-0013" (about 3 min on CPU).

## For the docs site
Animate the four arrows above. Show `compose.yaml`'s networks block next to the lab's VPC diagram (private subnets, endpoints, NAT).

## Next
M7: the web panel and BFF.
