# Serviços da AWS

Cada componente local tem um equivalente gerenciado na AWS. A maioria são os serviços do lab original, construídos em torno do **Amazon Bedrock AgentCore**. O código foi escrito contra os mesmos contratos:

- o orquestrador segue o contrato HTTP do AgentCore Runtime;
- o especialista fala A2A;
- a interface de memória corresponde à do AgentCore Memory;
- o índice vetorial usa o mapeamento da base de conhecimento do Bedrock;
- a política de guardrails usa os campos do `CreateGuardrail`.

{{diagram:aws-architecture}}

## Do local para a AWS

| Local | AWS |
|---|---|
| Painel (React) | **Amazon S3 + CloudFront** |
| BFF (FastAPI) | **API Gateway + Lambda, sessões no DynamoDB** |
| Keycloak | **Amazon Cognito (escopos de resource server)** |
| Agente orquestrador | **AgentCore Runtime (HTTP)** |
| Agente especialista KB | **AgentCore Runtime (A2A)** |
| Gateway de ferramentas (MCP) | **AgentCore Gateway + Lambda** |
| Armazenamento de memória | **AgentCore Memory** |
| OpenSearch k-NN + ingestão | **Bedrock Knowledge Base + OpenSearch Serverless** |
| Ollama (qwen2.5, bge-m3) | **Modelos do Bedrock (Nova, Titan Embeddings V2)** |
| Cofre de pseudônimos (Valkey) | **ElastiCache for Valkey + KMS** |
| Proxy de saída | **VPC endpoints (+ NAT atrás do Network Firewall)** |
| Logs anonimizados | **CloudWatch Logs + observabilidade do AgentCore** |

## Os serviços, um por um

### Amazon Bedrock AgentCore Runtime

Hospeda os dois agentes como contêineres vindos do Amazon ECR, em microVMs isoladas por sessão. Cada agente é configurado com:

- **protocolo:** HTTP para o orquestrador (`/invocations` e `/ping` na porta 8080), A2A para o especialista (porta 9000, agent card);
- **autorização de entrada:** um autorizador JWT próprio, com a discovery URL do Cognito e os client ids permitidos. O runtime recusa chamadas sem autenticação antes de o código rodar, e o código verifica o token de novo (defesa em profundidade);
- **modo de rede:** VPC, em sub-redes privadas (desafio F);
- **variáveis de ambiente:** os mesmos nomes usados localmente (`GATEWAY_URL`, `MEMORY_ID`, `KNOWLEDGE_BASE_ID`, `KB_SPECIALIST_URL`…).

O runtime envia um cabeçalho com o id da sessão, que o orquestrador já usa como sessão da memória.

### Amazon Bedrock AgentCore Gateway

Expõe as ferramentas de negócio como um endpoint MCP, com um autorizador JWT (Cognito) na entrada. As ferramentas podem ser **alvos Lambda**, como no lab, ou o servidor MCP já existente, implantado como **alvo de servidor MCP**. A verificação de escopo de cada ferramenta continua no código da ferramenta, usando o token repassado, então o analista continua sem conseguir pedir reposição.

### Amazon Bedrock AgentCore Memory

Um recurso de memória com **validade dos eventos** (30 dias, igual à validade dos pseudônimos) e três estratégias prontas: *semantic*, *user preference* e *summary*. Os namespaces são os mesmos usados localmente (`supplychain/user/{actorId}/…`).

- O orquestrador grava eventos com o `actorId` (do token) e o `sessionId` (do runtime).
- O pseudonimizador e o guardrail de saída continuam rodando **antes** de qualquer gravação: o AgentCore Memory guarda o que recebe, então só pode receber pseudônimos.

### Amazon Bedrock Knowledge Bases + OpenSearch Serverless

Uma fonte de dados no S3, o **Titan Text Embeddings V2** (1.024 dimensões) e uma coleção vetorial do OpenSearch Serverless já existente. O índice é `bedrock-knowledge-base-index`, com o campo vetorial `bedrock-kb-vector`, o campo de texto `AMAZON_BEDROCK_TEXT_CHUNK` e o campo de metadados `AMAZON_BEDROCK_METADATA`.

