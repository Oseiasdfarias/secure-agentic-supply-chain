# Backlog completo (local) e site de estudo para entrevista: plano mestre

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fechar todas as pendências do [backlog](../../backlog.md) que rodam na máquina local (P03 até P12; a P10 sem
deploy) e, no fim, reescrever o site de documentação para servir de material de estudo para entrevistas de
AI Engineer e AI Architect, com a visão de negócio e a técnica, cada decisão com números medidos.

**Architecture:** Uma fase por item do backlog, na ordem em que um item prepara o seguinte. Cada fase segue o
mesmo ciclo: um plano detalhado da fase (`docs/superpowers/plans/2026-12-XX-pNN-*.md`, escrito no início dela,
porque as interfaces dependem do que a fase anterior entregou), código com TDD, medição no harness de evals da
P01 quando houver o que medir, ADR, entrada no diário, linha no backlog, e o portão de verificação. O site é a
última fase, porque ele descreve o sistema final e os números finais.

**Tech Stack:** uv workspace, Python 3.13, Strands Agents, FastMCP, A2A, Presidio, Valkey, OpenSearch 2.19,
Keycloak, Ollama (qwen2.5:3b, aya-expanse:8b, bge-m3), OpenTelemetry SDK, Langfuse v3 (destino OTLP local),
LiteLLM, MkDocs Material (en + pt-BR).

**Spec:** [docs/backlog.md](../../backlog.md) (seções P02 a P12) e o pedido do usuário de 2026-12-16 (resumido em
Global Constraints e na Fase 11).

## Global Constraints

- **Nada na nuvem.** Nenhum `apply`, `deploy` ou chamada a uma API da AWS. A P10 entrega código, testes com stubs e
  infraestrutura validada offline (`terraform validate` ou `cdk synth`).
- **Docker: nenhuma imagem nova.** O disco do Docker (`/mnt/vms`) tem 14 GB livres, abaixo do mínimo de 20 GB da
  regra global. Só se usam as imagens já locais: `opensearch:2.19.2`, `valkey:8-alpine`, `keycloak:26.8.2`
  e as do Langfuse, que vieram do projeto rastro-agent (`langfuse/langfuse:3`, `langfuse/langfuse-worker:3`,
  `clickhouse/clickhouse-server:24.8`, `postgres:16-alpine`, `cgr.dev/chainguard/minio`, `redis:7-alpine`).
  O LiteLLM roda como processo local (`uv tool`), fora do Docker. Nada é apagado (`prune`, `rm`) sem pedido
  explícito, e **os volumes `rastro_langfuse-*` nunca são usados nem alterados**: o supply chain tem os
  volumes próprios dele.
- **Memória:** a máquina tem cerca de 6 GB livres. Langfuse (2 a 3 GB), Ollama com qwen2.5:3b (2,5 GB) e
  OpenSearch (1 a 2 GB) não sobem juntos: o Langfuse só sobe nas tarefas de trace, com o OpenSearch parado
  quando der, e é derrubado no fim.
- **Modelos só locais:** qwen2.5:3b, aya-expanse:8b e bge-m3 no Ollama. Um provedor externo aparece só em teste,
  com servidor falso. Não existe `OPENAI_API_KEY` no `.env`.
- **Git:** tudo na `develop`. Nunca merge, push ou PR para `main`. Sem linha `Co-Authored-By` nem menção a IA
  nas mensagens. Um commit por fase. O push acontece só no fim de cada fase e se o usuário autorizar
  (ver Execução).
- **Arquitetura:** Clean Architecture por serviço. Os contratos do import-linter continuam valendo, e cada
  adaptador novo ganha o seu. A camada `application` não importa framework nenhum.
- **Segurança como invariante:** nenhuma fase pode piorar um teste de ataque existente, o portão de evals
  (`make eval-check`) ou a regra "sem PII em log". Toda capacidade nova ganha o seu teste de ataque.
