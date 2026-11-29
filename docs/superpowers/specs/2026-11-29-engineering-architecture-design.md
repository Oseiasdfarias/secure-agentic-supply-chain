# Design — Arquitetura de código e fluxo de engenharia

> Status: rascunho para aprovação · Data: 2026-11-29
> Complementa `docs/design.md`. Aquele documento diz **o que** o sistema faz; este diz **como o código é organizado e escrito**.

## 1. Intenção e porquê
O usuário quer que o repositório demonstre duas coisas para quem o avaliar:
1. **Código legível e fácil de manter.**
2. **Capacidade de pensar arquitetura:** fronteiras claras entre o que é regra de negócio, o que é caso de uso e o que é detalhe técnico (LLM, banco, nuvem).

A escolha foi **Clean Architecture por serviço, com núcleo compartilhado**, num monorepo com *uv workspace*.

## 2. Objetivos, não-objetivos e anti-objetivos
**Objetivos**
- A estrutura de pastas mostra a arquitetura: dá para entender o sistema lendo a árvore.
- As regras de dependência entre camadas e entre serviços são **verificadas automaticamente**, por teste e no CI, e não só documentadas.
- Cada serviço tem as próprias dependências e roda sozinho, como no deploy real (um AgentCore Runtime por agente, uma Lambda por ferramenta).
- Qualidade automática a cada commit: lint, formatação, tipos estritos, regras de arquitetura e testes.
- Padrões de projeto usados **onde resolvem um problema concreto**, cada um com nome e justificativa num ADR ou no diário.

**Não-objetivos**
- Microsserviços de verdade, com malha de serviço, filas e versionamento de API. São 4 serviços pequenos.
- Cobertura de 100%. A meta é cobrir domínio e casos de uso; os adaptadores ficam com testes de contrato.

**Anti-objetivos (falha mesmo que funcione)**
- **Arquitetura de cerimônia:** interfaces com uma implementação só "por padrão", camadas vazias, abstrações sem motivo. Toda porta precisa ter pelo menos duas implementações reais ou previstas no design (local × AWS, ou fake de teste × real).
- O domínio importar framework (FastAPI, Strands, boto3, Presidio, redis).
- Um serviço importar código de outro serviço.
- PII em claro em log, exceção ou mensagem de erro.

## 3. Restrições
- Python ≥ 3.12, `uv` (0.11) como gerenciador. Frontend (M7) em TypeScript, com ferramentas próprias.
- O código dos agentes precisa continuar compatível com o AgentCore Runtime: `bedrock-agentcore` SDK e configuração só por env vars (ADR 0001).
- O CI roda no GitHub Actions, no runner `ubuntu-latest`. O Chrome está disponível lá, então os testes de render dos diagramas rodam no CI.
- Regras do usuário: trabalho só no `develop`, nunca push ou merge para `main`, sem atribuição de IA nos commits.

## 4. Abordagens consideradas — **escolhida: A**
| Opção | Como é | Por que foi escolhida ou descartada |
|---|---|---|
| **A. Clean Architecture por serviço + núcleo compartilhado** ✅ | `packages/` (domínio, segurança) e `services/` (um projeto por serviço), num uv workspace | Fronteiras explícitas, dependências isoladas por serviço, corresponde ao deploy. É mais configuração, mas o objetivo é justamente mostrar arquitetura. |
| B. Um pacote só em camadas | `src/supplychain/{domain,application,infrastructure,entrypoints}` | Mais simples, mas mistura as dependências dos serviços e apaga a fronteira entre eles. |
| C. Fatias por funcionalidade | Módulos por capacidade, com portas só nas bordas | Pragmático, mas deixa a Clean Architecture pouco visível. |

