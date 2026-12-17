# Platform: local first and AgentCore-ready, no route out, a BFF, the AWS side as code

<small>ADRs [0001](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0001-local-first-agentcore-ready.md), [0002](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0002-clean-architecture-workspace.md), [0003](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0003-quality-gates-definition-of-done.md), [0010](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0010-network-isolation.md), [0011](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0011-web-panel-and-bff.md), [0025](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0025-bedrock-provider-guardrails-and-iac.md)</small>

## 1. The business problem
A prompt-injected agent will try to send data somewhere. If the only thing stopping it is the prompt, nothing stops it.

There are two other costs:

- building directly on a cloud account means every experiment costs money and needs credentials;
- a design that only works in one vendor's console cannot be tested, attacked or reviewed by anyone without that account.

## 2. Technical context
The reference is the AWS lab: AgentCore Runtime, Gateway, Memory, Cognito, a Bedrock Knowledge Base, and private subnets with VPC endpoints. Every piece needed a local stand-in that behaves the same way.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| Build on AWS directly | Real services | Cost per experiment; credentials in the loop; nothing runs offline |
| Mocks of the AWS APIs | Fast tests | They test the mock, not the behaviour |
| **Open-source stand-ins with the same contracts, behind ports** (chosen) | Real tokens, a real index mapping, a real memory shape; the move to AWS is adapters | More services to run locally |
| Trust the code not to call out | Nothing to build | One injection away from exfiltration |
| **No route out, plus one allowlisting proxy** (chosen) | The network enforces it, whatever the agent does | Every new destination is a reviewed change |

## 4. Decision and why
- **Stand-ins.**
    - Keycloak plays Cognito, with real OAuth2 tokens.
    - OpenSearch plays the Knowledge Base, with the same mapping.
    - SQLite plays AgentCore Memory, with the same API shape.
    - The MCP gateway plays AgentCore Gateway, with the same tool names.
    - The orchestrator speaks the AgentCore Runtime HTTP contract.
- **Clean Architecture in every service,** enforced in CI by import-linter: use cases depend on ports only, frameworks live in adapters. That is why Bedrock, Bedrock Guardrails and Terraform arrived in P10 without touching the application layer.
- **Network.**
    - One Docker network with IP masquerading **off** and no external DNS.
    - One egress proxy with an anchored allowlist of two destinations: the model endpoint and the OpenAI API over HTTPS.
    - Policy as code: `test_network_policy.py` checks `compose.yaml` on every CI run.
- **BFF.**
    - The browser holds no token, only an HttpOnly session cookie.
    - The BFF holds the client secrets, and reveal and erasure are audited human actions there.
- **AWS as code (P10).**
    - `infra/terraform/` builds the VPC (private subnets, no default route), the endpoints from `policy/network-aws.yaml`, Cognito, the Bedrock Guardrail from `policy/guardrail.yaml`, ECR and the runtime role.
    - It is validated with `terraform validate`. `test_iac_policy.py` scans it for any route out.

## 5. Measured numbers
| What | Value |
|---|---|
| Live probes from inside the containers | direct requests fail; external names do not resolve; the proxy answers 403 to every bypass attempt in ADR 0010 (other hosts, other ports, plain HTTP, userinfo tricks) |
| Quality gate | 978 tests in `make check`, ruff, mypy strict, import contracts (16 kept) |
| IaC mutation check | adding a NAT gateway and a `0.0.0.0/0` rule fails 4 policy tests |
| Fixed AWS cost while it exists | about $100/month, from 7 interface endpoints in 2 AZs |

## 6. Failure modes
- **A host service bound to 0.0.0.0** was reachable from the private network. `make host-firewall` closes it, with a root rule that does not survive a reboot. In AWS, security groups play this part.
- **Host-only filtering** in the first proxy version let any port on the host through. It was found in review, and the allowlist now pins host *and* port.
- **AgentCore Runtime, Gateway and Memory** are not in the Terraform yet: they need AWS provider 6.x.

## 7. On AWS
| Local | AWS |
|---|---|
| Docker network without masquerade | private subnets with no route out |
| Egress proxy allowlist | VPC interface endpoints |
| Keycloak | Cognito |
| Compose services | AgentCore Runtimes |
| Network policy test | `test_iac_policy.py` |

## 8. How to tell it
- **30 seconds:** "Everything runs and can be attacked on a laptop, with open-source stand-ins that keep the AWS contracts behind ports. The network, not the prompt, stops exfiltration: no route out except an allowlisting proxy, checked as code. The AWS side is Terraform built from the same policy files."
- **2 minutes:**
    - stand-ins versus mocks;
    - Clean Architecture as what made P10 cheap;
    - the network design and the review finding;
    - the BFF;
    - the local ↔ AWS table.
- **Deep dive:**
    - DNS as an exfiltration channel;
    - the socat relay as a local VPC endpoint;
    - the eraser's Valkey ACL;
    - why AgentCore resources are not in the Terraform.

## 9. Likely questions
- **"Why not just deploy to AWS?"** I can, and the adapters and IaC are there. Local first means the security properties are tested on every commit without an account, and the design does not depend on a console.
- **"How do you stop a compromised agent from exfiltrating data?"** There is no route out. Only allowlisted destinations are reachable, DNS is closed, the agent holds no secrets, and its token is the caller's.
- **"What would you change to go to production?"** Write the Memory and Knowledge Base adapters, put AgentCore in IaC, add a session store and real user sign-in, add an OTLP collector, and set up CI deploys per environment.

## 10. At scale
- One AWS account per environment.
- SCPs that forbid internet gateways in agent accounts.
- VPC Lattice or PrivateLink to internal services.
- An egress firewall with TLS inspection where policy allows.
- IaC in CI with plan review.