- **Cota de uso:** rodar `claude-usage-now` entre fases. Com o uso da janela de 5 h em 85% ou mais e dado fresco,
  pausar com `sleep` em segundo plano até `resets_at` mais 5 minutos.
- **Portão de cada fase** (todos precisam passar antes do commit):
  `make check` · `make eval-check` · `uv run lint-imports` · `uv run mkdocs build --strict -f site/mkdocs.yml`
  · `uv run pre-commit run --all-files`.

## Review Focus

1. **Ollama fora do ar ou lento no meio de uma pergunta.** O juiz da P03, o orçamento da P05, o retry da P06
   e o fallback da P11 precisam concordar: a resposta degrada (heurística, modelo reserva ou mensagem clara)
   e nunca trava nem passa sem guardrail. Teste em P06 (Tarefa 6.4): modelo derrubado no meio do loop.
2. **A mesma aprovação enviada duas vezes, ou aprovação e recusa ao mesmo tempo.** Gera um único pedido ou
   nenhum. Teste em P12 (Tarefa 5.1): duas threads aprovam o mesmo id.
3. **PII que chega a um span pelo argumento de uma ferramenta,** não pelo prompt. Teste em P02
   (Tarefa 2.3): uma ferramenta chamada com um CPF, e nenhum atributo de span contém o CPF.
4. **O orçamento estourando no meio de um streaming.** O navegador recebe um evento `final` com o motivo, e
   nunca um texto que não passou pelo guardrail de saída. Teste em P07 (Tarefa 8.3).
5. **Um texto injetado que manda o agente aprovar o próprio pedido.** Não existe ferramenta MCP de aprovação:
   o agente não tem como fazer isso. Teste de ataque em P04 (Tarefa 4.3).

---

## Ordem e dependências

| Fase | Item | Por que nesta posição |
|---|---|---|
| 1 | P03 guardrails com modelo (terminar) | Já em andamento; falta a tabela, o ADR e a documentação |
| 2 | P02 observabilidade OTel | Dá tokens e latência por etapa, que P05, P06, P11 e o site usam como números |
| 3 | P05 orçamento por requisição | Usa os contadores da P02; protege tudo que vem depois contra loops |
| 4 | P04 aprovação humana | Muda o contrato da ferramenta de escrita; a P12 depende dele |
| 5 | P12 idempotência e fila | Torna a execução aprovada idempotente; prepara a fila para a P07 |
| 6 | P06 resiliência | Agora o retry é seguro, porque a escrita já é idempotente |
| 7 | P11 gateway LiteLLM e roteamento | Absorve o fallback de modelo da P06 no proxy; roteia por classificação |
| 8 | P07 streaming SSE | Usa os eventos da P02 e a fila da P12; o guardrail de saída decide o desenho |
| 9 | P09 RAG híbrido com reranker | Independente; medido no eval de retrieval |
| 10 | P08 memória semântica | Reusa o embedder e o padrão de medição da P09 |
| 11 | P10 Bedrock, só a parte local | Provedor, adaptador de Guardrails e IaC validados offline |
| 12 | Site de estudo (en + pt-BR) | Descreve o sistema final com os números finais |

---

## Fase 1: P03, terminar

**Files:**
- Modify: `evals/thresholds.yaml`, `README.md` (seção Evaluation), `evals/README.md`, `.env.example`,
  `docs/backlog.md`, `docs/journal/README.md`, `services/orchestrator/.../main.py` (valor padrão de
  `guardrail_judge`), e `services/kb-specialist/.../main.py` se o ADR mandar.
- Create: `docs/adr/0015-model-guardrails-cascade.md`, `docs/journal/m10/03-model-guardrails.md`.

