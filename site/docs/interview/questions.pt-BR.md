# Banco de perguntas por cargo

As perguntas que guias de entrevista e vagas de 2026 mais repetem (a pesquisa e as fontes estão no repositório: [docs/research](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/research/2026-12-cargos-ia.md)), respondidas com este projeto. Cada resposta é um começo de cerca de um minuto; a página indicada tem a profundidade.

## AI Engineer: construir e provar que funciona

**1. Como você sabe que o seu agente funciona?**

- Seis suítes de eval sobre o código de produção, com verificação determinística onde os fatos são verificáveis, e portões que falham em qualquer caso novo que falhe.
- No agente, pontuo cinco coisas separadas: sucesso da tarefa, escolha de ferramenta, argumentos, privacidade e autorização.

→ [Evals](../decisions/evals.md)

**2. Como avaliar um agente além da resposta final?**

- A trajetória: quais ferramentas, com quais argumentos, quantas chamadas.
- Se valores pessoais chegaram ao modelo: o argumento `cpf` tem de ser um token `<CPF_n>`.
- Mais latência e tokens.

→ [Evals](../decisions/evals.md)

**3. Uma resposta de RAG está errada, mas o documento certo existe. Como depurar?**

- Separe por etapa:
    - a ordem bruta (hit@k): embedding ou chunking?
    - o conjunto entregue depois da triagem: quarentena?
    - a geração: a resposta está fundamentada?
- A minha suíte reporta as duas primeiras separadas.
- A minha primeira rodada híbrida foi pior que o k-NN porque o BM25 indexava só o corpo.

→ [Recuperação](../decisions/retrieval.md)

**4. Busca híbrida: como fundir BM25 e vetores?**

- Reciprocal Rank Fusion com k=60, sobre as posições, então não há escalas de pontuação para conciliar nem pesos para ajustar.
- 20 candidatos por recuperador.

→ [Recuperação](../decisions/retrieval.md)

**5. Como impedir a injeção de prompt?**

- Em camadas:
    - heurística normalizada, depois um juiz por modelo em cascata (recall 0,61 → 0,95);
    - documentos triados e em quarentena;
    - um especialista só de leitura;
    - o token de quem pergunta;
    - uma pessoa aprova as escritas;
    - nenhuma rota de saída na rede.
- Nenhuma camada isolada é confiável.

→ [Guardrails](../decisions/guardrails.md)

**6. LLM-as-judge: quais são os modos de falha?**

- É não determinístico, é lento, e pode ser atacado pelo texto que lê.
- O meu responde num JSON schema fechado, lê o texto emoldurado como dado, fica atrás de uma heurística que ele não consegue anular e é medido num hold-out.

→ [Guardrails](../decisions/guardrails.md)

**7. Como projetar a memória de um agente?**

- Eventos de curto prazo e registros extraídos de longo prazo.
- Recall por significado, e consolidação de quase-duplicatas com um limiar medido mais a proteção de identificadores.
- Os registros passam pelo guardrail (envenenamento de memória), e o apagamento cobre os vetores.

→ [Memória](../decisions/memory.md)

**8. Como impedir um agente de entrar em laço ou queimar tokens?**

- Um orçamento por pergunta, aplicado no laço: 8 chamadas de ferramenta, 12.000 tokens, 300 s.
- Mais uma mensagem de parada clara, e evals que acompanham a média de chamadas.

→ [Confiabilidade](../decisions/reliability.md)

**9. Como tornar seguro repetir chamadas de ferramenta?**

- Uma chave de idempotência por pergunta, guardada com o resultado por 7 dias.
- Uma única camada de retentativa, com jitter, só para erros transitórios.

→ [Confiabilidade](../decisions/reliability.md)

**10. O que você rastreia e monitora?**

- Spans OpenTelemetry: chamadas de modelo com tokens, chamadas de ferramenta, etapas de guardrail.
- Custo por persona, paradas por orçamento, taxas de bloqueio.
- O conteúdo fica desligado por padrão.

→ [Observabilidade](../decisions/observability.md)