## 5. Estrutura do monorepo
```
secure-agentic-supply-chain/
├── pyproject.toml              # raiz do workspace: ferramentas e grupos dev; sem código
├── uv.lock
├── packages/
│   ├── domain/                 # supplychain-domain   → import supplychain.domain
│   └── security/               # supplychain-security → import supplychain.security
├── services/
│   ├── orchestrator/           # supplychain-orchestrator
│   ├── tools-gateway/          # supplychain-tools-gateway
│   ├── kb-specialist/          # supplychain-kb-specialist
│   └── bff/                    # supplychain-bff
├── tools/
│   ├── datagen/                # supplychain-datagen (só dev): gerador de dados sintéticos
│   └── ingest/                 # supplychain-ingest (M5): chunking + embeddings para a KB
├── web/                        # frontend React (M7)
├── data/                       # dados gerados + corpus da KB (artefatos, não código)
├── docs/  scripts/  infra/
└── .github/workflows/ci.yml
```
- **Nome de import comum: `supplychain`**, um *namespace package* (PEP 420), sem `__init__.py` na raiz `supplychain/`. Cada membro do workspace contribui com um subpacote: `supplychain.domain`, `supplychain.security`, `supplychain.orchestrator` etc.
- Cada membro tem `pyproject.toml`, `src/supplychain/<nome>/` e `tests/`, e declara só as dependências de que precisa. Os adaptadores pesados de `security` entram como *extras*: `supplychain-security[presidio]` e `[valkey]`.
- `services/*` recebem implementação a partir da M1. Na fundação (seção 10), **só `packages/domain` e `tools/datagen` são criados**. `packages/security` nasce na M3, junto com o primeiro código real, porque criá-lo vazio contraria a regra de não ter camadas vazias.

## 6. Camadas e regras de dependência
### 6.1 Dentro de cada serviço
```
supplychain/<serviço>/
├── domain/        # regras próprias do serviço (se houver); sem I/O, sem framework
├── application/   # casos de uso + PORTAS (Protocols) que eles precisam
├── adapters/      # implementações das portas: inbound (HTTP, MCP, A2A) e outbound (LLM, vault, repos)
└── main.py        # COMPOSITION ROOT: lê config, instancia adaptadores, injeta nos casos de uso, sobe o app
```
**Regra:** `domain` ← `application` ← `adapters` ← `main`. Uma camada só importa as que estão à sua esquerda.

### 6.2 Entre pacotes
| Pacote | Pode importar | Não pode importar |
|---|---|---|
| `supplychain.domain` | stdlib | qualquer outro `supplychain.*`, qualquer framework |
| `supplychain.security` | `domain` | `services` |
| `supplychain.<serviço>` | `domain`, `security` | outro serviço |
| `supplychain.datagen` | `domain` | `security` (aplicação), `services` |

### 6.3 Verificação
- Contratos do **`import-linter`** em `pyproject.toml` da raiz:
  - um contrato `layers` por serviço (domain/application/adapters/main);
  - um contrato `independence` entre os serviços;
  - um contrato `forbidden` impedindo o domínio de importar frameworks: fastapi, strands, boto3, presidio_analyzer, redis, valkey, httpx, pydantic.
- Roda com `make lint` e no CI.

## 7. Padrões de projeto — onde e por quê
| Padrão | Onde | Problema que resolve |
|---|---|---|
| **Value Object** | `domain`: `Cpf`, `Cnpj`, `Cnh`, `Plate`, `Email`, `Sku`, `Money` | Um `Cpf` só existe se for válido (validação no construtor, imutável). Isso acaba com o "string que talvez seja CPF" espalhado pelo código. |
| **Entity / Aggregate** | `domain`: `Order` (com `OrderItem`), `Supplier`, `Driver`, `Customer`, `InventoryItem`, `Inspection` | As invariantes ficam num lugar só (ex.: pedido sem itens não existe). |
| **Ports & Adapters** (Hexagonal) | `application` define Protocols; `adapters` implementam | Trocar local × AWS sem mexer no caso de uso (ADR 0001). |
| **Strategy** | `LLMProvider` (ollama, openai, bedrock), `VectorStore` (opensearch, aws-kb), `TokenVerifier` (keycloak, cognito) | Escolha em tempo de configuração. |
| **Chain of Responsibility / Pipeline** | `security`: `GuardrailPipeline` com etapas `JwtCheck → InputGuardrail → PiiPseudonymizer → … → OutputGuardrail` | Cada camada de segurança é uma classe pequena e testável. A ordem é explícita, e cada etapa escreve no *security trace*. |
| **Repository** | Portas `OrderRepository` etc. no `application` do tools-gateway; adaptadores JSONL (local) e DynamoDB (AWS) | O caso de uso não sabe onde os dados estão. |
| **Specification / Policy** | `security`: `DataClassificationPolicy`, lida de `policy/data-classification.yaml` | A regra (mascarar, pseudonimizar, bloquear) é dado, não `if` espalhado. |
| **Decorator** | Checagem de escopo OAuth por ferramenta MCP (`@requires_scope("supplychain/write")`) | Autorização declarativa e visível em cada ferramenta. |
| **Composition Root + DI manual** | `main.py` de cada serviço | Sem framework de DI. As dependências ficam explícitas e são fáceis de trocar nos testes. |
| **Factory** | `make_llm_provider(settings)` e parecidos, dentro do composition root | Centraliza o "qual implementação usar". |

