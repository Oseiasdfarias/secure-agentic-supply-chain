# ADR 0002 — Clean Architecture per service, shared core, uv workspace

- **Status:** accepted · 2026-11-29

## Context
The system has four deployables (orchestrator, tools-gateway, kb-specialist, bff) that share a business domain and a security core (PII, vault, guardrails). The repository also has to show architectural thinking: readable, maintainable code with explicit boundaries.

## Decision
- One **uv workspace** with members `packages/*` (shared core), `services/*` (one per deployable) and `tools/*` (dev tools). Everything is imported under the `supplychain` namespace (PEP 420).
- **Inside each service:** `domain ← application ← adapters ← main.py`. `main.py` is the composition root, with manual dependency injection.
- **Between packages:**
  - the domain depends on nothing;
  - `security` depends only on the domain;
  - services depend on the domain and `security`, never on each other.
- Rules are enforced by **import-linter** contracts in CI, not just documented.
- **Every port needs at least two real or planned implementations** (local × AWS, or fake × real). This guards against ceremonial abstractions.

## Alternatives
- **One layered package:** simpler, but it mixes the services' dependencies and blurs their boundaries.
- **Feature slices with ports only at the edges:** pragmatic, but the architecture becomes hard to see.

## Consequences
- More `pyproject.toml` files and configuration.
- Each service builds a small image with only its own dependencies, which matches AgentCore Runtime and Lambda deployment.
- Breaking a boundary fails CI.
