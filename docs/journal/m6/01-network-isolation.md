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

## Review fix pass
The independent review probed the running stack and found one Critical problem and four Important ones. Each fix was verified by live probes I watched fail first, except the relay check: I wrote it after the relay had already moved, so I never saw it fail, and the reviewer's own probe is the red evidence for that one.
- **Critical:** the proxy filtered by host only, so any port of `host.docker.internal` was reachable through it. That reached other projects' LocalStack and MailHog. Now `FilterURLs On` pins scheme, host and port per line.
- **The model relay listened on `docker0`,** where every container could reach it. It now listens on the egress bridge and accepts only that subnet (socat `range=`).
- **DNS exfiltration:** external lookups worked from every container. `dns: [127.0.0.1]` keeps container names working and stops the rest.
- **Hardening drift:** the tests now check `cap_drop`, `read_only` (with named exceptions), a non-root `USER`, the DNS lock and the relay range. Keycloak and OpenSearch now drop all capabilities.
- **Host ports bound to 0.0.0.0:** fixing this needs root, so `sudo make host-firewall` adds the rule and the gap is documented. Its test is an xfail until the rule is applied.
- From the M5 sanity check: KB masking now drops a PERSON finding only when all its words are common words, so "Júlia", "JOÃO SILVA", "Ana-Clara Souza" and "Maria D'Ávila" stay masked.
