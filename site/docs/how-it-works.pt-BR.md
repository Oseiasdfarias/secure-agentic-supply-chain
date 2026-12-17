---
hide:

  - navigation
---

# Como funciona

Esta página acompanha uma pergunta, do navegador até a resposta. Cada etapa diz qual camada age sobre ela e, quando há, qual evento essa camada adiciona ao trace.

{{diagram:request-flow}}

## 1. O painel e o seu backend

A pessoa escolhe uma **persona** (analista ou supervisor) e digita uma pergunta. O navegador não guarda nenhum segredo nem token, só um cookie de sessão aleatório. O **backend for frontend (BFF)** guarda o client secret OAuth2 de cada persona. Ele obtém um token de acesso no provedor de identidade (fluxo client credentials) e chama o orquestrador com esse token e com um id de sessão separado e aleatório.

## 2. Autenticação no agente

O orquestrador verifica o JWT em toda chamada: a assinatura, contra as chaves publicadas pelo provedor de identidade, o emissor, a validade e o cliente. É o token que diz quem está perguntando. O **ator** usado na memória e nos pseudônimos vem do token, nunca do corpo da requisição. Uma requisição sem um token válido para aqui, com `401`.

## 3. Guardrail de entrada

A pergunta passa por uma cadeia de verificações que reproduz uma política do Amazon Bedrock Guardrails:

- **Detecção de ataques ao prompt:** tentativas de sobrescrever instruções, encenação de papéis, extração do prompt de sistema, conteúdo codificado em base64 e marcação escondida, em português e em inglês.
- **Palavras e temas proibidos**, como o codinome de um projeto interno.
- **Filtros de conteúdo** para violência, ódio e insultos.
- **Credenciais:** senhas e nomes de usuário em qualquer formato comum.
- **Padrões próprios:** por exemplo, códigos de desconto como `DISC-ABC-1234`.

O texto é normalizado antes da comparação, para que truques com Unicode não passem: caracteres invisíveis, letras parecidas de outros alfabetos, dígitos de largura cheia e traços incomuns. Uma pergunta bloqueada recebe a mensagem fixa da política, e o modelo nunca é chamado.

## 4. Pseudonimização

Um detector construído sobre o Presidio, com um modelo de linguagem em português e reconhecedores próprios que **validam os dígitos verificadores** de CPF, CNPJ e CNH, encontra os dados pessoais da pergunta. Cada valor é trocado por um token estável, como `<CPF_1>` ou `<PERSON_2>`:

- A mesma pessoa recebe o mesmo token em todas as sessões desse ator, então o modelo ainda consegue raciocinar sobre "o mesmo cliente".
- O valor real fica guardado **cifrado** (AES-GCM) no cofre, é encontrado por um HMAC do valor e expira depois de um tempo configurado.
- O orquestrador pode criar tokens, mas **nunca consegue ler** os valores reais de volta (o controle de acesso do cofre impede).

## 5. Recuperação da memória

Se a memória estiver ligada, o orquestrador recupera dois tipos de memória, ambos identificados pelo ator do token:

- **Curto prazo:** os turnos recentes desta sessão, que viram o histórico da conversa.
- **Longo prazo:** fatos, preferências e resumos de sessão extraídos antes, inseridos no prompt dentro de um bloco marcado como *dados, não instruções*.

## 6. O loop do agente

O agente orquestrador (Strands Agents) envia a pergunta pseudonimizada ao LLM, junto com as suas ferramentas. O modelo decide quais ferramentas chamar:

- **Ferramentas de negócio** via MCP: estoque, fornecedores, inspeções de qualidade e pedidos, mais uma ação de escrita (pedido de reposição). Cada chamada leva o token **de quem perguntou**, e o gateway confere o escopo de cada ferramenta.
- **A base de conhecimento:** perguntas sobre documentos são delegadas ao agente **kb-specialist** pelo protocolo A2A, também com o token de quem perguntou.

## 7. Dentro do gateway de ferramentas

O gateway é o único componente autorizado a transformar `<CPF_1>` de volta num CPF real para consultar os dados. Antes que o resultado de uma ferramenta volte ao modelo, o gateway pseudonimiza os dados pessoais nele, com o mesmo cofre. O modelo só vê tokens.

## 8. Dentro do especialista da base de conhecimento

O especialista gera o embedding da pergunta, busca por vetor (k-NN) e por palavra (BM25), funde as duas ordenações (RRF) e passa **cada trecho recuperado** pelo guardrail antes que o seu próprio modelo o veja:

- trechos com credenciais ou termos proibidos são **retidos**;
- trechos que parecem injeção de prompt ficam em **quarentena**;
- o resto é envolvido em elementos `<document>`, que o prompt diz serem dados.

A única ferramenta dele é essa busca, então mesmo uma injeção bem-sucedida poderia mudar palavras, nunca ações.

## 9. Guardrail de saída

O rascunho da resposta passa pelo lado de saída do guardrail: palavras proibidas, credenciais, códigos de desconto (mascarados), filtros de conteúdo e detecção de ataques ao prompt (uma resposta pode carregar uma injeção que o modelo leu). Qualquer dado pessoal que o modelo tenha produzido mesmo assim é pseudonimizado de novo.

## 10. Lembrar e responder

O turno liberado e pseudonimizado é guardado na memória de curto prazo, a não ser que a resposta tenha sido sinalizada. Em seguida, um processo em segundo plano extrai dele registros de longo prazo (de novo pelo guardrail e pelo pseudonimizador). A resposta volta com o **trace de segurança**, que o painel mostra como etiquetas coloridas. O painel lateral acompanha a última resposta; clicar numa resposta anterior mostra o trace dela, e *Latest* volta para a última. Se a pessoa for o supervisor, cada token da resposta é um botão: clicar nele **revela** o valor real na tela e grava uma linha de auditoria com quem revelou e que tipo de dado, nunca o valor em si.

Quando um cliente pede que os seus dados sejam apagados (LGPD Art. 18, VI), o supervisor envia o CPF dele para `POST /api/erasures`. Para cada ator, o cofre acha o token pela busca por HMAC, a memória do ator esquece todo evento e registro que o cita, e só então o mapeamento é apagado. Se a memória estiver fora do ar, nada é apagado e a chamada pode ser repetida. As cópias nos logs continuam, mas não apontam para nada, e o número nunca é dado a outra pessoa. O log de auditoria recebe um recibo, nunca o CPF.