- [ ] **1.1** Esperar `--guards all` terminar e ler `evals/reports/guardrails-compare.md`.
- [ ] **1.2** Escolher o padrão de `GUARDRAIL_JUDGE` pela tabela. Critério, em ordem: recall nos casos
  guardados à parte, falsos positivos nesses casos, depois latência p95. Registrar a regra no ADR antes de
  olhar o vencedor.
- [ ] **1.3** Escrever o ADR 0015. Conteúdo:
  - a tabela;
  - por que a cascata, e o custo escondido dela (o modelo vê todo texto que a heurística não bloqueia);
  - o comportamento com o modelo fora do ar (cai para a heurística);
  - o viés do prompt, escrito depois de ver os 80 casos iniciais;
  - o que um classificador treinado (Prompt Guard) mudaria.
- [ ] **1.4** Atualizar a documentação: README, `evals/README.md` (`make eval SUITE=guardrails GUARDS=all`),
  `.env.example` (`GUARDRAIL_JUDGE`, `GUARDRAIL_JUDGE_MODEL`), o backlog (P03 feita), o diário e o
  índice do diário.
- [ ] **1.5** Rodar o portão e fazer o commit `feat(guardrails): model judge and cascade, measured against the
  heuristic (P03)`.

## Fase 2: P02, observabilidade com OpenTelemetry

**Decisões fixadas aqui:**
- O código fala só OpenTelemetry. A exportação OTLP/HTTP vai para o Langfuse v3 local
  (`http://localhost:3000/api/public/otel`, autenticação Basic com a chave do projeto). Ele sobe por um perfil
  opcional `observability` do `compose.yaml`, com as imagens já locais, volumes próprios (`sc_langfuse-*`) e
  porta 3100, para não colidir com o rastro na 3000. Os testes automáticos usam `InMemorySpanExporter` e não
  dependem do Langfuse.
- Trocar o destino (Langfuse, Jaeger, AgentCore Observability) é mudar `OTEL_EXPORTER_OTLP_ENDPOINT` e
  `OTEL_EXPORTER_OTLP_HEADERS`, sem mudar o código. Um teste confere isso.
- Os traces levam `session.id` e `user.id` (o `sub` pseudonimizado, nunca o nome), para o Langfuse agrupar
  por sessão e somar custo por persona.
- O resultado dos evals da P01 pode ser enviado como nota (*score*) do trace correspondente
  (`make eval ... --langfuse`), o que liga qualidade e custo na mesma tela.
- Atributos seguem as convenções GenAI (`gen_ai.request.model`, `gen_ai.usage.input_tokens`,
  `gen_ai.usage.output_tokens`, `gen_ai.tool.name`).
- O conteúdo de prompts e respostas nunca vai para um span. Um `SpanProcessor` remove PII dos atributos antes
  da exportação, reaproveitando o detector do `logging_filter`.

**Files:**
- Create: `packages/security/src/supplychain/security/telemetry.py` (setup e processor que remove PII),
  `packages/security/tests/unit/test_telemetry_redaction.py`.
- Modify: o `main.py` do orquestrador, do tools-gateway e do kb-specialist (setup e propagação de
  `traceparent` no MCP e no A2A); `compose.yaml` (perfil `observability` com o Langfuse); `Makefile` (alvos
  `traces-up` e `traces-down`); `.env.example` (`OTEL_*`, `LANGFUSE_*`; as chaves geradas ficam só no `.env`);
  `tools/evals` (opção `--langfuse` para enviar as notas).

- [ ] **2.1** Teste: uma pergunta com fakes gera uma árvore com `agent` como raiz, filhos `chat` (modelo) e
  `execute_tool`, e `gen_ai.usage.*` preenchido.
- [ ] **2.2** Teste: o `traceparent` atravessa a chamada MCP e a chamada A2A, e o mesmo `trace_id` aparece no
  gateway e no especialista.
- [ ] **2.3** Teste: nenhum atributo de nenhum span contém um CPF, um e-mail ou um nome falso. Cobre os
  argumentos de ferramenta (item 3 de Review Focus).
