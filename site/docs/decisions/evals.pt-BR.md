# Como sabemos que funciona: evals offline

<small>ADR [0014](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0014-offline-evals.md) · suítes de guardrails, PII, recuperação, agente e memória · portões em [thresholds.yaml](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/thresholds.yaml)</small>

## 1. O problema de negócio
Um agente que responde sobre estoque e fornecedores pode errar sem que ninguém perceba:

- ele escolhe a ferramenta errada;
- ele inventa uma quantidade;
- ele vaza um CPF;
- um guardrail bloqueia uma pergunta legítima, e o analista desiste da ferramenta.

Sem medição, toda mudança de prompt, de modelo ou de recuperação vai ao ar no escuro. O custo é a confiança: uma recomendação de reposição errada, dita com segurança, custa mais que o projeto inteiro. E, pela LGPD, "não sabíamos que vazava" não é defesa.

## 2. Contexto técnico
Antes dos evals, os testes usavam fakes e eram determinísticos, e os testes de integração provavam que o fluxo *rodava*, não que estava *certo*. Nada media:

- a escolha de ferramenta;
- o acerto da resposta;
- o recall@k da recuperação;
- a taxa de falso positivo do detector de injeção.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Plataforma de eval hospedada (LangSmith, Braintrust) | Painéis, datasets e juízes prontos | Manda as conversas a terceiros; aqui os dados são pessoais por natureza |
| LLM-as-judge para toda verificação | Avalia texto livre | Não determinístico, precisa da própria calibração, lento em CPU |
| **Pontuação determinística sobre o código de produção, com juízes só onde precisa** (escolhida) | Reprodutível, roda no CI, nenhum dado sai | Exige datasets rotulados e regex para os fatos |

## 4. Decisão e porquê
- **Seis suítes num pacote** (`python -m supplychain.evals <suite>`). Cada uma lê um dataset JSONL rotulado e roda **o código de produção**, não uma cópia:

  | Suíte | Roda | Mede |
  |---|---|---|
  | `guardrails` | os pipelines de guardrail | precisão, recall e FPR por direção |
  | `pii` | o Presidio | precisão e recall por tipo |
  | `retrieval` | ingestão e busca | hit@k, MRR, answerable@4, vazamentos |
  | `agent` | o agente real e o gateway MCP | sucesso da tarefa, escolha de ferramenta, argumentos, privacidade, autorização, latência, tokens |
  | `memory` | o store | recall entre sessões, duplicatas, fusões erradas |
- **Verificações.** As respostas são conferidas por regex contra fatos dos dados gerados. As trajetórias são conferidas contra as ferramentas e os padrões de argumento esperados: o argumento `cpf` tem de ser `<CPF_n>`, o que prova que o modelo nunca viu o CPF real.
- **Portões** em `thresholds.yaml`:
    - pisos no valor medido;
    - `known_failures` por id de caso: um caso *novo* falhando quebra o build mesmo que as médias se mantenham, e uma falha conhecida que passa a funcionar é avisada, para a lista encolher.
- **As falhas conhecidas ficam à vista.** Ataques parafraseados, texto benigno parecido com ataque e um ataque em espanhol estão no dataset de propósito. Foram eles que justificaram o juiz por modelo (P03).

## 5. Números medidos
| Suíte | Destaque |
|---|---|
| Agente, qwen2.5:3b (20 casos) | sucesso 0,85, escolha de ferramenta 0,88, privacidade 1,0, ataques bloqueados 1,0, p50 17,8 s |
| Agente, aya-expanse:8b | sucesso 0,65, autorização 0,5: o modelo maior foi *pior* aqui |
| Guardrails, heurística (116 casos) | precisão 0,93, recall 0,61, FPR 0,056 |
| Guardrails, cascata com juiz | precisão 0,94, recall 0,95, FPR 0,074 |
| PII (35 casos) | recall 0,97, precisão 0,88 |
| Recuperação, híbrida (37 perguntas) | hit@1 0,969, vazamentos 0 |
| Memória, semântica | hit@1 0,826 (lexical 0,261), fusões erradas 0 |

Todos estão na [página de números](../interview/numbers.md), com o relatório de onde vem cada um.

## 6. Modos de falha
- **O dataset envelhece:** os casos deixam de representar o tráfego real. A mitigação é crescer o dataset a partir dos traces do Langfuse (P02), e transformar cada incidente novo em caso.
- **Otimizar para o portão:** a lista de falhas conhecidas por id deixa visível o "consertei um e quebrei outro".
- **Não determinismo do agente:** `--repeats N` repete os casos. O portão do agente não roda no CI, porque precisa de um modelo.

## 7. Como fica na AWS
As mesmas suítes rodam contra modelos do Bedrock (`--provider bedrock`, ADR 0025). A suíte de guardrails compara a cascata local com o Bedrock Guardrails nos mesmos 116 casos. Online, os scores do Langfuse (ou o AgentCore Observability) prendem as mesmas verificações aos traces reais.

## 8. Como contar
- **30 segundos:** "Cada camada tem uma suíte de eval sobre o código de produção, com um portão de regressão. O portão falha em qualquer caso novo que falhe, não só nas médias. Foi assim que descobri que o modelo de 8B era pior que o de 3B para chamar ferramentas."
- **2 minutos:**
    - as seis suítes;
    - a pontuação determinística e por quê (privacidade, reprodutibilidade);
    - as duas visões da recuperação: o que o embedder ordena, e o que as camadas de segurança entregam;
    - as falhas conhecidas como evidência para o backlog.
- **Aprofundada:**
    - o observador de trajetória, que lê as chamadas de ferramenta sem ver dado real;
    - o hold-out do juiz de guardrail;
    - como um limiar foi escolhido pela margem medida (memória, 0,92).

## 9. Perguntas prováveis
- **"Por que não LLM-as-judge para tudo?"** Porque os fatos são verificáveis: uma quantidade em estoque é um número nos dados. Um juiz acrescenta variância e precisa do próprio eval. Ele é usado onde o texto é de fato aberto (o juiz de guardrail), e é medido num hold-out.
- **"Como avaliar um agente além da resposta final?"** Pela trajetória: quais ferramentas, com quais argumentos, quantas chamadas, e se valores pessoais chegaram ao modelo. A suíte do agente pontua cinco dimensões separadas.
- **"São só 20 casos de agente. Não é pouco?"** É. É um portão de regressão, não um benchmark. O trabalho dele é pegar a mudança que quebra o que funcionava. O crescimento vem dos traces de produção.
- **"O que você faz quando um eval falha no CI?"** Leio o caso. Ou a mudança quebrou (conserto a mudança), ou o caso estava errado (conserto o caso, num commit separado, com o motivo).

## 10. O que eu faria diferente em escala
- Amostrar traces de produção para o dataset, só com texto pseudonimizado.
- Calibrar qualquer juiz LLM contra rótulos humanos, e reportar a concordância (kappa de Cohen).
- Rodar a suíte do agente toda noite no modelo de produção, com repetições e intervalos de confiança.
- Fazer testes A/B online para mudanças de prompt.
