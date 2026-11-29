# ADR 0001 — Local-first, AgentCore-ready

- **Status:** accepted · 2026-11-29

## Context
The project recreates the "AWS Agentic AI Demonstrated" lab architecture (orchestrator + specialists, MCP tools, RAG, memory, OAuth, guardrails, VPC isolation) to study modern agentic architecture and AI security. The AWS account with credits is not available yet, and cloud services such as OpenSearch Serverless or NAT Gateways bill per hour even when idle.

## Decision
Build and run everything **locally first** (Docker Compose) with AWS-faithful equivalents (OpenSearch, Keycloak, an AgentCore-Memory-like API), while keeping the **agent code deployable unchanged to Amazon Bedrock AgentCore**:
- agents use the `bedrock-agentcore` SDK (`/invocations`, `/ping`);
- configuration comes only from environment variables with the lab's names (`GUARDRAIL_ID`, `GATEWAY_URL`, `MEMORY_ID`, ...);
- every external dependency sits behind an interface (`LLMProvider`, `VectorStore`, `MemoryStore`, `TokenVerifier`, `GuardrailEngine`) with a local implementation and an AWS stub.

## Consequences
- Zero cloud cost during development; paid LLM API only for demos.
- Some AWS behaviour (IAM, managed guardrail tiers, VPC endpoints) is approximated, not reproduced.
- A later phase adds Terraform and AWS adapters without touching agent logic.
