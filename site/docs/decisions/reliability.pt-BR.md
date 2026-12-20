# Confiabilidade e controle de custo: orçamento por pergunta, retentativas com disjuntor, ferramentas idempotentes

<small>ADRs [0017](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0017-request-budget.md), [0019](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0019-async-execution-and-idempotency.md), [0020](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0020-resilience-retry-breaker-fallback.md), [0028](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0028-task-claims-and-fencing.md)</small>

## 1. O problema de negócio
Um laço de agente não tem fim natural:

- um modelo confuso pode chamar ferramentas para sempre;
- uma pergunta pode queimar um dia de tokens;
- uma retentativa depois de um timeout pode fazer o mesmo pedido de reposição duas vezes;
- quando o provedor do modelo cai, todas as perguntas falham juntas.

É o OWASP LLM10 (consumo sem limite), mais falhas comuns de sistema distribuído.

## 2. Contexto técnico
O laço do agente é o event loop do Strands. As chamadas de ferramenta vão por MCP ao gateway, e as chamadas de modelo vão ao Ollama, a uma API hospedada ou ao proxy LiteLLM.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Timeout na requisição HTTP | Trivial | Não para um laço de chamadas baratas; nenhum teto de tokens |
| **Orçamento por pergunta: chamadas de ferramenta, tokens, tempo** (escolhida) | Um teto que não depende do comportamento do modelo | Os limites são decisões de produto a ajustar |
| Retentativas em todo lugar (padrão dos SDKs) | De graça | As camadas se multiplicam: botocore × Strands × aplicação |
| **Uma única camada de retentativa com jitter, um disjuntor por dependência e um modelo reserva local** (escolhida) | Uma oscilação custa segundos; uma queda é detectada uma vez a cada 30 s | Estado do disjuntor por processo |
| **Chave de idempotência por pergunta para escritas** (escolhida) | Repetir cria uma reposição pendente | Um armazenamento de chaves com TTL |

## 4. Decisão e porquê
- **O orçamento** é aplicado por hooks dentro do laço do agente (`BudgetHooks`), no laço inteiro:
    - no máximo 8 chamadas de ferramenta, 12.000 tokens e 300 s por pergunta (padrões, ajustáveis no ambiente);
    - passado um limite, a próxima chamada de ferramenta é cancelada, e a resposta diz que a pergunta foi interrompida e deve ser estreitada;
    - os padrões ficam bem acima dos casos legítimos dos evals (cerca de 1.300 tokens de entrada por chamada, no máximo duas chamadas de ferramenta).
- **Resiliência.**
    - O `ResilientModel` repete só erros **transitórios**: timeouts, 429, 5xx, `ModelThrottledException`. Um 4xx nunca é repetido.
    - O backoff é exponencial com jitter total.
    - Há um disjuntor por dependência, que abre depois de 5 falhas, por 30 s.
    - O modelo reserva é sempre **local**, então um fallback nunca manda dado para um lugar menos confiável.
    - As retentativas próprias dos SDKs ficam desligadas (`retry_strategy=None`, `total_max_attempts=1` no botocore).
- **Idempotência.**
    - Cada pergunta ganha uma chave, enviada em toda chamada de ferramenta.
    - O gateway guarda chave + ferramenta + argumentos → resultado por 7 dias, então uma escrita repetida devolve o primeiro resultado.
    - Com isso, a execução assíncrona por fila e worker não exige mudança no agente.
- **Um dono por sessão (ADR 0028).** Um worker toma a sessão (um prazo de 120 s, renovado enquanto trabalha), e cada resultado que ele grava é cercado pelo token do claim, que sobe a cada novo dono. Um worker que trava e acorda tarde não grava nada. Medido: 1000 rodadas de 8 workers, 0 com dois donos; 200 gravações atrasadas, 0 aceitas.

## 5. Números medidos
| O quê | Valor |
|---|---|
| Casos legítimos dos evals | ≤ 2 chamadas de ferramenta, ~1.300 tokens de entrada por chamada de modelo |
| Primeiro padrão de tempo (180 s) | cortou um caso legítimo em CPU; subiu para 300 s |
| Testes de falha | o modelo principal cai no meio do laço e o reserva termina; o gateway responde 503 e depois funciona; um 401 nunca é repetido |
| Agente p50 / p95, qwen2.5:3b em CPU | 17,8 s / 329 s |

## 6. Modos de falha
- **Retentativas numa requisição que vai falhar de qualquer jeito** somam latência. O relógio do orçamento ainda a encerra em 300 s.
- **O estado do disjuntor é por processo.** Cada réplica descobre a queda sozinha.
- **Reuso de chave:** um cliente que reusa a mesma chave para outra pergunta com os mesmos argumentos em 7 dias recebe o primeiro resultado. As chaves são geradas por pergunta, então isso não acontece na prática.

## 7. Como fica na AWS
- Os mesmos hooks rodam dentro do AgentCore Runtime.
- O Bedrock acrescenta cotas por conta, e o gateway de modelos acrescenta orçamento por chave: três camadas (requisição, chave, conta) com papéis diferentes.
- O armazenamento de idempotência vira DynamoDB com TTL.

## 8. Como contar
- **30 segundos:** "Cada pergunta tem um orçamento de chamadas de ferramenta, tokens e segundos, aplicado dentro do laço do agente. Uma única camada de retentativa com jitter, um disjuntor por dependência e um modelo reserva local. As escritas levam uma chave de idempotência, então uma retentativa nunca pede duas vezes."
- **2 minutos:**
    - o OWASP LLM10;
    - por que os limites ficam no laço, não no HTTP;
    - erro transitório e erro permanente;
    - retentativa e disjuntor;
    - por que há uma camada só;
    - a idempotência como pré-condição para repetir escritas e para a execução assíncrona.
- **Aprofundada:**
    - o orçamento cortou um caso legítimo em 180 s (limites são decisões de produto);
    - o fallback respeita a classificação dos dados;
    - o TTL das chaves.

## 9. Perguntas prováveis
- **"Como impedir um agente de entrar em laço?"** Com um orçamento rígido no laço (chamadas, tokens, tempo), uma mensagem de parada clara e evals que acompanham a média de chamadas de ferramenta.
- **"Retentativa e circuit breaker: qual a diferença?"** A retentativa trata uma oscilação; o disjuntor trata uma queda. Sem disjuntor, as retentativas multiplicam a carga num serviço que já caiu.
- **"Como tornar seguro repetir uma chamada de ferramenta?"** Com uma chave de idempotência por operação lógica, guardada com o resultado, para a escrita acontecer uma vez só.

## 10. O que eu faria diferente em escala
- Estado do disjuntor compartilhado (Redis).
- Concorrência adaptativa.
- Orçamento por cliente.
- Jobs assíncronos com stream de status para perguntas longas.
- Alertas de custo por persona a partir do log de uso do gateway.