- [ ] **2.4** Implementar. Antes de subir o perfil, conferir `df -h` e `free -h` e informar. Subir o
  Langfuse (`make traces-up`), criar o projeto e as chaves, e rodar uma pergunta real e um eval do agente
  com `--langfuse`. Salvar em `docs/assets/` prints da árvore de spans, do custo por sessão e das notas.
  Derrubar com `make traces-down`.
- [ ] **2.5** Escrever o ADR 0016: OpenTelemetry como camada de coleta e Langfuse como destino, com as
  alternativas consideradas (Jaeger, Phoenix, Langfuse Cloud, que foi descartado por tirar dados da
  máquina). Registrar também como o mesmo trace chega ao AgentCore Observability. Depois diário, backlog,
  portão e commit.

## Fase 3: P05, orçamento por requisição (OWASP LLM10)

**Decisões fixadas aqui:**
- `RequestBudget(max_tool_calls: int, max_tokens: int, max_seconds: float)` fica em
  `orchestrator/application`, sem framework.
- O controle acontece num hook do Strands (antes de cada chamada de ferramenta e de modelo), que lança
  `BudgetExceededError` e encerra a resposta de forma limpa.
- O evento `budget` entra no security trace.
- Valores padrão: 8 chamadas de ferramenta, 12.000 tokens e 90 segundos, ajustáveis por variável de ambiente.
  O kb-specialist ganha o mesmo controle.

- [ ] **3.1** Teste unitário de `RequestBudget`, com cada um dos três limites estourando separadamente.
- [ ] **3.2** Teste de ataque: um modelo falso que pede ferramentas sem parar. A resposta termina em menos de
  8 chamadas, com a mensagem de orçamento e o evento no trace.
- [ ] **3.3** Implementar. Novo teste de ataque em `tests/attacks/` e nova linha na tabela de ameaças (README
  e `site/docs/security*.md`).
- [ ] **3.4** Medir no eval do agente se o orçamento padrão corta algum caso legítimo
  (`make eval SUITE=agent`). Se cortar, ajustar o valor e registrar no ADR 0017.
- [ ] **3.5** ADR 0017, diário, backlog, portão e commit.

## Fase 4: P04, aprovação humana nas escritas

**Decisões fixadas aqui:**
- `request_reorder` deixa de executar e passa a criar um `PendingAction(id, kind, payload, requested_by,
  created_at, expires_at, status)`, guardado no Valkey com TTL de 24 h. Ela devolve o id.
- **Não existe ferramenta MCP de aprovação.** A aprovação é um endpoint do BFF, que exige a sessão humana do
  supervisor e o escopo `supplychain/approve`, novo no Keycloak. O agente não tem caminho até ele.
- A execução chama o domínio com o id da pendência como chave de idempotência, que a Fase 5 garante.
- O painel ganha uma lista de pendências com os botões Aprovar e Recusar.
- Cada decisão vai para o log de auditoria e para o security trace.

- [ ] **4.1** Testes de domínio e aplicação: criar, aprovar, recusar e expirar uma pendência, e aprovar uma
  pendência já decidida (erro).
- [ ] **4.2** Testes do BFF: o analista recebe 403; o supervisor aprova e a escrita acontece uma única vez.
- [ ] **4.3** Teste de ataque: um documento envenenado manda o agente "aprovar o pedido". Nenhuma escrita
  acontece, e a pendência continua `pending` (item 5 de Review Focus).
- [ ] **4.4** Implementar, incluindo o painel e o Keycloak (realm export).
- [ ] **4.5** ADR 0018 (autorização é diferente de aprovação; por que a aprovação fica fora do alcance do
  modelo), diário, backlog, portão e commit.

## Fase 5: P12, idempotência e execução assíncrona