**11. Por que não fazer streaming de tokens para o usuário?**

- Porque a resposta precisa passar antes pelo guardrail de saída.
- Faço streaming do trabalho (etapas e nomes de ferramenta) e mando a resposta no fim.

→ [Observabilidade](../decisions/observability.md)

**12. Como você escolhe um modelo?**

- Pelo meu eval.
- O modelo de 3B venceu o de 8B em chamada de ferramenta (sucesso 0,85 contra 0,65).

→ [Modelos](../decisions/models.md)

## AI Architect: decidir e governar

**13. Projete um sistema agêntico para um domínio regulado.**
Siga o [roteiro de 45 minutos](system-design.md):

- os dados primeiro;
- o menor sistema;
- um agente só por fronteira de confiança;
- as escritas atrás de uma pessoa;
- evals e portões.

**14. Onde mora a governança no seu projeto?**

- Em código e em dados, não em documentos:
    - um arquivo de política de guardrail usado pelo pipeline local e pelo Bedrock Guardrail;
    - um arquivo de classificação de dados que decide o roteamento;
    - uma política de rede conferida no CI;
    - eventos de auditoria para revelar, apagar e aprovar.

→ [Plataforma](../decisions/platform.md)

**15. Como tratar a LGPD (ou o GDPR) com LLMs?**

- Minimizar: as ferramentas devolvem views sem campos pessoais.
- Pseudonimizar: tokens por ator.
- Manter o confidencial local: o roteamento.
- Apagar: um vínculo, e com ele a memória e os vetores.
- Revelar só por uma pessoa, com auditoria.

→ [Privacidade](../decisions/privacy.md)

**16. MCP e A2A: por que usar?**

- O MCP separa as ferramentas do agente e dá um lugar único para a autorização. É também o que o AgentCore Gateway fala.
- O A2A põe o especialista de documentos atrás de uma fronteira de protocolo, que coincide com a fronteira de confiança dele.

→ [Ferramentas](../decisions/tools-and-identity.md), [Recuperação](../decisions/retrieval.md)

**17. Como levar isso para a AWS sem reescrever?**

- Portas em toda fronteira.
- O modelo e o Bedrock Guardrails são adaptadores, já escritos e testados com stubs.
- Rede, identidade e guardrail são Terraform construído a partir dos mesmos arquivos de política.
- Faltam dois adaptadores.

→ [Plataforma](../decisions/platform.md)

**18. Como modelar o custo de uma decisão de arquitetura?**

- Por pergunta: os tetos do orçamento, mais o custo por persona vindo do log de uso do gateway.
- Por decisão: por exemplo, o juiz custa cerca de 3,6 s por texto em CPU, o reranker cerca de 2 minutos, e os endpoints cerca de US$ 100 por mês.
- Depois, comparar cada custo com o ganho medido.

→ [Caso de negócio](business-case.md)

**19. Construir ou comprar guardrails?**

- Ser dono da porta, e comprar ou construir o adaptador.
- O Bedrock Guardrails entra na mesma porta que a minha cascata, então os dois podem ser medidos nos mesmos 116 casos.

→ [Guardrails](../decisions/guardrails.md)

**20. O que você faria diferente em escala?**

- Cada página de decisão termina com isso. A lista curta:
    - um índice vetorial para a memória, um reranker cross-encoder;
    - chaves virtuais com orçamento, traces com amostragem de cauda;
    - estado do disjuntor compartilhado;
    - uma conta por ambiente, com SCPs contra internet gateways.

## Perguntas difíceis para ensaiar

- "O dataset do agente tem 20 casos. Isso tem significado?" Como portão de regressão, sim; como benchmark, não. Diga isso antes que perguntem.
- "O guardrail heurístico não é teatro de segurança?" O recall dele sozinho é 0,61. Ele é a primeira camada barata, que bloqueia as famílias conhecidas sem chamar modelo. O papel dele na cascata é o custo, não a cobertura.
- "O que quebra primeiro em produção?" A latência em CPU, e a FPR do guardrail no tráfego real: as duas são medidas, e as duas têm plano.
