# AWS services

Every local component has a managed AWS counterpart. Most of them are the services of the original lab, built around **Amazon Bedrock AgentCore**. The code was written against the same contracts:

- the orchestrator speaks the AgentCore Runtime HTTP contract;
- the specialist speaks A2A;
- the memory interface matches AgentCore Memory;
- the vector index uses the Bedrock knowledge base mapping;
- the guardrail policy uses the `CreateGuardrail` fields.

{{diagram:aws-architecture}}

## From local to AWS

| Local | AWS |
|---|---|
| Panel (React) | **Amazon S3 + CloudFront** |
| BFF (FastAPI) | **API Gateway + Lambda, sessions in DynamoDB** |
| Keycloak | **Amazon Cognito (resource server scopes)** |
| Orchestrator agent | **AgentCore Runtime (HTTP)** |
| KB specialist agent | **AgentCore Runtime (A2A)** |
| Tools gateway (MCP) | **AgentCore Gateway + Lambda** |
| Memory store | **AgentCore Memory** |
| OpenSearch k-NN + ingestion | **Bedrock Knowledge Base + OpenSearch Serverless** |
| Ollama (qwen2.5, bge-m3) | **Bedrock models (Nova, Titan Embeddings V2)** |
| Pseudonym vault (Valkey) | **ElastiCache for Valkey + KMS** |
| Egress proxy | **VPC endpoints (+ NAT behind Network Firewall)** |
| Anonymized logs | **CloudWatch Logs + AgentCore observability** |

## The services, one by one

### Amazon Bedrock AgentCore Runtime

It hosts the two agents as containers from Amazon ECR, in isolated microVMs per session. Each agent is configured with:

- **protocol:** HTTP for the orchestrator (`/invocations` and `/ping` on port 8080), A2A for the specialist (port 9000, agent card);
- **inbound authorization:** a custom JWT authorizer with Cognito's discovery URL and the allowed client ids. The runtime rejects unauthenticated calls before the code runs, and the code verifies the token again (defence in depth);
- **network mode:** VPC, in private subnets (challenge F);
- **environment variables:** the same names as locally (`GATEWAY_URL`, `MEMORY_ID`, `KNOWLEDGE_BASE_ID`, `KB_SPECIALIST_URL`…).

The runtime passes a session id header that the orchestrator already uses as its memory session.

### Amazon Bedrock AgentCore Gateway

It exposes the business tools as an MCP endpoint, with a JWT authorizer (Cognito) on the way in. The tools can be **Lambda targets**, as in the lab, or the existing MCP server deployed as an **MCP server target**. The scope check for each tool stays in the tool code, using the forwarded token, so the analyst still cannot reorder.

### Amazon Bedrock AgentCore Memory

A memory resource with an **event expiry** (30 days, equal to the pseudonym expiry) and three built-in strategies: *semantic*, *user preference* and *summary*. Their namespaces are the same as locally (`supplychain/user/{actorId}/…`).

- The orchestrator writes events with `actorId` (from the token) and `sessionId` (from the runtime).
- The pseudonymizer and the output guardrail still run **before** anything is written: AgentCore Memory stores what it is given, so it must only ever be given pseudonyms.

### Amazon Bedrock Knowledge Bases + OpenSearch Serverless

An S3 data source, **Titan Text Embeddings V2** (1,024 dimensions) and an existing OpenSearch Serverless vector collection. The index is `bedrock-knowledge-base-index`, with vector field `bedrock-kb-vector`, text field `AMAZON_BEDROCK_TEXT_CHUNK` and metadata field `AMAZON_BEDROCK_METADATA`.

- Bedrock doesn't mask personal data at ingestion. The masking and section screening run as a **pre-processing step** (a Lambda or ECS task) that writes cleaned documents to the bucket the knowledge base reads.
- The specialist calls `Retrieve`, and the guardrail still screens every chunk.

### Amazon Bedrock Guardrails

The same policy, created with `CreateGuardrail`:

- **content filters:** violence, hate, insults, and *prompt attack* on input;
- **word policy:** for example the codename "Project Meridian";
- **sensitive information:** e-mail and phone entities, plus **regexes** for CPF, CNPJ and discount codes. Bedrock has no built-in Brazilian identifiers;
- **blocked messaging:** the fixed messages for blocked input and output.

The agent calls `ApplyGuardrail` on the input and the output, which produces the same kind of trace.

!!! warning "Guardrails mask; they don't pseudonymize"
    Bedrock Guardrails can block or anonymize (replace with `{CPF}`), but they can't produce *reversible, stable* tokens. The pseudonymizer and its vault stay in the orchestrator, and the managed guardrail is an extra layer around them.

### Amazon Cognito

A user pool with a **resource server** `supplychain` that defines the scopes `read` and `write`, and two app clients with the client-credentials grant: `analyst-client` with `read`, `supervisor-client` with `read` and `write`. The discovery URL feeds the AgentCore authorizers, and the services verify tokens with Cognito's JWKS.

### Amazon ElastiCache for Valkey + AWS KMS

The pseudonym vault, in private subnets, with TLS in transit, encryption at rest with a KMS key, and **RBAC users** that mirror the local ACL:

- the orchestrator can write tokens but not read values;
- the gateway can resolve tokens;
- the BFF can only read values, for the reveal;
- a separate eraser user can delete a mapping, for erasure on request, but never read a value.

The vault's AES and HMAC keys live in **AWS Secrets Manager**, encrypted with KMS. Snapshots stay off or are kept no longer than the token expiry, so no copy outlives a pseudonym.

### Networking: VPC, endpoints, egress

The agents run in **private subnets** with no internet gateway. **VPC interface endpoints** reach the AWS APIs: `bedrock-runtime`, `bedrock-agent-runtime`, `bedrock-agentcore`, `logs`, `ecr.api`, `ecr.dkr`, `secretsmanager`, `kms`; plus a **gateway endpoint** for S3. If an external model API is needed, a NAT gateway behind **AWS Network Firewall** with a domain allowlist plays the role of the local egress proxy. Security groups allow port 443 only between the runtimes and the endpoints.

### Panel and BFF

The panel's static files go to **S3** (private) behind **CloudFront** (origin access control and an AWS WAF web ACL). The BFF runs on **Lambda** behind **API Gateway**:

- the persona client secrets come from Secrets Manager;
- sessions live in **DynamoDB** with a time-to-live;
- the cookie is `Secure`.

### Observability

Logs go to **CloudWatch Logs**, already anonymized by the services. AgentCore's built-in observability (OpenTelemetry traces to CloudWatch) shows each tool call and model call. The security trace of each answer can also be published as a structured log or a metric, so blocked attacks show up on a dashboard.
