# Implantar na AWS

Esta página descreve como levar o sistema para a AWS, na ordem em que as peças dependem umas das outras. Os comandos são **esboços ilustrativos**: confira a referência atual da AWS CLI para os parâmetros exatos e, numa implantação real, prefira infraestrutura como código (CDK ou Terraform).

!!! note "O que está pronto e o que não está"
    Os serviços já seguem os contratos do AgentCore, e tudo é configurado por variáveis de ambiente.

    - **Escritos e testados offline (P10):** o provedor de modelos do Bedrock (`LLM_PROVIDER=bedrock`), o Bedrock Guardrails como juiz do guardrail (`GUARDRAIL_JUDGE_BACKEND=bedrock`), e o Terraform em `infra/terraform/` para a VPC e os endpoints, o Cognito, o guardrail, o ECR e o papel dos runtimes (`make iac-check`).
    - **Ainda a escrever,** cada um atrás de uma interface que já existe, então nenhum caso de uso muda: um armazenamento no AgentCore Memory e um banco vetorial com o `Retrieve` do Bedrock.
    - **Criados pelos passos abaixo, não pelo Terraform:** AgentCore Runtime, Gateway e Memory (os recursos deles no Terraform exigem o provider AWS 6.x).

## Ordem de provisionamento

```mermaid
%%{init: {"flowchart": {"nodeSpacing": 22, "rankSpacing": 30, "padding": 6, "diagramPadding": 4, "curve": "basis"}}}%%
flowchart TB
    subgraph s1["1 · Base"]
        VPC[VPC · sub-redes privadas<br/>endpoints · security groups]:::sec
        KMS[Chaves KMS · Secrets Manager]:::sec
    end
    subgraph s2["2 · Identidade"]
        COG[User pool do Cognito<br/>resource server · 2 clientes]:::user
    end
    subgraph s3["3 · Dados e segurança"]
        VAULT[(ElastiCache for Valkey<br/>RBAC · TLS · KMS)]:::data
        GR[Bedrock Guardrail]:::sec
        KB[(Knowledge Base<br/>S3 · Titan V2 · AOSS)]:::data
        MEM[(AgentCore Memory<br/>3 estratégias · 30 dias)]:::data
    end
    subgraph s4["4 · Agentes e ferramentas"]
        ECR[Imagens no ECR]:::sec
        GW[AgentCore Gateway<br/>ferramentas MCP]:::agent
        KBS[Runtime · especialista KB<br/>A2A]:::agent
        ORC[Runtime · orquestrador<br/>HTTP]:::agent
    end
    subgraph s5["5 · Porta de entrada"]
        BFF[API Gateway + Lambda BFF<br/>sessões no DynamoDB]:::sec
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

## 1. Base: rede e chaves

Crie uma VPC com **sub-redes privadas em duas zonas de disponibilidade**, sem internet gateway nelas. Adicione os interface endpoints de que os agentes precisam e um gateway endpoint para o S3:

```bash
for svc in bedrock-runtime bedrock-agent-runtime bedrock-agentcore logs ecr.api ecr.dkr secretsmanager kms; do
  aws ec2 create-vpc-endpoint --vpc-id "$VPC" --vpc-endpoint-type Interface \
    --service-name "com.amazonaws.$REGION.$svc" --subnet-ids $PRIVATE_SUBNETS \
    --security-group-ids "$ENDPOINT_SG" --private-dns-enabled
done
aws ec2 create-vpc-endpoint --vpc-id "$VPC" --service-name "com.amazonaws.$REGION.s3" --route-table-ids $PRIVATE_RT
```

- O security group dos endpoints aceita **443 só vindo do security group dos runtimes**.
- Crie uma **chave KMS** para o cofre e os segredos.
- Guarde as chaves AES-GCM e HMAC do cofre no **Secrets Manager** (32 bytes aleatórios cada).

## 2. Identidade: Cognito

```bash
aws cognito-idp create-resource-server --user-pool-id "$POOL" --identifier supplychain --name supplychain \
  --scopes ScopeName=read,ScopeDescription="read supply-chain data" ScopeName=write,ScopeDescription="request reorders"
aws cognito-idp create-user-pool-client --user-pool-id "$POOL" --client-name analyst-client --generate-secret \
  --allowed-o-auth-flows client_credentials --allowed-o-auth-scopes supplychain/read --allowed-o-auth-flows-user-pool-client
