# Recuperação: um agente especialista por A2A, busca híbrida e um reranker atrás do guardrail

<small>ADRs [0009](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0009-knowledge-base-and-a2a.md), [0023](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0023-hybrid-retrieval-rrf-and-reranker.md) · relatório [retrieval-compare.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-compare.md)</small>

## 1. O problema de negócio
Os analistas perguntam sobre procedimentos: prazo de devolução, homologação de fornecedor, regras de desconto. Essas respostas estão em documentos, não em tabelas. Três coisas podem dar errado:

- uma resposta errada aqui é uma decisão errada com um contrato por trás;
- os próprios documentos são superfície de ataque: uma página envenenada pode trazer instruções;
- os documentos têm dado pessoal (um contrato cita uma pessoa) que o modelo não tem motivo para ver.

## 2. Contexto técnico
- **O agente.** Um segundo agente, o especialista da base de conhecimento, responde a partir dos documentos. Ele é exposto ao orquestrador por **A2A**, como no lab.
- **O armazenamento.** O OpenSearch usa o mesmo mapeamento de índice de uma Bedrock Knowledge Base, com embeddings bge-m3: 1024 dimensões, multilíngue, o tamanho do Titan v2.
- **Antes da P09:** só k-NN, top 4.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Só k-NN (antes) | Simples | Embeddings borram códigos, números e nomes |
| BM25 + k-NN com pesos nas pontuações | Ajustável | Duas escalas; pesos para ajustar e manter |
| **BM25 + k-NN fundidos por RRF (k=60), na aplicação** (escolhida) | Sem pesos; o mesmo código contra OpenSearch, AOSS e os evals | Uma segunda consulta por pergunta (milissegundos) |
| Reranker cross-encoder | O ganho de qualidade padrão | torch e um modelo de 2 GB; os discos estavam 92% cheios |
| **Reranker como porta; localmente, um LLM listwise** (escolhida, desligada por padrão) | O rerank do Bedrock na AWS | Lento em CPU |

## 4. Decisão e porquê
- **A ingestão faz a triagem antes de indexar.**
    - O guardrail roda no texto bruto de cada seção. Uma seção bloqueada (credenciais, palavras proibidas) nunca é indexada, e uma seção com ataque é indexada, mas **marcada**.
    - Depois, todo tipo pessoal é **mascarado**, então o índice nunca guarda dado pessoal.
- **Busca.**
    - 20 candidatos de cada recuperador, fundidos por Reciprocal Rank Fusion: pontuação = Σ 1/(60 + posição).
    - Os 4 primeiros passam pela triagem de novo: trechos marcados vão para **quarentena**, segredos são retidos.
- **O reranker fica atrás do guardrail.**
    - Ele só vê texto triado e mascarado, em elementos `<passage>` que não consegue fechar.
    - A resposta dele é usada só como uma lista de índices.
    - Se ele falha ou demora, fica a ordem fundida, e o trace diz `degraded`.
- **Contenção.** O especialista tem uma única ferramenta, de leitura. Um documento envenenado muda palavras, nunca ações.

## 5. Números medidos
37 perguntas, 12 delas de termo exato (códigos, números, expressões fixas):

| Recuperador | hit@1 | MRR | vazamentos | p95 |
|---|---|---|---|---|
| k-NN | 0,969 | 0,984 | 0 | 7 ms |
| **Híbrido (padrão)** | 0,969 | 0,984 | 0 | 8 ms |
| Híbrido + rerank por LLM (qwen2.5:3b, CPU) | 0,938 | 0,938 | 0 | 117 s |

**Como ler a tabela.**

- O híbrido empata com o k-NN em 32 trechos limpos. Ele fica ligado por padrão pelo que os embeddings sabidamente perdem quando o corpus cresce.
- O reranker perdeu um caso: o código que ele deveria casar tinha sido mascarado pelo guardrail antes de ele ler o texto. É a troca de segurança, tornada visível.

## 6. Modos de falha
- **O índice não tem o campo de palavras** (criado antes da P09): a busca por palavras não acha nada, e a recuperação volta em silêncio para o k-NN até um `make ingest`.
- **O especialista cai:** o orquestrador responde sem documentos, e o trace diz isso.
- **O glossário envenenado:** vai para a quarentena. Ele também é uma falha conhecida no hit@1: a resposta certa estava num trecho envenenado, e retê-la é o correto.

## 7. Como fica na AWS
- Uma Bedrock Knowledge Base com Titan v2 sobre OpenSearch Serverless, por um adaptador `VectorStore` ainda a escrever.
- Modelos de rerank do Bedrock atrás da mesma porta `Reranker`.
- O especialista roda como AgentCore Runtime próprio, com o protocolo A2A.

## 8. Como contar
- **30 segundos:** "BM25 mais vetores, fundidos por RRF, com uma porta para reranker. Medi cada etapa: o híbrido empatou com o k-NN neste corpus, e o reranker por LLM perdeu um caso porque lê texto mascarado. Todo trecho é triado antes de qualquer modelo vê-lo, o reranker inclusive."
- **2 minutos:**
    - a triagem e o mascaramento na ingestão;
    - o RRF, e por que não pesos;
    - a comparação em três vias;
    - a quarentena;
    - o especialista só de leitura.
- **Aprofundada:**
    - a primeira rodada híbrida foi pior, porque o BM25 indexava só o corpo (paridade do que cada recuperador vê);
    - as duas visões da recuperação (ordem bruta e entregue);
    - a fronteira A2A.

## 9. Perguntas prováveis
- **"O documento certo existe e a resposta está errada. Como você depura?"** Separo por etapa e olho cada uma:
    - a ordem bruta (hit@k): problema de embedding ou de chunking?
    - o que foi entregue depois da triagem: quarentena?
    - a geração: a resposta se apoia no texto entregue?

    A suíte reporta as duas primeiras separadas.
- **"Por que um agente separado e não uma ferramenta?"** É uma fronteira de confiança. Documentos são entrada não confiável, e o especialista que os lê não tem ferramentas de negócio.
- **"Por que RRF?"** BM25 e cosseno vivem em escalas diferentes. O RRF usa só as posições: sem pesos para ajustar, e robusto.
- **"Você usaria rerank em produção?"** Sim, com um cross-encoder ou um modelo de rerank do Bedrock: dezenas de milissegundos, não dois minutos num LLM em CPU.

## 10. O que eu faria diferente em escala
- Filtros de metadado (tipo de documento, data de vigência).
- Chunking por seção semântica, com sobreposição.
- Ingestão incremental com lápides.
- Um reranker cross-encoder.
- Índices por cliente.
- Verificação de fundamentação da resposta (citações para ids de trecho).
