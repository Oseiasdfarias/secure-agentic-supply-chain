# Deploy to AWS

This page describes how to take the system to AWS, in the order the pieces depend on each other. The commands are **illustrative sketches**: check the current AWS CLI reference for exact parameters, and prefer infrastructure as code (CDK or Terraform) for a real deployment.

!!! note "What is ready and what isn't"
    The services already follow the AgentCore contracts, and everything is configured with environment variables.

    - **Written and tested offline (P10):** the Bedrock model provider (`LLM_PROVIDER=bedrock`), Bedrock Guardrails as the guardrail judge (`GUARDRAIL_JUDGE_BACKEND=bedrock`), and Terraform in `infra/terraform/` for the VPC and endpoints, Cognito, the guardrail, ECR and the runtime role (`make iac-check`).
    - **Still to write,** each behind an existing interface, so no use case changes: an AgentCore Memory store and a Bedrock `Retrieve` vector store.
    - **Created by the steps below, not by Terraform:** AgentCore Runtime, Gateway and Memory (their Terraform resources need AWS provider 6.x).

## Order of provisioning

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 22, "rankSpacing": 30, "padding": 6, "diagramPadding": 4, "curve": "basis"}}}%%
flowchart TB
    subgraph s1["1 · Foundation"]
        VPC[VPC · private subnets<br/>endpoints · security groups]:::sec
        KMS[KMS keys · Secrets Manager]:::sec
    end
    subgraph s2["2 · Identity"]
        COG[Cognito user pool<br/>resource server · 2 clients]:::user
    end
    subgraph s3["3 · Data and safety"]
        VAULT[(ElastiCache for Valkey<br/>RBAC · TLS · KMS)]:::data
        GR[Bedrock Guardrail]:::sec
        KB[(Knowledge Base<br/>S3 · Titan V2 · AOSS)]:::data
        MEM[(AgentCore Memory<br/>3 strategies · 30 days)]:::data
    end
    subgraph s4["4 · Agents and tools"]
        ECR[ECR images]:::sec
        GW[AgentCore Gateway<br/>MCP tools]:::agent
        KBS[Runtime · KB specialist<br/>A2A]:::agent
        ORC[Runtime · Orchestrator<br/>HTTP]:::agent
    end
    subgraph s5["5 · Front door"]
        BFF[API Gateway + Lambda BFF<br/>DynamoDB sessions]:::sec
        WEB[S3 + CloudFront + WAF]:::user
    end
    s1 --> s2 --> s3 --> s4 --> s5
    ECR --> GW & KBS & ORC
    KBS --> ORC
    GW --> ORC

    classDef user fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    classDef agent fill:transparent,stroke:#6b6b6b,stroke-width:2px
    classDef sec fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    classDef data fill:transparent,stroke:#8f8f8f,stroke-width:1.5px,stroke-dasharray:4 3
    linkStyle default stroke-width:2px
```

## 1. Foundation: network and keys

Create a VPC with **private subnets in two Availability Zones** and no internet gateway on them. Add the interface endpoints the agents need, and a gateway endpoint for S3:

```bash
for svc in bedrock-runtime bedrock-agent-runtime bedrock-agentcore logs ecr.api ecr.dkr secretsmanager kms; do
  aws ec2 create-vpc-endpoint --vpc-id "$VPC" --vpc-endpoint-type Interface \
    --service-name "com.amazonaws.$REGION.$svc" --subnet-ids $PRIVATE_SUBNETS \
    --security-group-ids "$ENDPOINT_SG" --private-dns-enabled
done
aws ec2 create-vpc-endpoint --vpc-id "$VPC" --service-name "com.amazonaws.$REGION.s3" --route-table-ids $PRIVATE_RT
```

- The endpoint security group accepts **443 from the runtimes' security group only**.
- Create a **KMS key** for the vault and the secrets.
- Store the vault's AES-GCM and HMAC keys in **Secrets Manager** (32 random bytes each).

## 2. Identity: Cognito

```bash
aws cognito-idp create-resource-server --user-pool-id "$POOL" --identifier supplychain --name supplychain \
  --scopes ScopeName=read,ScopeDescription="read supply-chain data" ScopeName=write,ScopeDescription="request reorders"