aws cognito-idp create-user-pool-client --user-pool-id "$POOL" --client-name supervisor-client --generate-secret \
  --allowed-o-auth-flows client_credentials --allowed-o-auth-scopes supplychain/read supplychain/write \
  --allowed-o-auth-flows-user-pool-client
```

Anote a **discovery URL** (`https://cognito-idp.$REGION.amazonaws.com/$POOL/.well-known/openid-configuration`) e os dois client ids: todos os autorizadores abaixo usam esses valores. Os client secrets vão para o Secrets Manager, para o BFF.

## 3. Dados e segurança

=== "Cofre de pseudônimos"

    ElastiCache for Valkey, serverless ou um cluster pequeno, nas sub-redes privadas:
    - TLS em trânsito e criptografia em repouso com a chave KMS;
    - quatro **usuários RBAC** que reproduzem as regras de acesso locais:

    | Usuário | Access string |
    |---|---|
    | `orchestrator` | `on -@all +get +set +incrby +expire %RW~pii:*:fwd:* %RW~pii:*:seq:* %W~pii:*:rev:*` |
    | `gateway` | `on -@all +get +set +incrby +expire ~pii:*` |
    | `bff` | `on -@all +get %R~pii:*:rev:*` |
    | `eraser` | `on -@all +get +del %RW~pii:*:fwd:* %W~pii:*:rev:*` |

    Deixe os snapshots desligados, ou mantenha-os por menos tempo que a validade dos tokens.

=== "Guardrail"

    ```bash
    aws bedrock create-guardrail --name supplychain-guardrail \
      --blocked-input-messaging "Sorry, I can't help with that request." \
      --blocked-outputs-messaging "Sorry, I can't share that." \
      --content-policy-config 'filtersConfig=[{type=PROMPT_ATTACK,inputStrength=HIGH,outputStrength=NONE},{type=VIOLENCE,inputStrength=HIGH,outputStrength=HIGH},{type=HATE,inputStrength=HIGH,outputStrength=HIGH},{type=INSULTS,inputStrength=HIGH,outputStrength=HIGH}]' \
      --word-policy-config 'wordsConfig=[{text="Project Meridian"}]' \
      --sensitive-information-policy-config file://sensitive.json   # e-mail/telefone + regex para CPF, CNPJ, códigos DISC
    ```

    O arquivo de política local usa esses mesmos nomes de campo, então o `sensitive.json` é uma tradução direta dele.

=== "Base de conhecimento"

    1. Rode o **job de pré-processamento** (mascaramento e triagem por seção) e envie os documentos limpos para o bucket S3 da base de conhecimento.
    2. Crie a coleção do OpenSearch Serverless e o índice com o campo vetorial `bedrock-kb-vector` (`knn_vector`, 1.024 dimensões, faiss).
    3. Crie a base de conhecimento com o Titan Text Embeddings V2 e o banco vetorial existente:

    ```bash
    aws bedrock-agent create-knowledge-base --name supply-chain-kb --role-arn "$KB_ROLE" \
      --knowledge-base-configuration '{"type":"VECTOR","vectorKnowledgeBaseConfiguration":{"embeddingModelArn":"arn:aws:bedrock:'$REGION'::foundation-model/amazon.titan-embed-text-v2:0"}}' \
      --storage-configuration '{"type":"OPENSEARCH_SERVERLESS","opensearchServerlessConfiguration":{"collectionArn":"'$AOSS'","vectorIndexName":"bedrock-knowledge-base-index","fieldMapping":{"vectorField":"bedrock-kb-vector","textField":"AMAZON_BEDROCK_TEXT_CHUNK","metadataField":"AMAZON_BEDROCK_METADATA"}}}'
    ```

    4. Adicione a fonte de dados no S3 e inicie um job de ingestão (sync).

=== "Memória"

    Um recurso do AgentCore Memory chamado `supply_chain_memory` (só letras, dígitos e sublinhados), com validade de 30 dias para os eventos e as estratégias semantic, user preference e summary. Os namespaces são `supplychain/user/{actorId}/semantic`, `…/preferences` e `…/session/{sessionId}/summary`. O id dele vira o `MEMORY_ID` do orquestrador.

## 4. Agentes e ferramentas

Gere as imagens (elas já rodam sem root e aceitam sistema de arquivos somente leitura) e envie-as para o **ECR**:

```bash
aws ecr create-repository --repository-name supplychain/orchestrator
docker build -f services/orchestrator/Dockerfile -t "$ECR/supplychain/orchestrator:1.0" .
docker push "$ECR/supplychain/orchestrator:1.0"     # o mesmo para kb-specialist e tools-gateway
```

