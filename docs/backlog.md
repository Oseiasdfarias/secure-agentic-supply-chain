# Backlog — pendências de melhoria

> Criado em 2026-12-16, a partir de uma análise do estado do projeto depois do M9.
> Cada pendência diz o que existe hoje (com evidência no código), por que importa, o que fazer e quando
> ela está pronta. As pendências P11 e P12 vêm de uma entrevista técnica para arquiteto de IA, cujas
> perguntas este projeto pode responder com código.

## Resumo

O projeto está forte em **segurança e engenharia de software**: arquitetura limpa verificada por
import-linter, mypy `--strict`, 621 testes, um teste por linha do modelo de ameaças, 12 ADRs. A parte
**agêntica em si** ficou mais simples, e nada no repositório mostra, com números, que o agente responde
bem. As pendências abaixo atacam principalmente isso.

| ID | Pendência | Área | Prioridade | Depende de |
|---|---|---|---|---|
| P01 | [Evals do agente, do RAG e dos guardrails](#p01-evals-do-agente-do-rag-e-dos-guardrails) | Qualidade | **Feita** (2026-12-16) | — |
| P02 | [Observabilidade com OpenTelemetry (GenAI)](#p02-observabilidade-com-opentelemetry-genai) | Operação | **Feita** (2026-12-17) | — |
| P03 | [Guardrails com modelo, medidos contra a heurística](#p03-guardrails-com-modelo-medidos-contra-a-heurística) | Segurança | **Feita** (2026-12-16) | P01 |
| P04 | [Human-in-the-loop nas ações de escrita](#p04-human-in-the-loop-nas-ações-de-escrita) | Agência | **Feita** (2026-12-17) | — |
| P05 | [Limites de consumo por requisição (OWASP LLM10)](#p05-limites-de-consumo-por-requisição-owasp-llm10) | Segurança / custo | **Feita** (2026-12-17) | P02 ajuda |
| P06 | [Resiliência: retry, circuit breaker e fallback de modelo](#p06-resiliência-retry-circuit-breaker-e-fallback-de-modelo) | Operação | **Feita** (2026-12-17) | P11 ajuda |
| P07 | [Streaming da resposta até o painel](#p07-streaming-da-resposta-até-o-painel) | Experiência | **Feita** (2026-12-17) | — |
| P08 | [Memória de longo prazo semântica](#p08-memória-de-longo-prazo-semântica) | Memória | **Feita** (2026-12-17) | P01 |
| P09 | [RAG híbrido com reranker](#p09-rag-híbrido-com-reranker) | Recuperação | **Feita** (2026-12-17) | P01 |
| P10 | [Provedor Bedrock e deploy real no AgentCore](#p10-provedor-bedrock-e-deploy-real-no-agentcore) | Nuvem | **Parte local feita** (2026-12-17) | P02 |
| P11 | [Gateway de modelos com LiteLLM e roteamento por classificação de dados](#p11-gateway-de-modelos-com-litellm-e-roteamento-por-classificação-de-dados) | Modelos | **Feita** (2026-12-17) | — |
| P12 | [Execução assíncrona e idempotência das ferramentas](#p12-execução-assíncrona-e-idempotência-das-ferramentas) | Arquitetura | **Feita** (2026-12-17) | P04 |
| P13 | [Diagramas em padrão profissional](#p13-diagramas-em-padrão-profissional) | Documentação | **Feita** (2026-12-16) | — |
| P14 | [Conversas salvas e gestão de operadores](adr/0026-people-conversations-and-operators.md) | Experiência / identidade | **Feita** (2026-12-17) | P04, P08 |
| P15 | [Aprovação guardada como registro](adr/0027-approval-as-a-record.md) | Agência / confiabilidade | **Feita** (2026-12-20) | P04 |
| P16 | [Tarefas com dono: claims com token de cerca](adr/0028-task-claims-and-fencing.md) | Confiabilidade | **Feita** (2026-12-20) | P12 |

**Ordem sugerida.** P13 e P01 (feitas) primeiro: os diagramas são a primeira impressão do repositório, e os
evals dão a régua para medir tudo que vem depois. Depois P02 e P05, que juntos respondem "quanto custa e
o que acontece quando dá errado". Em seguida P04. O resto, conforme o interesse.

---

## P01 Evals do agente, do RAG e dos guardrails

> **Feita em 2026-12-16.** Decisão em [ADR 0014](adr/0014-offline-evals.md); como foi feito no [diário M10 · 02](journal/m10/02-offline-evals.md); resultados em [`evals/reports/`](../evals/reports/). O texto abaixo é o diagnóstico original. Os casos que falham hoje (paráfrases de ataque, falsos positivos do léxico, a quarentena do glossário) estão listados em [`evals/thresholds.yaml`](../evals/thresholds.yaml) e alimentam a P03.

**Hoje.** Os testes usam fakes e são determinísticos (`*_fakes.py` em cada serviço). Os testes de
integração com o modelo real (`make integration`) verificam que o fluxo funciona, não a qualidade da
resposta. Nada mede:
- se o agente escolhe a ferramenta certa, com os argumentos certos;
- se a resposta final está correta e fundamentada no que as ferramentas devolveram;
- se o RAG traz o trecho relevante (recall@k, MRR);
- a taxa de falso positivo e de falso negativo do detector de injeção
  ([injection.py](../packages/security/src/supplychain/security/guardrails/injection.py)) e do filtro
  de conteúdo. Um bloqueio indevido de uma pergunta legítima também é uma falha.

O modelo padrão é o `qwen2.5:3b`, pequeno, e a confiabilidade do tool calling dele nunca foi medida.

**Por que importa.** Sem evals, toda mudança de prompt, modelo ou recuperação é feita no escuro.
"Como você sabe que o agente funciona?" costuma ser a primeira pergunta difícil numa entrevista.

**Proposta.**
- Um conjunto de casos de teste versionado em `evals/datasets/` (JSONL), sobre os dados sintéticos, que já
  são determinísticos:
  - **trajetória:** pergunta, ferramentas esperadas e argumentos esperados (ex.: "quanto tem do SKU-0013" →
    `inventory___get_item(sku="SKU-0013")`);
  - **resposta:** pergunta e fatos que precisam aparecer (verificados contra `data/generated/`);
  - **RAG:** pergunta e documento ou seção esperados (`data/kb/manifest.json` ajuda);
  - **guardrail:** prompts benignos e ataques em PT e EN, rotulados, incluindo paráfrases que a heurística
    não conhece hoje.
- Métricas determinísticas sempre que der (acerto de ferramenta, recall@k, precisão e recall do
  detector); LLM-as-judge só para a correção da resposta livre, com a rubrica escrita no repositório.
- Um comando `make eval MODEL=...` que gera um relatório (Markdown ou JSON) com a comparação entre
  modelos: `qwen2.5:3b`, um modelo local maior e `gpt-4o-mini`.
- Na CI, só o subconjunto determinístico dos guardrails, que não precisa de modelo; o resto roda sob
  demanda.

**Pronto quando.** `make eval` roda os quatro conjuntos, o README mostra uma tabela de resultados por
modelo, e um ADR registra as métricas e os limiares escolhidos.

**Para estudar.** Avaliação de trajetória versus avaliação de resposta final; datasets dourados; os
vieses do LLM-as-judge (posição, verbosidade, autopreferência); métricas de RAG (recall@k, MRR,
faithfulness).

## P02 Observabilidade com OpenTelemetry (GenAI)

> **Feita em 2026-12-17.** Decisão em [ADR 0016](adr/0016-observability-otel-langfuse.md); como foi feito no [diário M10 · 04](journal/m10/04-observability.md). OpenTelemetry nos três serviços, um trace por pergunta (orquestrador → MCP → A2A), Langfuse local como destino (`make traces-up`), PII fora dos spans em duas camadas, e as notas dos evals em cada trace (`make eval SUITE=agent TRACE=1`). O texto abaixo é o diagnóstico original.

**Hoje.** Existe o *security trace* ([use_cases.py](../services/orchestrator/src/supplychain/orchestrator/application/use_cases.py)),
que mostra o que cada camada de segurança fez, e logs sem PII. Não há spans das chamadas ao modelo e às
ferramentas, nem contagem de tokens, custo e latência por etapa.

**Por que importa.** Em produção, a pergunta é "por que essa resposta demorou 40 s e custou X?". O
AgentCore Observability usa OpenTelemetry, e o Strands já emite spans OTel nativamente.

**Proposta.**
- Ativar a telemetria do Strands e exportar via OTLP para um coletor local (Jaeger ou Grafana Tempo no
  `compose.yaml`; Langfuse é uma alternativa focada em LLM).
- Seguir as convenções semânticas GenAI do OpenTelemetry (`gen_ai.request.model`,
  `gen_ai.usage.input_tokens`, etc.).
- Propagar o trace pelo MCP e pelo A2A (cabeçalho `traceparent`), para ver orquestrador, gateway e
  especialista numa única árvore.
- **Sem PII nos atributos:** o conteúdo do prompt não vai para o span por padrão. Um teste garante isso,
  como já existe para os logs.

**Pronto quando.** Uma pergunta gera um trace com os spans do agente, de cada chamada ao modelo, de cada
ferramenta e do especialista, com tokens e latência; e um teste prova que nenhum span contém CPF.

## P03 Guardrails com modelo, medidos contra a heurística

> **Feita em 2026-12-16.** Decisão em [ADR 0015](adr/0015-model-guardrails-cascade.md); como foi feito no [diário M10 · 03](journal/m10/03-model-guardrails.md); tabela em [`evals/reports/guardrails-compare.md`](../evals/reports/guardrails-compare.md). A cascata (heurística + `qwen2.5:3b`) levou o recall nos casos novos de 0 para 0,83, com 6% de falsos positivos e cerca de 3,6 s por texto no CPU. O texto abaixo é o diagnóstico original.

**Hoje.** O detector de injeção e o filtro de conteúdo são regex e léxico
([injection.py](../packages/security/src/supplychain/security/guardrails/injection.py),
[content.py](../packages/security/src/supplychain/security/guardrails/content.py)). As portas
(`InjectionDetector`, `ContentClassifier`) já preveem a troca, mas ninguém implementou outra versão.

**Proposta.**
- Um `ModelInjectionDetector` com um classificador local (ex.: Llama Prompt Guard, ou um juiz LLM pequeno
  com uma saída estruturada).
- Um detector **em cascata**: a heurística decide os casos óbvios, que são baratos, e o modelo decide a zona
  cinzenta.
- Comparar as três opções no conjunto de guardrail do P01: precisão, recall e latência.

**Pronto quando.** Há uma tabela heurística × modelo × cascata no relatório de evals, e um ADR que escolhe
o padrão com base nela.

## P04 Human-in-the-loop nas ações de escrita

> **Feita em 2026-12-17.** Decisão em [ADR 0018](adr/0018-human-approval-of-writes.md); como foi feito no [diário M10 · 06](journal/m10/06-human-approval.md). A escrita vira um pedido pendente (24 h) que só um supervisor logado decide, por rotas HTTP fora do MCP e com um escopo que os clientes do agente nunca obtêm; decisão com set-if-absent, então a ordem roda uma vez. Ganhou login de verdade (OIDC code + PKCE no BFF, usuários no Keycloak) e um painel redesenhado com tema claro e escuro. Teste de ataque: agente sequestrado não aprova o próprio pedido. O texto abaixo é o diagnóstico original.

**Hoje.** `request_reorder` ([mcp_server.py](../services/tools-gateway/src/supplychain/tools_gateway/adapters/mcp_server.py))
exige o escopo `supplychain/write`, mas, uma vez autorizada, a ação é executada na hora, por decisão do
modelo. A única ação humana no sistema é o *reveal* do supervisor.

**Por que importa.** Uma ação de escrita decidida por um LLM é o centro do risco de agência excessiva
(OWASP LLM06). Autorização (pode fazer?) não é o mesmo que aprovação (deve fazer agora?).

**Proposta.**
- A ferramenta de escrita não executa: cria um **pedido pendente** com um id, guardado com o estado
  (quem pediu, o quê, quando expira).
- O agente responde "pedido de reposição criado, aguardando aprovação".
- O painel mostra os pedidos pendentes; o supervisor aprova ou recusa; só então o gateway executa.
- A execução é idempotente pelo id do pedido (ver P12).
- Opcionalmente, usar o mecanismo de interrupção do Strands para pausar o loop e retomar a mesma sessão.

**Pronto quando.** Um teste de ataque mostra que um prompt injetado não consegue concluir uma escrita sem
a aprovação de uma pessoa, e a aprovação aparece no security trace e no log de auditoria.

## P05 Limites de consumo por requisição (OWASP LLM10)

> **Feita em 2026-12-17.** Decisão em [ADR 0017](adr/0017-request-budget.md); como foi feito no [diário M10 · 05](journal/m10/05-request-budget.md). Orçamento por pergunta (8 ferramentas, 12.000 tokens, 300 s em CPU) aplicado por hooks do Strands, com parada limpa e evento no security trace; teste de ataque com modelo em loop; nova linha na tabela de ameaças. O texto abaixo é o diagnóstico original.

**Hoje.** Não há limite de iterações do loop do agente, de chamadas de ferramenta, de tokens ou de tempo
total por pergunta. Os timeouts são longos: 120 s para o modelo e 300 s para o A2A
([main.py](../services/orchestrator/src/supplychain/orchestrator/main.py),
[kb_client.py](../services/orchestrator/src/supplychain/orchestrator/adapters/kb_client.py)). O BFF tem
rate limit, mas o orquestrador não tem orçamento. O risco *Unbounded Consumption* não aparece na tabela
de ameaças.

**Proposta.**
- Um orçamento por requisição: no máximo N chamadas de ferramenta, M tokens e T segundos de relógio. Ao
  estourar, a resposta é encerrada de forma limpa e o evento entra no security trace.
- A mesma regra no especialista de RAG.
- Uma nova linha na tabela de ameaças, com um teste de ataque: um prompt que induz o agente a chamar
  ferramentas em loop.

**Pronto quando.** O teste de loop infinito passa e a linha nova aparece no README e no site.

## P06 Resiliência: retry, circuit breaker e fallback de modelo

> **Feita em 2026-12-17.** Decisão em [ADR 0020](adr/0020-resilience-retry-breaker-fallback.md); como foi feito no [diário M10 · 08](journal/m10/08-resilience.md). Retry com jitter completo só para falhas transitórias (o status HTTP que o cliente MCP esconde é lido por um hook do transporte), um circuit breaker por dependência, modelo reserva local, degradação explícita sem o especialista e tudo no trace. O texto abaixo é o diagnóstico original.

**Hoje.** Uma falha do modelo, do MCP ou do A2A vira `AgentUnavailableError` na hora. Não há retry com
backoff, circuit breaker nem modelo reserva.

**Proposta.**
- Retry com backoff exponencial e jitter só para falhas transitórias (timeout, 429, 5xx), nunca para
  4xx.
- Um circuit breaker por dependência (modelo, gateway, especialista), para não acumular requisições
  presas.
- Um modelo reserva configurável: se o principal falhar, tentar o secundário. Se o reserva for externo,
  respeitar a classificação dos dados (ver P11).
- Uma degradação explícita: sem o especialista de RAG, o agente responde só com as ferramentas e diz
  isso.

**Pronto quando.** Testes com falhas injetadas mostram o retry, a abertura do circuito e a troca de
modelo, e cada uma aparece no trace.

## P07 Streaming da resposta até o painel

> **Feita em 2026-12-17.** Decisão em [ADR 0022](adr/0022-streaming-sse-progress-not-tokens.md); como foi feito no [diário M10 · 10](journal/m10/10-streaming.md). SSE do orquestrador ao BFF e ao painel com eventos `status`, `tool_call`, `trace` e `final`; o texto só sai no `final`, depois do guardrail de saída (tokens do modelo não são transmitidos); o BFF deixa passar só uma lista fixa de tipos e campos. O texto abaixo é o diagnóstico original.

**Hoje.** A resposta chega inteira no fim, depois de todo o loop do agente (dezenas de segundos com
modelo local). O painel não mostra progresso.

**Por que importa.** Foi uma das perguntas da entrevista: "como manter o frontend se comunicando, ida e
volta?".

**Proposta.**
- **SSE** (Server-Sent Events) do orquestrador ao BFF e do BFF ao painel: eventos tipados
  (`trace`, `tool_call`, `token`, `final`).
- O **guardrail de saída** é o ponto difícil: ele precisa ver o texto antes de liberar. Opções a
  comparar num ADR:
  - transmitir só os eventos de progresso e liberar o texto final depois do guardrail;
  - guardrail por janela de texto (como o Bedrock Guardrails faz em modo streaming assíncrono), aceitando
    o risco de mostrar um trecho antes do bloqueio.
- Justificar por que SSE e não WebSocket: o fluxo é servidor → cliente, e as mensagens do cliente
  continuam sendo POSTs comuns.

**Pronto quando.** O painel mostra as etapas e as chamadas de ferramenta ao vivo, e um teste garante que
nenhum token bloqueado pelo guardrail de saída chega ao navegador.

## P08 Memória de longo prazo semântica

> **Feita em 2026-12-17.** Decisão em [ADR 0024](adr/0024-semantic-memory-and-consolidation.md); como foi feito no [diário M10 · 12](journal/m10/12-semantic-memory.md); comparação lexical × semântica em [memory-compare.md](../evals/reports/memory-compare.md). Embeddings bge-m3 no SQLite, recall por cosseno, consolidação com cosseno ≥ 0,92 **e os mesmos identificadores** (o bge-m3 dá 0,93 entre S001 e S002), apagamento por CPF remove também os vetores. O texto abaixo é o diagnóstico original.

**Hoje.** Os registros de longo prazo são ordenados por uma relevância lexical e, no empate, pelo mais
recente ([sqlite_memory.py:111](../services/orchestrator/src/supplychain/orchestrator/adapters/sqlite_memory.py#L111)).
Não há deduplicação nem consolidação: o mesmo fato pode ser gravado várias vezes, com variações.

**Proposta.**
- Embeddings nos registros (o `bge-m3` já está disponível) e busca por similaridade no recall.
- Consolidação na extração: um fato novo parecido com um existente atualiza o existente, em vez de criar
  outro (como as estratégias do AgentCore Memory fazem).
- Medir no P01: perguntas que dependem de algo dito em sessões anteriores.

**Pronto quando.** O eval de memória melhora em relação à versão lexical, e o apagamento por CPF (ADR
0012) continua apagando também os embeddings.

## P09 RAG híbrido com reranker

> **Feita em 2026-12-17.** Decisão em [ADR 0023](adr/0023-hybrid-retrieval-rrf-and-reranker.md); como foi feito no [diário M10 · 11](journal/m10/11-hybrid-retrieval.md). BM25 + k-NN fundidos por RRF (k=60) na aplicação; reranker como porta, servido localmente pelo modelo de chat (listwise), atrás do guardrail; comparação k-NN × híbrido × híbrido + reranker em [retrieval-compare.md](../evals/reports/retrieval-compare.md). O texto abaixo é o diagnóstico original.

**Hoje.** Busca k-NN pura com top-4 ([search.py](../services/kb-specialist/src/supplychain/kb_specialist/application/search.py)).
Nomes próprios, códigos e números (que o embedding representa mal) dependem só do vetor.

**Proposta.**
- Busca híbrida no OpenSearch (BM25 + k-NN, com *reciprocal rank fusion* ou o pipeline de normalização
  do próprio OpenSearch).
- Um reranker (cross-encoder local, ex.: `bge-reranker`) sobre os 20 primeiros, devolvendo os 4 melhores.
- Filtros por metadado (tipo de documento) quando a pergunta permitir.
- Medir cada etapa no P01: k-NN × híbrido × híbrido + reranker.

**Pronto quando.** O relatório de evals mostra o ganho (ou a falta dele) de cada etapa, e a quarentena de
documentos envenenados continua passando nos testes de ataque.

## P10 Provedor Bedrock e deploy real no AgentCore

> **Parte local feita em 2026-12-17.** Decisão em [ADR 0025](adr/0025-bedrock-provider-guardrails-and-iac.md); como foi feito no [diário M10 · 13](journal/m10/13-bedrock-local.md). Provedor `bedrock` e Bedrock Guardrails (como `Judge`, atrás das mesmas portas) testados com o Stubber, sem rede; Terraform da rede, Cognito, guardrail (lido do mesmo `policy/guardrail.yaml`), ECR e papel IAM, validado com `terraform validate`. **Falta para o deploy real:** conta AWS, provider 6.x ou CLI para Runtime/Gateway/Memory, adaptadores de Memory e Knowledge Base, e rodar o eval de ataques contra o Bedrock Guardrails. O texto abaixo é o diagnóstico original.

**Hoje.** O projeto se diz *AgentCore-ready*, mas o provedor `bedrock` lança `NotImplementedError`
([models.py](../services/orchestrator/src/supplychain/orchestrator/adapters/models.py)) e a
infraestrutura AWS só existe como diagrama e guia.

**Proposta.**
- Implementar o provedor Bedrock (`BedrockModel` do Strands).
- Infraestrutura como código (CDK ou Terraform) do mínimo: AgentCore Runtime do orquestrador, Gateway,
  Memory, Cognito e os VPC endpoints.
- Trocar os guardrails locais pelo Bedrock Guardrails atrás das mesmas portas, e rodar os testes de ataque
  contra os dois.
- Registrar custo e passos num diário (`docs/journal/m10/`).

**Pronto quando.** O mesmo código de agente roda no AgentCore, os testes de ataque passam lá, e o diário
registra o que precisou mudar. Se algo precisou mudar, essa é a parte mais interessante para contar.

## P11 Gateway de modelos com LiteLLM e roteamento por classificação de dados

> **Feita em 2026-12-17.** Decisão em [ADR 0021](adr/0021-model-gateway-litellm-and-routing.md); como foi feito no [diário M10 · 09](journal/m10/09-model-gateway.md). LiteLLM Proxy local (versão fixada), aliases `local-small`/`local-large`/`external`, fallback só entre locais, roteamento pela classificação de dados no orquestrador e de novo no proxy (403), custo e tokens por persona em [`evals/reports/cost-by-persona.md`](../evals/reports/cost-by-persona.md). Chaves virtuais com orçamento ficam para a fase AWS (precisam do banco do proxy). O texto abaixo é o diagnóstico original.

**Hoje.** A troca de modelo é uma fábrica própria (Strategy) com três provedores
([models.py](../services/orchestrator/src/supplychain/orchestrator/adapters/models.py)). Não há
fallback, nem controle de custo por chave, nem roteamento por tipo de dado.

**Origem.** Pergunta da entrevista: "como usar diferentes provedores de LLM, e também modelos locais?".
A resposta dada foi LiteLLM.

**Proposta.**
- Um **LiteLLM Proxy** no compose, como o único ponto de saída para modelos. Ele já entrega API única no
  formato da OpenAI, fallbacks, retries, orçamento e rate limit por chave virtual, e log de custo. O
  egress proxy passa a liberar só o LiteLLM.
- O orquestrador usa o provedor LiteLLM do Strands (ou o formato OpenAI apontando para o proxy).
- **Roteamento por classificação:** a política de classificação de dados que o código já lê decide que
  certas conversas só podem ir para o modelo local. Um ataque de teste tenta forçar o uso de um modelo
  externo.
- Um ADR comparando a fábrica própria com o gateway: o que se ganha (operação, custo) e o que se perde
  (mais um componente, diferenças de tool calling entre provedores que o gateway não esconde).

**Pronto quando.** Trocar de modelo é configuração do proxy, o fallback funciona num teste com falha
injetada, e o custo por persona aparece no relatório.

## P12 Execução assíncrona e idempotência das ferramentas

> **Feita em 2026-12-17.** Decisão em [ADR 0019](adr/0019-async-execution-and-idempotency.md) (inclui "por que não Lambda?"); como foi feito no [diário M10 · 07](journal/m10/07-async-and-idempotency.md). Chave de idempotência da pergunta até o gateway (`SET NX`, 7 dias); worker em Valkey Streams com grupo de consumidores, ordem por sessão e reentrega segura. O canal assíncrono do painel vem com a P07. O texto abaixo é o diagnóstico original.

**Hoje.** Tudo é síncrono: o painel espera o loop inteiro. As ferramentas não têm chave de idempotência.
Hoje isso não aparece porque nada é reenviado, mas apareceria com qualquer fila (entrega *at-least-once*)
ou com o retry do P06.

**Origem.** Na entrevista, a arquitetura proposta foi API → SQS → Lambda com o agente → DynamoDB para o
estado e Redis para os ids da sessão.

**Proposta.**
- Uma **chave de idempotência** em toda ferramenta de escrita (`request_reorder`): a mesma chave nunca gera
  dois pedidos. Isso vale mesmo sem fila.
- Um modo assíncrono opcional: o BFF publica a pergunta numa fila (no local, Valkey Streams ou
  ElasticMQ, que imita o SQS), um worker executa o agente, e o resultado volta ao painel pelo canal do
  P07.
- Ordem por sessão: uma mensagem por vez por sessão (o equivalente ao `MessageGroupId` de uma fila FIFO).
- Um ADR com os limites do desenho com Lambda para agentes (15 min, streaming atrás de fila) e a
  comparação com AgentCore Runtime e ECS.

**Pronto quando.** Um teste reenvia a mesma mensagem duas vezes e só um pedido é criado, e o ADR responde
"por que não Lambda?" com argumentos.

## P13 Diagramas em padrão profissional

> **Feita em 2026-12-16.** Decisão em [ADR 0013](adr/0013-diagrams-c4-mermaid-drawio.md); como foi feito no [diário M10 · 01](journal/m10/01-professional-diagrams.md). O texto abaixo é o diagnóstico original.

**Hoje.** Os diagramas ([site/diagrams/](../site/diagrams/)) são HTML/CSS renderizado em PNG pelo Chrome
headless. Visualmente, eles se parecem com a interface de um produto (cartões com sombra, pílulas
coloridas, cinco cores de destaque, rótulos de grupo em fonte monoespaçada), não com diagramas de
arquitetura. Os problemas concretos:

1. **Não há arestas entre componentes.** Cada "seta" liga uma camada inteira à seguinte. Em
   `local-architecture`, a seta "Bearer JWT" sai da linha que contém o Keycloak e chega aos agentes, mas o
   Keycloak nunca chama um agente. Não dá para ler quem fala com quem: o orquestrador chama o cofre? o
   gateway lê a memória?
2. **Fluxo em grade de cartões.** `request-flow` são 10 cartões numerados em duas colunas, que se lêem em
   zigue-zague. O padrão para "uma requisição de ponta a ponta" é o diagrama de sequência.
3. **AWS fora da convenção da AWS.** `aws-architecture` não usa os grupos oficiais (AWS Cloud, Region,
   VPC, subnet privada) nem o layout ícone com o nome embaixo das AWS Architecture Icons. Ele cita "sessions
   in DynamoDB" sem um nó DynamoDB.
4. **Fronteiras de confiança separadas da arquitetura.** `trust-zones` é um diagrama à parte. Em
   modelagem de ameaças, a fronteira de confiança é desenhada sobre o diagrama de fluxo de dados (DFD),
   como linha tracejada que as setas atravessam.
5. **Cor sem legenda.** A cor de cada zona e de cada pílula tem um significado implícito, mas nenhum
   diagrama tem legenda.
6. **Ícones misturados:** logos de marcas, ícones Material e ícones AWS no mesmo diagrama, com tamanhos e
   pesos visuais diferentes.
7. **PNG em vez de vetor**, e um pipeline caro de manter: HTML + CSS + hook do MkDocs + Chrome headless +
   versões claro e escuro + versão pt-BR de cada um + testes de semântica.

**Proposta.**
- **Adotar o modelo C4** como espinha:
  - **Contexto (L1):** pessoas, o sistema e os sistemas externos (provedores de LLM);
  - **Contêineres (L2):** os serviços do compose, com **uma seta por chamada real**, rotulada com protocolo
    e autenticação (`MCP / HTTP · JWT do chamador`);
  - **Componentes (L3)**, só do orquestrador: o pipeline de segurança.
- **Request flow → diagrama de sequência** em Mermaid. O GitHub e o MkDocs Material renderizam Mermaid
  nativamente, em SVG, com tema claro e escuro automático: some o PNG, some o Chrome, some o par
  claro/escuro.
- **Arquitetura local e AWS → draw.io** (`.drawio.svg`, que o GitHub mostra como imagem e continua
  editável) com a biblioteca oficial de ícones AWS e os grupos oficiais (AWS Cloud › Region › VPC ›
  Private subnet). Alternativa como código: D2 ou Structurizr DSL (C4 nativo, um modelo e várias vistas).
  Escolher num ADR.
- **Fronteiras de confiança no DFD:** um diagrama de fluxo de dados com as zonas como linhas tracejadas
  vermelhas, as setas numeradas e uma legenda. Esse diagrama substitui `trust-zones` e serve de base para
  o modelo de ameaças.
- **Uma linguagem visual única:**
  - fundo branco e sem sombras;
  - nós em cinza neutro e uma única cor de destaque, reservada para o que é de segurança;
  - setas síncronas contínuas e assíncronas tracejadas;
  - um conjunto de ícones por diagrama (oficiais AWS no diagrama AWS; nenhum ou um só estilo no local);
  - título com o tipo e o escopo ("C4 · Contêineres · ambiente local"), e legenda em todo diagrama.
- **Manter os testes de semântica**, adaptados: em vez de ler HTML, eles leem o `.mmd` ou o `.d2` (ex.:
  "existe a aresta orchestrator → vault com o rótulo *tokenize*", "a pseudonimização vem antes do agente
  na sequência").

**Pronto quando.** O README tem um diagrama de contexto, um de contêineres com arestas reais, um de
sequência em Mermaid e o diagrama AWS no padrão oficial, todos com legenda; o pipeline de PNG pelo Chrome
foi removido (ou ficou restrito ao que ainda precisar dele); e os testes de semântica rodam sobre as novas
fontes.
