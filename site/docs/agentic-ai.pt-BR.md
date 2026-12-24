---
hide:

  - navigation
---

# Técnicas de IA agêntica

Aqui, um *agente* é um modelo de linguagem num loop: ele lê a conversa, decide se chama uma ferramenta, lê o resultado e repete até conseguir responder. Esta página descreve as técnicas que o sistema combina e como cada uma foi tornada segura.

## Orquestrador e especialista (multiagente)

O sistema tem dois agentes com funções diferentes:

- **Orquestrador:** o agente com quem o usuário conversa. Ele cuida da conversa, das ferramentas de negócio e das camadas de segurança.
- **Especialista da base de conhecimento:** responde perguntas sobre os documentos da empresa, com exatamente uma ferramenta, somente leitura.

{{diagram:agents}}

Para o orquestrador, o especialista é só mais uma ferramenta, `ask_knowledge_base`. Esse padrão **orquestrador–especialista** mantém pequenos o contexto e as permissões de cada agente. O especialista nunca vê pedidos nem clientes, e o orquestrador nunca vê os documentos brutos.

## Uso de ferramentas via MCP

As capacidades de negócio são expostas por um servidor **MCP (Model Context Protocol)**: listar o estoque, encontrar fornecedores, ler inspeções de qualidade, listar pedidos, pedir reposição. O MCP dá ao modelo um catálogo tipado de ferramentas (nome, descrição, JSON schema dos argumentos) e um jeito padrão de chamá-las via HTTP.

- **Os nomes e as descrições das ferramentas fazem parte do prompt.** Foram escritos para que o modelo escolha a ferramenta certa a partir de uma pergunta curta, e os schemas dos argumentos são rígidos.
- **As ferramentas devolvem o mínimo.** Uma ferramenta devolve os campos de que a pergunta precisa, não registros inteiros (minimização de dados).
- **As permissões são por ferramenta.** As ferramentas de leitura exigem `supplychain/read`, e a de reposição exige `supplychain/write`. O gateway confere isso contra o token **de quem perguntou**, que o agente repassa, então o modelo não consegue escalar privilégios "decidindo" chamar uma ferramenta de escrita.

## Delegação entre agentes (A2A)

O especialista roda como um servidor **A2A**, o protocolo aberto Agent2Agent: ele publica um *agent card* (quem ele é, que habilidades oferece) e aceita tarefas como mensagens JSON-RPC. O cliente do orquestrador:

- confere se o agent card aponta para o endereço configurado, para que um card errado ou hostil não desvie o token de quem perguntou;
- envia a pergunta com o bearer token de quem perguntou, que o especialista verifica como qualquer outro serviço;
- trata uma tarefa que falhou como "base de conhecimento indisponível", nunca como resposta;
- recebe a resposta do especialista dentro de um elemento `<kb_answer>`, que o seu prompt diz serem dados.

## Geração aumentada por recuperação (RAG)

Os documentos da empresa (políticas, procedimentos, contratos) viram uma base de conhecimento pesquisável:

{{diagram:rag}}

1. **Divisão em trechos:** os documentos são divididos por seção, e as seções longas por parágrafo, até cerca de 1.200 caracteres, para que cada trecho carregue uma ideia com o seu título e subtítulo.
2. **Triagem na ingestão:** cada seção inteira passa pelo guardrail no texto bruto.
    - Uma seção com credenciais ou um termo proibido **nem é indexada**.
    - Uma seção que parece injeção de prompt é indexada com todos os trechos **sinalizados**, para que um ataque dividido entre trechos ainda seja pego.