## 7.1 Mapa M1–M7 → onde cada coisa mora (para o builder)
| Etapa | Pacote(s) | O que nasce lá |
|---|---|---|
| M1 | `services/tools-gateway`, `services/orchestrator` | Repositories (JSONL), casos de uso das ferramentas, servidor MCP (adapter inbound), `LLMProvider` (ollama, openai) |
| M2 | `security` (`TokenVerifier`), `tools-gateway` (decorator de escopo), `orchestrator` | Verificação de JWT, escopos por ferramenta |
| M3 | `security` | Pipeline de guardrails, detectores PII (Presidio + VOs do domínio), vault (porta + adaptador Valkey), trace |
| M4 | `orchestrator` | Porta `MemoryStore` + adaptador SQLite no estilo AgentCore Memory |
| M5 | `kb-specialist`, `tools/ingest` (novo membro, dev/ops) | `VectorStore` (OpenSearch), ingestão, servidor A2A |
| M6 | `infra/` | Redes Docker, egress-proxy (sem código Python novo) |
| M7 | `services/bff`, `web/` | BFF FastAPI, React |

## 8. Convenções de código
- **Tipos:** `mypy --strict` em todos os pacotes. No domínio, nada de `Any`. Contratos de porta usam `typing.Protocol`.
- **Imutabilidade:** entidades e VOs do domínio são `@dataclass(frozen=True, slots=True)`.
- **Erros:** cada pacote tem uma hierarquia própria (`DomainError` → `InvalidCpf`…; `SecurityError`; `ToolError`). As mensagens **nunca** contêm o valor de PII: "invalid CPF", não "invalid CPF 123…".
- **Config:** `pydantic-settings` só no composition root, com nomes de env vars iguais aos do lab (`GUARDRAIL_ID`, `GATEWAY_URL`, `MEMORY_ID`…). Camadas internas recebem valores, nunca leem `os.environ`.
- **Logs:** `structlog` em JSON, com um processor que anonimiza PII antes de emitir. Sem `print`.
- **Tamanho:** guia (não regra rígida) de funções até ~30 linhas e arquivos até ~300 linhas. Se passar, quebrar por responsabilidade.
- **Nomes:** casos de uso são verbos (`GetOrderStatus`, `PseudonymizeText`); portas são substantivos de papel (`OrderRepository`, `LLMProvider`); adaptadores levam a tecnologia no nome (`JsonlOrderRepository`, `OllamaProvider`).
- **Docstrings:** estilo Google, só em API pública (portas, casos de uso, VOs). Comentários explicam o *porquê*, não o *o quê*.
- **Async:** serviços HTTP, MCP e A2A são async de ponta a ponta. O domínio é síncrono e puro.

## 9. Testes e fluxo de trabalho
### 9.1 Pirâmide
| Nível | Onde | Como |
|---|---|---|
| Unit (domínio) | `packages/*/tests/unit` | Puro, rápido, sem I/O |
| Unit (casos de uso) | `services/*/tests/unit` | Com **fakes** das portas (classes em memória), não mocks |
| Contrato de porta | `tests/contract` | A mesma suíte roda contra o fake e o adaptador real, o que garante que o fake não mente |
| Integração | `tests/integration` (marker `integration`) | Precisa de Docker (Valkey, OpenSearch, Keycloak). Fora do `make test` padrão |
| E2E / ataque | `tests/e2e` | Cenários da tabela de ameaças do design §5.3. LLM fake determinístico |