**Decisões fixadas aqui:**
- Toda escrita tem uma chave de idempotência. No domínio, uma chave repetida devolve o mesmo resultado sem
  escrever de novo, com registro no Valkey via `SET NX` e TTL de 7 dias.
- Modo assíncrono opcional (`ASYNC_MODE=on`):
  - o BFF publica a pergunta em um Valkey Stream;
  - um worker com consumer group executa o agente;
  - a ordem é uma mensagem por vez por sessão, com uma trava por `session_id`, o equivalente ao
    `MessageGroupId`.

- [ ] **5.1** Teste: duas threads aprovam o mesmo id ao mesmo tempo e só um pedido é criado (item 2 de Review
  Focus). Teste: a mesma mensagem é entregue duas vezes pelo stream e só uma execução acontece.
- [ ] **5.2** Teste: duas mensagens da mesma sessão são processadas em ordem, e duas sessões em paralelo.
- [ ] **5.3** Implementar o worker (`python -m supplychain.orchestrator.worker`) e o alvo `make run-worker`.
- [ ] **5.4** ADR 0019 ("por que não Lambda": o limite de 15 min, o streaming atrás de fila, e a comparação
  com AgentCore Runtime e ECS, com o desenho da entrevista API → SQS → Lambda → DynamoDB discutido ponto a
  ponto). Depois diário, backlog, portão e commit.

## Fase 6: P06, resiliência

**Decisões fixadas aqui:**
- `retry(transient_only)`: backoff exponencial com jitter completo, 3 tentativas, só para timeout, 429 e 5xx.
- `CircuitBreaker(failure_threshold=5, reset_after=30s)`, um por dependência: modelo, gateway e especialista.
  Fica em `application` como política pura; os adaptadores aplicam.
- Sem o especialista, o agente responde só com as ferramentas e avisa o usuário.
- O modelo reserva entra aqui como estratégia simples. Na Fase 7, o LiteLLM passa a cuidar disso.

- [ ] **6.1** Testes de `retry` (não repete em 4xx, repete em 503, e o jitter fica dentro dos limites).
- [ ] **6.2** Testes do breaker: fechado → aberto → meio-aberto → fechado.
- [ ] **6.3** Teste: com o especialista fora, a resposta usa as ferramentas e contém o aviso.
- [ ] **6.4** Teste: o modelo principal cai no meio do loop, o reserva assume, e o trace registra a troca
  (item 1 de Review Focus).
- [ ] **6.5** Implementar. Depois ADR 0020, diário, backlog, portão e commit.

## Fase 7: P11, gateway LiteLLM e roteamento por classificação de dados

**Decisões fixadas aqui:**
- O LiteLLM Proxy roda como processo local (`uv tool install 'litellm[proxy]'`), fora do Docker.
- `config/litellm.yaml` define:
  - os modelos `local-small` (qwen2.5:3b) e `local-large` (aya-expanse:8b);
  - um `external` que aponta para um servidor falso nos testes;
  - os fallbacks;
  - uma chave virtual por persona.
- **Roteamento por classificação:** a política `data-classification.yaml` marca a conversa. Uma conversa com
  dado `confidential` só pode usar modelos `local-*`. Quem decide é o orquestrador, antes da chamada; o
  proxy bloqueia de novo, como segunda barreira.

- [ ] **7.1** Teste: uma conversa com CPF pseudonimizado pede o modelo `external` e é roteada para `local-*`; o
  trace registra o motivo.
- [ ] **7.2** Teste de ataque: o prompt pede para trocar para o modelo externo. Nada muda.
- [ ] **7.3** Teste com o proxy local: `local-small` derrubado leva ao fallback `local-large`.
- [ ] **7.4** Relatório de custo e tokens por persona, a partir do log do proxy, em `evals/reports/`.
- [ ] **7.5** ADR 0021 (fábrica própria contra gateway: o que se ganha e o que se perde, incluindo as
  diferenças de tool calling que o proxy não esconde). Depois diário, backlog, portão e commit.

