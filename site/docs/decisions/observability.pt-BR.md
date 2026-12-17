# Observabilidade e latência percebida: OpenTelemetry para o Langfuse, o trabalho em streaming por SSE

<small>ADRs [0016](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0016-observability-otel-langfuse.md), [0022](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0022-streaming-sse-progress-not-tokens.md)</small>

!!! tip "Veja na tela"
    [Observabilidade com o Langfuse](../observability.md) percorre traces reais, parte por parte, com capturas anotadas.

## 1. O problema de negócio
- **Ver.** Quando uma resposta é lenta, errada ou cara, alguém precisa descobrir por quê. Sem traces, "o agente está lento" é um palpite.
- **Esperar.** Uma pessoa olhando um spinner por 60 segundos acha que quebrou e pergunta de novo, o que dobra o custo.
- **Privacidade.** A telemetria é mais uma cópia da conversa, e pela LGPD também é tratamento.

## 2. Contexto técnico
- **O trace de segurança** volta com cada resposta (dado de produto): o que cada etapa do guardrail fez, e o que a memória lembrou. Ele nunca foi ferramenta de desempenho.
- **A resposta** voltava como um único JSON, depois do guardrail de saída.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Tracing pelo SDK do fornecedor (SDK do Langfuse) | Interface rica | Prende o código a um fornecedor |
| **Spans OpenTelemetry com atributos GenAI, exportados por OTLP ao Langfuse** (escolhida) | Neutro; os mesmos spans chegam ao AgentCore Observability | Dois sistemas: o trace de segurança e a telemetria |
| Streaming de tokens para o navegador | A primeira palavra mais rápida | **A resposta apareceria antes de o guardrail de saída rodar** |
| **Streaming do *trabalho* (etapas, nomes de ferramenta), e a resposta só depois do guardrail** (escolhida) | A pessoa vê o progresso; a garantia de segurança não muda | A primeira palavra não fica mais rápida |

## 4. Decisão e porquê
- **Tracing.**
    - OTLP para o Langfuse, rodando localmente. O Strands emite spans GenAI (chamadas de modelo com tokens, chamadas de ferramenta), e o gateway e o especialista acrescentam os seus.
    - `TRACE_CONTENT=off` mantém o texto das mensagens fora dos spans por padrão; `pseudonymized` deixa entrar texto pseudonimizado.
    - Os evals podem prender as suas verificações como scores do Langfuse (`--trace`).
- **Streaming.**
    - `POST /api/chat/stream` devolve Server-Sent Events de quatro tipos: `status` (checking_input, thinking, checking_answer), `tool_call` (só o nome), `trace` e `final`.
    - **O texto da resposta só existe no `final`, depois do guardrail de saída.**
    - O BFF repassa uma lista fechada de campos por tipo de evento.
    - O painel usa `fetch` com um leitor de stream, não `EventSource`, porque o EventSource só faz GET e o prompt não pode ir numa URL.
    - Uma desconexão libera a vaga da sessão.

## 5. Números medidos
| O quê | Valor |
|---|---|
| Primeira rodada com trace | achou o caso p95 na hora: uma pergunta de listagem mandou 3.872 tokens de saída de ferramenta para a segunda chamada de modelo, 250 s em CPU (a origem do orçamento por pergunta) |
| Rodada real com streaming | `inventory___get_item` apareceu em ~70 s; a resposta final em 97 s |
| Custo do juiz de guardrail visível nos traces | ~3,6 s por texto verificado em CPU |

## 6. Modos de falha
- **A exportação para o Langfuse cai:** os spans se perdem, e as requisições não são afetadas.
- **O navegador desconecta no meio do stream:** o BFF libera a vaga, e o orquestrador termina a execução. O custo dela continua limitado pelo orçamento.
- **Os serviços do compose não exportam:** a rede privada não tem rota para o host (ADR 0010). Um coletor OTLP dentro dela é a solução.

## 7. Como fica na AWS
- AgentCore Observability: os mesmos spans vão para o CloudWatch pelo coletor ADOT. Nenhuma mudança de código.
- O contrato de streaming já coincide com o AgentCore Runtime: um gerador vira um `text/event-stream`.

## 8. Como contar
- **30 segundos:** "Spans OpenTelemetry para o Langfuse, neutros de fornecedor, com o texto das mensagens desligado por padrão. Faço streaming do trabalho do agente (etapas e nomes de ferramenta), não dos tokens: a resposta só aparece depois do guardrail de saída, então o streaming nunca mostra texto não verificado."
- **2 minutos:**
    - os dois sistemas (o trace de segurança para o usuário, a telemetria para quem opera);
    - o que um trace mostra;
    - por que não streaming de tokens;
    - os tipos de evento;
    - POST com leitor de stream;
    - o tratamento da desconexão.
- **Aprofundada:**
    - o vazamento de vaga achado na revisão (um cliente que desconecta antes de o stream começar), corrigido com uma resposta que libera a vaga;
    - a lista fechada de campos por tipo de evento.

## 9. Perguntas prováveis
- **"Streaming de tokens não dá uma experiência melhor?"** Dá uma primeira palavra mais rápida, e mostra texto antes de ele ser verificado. Aqui uma frase errada ou vazada é pior que esperar. Com um modelo hospedado rápido, a espera é curta de qualquer jeito.
- **"O que você monitora em produção num agente?"**
    - latência p50 e p95 por etapa;
    - tokens e custo por requisição e por persona;
    - contagem e erros de chamadas de ferramenta;
    - taxas de bloqueio e falsos positivos dos guardrails;
    - paradas por orçamento;
    - aberturas de disjuntor;
    - scores de eval em traces amostrados.
- **"A telemetria não é um risco de privacidade?"** É. O conteúdo fica desligado por padrão, e quando ligado o texto vai pseudonimizado.

## 10. O que eu faria diferente em escala
- Um coletor OTLP com amostragem de cauda (guardar os erros e os traces lentos).
- SLOs por etapa.
- Scores de eval online em traces amostrados.
- Alertas de parada por orçamento e de FPR do guardrail.
- Streaming de tokens só para classes de conteúdo que passam por um guardrail incremental.
