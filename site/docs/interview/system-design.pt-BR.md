# System design em 45 minutos, no quadro branco

O projeto contado do jeito que uma rodada de system design acontece: requisitos primeiro, depois o menor projeto que funciona, depois as partes difíceis, cada uma respondida com algo construído e medido. Os tempos são um orçamento, não um roteiro.

## 0–5 min: esclarecer o problema

Pergunte antes de desenhar:

- **Quem pergunta:** analistas e supervisores de uma equipe de supply chain, sobre estoque, pedidos, fornecedores, qualidade e procedimentos.
- **Quais dados:**
    - tabelas de negócio: dado pessoal nos pedidos (CPF do cliente, CNH do motorista, placas, telefones);
    - documentos da empresa: procedimentos, contratos;
    - texto em português.
- **Quais ações:** leituras, mais uma escrita, a reposição, que custa dinheiro de verdade.
- **Restrições:** LGPD (necessidade, segurança, eliminação a pedido), uma nuvem-alvo (AWS AgentCore), nenhuma verba para conta de nuvem durante o desenvolvimento.
- **Escala:** dezenas de pessoas, centenas de perguntas por dia. Latência importa menos que acerto e privacidade.

Diga a fronteira em voz alta: "O menor sistema é um agente com ferramentas de leitura. Só acrescento um segundo agente onde uma fronteira de confiança pede, e uma escrita só atrás de uma pessoa."

## 5–15 min: o desenho central

```
navegador ─ BFF (cookie de sessão, guarda os segredos dos clientes)
              │  POST /api/chat/stream  (SSE)
              ▼
          agente orquestrador ── guardrail de entrada ── pseudonimizador ── recall da memória
              │  token de quem pergunta       │ alias de modelo pela classificação dos dados
              ├── gateway MCP de ferramentas (escopo por ferramenta, resolve pseudônimos na borda)
              ├── especialista da base por A2A (recuperação híbrida, só leitura, quarentena)
              └── gateway de modelos (LiteLLM) → modelo local ou hospedado
          guardrail de saída ── re-pseudonimizar ── resposta final
```

A narração:

- O laço do agente é do orquestrador: um modelo com ferramentas, e um orçamento por pergunta.
- As ferramentas ficam atrás de um gateway, então a autorização mora num lugar só.
- Os documentos são lidos por um agente separado, só de leitura, porque são entrada não confiável.
- O modelo é um alias atrás de um gateway.

Detalhes: [Arquitetura](../architecture.md), [Como funciona](../how-it-works.md).

## 15–30 min: as partes difíceis (quem entrevista escolhe; tenha todas prontas)

| Se perguntarem sobre… | Diga | Prova |
|---|---|---|
| Privacidade | Pseudônimos por ator. O modelo nunca vê um CPF. O apagamento remove um vínculo. | [Privacidade](../decisions/privacy.md) |
| Injeção de prompt | Heurística, depois um juiz por modelo em cascata; quarentena para documentos; a rede sem rota de saída; escritas exigem uma pessoa. | [Guardrails](../decisions/guardrails.md), [Plataforma](../decisions/platform.md) |
| O agente sair do controle | O token de quem pergunta, um escopo por ferramenta, aprovação humana das escritas, orçamento por pergunta. | [Ferramentas e identidade](../decisions/tools-and-identity.md), [Confiabilidade](../decisions/reliability.md) |
| Qualidade do RAG | BM25 + k-NN híbrido com RRF, medido por etapa; o reranker atrás do guardrail. | [Recuperação](../decisions/retrieval.md) |
| Memória | O formato do AgentCore Memory; recall semântico; consolidação com a proteção de identificadores. | [Memória](../decisions/memory.md) |
| Custo | Orçamento por pergunta, roteamento pelos dados, custo por persona a partir do gateway. | [Modelos](../decisions/models.md), [Caso de negócio](business-case.md) |
| Confiabilidade | Uma camada de retentativa com jitter, disjuntores, modelo reserva local, escritas idempotentes. | [Confiabilidade](../decisions/reliability.md) |

## 30–40 min: como saber que funciona, e como operar

- **Evals.** Seis suítes sobre o código de produção, com portões que falham em qualquer caso *novo* que falhe. Cite dois números:
    - o recall do guardrail foi de 0,61 a 0,95 com a cascata;
    - o hit@1 da memória foi de 0,26 a 0,83.

    Veja [os números](numbers.md).
- **Observabilidade:**
    - OpenTelemetry para o Langfuse, com o conteúdo desligado por padrão;
    - progresso em streaming por SSE, com a resposta só depois do guardrail de saída.
- **A ida para a AWS:**
    - o modelo e o Bedrock Guardrails como adaptadores;
    - Terraform construído a partir dos mesmos arquivos de política;
    - a política de rede conferida como código.

## 40–45 min: trade-offs e o que mudaria

- **O modelo local pequeno é lento:** 18 s no p50, mais de 5 minutos no p95 em CPU. Um modelo hospedado resolve a latência, e o roteamento mantém as conversas confidenciais locais.
- **O juiz do guardrail custa cerca de 3,6 s por texto em CPU.** Um classificador treinado como camada intermediária reduziria isso.
- **Em escala:**
    - um índice vetorial para a memória;
    - um reranker cross-encoder;
    - estado do disjuntor compartilhado;
    - chaves virtuais com orçamento;
    - traces com amostragem de cauda;
    - o AgentCore Memory e uma Bedrock Knowledge Base pelos dois adaptadores que faltam.

## Erros que esta estrutura evita

- Desenhar caixas antes de perguntar quais dados são pessoais.
- Acrescentar agentes porque soa agêntico. Aqui são dois, e cada um se justifica por uma fronteira de confiança.
- Dizer "colocaríamos guardrails" sem dizer quais, a que custo, medidos como.
- Esquecer as escritas. A falha interessante de um agente é uma ação, não uma frase.