- O Bedrock não mascara dados pessoais na ingestão. O mascaramento e a triagem por seção rodam numa **etapa de pré-processamento** (uma Lambda ou uma tarefa ECS), que grava os documentos limpos no bucket que a base de conhecimento lê.
- O especialista chama o `Retrieve`, e o guardrail continua fazendo a triagem de cada trecho.

### Amazon Bedrock Guardrails

A mesma política, criada com o `CreateGuardrail`:

- **filtros de conteúdo:** violência, ódio, insultos e *prompt attack* na entrada;
- **política de palavras:** por exemplo, o codinome "Project Meridian";
- **informações sensíveis:** as entidades de e-mail e telefone, mais **regex** para CPF, CNPJ e códigos de desconto. O Bedrock não tem identificadores brasileiros prontos;
- **mensagens de bloqueio:** as mensagens fixas para entrada e saída bloqueadas.

O agente chama o `ApplyGuardrail` na entrada e na saída, o que gera o mesmo tipo de trace.

!!! warning "Os guardrails mascaram; não pseudonimizam"
    O Bedrock Guardrails consegue bloquear ou anonimizar (trocar por `{CPF}`), mas não consegue gerar tokens *reversíveis e estáveis*. O pseudonimizador e o seu cofre ficam no orquestrador, e o guardrail gerenciado é uma camada a mais em volta deles.

### Amazon Cognito

Um user pool com um **resource server** `supplychain` que define os escopos `read` e `write`, e dois app clients com o fluxo client credentials: `analyst-client` com `read`, `supervisor-client` com `read` e `write`. A discovery URL alimenta os autorizadores do AgentCore, e os serviços verificam os tokens com o JWKS do Cognito.

### Amazon ElastiCache for Valkey + AWS KMS

O cofre de pseudônimos, em sub-redes privadas, com TLS em trânsito, criptografia em repouso com uma chave do KMS e **usuários RBAC** que espelham a ACL local:

- o orquestrador pode gravar tokens, mas não ler valores;
- o gateway pode resolver tokens;
- o BFF só pode ler valores, para a revelação;
- um usuário eraser separado pode apagar um mapeamento, para a exclusão sob pedido, mas nunca ler um valor.

As chaves AES e HMAC do cofre ficam no **AWS Secrets Manager**, cifradas com o KMS. Os snapshots ficam desligados ou são mantidos por no máximo a validade dos tokens, para que nenhuma cópia dure mais que um pseudônimo.

### Rede: VPC, endpoints, saída

Os agentes rodam em **sub-redes privadas** sem internet gateway. **VPC interface endpoints** alcançam as APIs da AWS: `bedrock-runtime`, `bedrock-agent-runtime`, `bedrock-agentcore`, `logs`, `ecr.api`, `ecr.dkr`, `secretsmanager`, `kms`; mais um **gateway endpoint** para o S3. Se for preciso usar uma API de modelo externa, um NAT gateway atrás do **AWS Network Firewall**, com uma lista de domínios permitidos, faz o papel do proxy de saída local. Os security groups liberam a porta 443 só entre os runtimes e os endpoints.

### Painel e BFF

Os arquivos estáticos do painel vão para o **S3** (privado), atrás do **CloudFront** (origin access control e uma web ACL do AWS WAF). O BFF roda numa **Lambda** atrás do **API Gateway**:

- os client secrets das personas vêm do Secrets Manager;
- as sessões ficam no **DynamoDB**, com time-to-live;
- o cookie é `Secure`.

### Observabilidade

Os logs vão para o **CloudWatch Logs**, já anonimizados pelos serviços. A observabilidade nativa do AgentCore (traces OpenTelemetry no CloudWatch) mostra cada chamada de ferramenta e de modelo. O trace de segurança de cada resposta também pode ser publicado como log estruturado ou métrica, para que os ataques bloqueados apareçam num dashboard.
