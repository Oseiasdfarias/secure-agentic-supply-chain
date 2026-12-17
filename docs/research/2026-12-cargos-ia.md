# O que entrevistas de AI Engineer e AI Architect cobram (dez/2026)

Pesquisa da Fase 12 (tarefa 12.1). Decide a matriz da seção "Entrevista" do site (tarefa 12.2).

**Fontes.**
- Guias de entrevista publicados em 2026: [Penn Career Services](https://careerservices.upenn.edu/blog/2026/06/25/45-ai-engineer-interview-questions-answers-2026-guide/), [DataCamp](https://www.datacamp.com/blog/ai-engineer-interview-questions), [Exponent](https://www.tryexponent.com/blog/ai-engineer-interview-questions), [DEV: AI engineer interview playbook](https://dev.to/truongpx396/the-ai-engineer-interview-playbook-45pb), [DataTalks.Club: LLM system design interview](https://datatalks.club/wiki/llm-system-design-interview), [KDnuggets: how to answer AI system design questions](https://www.kdnuggets.com/how-to-answer-ai-system-design-interview-questions), [Level Up: explain the decisions behind the diagram](https://levelup.gitconnected.com/ai-system-design-interview-questions-with-examples-1da61fa425e8), [Analytics Vidhya: 30 agentic AI questions](https://www.analyticsvidhya.com/?p=250874), [amitshekhariitbhu/ai-engineering-interview-questions](https://github.com/amitshekhariitbhu/ai-engineering-interview-questions).
- Vagas e papéis de arquiteto: [KDnuggets: roadmap to AI architect 2026](https://www.kdnuggets.com/the-roadmap-to-becoming-an-ai-architect-in-2026), [Fast Company: 3 essential roles for scaling AI](https://www.fastcompany.com/91402840/3-essential-roles-for-scaling-ai), [ServiceNow: what is an AI architect](https://www.servicenow.com/university/what-is-an-ai-architect.html), vagas de "Agentic AI Architect" e "AI Architect with AI Governance" no Dice, e "AI Architect" na Hitachi (Jobgether).

**Limites.** São guias de preparação e anúncios de vaga, não processos seletivos verificados. A amostra de vagas é pequena. Os temas abaixo aparecem em várias fontes independentes; os detalhes de empresa citados nos guias são relatos.

## O que se repete

**AI Engineer: construir e provar que funciona.**
- **Avaliação** é apontada como a maior lacuna dos candidatos:
  - "como você sabe que funciona?";
  - avaliar um agente além da resposta final (escolha de ferramenta, argumentos);
  - falhas e calibração de LLM-as-judge;
  - evals offline mais métricas online.
- **RAG:**
  - diagnosticar uma resposta errada quando o documento certo existe (chunking, embeddings, filtros, limiar, reranking);
  - busca híbrida BM25 + densa;
  - identificadores exatos.
- **Agentes:**
  - o laço do agente e as condições de parada;
  - memória de curto e longo prazo;
  - falhas como laço infinito, ferramenta errada e ação irreversível;
  - humano no laço.
- **Segurança:**
  - injeção direta e indireta (documento ou página com instruções);
  - exfiltração por prompt, ferramenta, log ou base;
  - "o texto do prompt não é a camada de segurança".
- **Operação (LLMOps):**
  - traces, custo por requisição, alertas;
  - batching, cache, escolha de modelo por camada (model tiering);
  - latência.

**AI Architect: decidir e governar.**
- **Orquestração** de sistemas multiagente nas plataformas de nuvem (Bedrock, Vertex, Foundry), com interoperabilidade (MCP, A2A).
- **Governança** como requisito de projeto, não auditoria posterior: política como código, trilha de auditoria, IA responsável, conformidade.
- **Custo:** modelar o custo de cada decisão de arquitetura.
- **Observabilidade, avaliação e medição de desempenho** como requisitos.
- **Enquadramento:** esclarecer requisitos (dados, privacidade, latência, atualização, escala) e escolher o menor sistema que resolve; só acrescentar agentes ou ferramentas quando o problema pede.

## Matriz cargo × tema × página (tarefa 12.2)

Cada tema aponta para a página do site que o cobre e para a prova no repositório. Legenda: E = AI Engineer, A = AI Architect.

| Tema | Cargo | Página do site | Prova |
|---|---|---|---|
| Como você sabe que funciona (evals) | E, A | decisions/evals | `evals/reports/`, `make eval-check` |
| Avaliar o agente além da resposta | E | decisions/evals | `agent-ollama-qwen2.5-3b.md` (tool_selection, tool_args) |
| LLM-as-judge e calibração | E | decisions/guardrails | `guardrails-compare.md` (hold-out) |
| RAG errado com o documento presente | E | decisions/retrieval | `retrieval-compare.md` |
| Híbrido BM25 + denso, reranking | E | decisions/retrieval | ADR 0023 |
| Memória de curto e longo prazo | E, A | decisions/memory | `memory-compare.md` |
| Laço do agente, parada, ferramenta errada | E | decisions/reliability | ADR 0017 (orçamento) |
| Ação irreversível, humano no laço | E, A | decisions/tools-and-identity | ADR 0018, ameaça 9 |
| Injeção direta e indireta | E, A | decisions/guardrails | `tests/attacks/`, quarentena |
| Exfiltração e LGPD | A | decisions/privacy | ADR 0006, 0012 |
| Rede sem saída | A | decisions/platform | ADR 0010, `test_network_policy.py`, `test_iac_policy.py` |
| Traces, custo por requisição | E, A | decisions/observability | Langfuse, `cost-by-persona.md` |
| Escolha de modelo por camada e por dado | A | decisions/models | ADR 0021 |
| Resiliência (retry, breaker, fallback) | E | decisions/reliability | ADR 0020 |
| Idempotência e execução assíncrona | E, A | decisions/reliability | ADR 0019 |
| Latência percebida (streaming) | E | decisions/observability | ADR 0022 |
| MCP e A2A | A | decisions/tools-and-identity, decisions/retrieval | ADR 0004, 0009 |
| Do laptop à nuvem, IaC | A | decisions/platform | `infra/terraform/`, ADR 0025 |
| Custo de cada decisão | A | interview/business-case | ADR 0017, 0021, 0025 |
| Enquadrar o problema e o menor sistema | A | interview/system-design | — |

Nenhum tema ficou sem página. "Batching de inferência" e "cache semântico" não têm página: o projeto não os implementa, e o banco de perguntas os trata como "o que eu faria em escala".