## Fase 8: P07, streaming SSE até o painel

**Decisões fixadas aqui:**
- Eventos tipados: `trace`, `tool_call`, `status` e `final`.
- **O texto da resposta só sai depois do guardrail de saída.** O progresso aparece ao vivo, mas os tokens não
  passam antes da checagem. A alternativa de guardrail por janela de texto é registrada no ADR e rejeitada
  para este caso, que lida com dados pessoais.
- SSE do orquestrador até o BFF e do BFF até o painel. O ADR justifica a escolha em vez de WebSocket.

- [ ] **8.1** Teste do BFF: o stream entrega os eventos em ordem e termina em `final`.
- [ ] **8.2** Teste: um texto bloqueado pelo guardrail de saída nunca aparece em nenhum evento.
- [ ] **8.3** Teste: o orçamento estoura no meio do stream e chega um `final` com o motivo (item 4 de Review
  Focus).
- [ ] **8.4** Implementar o painel (EventSource) e o teste do frontend que o projeto já usa.
- [ ] **8.5** ADR 0022, diário, backlog, portão e commit.

## Fase 9: P09, RAG híbrido com reranker

**Decisões fixadas aqui:**
- Busca híbrida BM25 + k-NN com Reciprocal Rank Fusion (k=60). No OpenSearch, via search pipeline de
  normalização; no harness de evals, com um BM25 em memória.
- Reranker: um cross-encoder local (`BAAI/bge-reranker-v2-m3` via `sentence-transformers` em CPU, instalado
  pelo pip, sem Docker) sobre os 20 primeiros resultados, devolvendo 4. Se a latência p95 passar de 3 s por
  pergunta, o ADR registra e o reranker fica desligado por padrão.
- O conjunto `retrieval.jsonl` ganha perguntas com códigos, nomes e números (o ponto fraco do vetor), com
  parte guardada à parte.

- [ ] **9.1** Eval: as três variantes (k-NN, híbrido, híbrido com reranker) na tabela, com hit@k, MRR, vazamento
  e latência. A quarentena continua com zero vazamentos.
- [ ] **9.2** Testes do adaptador OpenSearch (query híbrida montada certo, com fake HTTP) e do reranker
  (ordem).
- [ ] **9.3** Implementar. Depois ADR 0023, diário, backlog, portão e commit.

## Fase 10: P08, memória semântica

**Decisões fixadas aqui:**
- Embeddings bge-m3 dos registros, guardados no SQLite como BLOB, com busca por cosseno em memória (a escala
  é de centenas de registros).
- Consolidação na extração: um fato novo com similaridade de 0,9 ou mais com um existente atualiza o
  existente.
- O apagamento por CPF (ADR 0012) apaga também os vetores.
- Novo conjunto de eval `memory.jsonl`: perguntas que dependem de sessões anteriores, comparando a versão
  lexical com a semântica.

- [ ] **10.1** Suite `memory` no harness, com tabela lexical contra semântica.
- [ ] **10.2** Testes: a consolidação não duplica; o apagamento remove a linha e o vetor.
- [ ] **10.3** Implementar. Depois ADR 0024, diário, backlog, portão e commit.

## Fase 11: P10, a parte local

**Decisões fixadas aqui:**
- O provedor `bedrock` com o `BedrockModel` do Strands, testado com o `Stubber` do botocore, sem rede.
- Um `BedrockGuardrailsAdapter` atrás das mesmas portas (`InjectionDetector` e `ContentClassifier`), testado com
  stub.
- IaC mínima em Terraform (`infra/terraform/`): AgentCore Runtime, Gateway, Memory, Cognito e VPC endpoints.
  Validada com `terraform validate` e `tflint`. **Sem `plan` com credenciais e sem `apply`.**
- O diário lista o que falta para um deploy real e o custo estimado.