### 9.2 Ferramentas
- **ruff** (lint e formatação). Regras: `E, F, W, I, B, UP, SIM, N, S, PL, RUF, PT`; linha de 110.
- **mypy** em modo estrito.
- **import-linter**.
- **pytest** com `pytest-asyncio`.
- **pre-commit:** ruff, ruff-format, gitleaks e um check de arquivos grandes. O mypy fica só no CI e no `make check`, por ser lento.
- **GitHub Actions** (`.github/workflows/ci.yml`): roda em push e PR para `develop`, executando `uv sync --frozen`, ruff, mypy, lint-imports e pytest (unit + contrato + render). Inclui o badge de CI no README.
- **Makefile:** `make check` (tudo que o CI roda), `make test`, `make lint`, `make fmt`, `make diagrams`, `make data`.
- **Fixtures de teste com PII falsa:** o gitleaks precisa de um allowlist para `data/kb/onboarding-ti.md` (credenciais falsas de propósito). Isso fica registrado.

### 9.3 Definição de pronto (cada passo)
1. Plano escrito (`docs/superpowers/plans/`).
2. Testes escritos antes e vistos falhando.
3. `make check` verde: lint, tipos, arquitetura, testes.
4. Revisão independente no fim de cada etapa (M1, M2…), com os achados importantes corrigidos com teste.
5. ADR para cada decisão de arquitetura nova.
6. **Entrada no diário** (`docs/journal/`) no mesmo commit.
7. Push no `develop`, com o CI verde.

## 10. Fundação (antes da M1): reorganizar o que já existe
| Hoje | Vira | Mudança de comportamento |
|---|---|---|
| `src/security/pii/br_ids.py` (valida + gera) | `packages/domain/src/supplychain/domain/identifiers.py`: VOs `Cpf`, `Cnpj` (numérico e alfanumérico), `Cnh`, `Plate` | **Validação estrita de formato:** aceita só o formato canônico com pontuação ou só os dígitos/caracteres, e rejeita strings com outros separadores ou texto ("(52) 99822-4725" deixa de ser CPF). Achado da revisão da M0. |
| Funções `make_cnh`, `make_plate` | `tools/datagen/src/supplychain/datagen/identifiers.py` | A geração sai do domínio. |
| `data/generate.py` (função de ~100 linhas) | `tools/datagen/src/supplychain/datagen/`: `tables.py` (um builder por tabela) + `writer.py` + `__main__.py` | Comportamento igual. **Saída byte a byte idêntica** à de hoje (o teste de dados commitados prova isso). |
| `tests/` na raiz | Testes de cada pacote ao lado do pacote. Na raiz ficam os testes do repositório (README, diagramas, corpus da KB) | — |
| `src/` | Removido | — |
| Sem ferramentas | ruff, mypy, import-linter, pre-commit, CI | Todo o código existente passa a respeitar as regras |

Novos ADRs:
- **0002**: Clean Architecture por serviço + núcleo compartilhado (este design).
- **0003**: ferramentas de qualidade e definição de pronto.

Uma entrada no diário: `docs/journal/m0/06-engineering-foundation.md`.

## 11. Decisões minhas (para revisar)
- Nome de import `supplychain` (namespace) e distribuições `supplychain-*`.
- O domínio de negócio fica num pacote só (`supplychain.domain`), e não um por serviço. As entidades (Order, Supplier…) são compartilhadas entre tools-gateway, orchestrator e datagen. Regras específicas de um serviço ficam no `domain/` do próprio serviço.
- DI manual (sem framework); `pydantic-settings` só no composition root.
- `structlog` para logs; `pytest-asyncio` para async.
- Mypy só no CI e no `make check`, não no pre-commit (velocidade).
- Regra "toda porta tem ≥ 2 implementações reais ou previstas" contra abstração de cerimônia.

