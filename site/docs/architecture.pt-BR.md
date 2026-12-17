---
hide:

  - navigation
---

# Arquitetura

O sistema é dividido em serviços seguindo as fronteiras de confiança: um serviço que vê dados pessoais reais nunca conversa também com o modelo, e vice-versa. Cada serviço é uma aplicação pequena, construída do mesmo jeito. Os seus casos de uso dependem só de interfaces (portas), e os adaptadores conectam os frameworks (Strands, MCP, FastAPI, OpenSearch, Valkey). Isso mantém a lógica de segurança testável sem nenhum deles, e faz da ida para a AWS uma questão de trocar adaptadores.

## Contexto do sistema

Quem usa o sistema e de quais sistemas externos ele depende (C4, nível 1). Os diagramas seguintes aproximam o zoom: contêineres (nível 2) e depois os agentes (nível 3, na página [IA agêntica](agentic-ai.md)).

{{diagram:context}}

## Arquitetura local

Cada serviço da AWS usado no lab tem um substituto open source que se comporta do mesmo jeito. O modelo roda na máquina com o Ollama, ou numa API hospedada, passando pelo proxy de saída.

{{diagram:containers}}

<small>Legenda: contorno vermelho = controle de segurança ou fronteira de confiança · contorno tracejado = externo ou opcional · cilindro = armazenamento de dados · seta pontilhada = opcional ou assíncrona. Orquestrador, gateway e especialista também verificam cada JWT com as chaves publicadas pelo Keycloak (JWKS); essas setas foram omitidas.</small>

## Componentes

| Componente | O que faz | Desafio do lab |
|---|---|---|
| **Painel** | Chat em React com troca de persona, o trace de segurança de cada resposta e botões de revelar para o supervisor. Nenhum segredo no navegador. | — |
| **BFF** | Guarda os client secrets das personas, obtém tokens, mantém as sessões no servidor, chama o orquestrador, faz a revelação auditada e a exclusão sob pedido. | B |
| **Orquestrador** | O agente principal. Verifica tokens, roda os guardrails e o pseudonimizador, recupera e guarda memória, e chama as ferramentas e o especialista. Segue o contrato HTTP do AgentCore Runtime. | A, B, C, E |
| **Gateway de ferramentas** | Um servidor MCP com as ferramentas de negócio (estoque, fornecedores, qualidade, pedidos). Confere um escopo por ferramenta, resolve pseudônimos para as consultas e pseudonimiza os resultados. | C |
| **Especialista KB** | Um segundo agente, exposto via A2A, que responde a partir dos documentos da empresa por busca vetorial, tratando a entrada como não confiável. | D |
| **Banco vetorial** | OpenSearch com o plugin k-NN, usando o mesmo mapeamento de índice da base de conhecimento do Bedrock usada no lab, mais um campo de palavras (analisador `brazilian`) para o BM25. | D |
| **Cofre** | Valkey guardando token ↔ valor cifrado, com um usuário de controle de acesso separado por serviço. | A (extensão) |
| **Memória** | Um armazenamento no formato da API do AgentCore Memory: eventos por ator e sessão, e registros de longo prazo em namespaces. | E |
| **Provedor de identidade** | Keycloak com OAuth2 client credentials e os escopos `supplychain/read` e `supplychain/write`. | B |
| **Proxy de saída** | A única saída da rede privada, com uma lista de permissões de dois destinos. | F |
| **Gateway de modelos** | Um proxy LiteLLM com aliases de modelo. Desvia uma conversa com dado confidencial para um modelo local, recusa de novo no proxy, e registra tokens e custo por persona ([Modelos](decisions/models.md)). | — |
| **Aprovações** | Escritas pendentes no gateway de ferramentas, concluídas só por uma pessoa com o escopo de aprovação que entrou no painel ([Ferramentas e identidade](decisions/tools-and-identity.md)). | B |
| **Worker** | Roda perguntas enfileiradas de forma assíncrona; as chaves de idempotência tornam a repetição segura ([Confiabilidade](decisions/reliability.md)). | — |
| **Telemetria** | Spans OpenTelemetry para o Langfuse, com o conteúdo desligado por padrão ([Observabilidade](decisions/observability.md)). | — |

## Zonas de confiança

Dados pessoais reais existem em poucos lugares: na pergunta do usuário até o pseudonimizador trocá-los, no cofre (cifrados), nos dados de negócio por trás do gateway de ferramentas e na tela do supervisor depois de uma revelação. Tudo o que fica do lado do modelo lida com pseudônimos ou texto mascarado.

{{diagram:data-flow}}

<small>Legenda: contorno vermelho = controle de segurança ou fronteira de confiança · contorno tracejado = externo ou opcional · cilindro = armazenamento de dados · seta pontilhada = opcional ou assíncrona. Orquestrador, gateway e especialista também verificam cada JWT com as chaves publicadas pelo Keycloak (JWKS); essas setas foram omitidas.</small>

## O fluxo de uma requisição pelas camadas de segurança

A página [Como funciona](how-it-works.md) acompanha uma pergunta por todas as camadas, passo a passo.

## Redes

Todos os serviços ficam numa rede Docker **sem rota para a internet**. A tradução de endereços está desligada nela, e o DNS para fora está fechado. Só o proxy de saída está ligado também a uma segunda rede, com acesso à internet, e ele deixa passar requisições para exatamente dois destinos: o endpoint do modelo e a API da OpenAI (só HTTPS). O proxy é o equivalente local das sub-redes privadas com VPC endpoints do lab.

## Clean Architecture em todos os serviços

```
service/
  application/   casos de uso, regras de domínio, portas (interfaces) — sem importar frameworks
  adapters/      Strands, MCP, FastAPI, OpenSearch, Valkey, Keycloak, SQLite …
  main.py        raiz de composição: lê as configurações e liga os adaptadores aos casos de uso
```

Uma configuração do import-linter garante isso no CI: a camada de aplicação de cada serviço não pode importar nenhum framework, os serviços não podem importar uns aos outros, e o pacote de segurança compartilhado é uma biblioteca, não um serviço. As mesmas regras mantêm o caminho para a AWS aberto. Levar a memória para o AgentCore Memory, ou o banco vetorial para o OpenSearch Serverless, é escrever um adaptador para uma porta que já existe.