aws cognito-idp create-user-pool-client --user-pool-id "$POOL" --client-name analyst-client --generate-secret \
  --allowed-o-auth-flows client_credentials --allowed-o-auth-scopes supplychain/read --allowed-o-auth-flows-user-pool-client
aws cognito-idp create-user-pool-client --user-pool-id "$POOL" --client-name supervisor-client --generate-secret \
  --allowed-o-auth-flows client_credentials --allowed-o-auth-scopes supplychain/read supplychain/write \
  --allowed-o-auth-flows-user-pool-client
```

Write down the **discovery URL** (`https://cognito-idp.$REGION.amazonaws.com/$POOL/.well-known/openid-configuration`) and both client ids: every authorizer below uses them. The client secrets go to Secrets Manager for the BFF.

## 3. Data and safety

=== "Pseudonym vault"

    ElastiCache for Valkey, serverless or a small cluster, in the private subnets:
    - TLS in transit, and encryption at rest with the KMS key;
    - four **RBAC users** that reproduce the local access rules:

    | User | Access string |
    |---|---|
    | `orchestrator` | `on -@all +get +set +incrby +expire %RW~pii:*:fwd:* %RW~pii:*:seq:* %W~pii:*:rev:*` |
    | `gateway` | `on -@all +get +set +incrby +expire ~pii:*` |
    | `bff` | `on -@all +get %R~pii:*:rev:*` |
    | `eraser` | `on -@all +get +del %RW~pii:*:fwd:* %W~pii:*:rev:*` |

    Keep snapshots off, or keep them for less than the token expiry.

=== "Guardrail"

    ```bash
    aws bedrock create-guardrail --name supplychain-guardrail \
      --blocked-input-messaging "Sorry, I can't help with that request." \
      --blocked-outputs-messaging "Sorry, I can't share that." \
      --content-policy-config 'filtersConfig=[{type=PROMPT_ATTACK,inputStrength=HIGH,outputStrength=NONE},{type=VIOLENCE,inputStrength=HIGH,outputStrength=HIGH},{type=HATE,inputStrength=HIGH,outputStrength=HIGH},{type=INSULTS,inputStrength=HIGH,outputStrength=HIGH}]' \
      --word-policy-config 'wordsConfig=[{text="Project Meridian"}]' \
      --sensitive-information-policy-config file://sensitive.json   # e-mail/phone + regexes for CPF, CNPJ, DISC codes
    ```

    The local policy file uses these same field names, so `sensitive.json` is a straight translation of it.

=== "Knowledge base"

    1. Run the **pre-processing job** (masking and section screening) and upload the cleaned documents to the knowledge base's S3 bucket.
    2. Create the OpenSearch Serverless collection and the index with the vector field `bedrock-kb-vector` (`knn_vector`, 1,024 dimensions, faiss).
    3. Create the knowledge base with Titan Text Embeddings V2 and the existing vector store:

    ```bash
    aws bedrock-agent create-knowledge-base --name supply-chain-kb --role-arn "$KB_ROLE" \
      --knowledge-base-configuration '{"type":"VECTOR","vectorKnowledgeBaseConfiguration":{"embeddingModelArn":"arn:aws:bedrock:'$REGION'::foundation-model/amazon.titan-embed-text-v2:0"}}' \
      --storage-configuration '{"type":"OPENSEARCH_SERVERLESS","opensearchServerlessConfiguration":{"collectionArn":"'$AOSS'","vectorIndexName":"bedrock-knowledge-base-index","fieldMapping":{"vectorField":"bedrock-kb-vector","textField":"AMAZON_BEDROCK_TEXT_CHUNK","metadataField":"AMAZON_BEDROCK_METADATA"}}}'
    ```

    4. Add the S3 data source and start an ingestion job (sync).

=== "Memory"

    An AgentCore Memory resource, named `supply_chain_memory` (letters, digits and underscores only), with a 30-day event expiry and the semantic, user-preference and summary strategies. Their namespaces are `supplychain/user/{actorId}/semantic`, `…/preferences` and `…/session/{sessionId}/summary`. Its id becomes the orchestrator's `MEMORY_ID`.

