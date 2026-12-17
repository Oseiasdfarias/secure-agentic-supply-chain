# M10 · 13 — The AWS path made real, without an AWS account (backlog P10, local part)

- **Date:** 2026-12-17
- **Commits:** see `git log --grep "P10"`
- **Lab challenge:** A (guardrail) and F (network), in their AWS form

## Context
`LLM_PROVIDER=bedrock` raised `NotImplementedError`, and the AWS side was a guide. P10 had to make that path real and tested **with no account, no credentials and no download**. The decision is in [ADR 0025](../../adr/0025-bedrock-provider-guardrails-and-iac.md).

## What was built
- **The Bedrock model** in the model factory. It is tested with botocore's Stubber:
  - a Converse answer through a Strands agent;
  - a throttle that surfaces as a transient error for `ResilientModel`;
  - the client settings (one attempt, the request timeout, the region).
- **`BedrockGuardrailJudge`** (ApplyGuardrail → `Verdict`), one per direction, behind the cascades of ADR 0015. Seven Stubber tests cover verdicts, the source, the cache and the fallback.
- **`infra/terraform/`:**
  - VPC with private subnets and endpoints from `policy/network-aws.yaml`;
  - Cognito with the Keycloak scopes;
  - the Bedrock Guardrail built from `policy/guardrail.yaml`;
  - ECR and the runtime role.
- **Checks:** `make iac-check` (fmt, init, validate) and `tests/attacks/test_iac_policy.py`, the AWS form of the network-policy test. A mutation check (adding a NAT gateway and a `0.0.0.0/0` rule) made four of its tests fail.

## What I learned
- **A good port pays twice.** Because the model judge of P03 was a `Judge` behind the existing ports, Bedrock Guardrails became a 60-line adapter with no change to the pipeline, the cascades or the fallback.
- **Write the policy once and have both sides read it.** The guardrail YAML had used AWS field names since M3; reading it with `yamldecode` turned "local and cloud should match" into "they cannot differ".
- **Policy as data beats parsing HCL.** No HCL parser was installed, and the test does not need one: the allowlist is YAML that Terraform consumes, and the rest is a scan for forbidden constructs.
- **Watch for two retry layers.** botocore retries by default, and so does Strands' agent loop. With `ResilientModel` on top, that would be three layers. The client makes one attempt, and the test agent uses `retry_strategy=None`, as production does.
- **Say what was not done.** AgentCore resources need AWS provider 6.x, and a download needs the owner's go-ahead. The ADR's table lists what still has to be written (two adapters) and what it costs to keep running (about $100/month for the endpoints).

## Interview angle
"How do you move an agent from a laptop to AWS without rewriting it?"
- Put ports at the boundaries: model, guardrail judge, memory store, vector store, tool gateway.
- Write the security policy once, in a format both sides read.
- Test the cloud adapters offline with stubs.
- Keep a table of what changes (configuration and two adapters) and what stays (the application layer).