## 11.1 Esclarecimentos da revisão (decisões minhas)
- **`packages/security` na fundação:** não é criado (ver §5). As funções `format_cpf` e `format_cnpj` viram métodos dos VOs (`Cpf.formatted`, `Cnpj.formatted`). `only_digits` some.
- **Formatos aceitos pelos VOs** (construção e validação, não detecção):

  | VO | Aceita | Guarda | Rejeita |
  |---|---|---|---|
  | `Cpf.parse` | `000.000.000-00` ou `00000000000` | os 11 dígitos | qualquer outro separador, espaços internos, texto, todos os dígitos iguais, dígito verificador errado |
  | `Cnpj.parse` | `XX.XXX.XXX/XXXX-00` ou 14 caracteres seguidos; os 12 primeiros em `[0-9A-Z]` (maiúsculas ou minúsculas, normalizadas para maiúsculas) e os 2 últimos dígitos | os 14 caracteres em maiúsculas | outros separadores, todos iguais, DV errado |
  | `Cnh.parse` | exatamente 11 dígitos | os 11 dígitos | qualquer pontuação, todos iguais, DV errado |
  | `Plate.parse` | `ABC-1234`, `ABC1234` ou `ABC1D23`, sem distinguir maiúsculas | a forma em maiúsculas, sem hífen | o resto |

  Espaços nas pontas são removidos; dentro do valor, não. Cada VO tem `parse(s) -> Self` (lança `InvalidIdentifier` sem ecoar o valor) e `is_valid(s) -> bool`.

  **Detecção** (achar candidatos em texto livre) é responsabilidade dos detectores da M3. Eles usam regex próprias e validam cada candidato com `X.is_valid`.
- **datagen × domínio:** o `datagen` usa `Cpf.is_valid` e `Cnpj.is_valid` como filtro de validade e unicidade, o que é permitido, já que `datagen → domain`. O Faker emite CPF e CNPJ no formato canônico com pontuação, que continua aceito. A **prova de comportamento igual** é o teste existente que compara byte a byte os arquivos de `data/generated/`.
- **Domínio na fundação:** só os VOs de identificadores. Entidades (`Order`, `Supplier`…), `Email`, `Sku` e `Money` entram na M1, quando o tools-gateway precisar delas. Até lá o `datagen` continua emitindo dicts.
- **`data/` e testes da raiz:**
  - `data/` vira só artefatos: saem `data/__init__.py` e `data/generate.py`.
  - `make data` passa a rodar `uv run --package supplychain-datagen python -m supplychain.datagen data/generated`.
  - O teste dos dados commitados fica em `tools/datagen/tests/`.
  - `tests/` na raiz guarda só os testes do repositório (README, modelos dos diagramas, render, corpus da KB).
  - O pytest da raiz coleta `packages`, `services`, `tools` e `tests` com `--import-mode=importlib`.
- **Escopo das ferramentas:**
  - `ruff` vale para todo o Python do repositório.
  - `mypy --strict` vale para `packages/*`, `services/*` e `tools/*`. Os testes da raiz rodam com mypy no modo padrão.
  - Testes que precisam do Chrome são **pulados localmente** se não houver navegador, com o motivo exibido. No CI (`CI=true`), a falta do Chrome **falha** o teste.
- **Dados falsos de propósito:**
  - `gitleaks` tem allowlist para `data/kb/`, `data/generated/` e fixtures de teste.
  - `ruff` ignora `S105`/`S106`/`S101` em `tests/`.
- **CI:** o remoto já existe. O workflow roda em push e PR para `develop`. Proteção de branch não é necessária agora.

## 12. Deixado ao implementador
- Backend de build dos membros do workspace (hatchling ou uv_build), desde que suporte namespace package.
- O conjunto fino das regras do ruff e os ajustes de `ignore` por pasta (ex.: `S101` liberado em testes).
- O layout exato do arquivo de CI (jobs paralelos ou um só).
- Os nomes internos dos módulos dentro de cada camada.