## 4. Agents and tools

Build the images (they are already non-root and read-only friendly) and push them to **ECR**:

```bash
aws ecr create-repository --repository-name supplychain/orchestrator
docker build -f services/orchestrator/Dockerfile -t "$ECR/supplychain/orchestrator:1.0" .
docker push "$ECR/supplychain/orchestrator:1.0"     # same for kb-specialist and tools-gateway
```

Then create, in this order:

1. **AgentCore Gateway** for the tools, with a custom JWT authorizer (Cognito discovery URL, both client ids) and the tools as targets.
2. **KB specialist runtime**: the specialist's image with the **A2A** protocol, in VPC mode, with the same JWT authorizer. Environment: `KNOWLEDGE_BASE_ID`, `MODEL_ID`.
3. **Orchestrator runtime**: the orchestrator's image with the **HTTP** protocol, in VPC mode, with the same JWT authorizer. Environment: `GATEWAY_URL`, `KB_SPECIALIST_URL`, `MEMORY_ID`, `GUARDRAIL_ID`, `LLM_PROVIDER=bedrock`, plus the vault endpoint and secrets.

```bash
aws bedrock-agentcore-control create-agent-runtime --agent-runtime-name supplychain_orchestrator \
  --agent-runtime-artifact "containerConfiguration={containerUri=$ECR/supplychain/orchestrator:1.0}" \
  --role-arn "$ORCHESTRATOR_ROLE" \
  --network-configuration "networkMode=VPC,networkModeConfig={subnets=[$SUBNETS],securityGroups=[$RUNTIME_SG]}" \
  --protocol-configuration serverProtocol=HTTP \
  --authorizer-configuration "customJWTAuthorizer={discoveryUrl=$DISCOVERY_URL,allowedClients=[$ANALYST_ID,$SUPERVISOR_ID]}" \
  --environment-variables "GATEWAY_URL=$GATEWAY_URL,MEMORY_ID=$MEMORY_ID,LLM_PROVIDER=bedrock"
```

Each runtime's **IAM role** gets only what it uses:

| Role | Allowed |
|---|---|
| orchestrator | `bedrock:InvokeModel` (its model), `bedrock:ApplyGuardrail`, memory event and record APIs on its memory, the vault secrets |
| specialist | `bedrock:Retrieve` on its knowledge base, `bedrock:InvokeModel` (its model) |
| tools-gateway | the `approvals` and `reorder_requests` tables (P15): get, put, update, scan, condition check; no delete |
| orchestrator, again | the `task_claims` table (P16): get, put, update, condition check; no scan, no delete |
| all | write logs to their own CloudWatch log group |

Neither role can manage resources or read the other's secrets.

## 5. Front door

- **BFF:** Lambda with the BFF code behind API Gateway.
    - It reads the persona client secrets from Secrets Manager and stores sessions in DynamoDB with a TTL.
    - It calls the orchestrator runtime's invocation endpoint with the persona's token and the session header.
    - The `Secure` cookie flag is turned on.
- **Panel:** the built static files go to a private S3 bucket, served by CloudFront with origin access control, behind an AWS WAF web ACL with rate limiting. `/api/*` is routed to API Gateway on the **same** CloudFront domain, so the panel and its API share one origin, as they do locally.

## 6. Verify

The same scenarios that the tests run locally, against the deployed system:

- **No token:** a call without a token gets `401` at the runtime's authorizer.
- **Reorder:** refused for the analyst, allowed for the supervisor.
- **Personal data:** a CPF in a question shows as `pii · pseudonymized` in the trace. A scan of the memory records and the CloudWatch logs finds no raw CPF.
- **Poisoned document:** a question that retrieves the poisoned FAQ is answered without the payload, and the trace shows the chunk quarantined.
- **Network:** from a runtime in VPC mode, only the configured endpoints are reachable.

## Costs

The always-on parts are small: Cognito, the VPC endpoints, ElastiCache serverless, the OpenSearch Serverless collection (the largest fixed cost) and DynamoDB. AgentCore Runtime, Gateway, Memory, the models and Lambda are billed per use. For a demo, tear everything down after use. The OpenSearch Serverless collection and the interface endpoints keep charging while they exist.