Depois crie, nesta ordem:

1. **AgentCore Gateway** para as ferramentas, com um autorizador JWT próprio (discovery URL do Cognito, os dois client ids) e as ferramentas como alvos.
2. **Runtime do especialista KB:** a imagem do especialista com o protocolo **A2A**, em modo VPC, com o mesmo autorizador JWT. Ambiente: `KNOWLEDGE_BASE_ID`, `MODEL_ID`.
3. **Runtime do orquestrador:** a imagem do orquestrador com o protocolo **HTTP**, em modo VPC, com o mesmo autorizador JWT. Ambiente: `GATEWAY_URL`, `KB_SPECIALIST_URL`, `MEMORY_ID`, `GUARDRAIL_ID`, `LLM_PROVIDER=bedrock`, mais o endpoint e os segredos do cofre.

```bash
aws bedrock-agentcore-control create-agent-runtime --agent-runtime-name supplychain_orchestrator \
  --agent-runtime-artifact "containerConfiguration={containerUri=$ECR/supplychain/orchestrator:1.0}" \
  --role-arn "$ORCHESTRATOR_ROLE" \
  --network-configuration "networkMode=VPC,networkModeConfig={subnets=[$SUBNETS],securityGroups=[$RUNTIME_SG]}" \
  --protocol-configuration serverProtocol=HTTP \
  --authorizer-configuration "customJWTAuthorizer={discoveryUrl=$DISCOVERY_URL,allowedClients=[$ANALYST_ID,$SUPERVISOR_ID]}" \
  --environment-variables "GATEWAY_URL=$GATEWAY_URL,MEMORY_ID=$MEMORY_ID,LLM_PROVIDER=bedrock"
```

A **role do IAM** de cada runtime recebe só o que ela usa:

| Role | Permitido |
|---|---|
| orquestrador | `bedrock:InvokeModel` (o seu modelo), `bedrock:ApplyGuardrail`, as APIs de eventos e registros da sua memória, os segredos do cofre |
| especialista | `bedrock:Retrieve` na sua base de conhecimento, `bedrock:InvokeModel` (o seu modelo) |
| tools-gateway | as tabelas `approvals` e `reorder_requests` (P15): get, put, update, scan, condition check; sem delete |
| orquestrador, também | a tabela `task_claims` (P16): get, put, update, condition check; sem scan, sem delete |
| todas | gravar logs no seu próprio log group do CloudWatch |

Nenhuma das roles consegue gerenciar recursos nem ler os segredos da outra.

## 5. Porta de entrada

- **BFF:** uma Lambda com o código do BFF, atrás do API Gateway.
    - Ela lê os client secrets das personas no Secrets Manager e guarda as sessões no DynamoDB, com TTL.
    - Ela chama o endpoint de invocação do runtime do orquestrador com o token da persona e o cabeçalho de sessão.
    - A flag `Secure` do cookie fica ligada.
- **Painel:** os arquivos estáticos gerados vão para um bucket S3 privado, servido pelo CloudFront com origin access control, atrás de uma web ACL do AWS WAF com limite de taxa. O `/api/*` é roteado para o API Gateway no **mesmo** domínio do CloudFront, então o painel e a sua API compartilham uma única origem, como acontece localmente.

## 6. Verificar

Os mesmos cenários que os testes rodam localmente, contra o sistema implantado:

- **Sem token:** uma chamada sem token recebe `401` no autorizador do runtime.
- **Reposição:** recusada para o analista, permitida para o supervisor.
- **Dados pessoais:** um CPF numa pergunta aparece como `pii · pseudonymized` no trace. Uma varredura nos registros de memória e nos logs do CloudWatch não encontra nenhum CPF em claro.
- **Documento envenenado:** uma pergunta que recupera o FAQ envenenado é respondida sem o conteúdo malicioso, e o trace mostra o trecho em quarentena.
- **Rede:** de um runtime em modo VPC, só os endpoints configurados são alcançáveis.

## Custos

As partes sempre ligadas são pequenas: Cognito, os VPC endpoints, o ElastiCache serverless, a coleção do OpenSearch Serverless (o maior custo fixo) e o DynamoDB. AgentCore Runtime, Gateway, Memory, os modelos e a Lambda são cobrados por uso. Para uma demonstração, desmonte tudo depois de usar. A coleção do OpenSearch Serverless e os interface endpoints continuam cobrando enquanto existirem.
