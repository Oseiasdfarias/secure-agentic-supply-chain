# Modelos: um gateway com aliases, roteamento pela classificação dos dados, provedores atrás de uma fábrica

<small>ADRs [0021](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0021-model-gateway-litellm-and-routing.md), [0025](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0025-bedrock-provider-guardrails-and-iac.md) · config [litellm/config.yaml](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/config/litellm/config.yaml) · relatório [cost-by-persona.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/cost-by-persona.md)</small>

## 1. O problema de negócio
- **Para onde vão os dados.** O melhor modelo muitas vezes é hospedado, e um modelo hospedado fora do país é transferência internacional do que estiver no prompt. Uma conversa sobre os pedidos de um cliente específico não deveria sair de casa; uma pergunta sobre política de devolução pode sair.
- **Quem paga.** O financeiro quer saber quanto custam as perguntas de cada equipe.
- **Aprisionamento.** Trocar de modelo não deveria exigir mudar código.

## 2. Contexto técnico
A fábrica de modelos suportava Ollama e OpenAI por configuração. Não havia um lugar único para trocar de modelo, cair de um para outro ou contar o custo por quem pergunta.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Chamar o SDK de cada provedor no agente | Menos peças | A escolha de modelo, os fallbacks e o custo espalhados pelo código |
| **Um gateway de modelos (proxy LiteLLM) com aliases** (escolhida) | Um lugar para modelos, fallbacks e logs de uso; API compatível com a OpenAI | Mais um processo para rodar e fixar a versão |
| Roteamento decidido pelo modelo ou pelo prompt | Flexível | "Mude para o modelo externo" vira um ataque |
| **Roteamento pela classificação dos dados, decidido antes de o modelo rodar e conferido de novo no proxy** (escolhida) | Dado pessoal nunca chega a um modelo hospedado; duas checagens independentes | Limitado pelo recall do detector de PII |

## 4. Decisão e porquê
- **Aliases.**
    - `local-small` é o qwen2.5:3b, `local-large` é o aya-expanse:8b, `external` é o gpt-4o-mini.
    - O fallback vai de `local-small` para `local-large`, nunca para `external`.
- **Roteamento.**
    - Antes de o agente rodar, o orquestrador varre tudo o que o modelo veria (prompt, histórico, notas de memória). Se aparece um pseudônimo confidencial, um alias externo vira `local-small`.
    - O trace registra `model_route rerouted external → local-small (confidential data: CPF)`.
- **O proxy confere de novo.** Um hook antes da chamada recusa com 403 qualquer alias não local cujas mensagens tragam um pseudônimo confidencial. Ele não confia no orquestrador.
- **Custo.** O client id de quem pergunta vai no campo `user` da OpenAI, um callback grava uma linha de uso por chamada, e `make cost-report` soma por persona e por modelo.
- **A versão do proxy é fixada** (`litellm[proxy]==1.109.1`): duas versões no PyPI em março de 2026 traziam código que roubava credenciais. É higiene de cadeia de suprimentos aplicada à pilha de IA.
- **Provedores.** `ollama`, `openai`, `litellm` e, desde a P10, `bedrock` (o `BedrockModel` do Strands, id de inference profile, uma tentativa no botocore), todos escolhidos por configuração.

## 5. Números medidos
| O quê | Valor |
|---|---|
| Rodada real pelo proxy (6 chamadas) | analista 4 chamadas / 5.411 tokens de prompt; supervisor 2 / 3.487 |
| Segundos por chamada, local-small em CPU | 51 s |
| Eval do agente, qwen2.5:3b e aya-expanse:8b | sucesso 0,85 e 0,65 |
| Ataque 7.2 (conversa confidencial mandada ao `external`) | 403 no proxy |

## 6. Modos de falha
- **O proxy cai:** o orquestrador repete e abre o disjuntor (ADR 0020).
- **Dado pessoal que o detector perdeu** não é pseudonimizado, então não dispara a rota. O recall do detector (0,97) limita essa regra.
- **Ainda sem orçamento por persona:** chaves virtuais com orçamento precisam do banco do proxy.

## 7. Como fica na AWS
- `LLM_PROVIDER=bedrock` com `BEDROCK_MODEL_ID`. As credenciais vêm do papel do runtime.
- A regra de roteamento continua. Localmente "externo" é uma API hospedada; na AWS, a mesma regra pode manter as conversas confidenciais num modelo na região.
- O custo sai dos logs de invocação do Bedrock, ou do mesmo gateway na frente do Bedrock.

## 8. Como contar
- **30 segundos:** "Os modelos são aliases atrás de um gateway. A classificação dos dados decide onde a conversa pode rodar: uma conversa com o CPF de um cliente é desviada para um modelo local, e o proxy recusa de novo se algo escapar. Toda chamada é registrada com a persona, então o custo por equipe é um relatório."
- **2 minutos:**
    - aliases e fallbacks (nunca para um lugar menos confiável);
    - as duas checagens independentes;
    - por que o prompt não escolhe o modelo;
    - o relatório de custo;
    - a versão fixada e o porquê.
- **Aprofundada:**
    - qual retentativa mora onde: o orquestrador repete o proxy, e o proxy cai entre modelos com `num_retries: 0`;
    - o modelo de 8B foi pior que o de 3B em chamadas de ferramenta.

## 9. Perguntas prováveis
- **"Como você escolhe um modelo?"** Pelo eval, não pelo ranking público: sucesso da tarefa, escolha de ferramenta, latência e custo nos seus próprios casos. Aqui o modelo menor venceu.
- **"E model tiering?"** Os aliases tornam isso configuração. A regra de roteamento é um tiering por sensibilidade do dado; um tiering por dificuldade (modelo barato primeiro) cabe no mesmo gateway.
- **"E se o gateway for comprometido?"** Ele guarda as chaves dos provedores, então tem a versão fixada, roda localmente e fica atrás da lista de saída. As chaves nunca chegam aos agentes.

## 10. O que eu faria diferente em escala
- Chaves virtuais por equipe, com orçamento e limite de taxa.
- Cache semântico.
- Roteamento por dificuldade (modelo pequeno primeiro, escalar quando a confiança é baixa).
- Throughput provisionado para a carga constante.
- Alertas de custo.
