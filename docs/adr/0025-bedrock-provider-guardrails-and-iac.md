# ADR 0025 — Bedrock provider, Bedrock Guardrails behind the same ports, and the AWS side as Terraform

- **Status:** accepted · 2026-12-17 · backlog P10 (local part; no deploy)

## Context
- **The claim.** The project calls itself *AgentCore-ready* (ADR 0001), but `LLM_PROVIDER=bedrock` raised `NotImplementedError`, the guardrails existed only as the local pipeline, and the AWS side existed only as a diagram and a guide.
- **The constraint.** P10 had to make the AWS path real **without an AWS account in the loop**: no credentials, no `plan`, no `apply`, and nothing that downloads from the network.

## Decision
- **Model provider.** `make_model` builds Strands' `BedrockModel` for `LLM_PROVIDER=bedrock` ([models.py](../../services/orchestrator/src/supplychain/orchestrator/adapters/models.py)).
  - `BEDROCK_MODEL_ID` (an inference-profile id) is required, with no default to guess. `AWS_REGION` is optional.
  - The botocore client makes **one attempt** with the request timeout. Retries with jitter and the breaker stay in `ResilientModel` (ADR 0020); two retry layers would multiply.
  - A Bedrock `ThrottlingException` reaches it as `ModelThrottledException`, which `is_transient` already retries.
  - Credentials come from the runtime's role or the AWS chain, never from `.env`.
- **Guardrails.** `BedrockGuardrailJudge` calls `ApplyGuardrail` and returns a `Verdict` ([bedrock_judge.py](../../packages/security/src/supplychain/security/guardrails/bedrock_judge.py)). That makes Bedrock a **Judge**, so it uses the ports, cascades and fallback of ADR 0015 without changes:
  - `GUARDRAIL_JUDGE_BACKEND=bedrock` with `GUARDRAIL_JUDGE=model|cascade|cascade-gray`;
  - one judge per direction, because Bedrock's filters depend on the source (`INPUT`, `OUTPUT`);
  - a filter Bedrock **BLOCKED** becomes the verdict; a detection it let through stays through, because its configured strengths decide;
  - categories the ports do not model (`SEXUAL`) are ignored;
  - any AWS error means "unavailable", and the heuristic decides (degrade, never turn off);
  - one call per text, because the pipeline asks twice and Bedrock bills per text unit.
- **One policy, two enforcement points.** `policy/guardrail.yaml` already used CreateGuardrail's field names. The Terraform builds the Bedrock Guardrail from that file with `yamldecode`, so the local and the cloud guardrail cannot drift.
- **IaC** in `infra/terraform/`, the minimum AWS side:
  - a VPC with two private subnets and no default route;
  - interface endpoints for each AWS API the agents call, plus the S3 gateway endpoint;
  - security groups that admit the runtimes only;
  - Cognito with the same scopes and personas as Keycloak;
  - the guardrail and a pinned version;
  - ECR repositories (immutable tags, scan on push);
  - the runtimes' role, with least privilege.
- **Network policy as data.** The endpoint allowlist lives in `policy/network-aws.yaml`, which Terraform reads. `tests/attacks/test_iac_policy.py` pins it and scans the Terraform for any route out (internet or NAT gateway, public IPs, `0.0.0.0/0`, CIDR rules, `*` actions), as `test_network_policy.py` does for `compose.yaml` (ADR 0010).
- **AgentCore Runtime, Gateway and Memory are not in the Terraform.** Their resources exist only in AWS provider 6.x. The provider cached on this machine is 5.100, and downloading another needs the owner's go-ahead. They stay as the CLI steps of the deploy guide, which consume this module's outputs.

## What does and does not change between local and AgentCore
| Concern | Local | AgentCore | Code that changes |
|---|---|---|---|
| Model | Ollama / LiteLLM | Bedrock (`BedrockModel`) | configuration only |
| Guardrails | heuristics + local judge | heuristics + Bedrock Guardrails | configuration only (same ports) |
| Identity | Keycloak | Cognito (same scopes) | issuer and JWKS URLs |
| Network | Docker bridge without masquerade + allowlisting proxy | private subnets + VPC endpoints | none: the policy moves from compose.yaml to Terraform |
| Memory | SQLite (ADR 0008, 0024) | AgentCore Memory | a `MemoryStore` adapter, still to write |
| Tools | MCP gateway (FastAPI) | AgentCore Gateway | the URL |
| Knowledge base | OpenSearch + bge-m3 | Bedrock Knowledge Base + Titan v2 | a `VectorStore` adapter, still to write |

## Consequences
- `make check` exercises the Bedrock model and guardrail paths offline (botocore Stubber). `make iac-check` validates the Terraform; `terraform validate` passed against AWS provider 5.100.0.
- **Still needed for a real deploy:**
  - an account;
  - provider 6.x or the CLI for AgentCore;
  - the two adapters in the table (Memory and Knowledge Base);
  - a run of the guardrails eval with the Bedrock judge.
- **Cost estimate** (us-east-1, list prices): seven interface endpoints in two AZs come to about 14 × $0.01/h ≈ **$100/month** while they exist. That is the largest fixed cost; Cognito, ECR and the guardrail are close to zero at demo volume. Models, ApplyGuardrail and AgentCore are billed per use. Tear down after a demo.