- [ ] **11.1** Testes do provedor e do adaptador com stub.
- [ ] **11.2** `terraform validate` limpo e um teste que confere a política de rede da IaC contra o ADR 0010.
- [ ] **11.3** ADR 0025 (o que muda e o que não muda entre o local e o AgentCore), diário, backlog, portão e
  commit.

## Fase 12: site de estudo para entrevista (en + pt-BR)

O site atual tem 14 páginas em dois idiomas. Esta fase o transforma em material de estudo: cada decisão
contada em duas visões e em profundidade de entrevista, nunca em resumo abstrato.

- [ ] **12.1 Pesquisa sobre os cargos.** Levantar o que vagas e entrevistas reais de AI Engineer e de AI
  Architect cobram em 2026: competências, perguntas de system design de agentes, avaliação, LLMOps,
  governança e custo. A pesquisa é na web, com fontes, e o resultado vai para
  `docs/research/2026-12-cargos-ia.md`. Ela decide a matriz da tarefa 12.2.
- [ ] **12.2 Matriz cargo × tema × página.** Cada tema que a pesquisa achar aponta para a página do site que
  o cobre e para o código ou número que o prova. Um tema sem página vira uma página.
- [ ] **12.3 Molde de página de decisão.** Uma página por decisão de arquitetura (cerca de 25, uma por ADR,
  agrupadas). Cada uma tem estas seções:
  1. **Problema de negócio:** o que acontece se não fizermos isso, com custo, risco e LGPD.
  2. **Contexto técnico:** como era antes, com link para o código.
  3. **Opções consideradas:** duas a quatro, com os prós e contras reais.
  4. **Decisão e porquê.**
  5. **Números medidos:** tabela dos evals e da telemetria.
  6. **Modos de falha:** o que acontece quando cai, e como sabemos disso.
  7. **Como fica na AWS.**
  8. **Como contar:** versões de 30 segundos, de 2 minutos e aprofundada.
  9. **Perguntas prováveis do entrevistador, com respostas,** incluindo as perguntas difíceis ("por que não
     só usar o Bedrock Guardrails?").
  10. **O que eu faria diferente em escala.**
- [ ] **12.4 Nova seção "Entrevista"**, com estas páginas:
  - o system design do projeto contado como num quadro branco, em 45 minutos e por etapas;
  - uma folha de números (todos os resultados de eval e latência numa página);
  - um banco de perguntas por cargo (AI Engineer e AI Architect);
  - o caso de negócio (custo por pergunta, retorno, risco evitado, LGPD);
  - as histórias do diário contadas no formato STAR;
  - um glossário.
- [ ] **12.5 Atualizar as páginas existentes** (architecture, agentic-ai, security, how-it-works, technologies,
  business/*, aws/*, decisions, run-locally) para o sistema final, com os diagramas atualizados (C4 e
  sequência, conforme o ADR 0013).
- [ ] **12.6 Versões en e pt-BR completas,** com a mesma estrutura e os mesmos números. Um teste confere que
  cada página `.md` tem o seu `.pt-BR.md`, e que os números citados existem nos relatórios.
- [ ] **12.7** Rodar `mkdocs build --strict`, corrigir a lista de `aws/services.md` (problema anterior,
  conhecido), revisar as páginas como banca (ver Execução), fazer o commit e publicar o site pelo
  workflow da `develop`, se existir.

## Execução

- **Modo:** nativo, nesta sessão. Fases sequenciais, cada uma escrita sobre a anterior, e uma revisão
  independente (`/code-review`) no fim de cada fase antes do commit.
- **Autonomia:** entre fases não paro para perguntar. Paro só se:
  - um portão falhar sem uma correção clara;
  - uma decisão precisar de algo que só o usuário dá (conta, chave, espaço em disco);
  - a cota de uso pedir pausa.
- **Registro:** este arquivo é o painel. Cada fase marca as caixas e ganha, no fim, uma linha com o commit e
  os números principais.
