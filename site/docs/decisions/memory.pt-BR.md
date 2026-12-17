# Memória: eventos de curto prazo, registros de longo prazo, recall semântico e consolidação

<small>ADRs [0008](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0008-memory.md), [0024](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0024-semantic-memory-and-consolidation.md), [0026](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0026-people-conversations-and-operators.md) · relatório [memory-compare.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-compare.md)</small>

## 1. O problema de negócio
Um assistente que esquece que "o fornecedor S001 atrasa às sextas" faz as pessoas se repetirem. Um que lembra errado, juntando o atraso do S001 ao do S002, dá uma resposta errada com toda a segurança. A memória também guarda o que as pessoas disseram, que é dado pessoal com prazo de retenção e dever de eliminação.

## 2. Contexto técnico
A memória segue o formato do AgentCore Memory, atrás de uma porta:

- **curto prazo:** eventos (turnos) por ator e sessão, que expiram em 30 dias, o mesmo TTL dos pseudônimos;
- **longo prazo:** registros extraídos de forma assíncrona por um modelo, em namespaces por ator e estratégia (semântica, preferências, resumo).

Antes da P08, o recall ordenava por palavras em comum, e a deduplicação era só exata.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Vetores no OpenSearch | Escala | Um salto de rede, e uma segunda cópia de dado pessoal fora do fluxo de apagamento |
| **Vetores no arquivo SQLite, cosseno em Python** (escolhida) | Um arquivo, uma transação de apagamento; centenas de registros por namespace | Não escala para milhões |
| Consolidar por cosseno ≥ 0,9 | Simples | **Medido como errado:** o bge-m3 dá 0,93 entre "S001 atrasa" e "S002 atrasa" |
| **Cosseno ≥ 0,92 e os mesmos identificadores** (escolhida) | Nenhuma fusão errada no eval | Uma paráfrase que troca um nome fica duplicada |
| Um LLM decide "é o mesmo fato?" | O mais preciso | Uma chamada de modelo por fato, lendo texto influenciado pelo usuário |

## 4. Decisão e porquê
- **Identidade e conteúdo.**
    - O ator vem do token verificado. O id de sessão é o cabeçalho do AgentCore.
    - A memória guarda **só pseudônimos**, e um turno bloqueado ou marcado não é guardado, porque seria repetido depois como fala do próprio assistente.
- **O ator é uma pessoa (ADR 0026).** O agente roda com um token de máquina que todos os analistas compartilham, então o BFF assina uma declaração curta de quem está perguntando, e a memória é identificada por `cliente@pessoa`. As conversas salvas do painel são os mesmos eventos lidos como chat: pseudonimizados, por 30 dias, e alcançados pelo mesmo apagamento.
- **Um cofre esvaziado desliga os pseudônimos antigos.** Se o Valkey local reinicia, a numeração recomeça, então os tokens guardados viram `[CPF]` em vez de apontar para outro cliente.
- **Extração.** Um registro extraído é saída não confiável de modelo, então passa pelo guardrail de saída e pelo pseudonimizador antes de ser guardado (envenenamento de memória).
- **P08.**
    - Os registros ganham vetores bge-m3, marcados com o modelo que os gerou, e o recall ordena por cosseno.
    - Um fato novo com cosseno ≥ 0,92 em relação a um guardado **e com os mesmos identificadores** atualiza o guardado. Identificadores são códigos, tokens de pseudônimo e nomes depois do início da frase.
- **Degradação.** Se o embedder falha, a memória funciona como antes (palavras em comum), e os vetores são preenchidos no próximo recall.
- **O apagamento apaga também os vetores,** na mesma transação.

## 5. Números medidos
23 perguntas de sessões posteriores e 16 pares de consolidação:

| Métrica | Lexical (antes) | Semântica |
|---|---|---|
| hit@1 | 0,261 | 0,826 |
| hit@5 (o que vai ao prompt) | 0,609 | 1,0 |
| Duplicatas (paráfrase guardada duas vezes) | 1,0 | 0,125 |
| Fusões erradas (um fato perdido) | 0 | 0 |

**O limiar veio da margem medida.**

- Em 0,9, "S003 teve problemas de qualidade" se fundiu com "S003 teve atraso" (0,901).
- As paráfrases começam em 0,925.
- Um fato perdido custa mais que uma linha duplicada, então o limiar é 0,92.

## 6. Modos de falha
- **O store falha:** a resposta segue sem memória, e o trace diz `memory unavailable`. A memória é uma conveniência, não uma camada de segurança.
- **O embedder falha:** o recall volta às palavras em comum, e os vetores são preenchidos depois.
- **Contradições** ("prefere tabelas" e "prefere gráficos", 0,87): as duas ficam. Isso pede uma regra de substituição ou uma fusão por LLM; está em aberto.

## 7. Como fica na AWS
O AgentCore Memory, com as estratégias semântica, de preferências e de resumo, faz a extração e a consolidação como serviço gerenciado. O eval pontua qualquer `MemoryStore`, então a estratégia gerenciada pode ser medida nos mesmos casos.

## 8. Como contar
- **30 segundos:** "Eventos de curto prazo e registros de longo prazo, no formato do AgentCore Memory. O recall é por embeddings, e a consolidação atualiza quase-duplicatas. Medi o limiar antes: só o cosseno juntava dois fornecedores, então a regra também exige os mesmos identificadores."
- **2 minutos:**
    - os dois níveis;
    - o envenenamento de memória, e por que os registros extraídos passam pelo guardrail;
    - o eval;
    - os dois erros e os seus custos diferentes;
    - o apagamento cobre os vetores.
- **Aprofundada:**
    - a regra dos identificadores;
    - o preenchimento posterior e a marca de modelo nos vetores;
    - por que SQLite e não um banco vetorial nesta escala.

## 9. Perguntas prováveis
- **"Como você projeta a memória de um agente?"**
    - Separo eventos de conhecimento extraído.
    - Recupero por significado e consolido em vez de acrescentar.
    - Limito o que entra no prompt (top 5).
    - Trato a memória como entrada não confiável, e ponho todo artefato derivado no escopo do apagamento.
- **"O que é envenenamento de memória?"** Texto que é gravado na memória e repetido em sessões seguintes como contexto confiável. Aqui os registros passam pelo guardrail de saída, os turnos marcados não são guardados, e os registros são pseudonimizados.
- **"Por que não só uma janela de contexto longa?"** O custo e a latência crescem a cada turno, as sessões antigas se perdem, e o dado pessoal fica em todo prompt.

## 10. O que eu faria diferente em escala
- Um índice vetorial (ou o AgentCore Memory).
- Decaimento por tempo na ordenação.
- Regras de substituição para contradições.
- Limite por namespace, com resumo.
- Cache do embedding da pergunta dentro de uma requisição.