3. **Mascaramento:** dados pessoais nos títulos, subtítulos e texto são mascarados (`<CPF>`, `<PERSON>`) antes de qualquer coisa ser guardada. A base de conhecimento responde sobre procedimentos e não tem motivo para guardar o CPF de ninguém.
4. **Embeddings:** cada trecho vira um vetor de 1.024 dimensões (bge-m3 localmente, multilíngue; Titan Text Embeddings V2 na AWS).
5. **Busca híbrida:** a pergunta vira um embedding do mesmo jeito e é casada de duas formas: k-NN sobre os vetores (HNSW, produto interno sobre vetores normalizados, o índice do lab) e BM25 sobre o mesmo título, cabeçalho e texto. Vinte candidatos de cada são fundidos por Reciprocal Rank Fusion (k = 60). Um reranker pode reordená-los atrás do guardrail; ele vem desligado ([Recuperação](decisions/retrieval.md)).
6. **Recuperação não confiável:** cada trecho recuperado (título, subtítulo e texto) passa de novo pelo guardrail antes que o modelo do especialista o leia.
    - Trechos sinalizados ficam em quarentena.
    - Trechos sensíveis são retidos.
    - O resto é delimitado como dados `<document>`. O delimitador é neutralizado dentro do texto, então um trecho não consegue fechá-lo nem forjar outro.

## Memória

A memória segue o modelo do **Amazon Bedrock AgentCore Memory**:

- A **memória de curto prazo** é uma lista de eventos (turnos do usuário e do assistente) por *ator* e *sessão*. Eles voltam como histórico da conversa na próxima pergunta da mesma sessão.
- A **memória de longo prazo** é um conjunto de registros extraídos *de forma assíncrona* por três estratégias, cada uma no seu namespace:
    - **semântica:** fatos sobre o trabalho do usuário;
    - **preferência do usuário:** "prefere relatórios detalhados em tabelas";
    - **resumo:** um resumo de cada sessão.

    Um modelo de linguagem os extrai num formato restrito, depois de um pequeno intervalo, então a extração nunca atrasa a resposta.

{{diagram:memory}}

A memória é um caminho clássico para o **envenenamento de memória**: o que é guardado volta nos prompts futuros. Por isso:

- só texto liberado e pseudonimizado é guardado;
- um turno bloqueado na entrada ou na saída nunca é guardado, nem uma resposta que o guardrail sinalizou;
- os registros extraídos passam pelo guardrail de saída e pelo pseudonimizador antes de serem salvos;
- os registros recuperados entram no prompt dentro de um bloco `<memory>`, declarado como dados, que não pode ser fechado por dentro;
- a memória é identificada pela identidade do token, então duas personas que enviam o mesmo id de sessão veem memórias diferentes.

## Guardrails como pipeline

O guardrail é uma **cadeia de responsabilidade**: uma lista ordenada de etapas, em que cada uma inspeciona o texto e pode bloqueá-lo, mascarar parte dele ou sinalizá-lo. As etapas cobrem palavras proibidas, ataques ao prompt, credenciais, expressões regulares próprias e filtros de conteúdo. A configuração usa os mesmos nomes de campo de uma requisição `CreateGuardrail` do Amazon Bedrock, e cada etapa adiciona um evento ao trace.

As etapas de ataque ao prompt e de conteúdo ficam atrás de interfaces. A heurística decide primeiro; um modelo juiz pequeno (ou, na AWS, o Bedrock Guardrails) decide o que ela deixa em aberto, em cascata. O recall foi de 0,61 a 0,95 nos 116 casos, e de 0 a 0,83 no hold-out ([Guardrails](decisions/guardrails.md)).

## Agentes independentes do modelo

Os agentes são escritos com o **Strands Agents**, que conversa com vários provedores de modelo por uma única interface. Uma fábrica escolhe o modelo pela configuração:

- um modelo local com o Ollama (`qwen2.5:3b`), o padrão, para que nenhum dado saia da máquina;
- a OpenAI para demonstrações, pelo proxy de saída e só com dados sintéticos;
- o Amazon Bedrock na AWS.

As camadas de segurança ficam em volta do agente, não dentro do modelo, então se comportam do mesmo jeito com qualquer um deles.

## Humano no circuito

Revelar um valor real **não** é uma ferramenta, de propósito. Um modelo nunca decide desfazer a pseudonimização de nada. É um botão no painel, habilitado só para a persona supervisor e conferido de novo no servidor (o token da persona precisa ter `supplychain/write`, e o token precisa ser do mesmo ator), com limite de taxa e auditoria.
