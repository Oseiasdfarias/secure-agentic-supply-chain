# Glossário

| Termo | O que significa aqui |
|---|---|
| **A2A** | Protocolo Agent-to-Agent. O orquestrador chama o especialista da base de conhecimento por ele, como o AgentCore Runtime suporta. |
| **Ator** | O cliente OAuth que pergunta (uma persona). Os tokens de pseudônimo e a memória têm escopo nele. |
| **AgentCore** | A plataforma gerenciada de agentes da AWS: Runtime (hospeda agentes), Gateway (ferramentas por MCP), Memory, Identity, Observability. |
| **Alias (de modelo)** | Um nome como `local-small` que o gateway mapeia para um modelo de provedor. O código pede aliases, nunca provedores. |
| **answerable@4** | Métrica de recuperação: a fração de perguntas cuja resposta está nos 4 trechos entregues de fato ao modelo, depois da triagem de segurança. |
| **BFF** | Backend for frontend. Guarda segredos e sessões, para o navegador não guardar nenhum dos dois. |
| **BM25** | A função clássica de ordenação por palavras (frequência do termo, frequência inversa nos documentos, normalização pelo tamanho). |
| **Disjuntor (circuit breaker)** | Para de chamar uma dependência depois de falhas repetidas, por um tempo de espera, para não martelar um serviço caído. |
| **Orçamento (por requisição)** | Um teto por pergunta de chamadas de ferramenta, tokens e segundos, aplicado dentro do laço do agente. |
| **Cascata** | Verificações baratas primeiro, e um modelo caro só no que elas deixam sem decisão. |
| **Consolidação** | Atualizar um registro de memória guardado com um fato novo que diz a mesma coisa, em vez de acrescentar uma cópia. |
| **Apagamento** | Remover o vínculo token ↔ valor no cofre (e a memória que o cita), a pedido do titular (art. 18 da LGPD). |
| **FPR** | Taxa de falso positivo: texto legítimo bloqueado por um guardrail. |
| **Guardrail** | Uma verificação do texto que entra no modelo ou sai dele: palavras proibidas, ataque de prompt, credenciais, regex, conteúdo nocivo. |
| **hit@k / MRR** | Métricas de recuperação: o item certo está entre os k primeiros; a média de 1/posição do item certo. |
| **Chave de idempotência** | Uma chave por operação lógica, guardada com o resultado, para uma retentativa não repetir uma escrita. |
| **Juiz** | Um modelo que classifica um texto (ataque sim/não, categoria nociva) num schema fechado. |
| **Falha conhecida** | Uma lacuna medida, listada por id de caso nos limiares dos evals. O portão a tolera e falha em qualquer outra. |
| **LGPD** | A Lei Geral de Proteção de Dados (Lei 13.709/2018), próxima do GDPR. |
| **MCP** | Model Context Protocol, como os agentes descobrem e chamam ferramentas. O AgentCore Gateway fala esse protocolo. |
| **Envenenamento de memória** | Texto malicioso gravado na memória e repetido depois como contexto confiável. |
| **OTLP / OpenTelemetry** | O padrão neutro de fornecedor para traces, aqui exportados para o Langfuse (localmente) ou para o AgentCore Observability. |
| **Porta / adaptador** | Clean Architecture: uma interface de que o caso de uso depende, e a sua implementação para uma tecnologia. |
| **Pseudônimo (token)** | `<CPF_1>`: um marcador que o modelo vê no lugar de um valor, reversível só pelo cofre. |
| **Quarentena** | Trechos recuperados marcados como ataque de prompt são retidos e não chegam ao modelo. |
| **Reranker** | Um modelo de segunda etapa que reordena os candidatos da recuperação por relevância. |
| **RRF** | Reciprocal Rank Fusion: combina ordenações por Σ 1/(k + posição), com k = 60. |
| **SSE** | Server-Sent Events, um fluxo de eventos de mão única sobre HTTP, usado para o progresso. |
| **STAR** | Situação, Tarefa, Ação, Resultado: o formato das histórias de entrevista comportamental. |
| **Stubber** | A ferramenta do botocore que responde às chamadas da AWS nos testes, sem rede. |
| **Trace (de segurança)** | A lista de eventos de guardrail, PII e memória devolvida com cada resposta, como dado de produto. |
| **Cofre** | O Valkey guardando token → valor cifrado e HMAC(valor) → token, com um usuário de controle de acesso por serviço. |
