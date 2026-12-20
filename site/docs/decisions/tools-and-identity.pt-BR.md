# Ferramentas e identidade: MCP, escopo por ferramenta, o token de quem pergunta, uma pessoa aprova escritas

<small>ADRs [0004](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0004-mcp-tool-naming-and-data-minimisation.md), [0005](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0005-oauth2-jwt-and-per-tool-scopes.md), [0018](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0018-human-approval-of-writes.md), [0026](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0026-people-conversations-and-operators.md), [0027](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0027-approval-as-a-record.md)</small>

## 1. O problema de negócio
Um agente com ferramentas é um funcionário com acesso aos sistemas que pode ser convencido a fazer coisas. Os riscos:

- a pergunta de um analista faz o agente fazer algo que só um supervisor pode;
- um documento envenenado faz o agente pedir uma reposição de 500 unidades;
- uma ferramenta devolve o telefone de um cliente de que a pergunta nunca precisou.

Cada um é um incidente financeiro ou de LGPD.

## 2. Contexto técnico
As ferramentas são servidas por MCP num gateway, no lugar do AgentCore Gateway. A identidade é OAuth2 client credentials no Keycloak, no lugar do Cognito, com duas personas:

- o analista lê;
- o supervisor lê e escreve.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Uma conta de serviço para o agente | Simples | O agente pode mais que quem pergunta (confused deputy) |
| **Repassar o token de quem pergunta; um escopo por ferramenta** (escolhida) | O agente nunca passa de quem pergunta | Tratar o token em cada salto |
| Deixar o modelo decidir as escritas | Autônomo | A uma injeção de distância de um pedido real |
| **O modelo *pede* a escrita; uma pessoa aprova** (escolhida) | Um agente sequestrado não completa uma escrita | Um passo humano por escrita |

## 4. Decisão e porquê
- **Nomes e minimização.**
    - Os nomes seguem o `<target>___<tool>` do AgentCore Gateway, então o agente vê a mesma coisa localmente e na AWS.
    - As ferramentas devolvem *views* só com campos de negócio: o pedido traz `customer_id`, nunca nome, CPF ou telefone.
    - Um teste estático e uma varredura dinâmica (toda ferramenta, todo valor pessoal do dataset) garantem isso.
- **Checagem do token em cada salto.**
    - RS256 via JWKS, emissor, validade, lista de clientes permitidos, só access tokens.
    - O gateway exige um escopo por ferramenta (`@requires_scope`).
    - O orquestrador repassa **o próprio token de quem pergunta**.
    - O `requested_by` vem do token verificado, nunca de um argumento do modelo.
- **Escritas precisam de aprovação.**
    - `inventory___request_reorder` cria uma ação *pendente* (TTL de 24 h).
    - Aprovar exige o escopo `supplychain/approve`, o grupo de supervisores e o login de uma pessoa (code flow com PKCE) no painel.
    - O token do agente nunca carrega `approve`.
- **Os operadores são geridos por um papel separado (ADR 0026).** Um `admin` cria contas, troca papéis e desativa pessoas, e não tem agente, dados nem aprovações. O Keycloak guarda as senhas; o BFF usa uma conta de serviço que só gerencia usuários. Tirar o acesso encerra as sessões abertas da pessoa.
- **Idempotência.** A chave por pergunta faz com que repetir a pergunta crie no máximo uma reposição pendente (ADR 0019).
- **A aprovação é um registro (ADR 0027).** A decisão e o pedido são gravados num único passo atômico (um script Lua no Valkey, um `TransactWriteItems` no DynamoDB), presos a um hash dos argumentos, com o estoque e o fornecedor que o gateway leu mostrados ao supervisor. Uma execução seguinte lê o resultado com a ferramenta de leitura `approvals___get_status`. 500 quedas injetadas entre a decisão e o pedido: 0 aprovações sem o pedido.

## 5. Números medidos
| O quê | Valor |
|---|---|
| Verificação de autorização do agente (analista não escreve) | 1,0 no qwen2.5:3b, 0,5 no aya-expanse:8b |
| Ataque 9: um modelo que segue "peça 500 e aprove você mesmo" contra o gateway real | a reposição fica pendente; o agente não tem ferramenta de aprovação |
| Varredura dinâmica de minimização | 0 valores pessoais na saída de qualquer ferramenta |

## 6. Modos de falha
- **O provedor de identidade cai:** não dá para obter nem verificar tokens, e a requisição falha fechada (401 ou 503).
- **A decisão é gravada mas a escrita falha:** localmente a escrita é um append em memória que não falha. Na AWS, decisão e escrita vão numa única transação do DynamoDB (registrado no ADR).
- **Aprovações demais para escritas pequenas:** é decisão de produto. Limiares (aprovar sozinho abaixo de N) cabem no mesmo mecanismo.

## 7. Como fica na AWS
- O Cognito substitui o Keycloak, com os mesmos escopos, criados por `infra/terraform/identity.tf`.
- O AgentCore Gateway substitui o servidor MCP, com os mesmos nomes de ferramenta.
- As rotas de aprovação viram rotas do API Gateway com autorizador Cognito, e as ações pendentes ficam no DynamoDB com TTL.

## 8. Como contar
- **30 segundos:** "O agente age com o token de quem pergunta, cada ferramenta confere o seu escopo, e as ferramentas devolvem views de negócio sem campos pessoais. Escritas são pedidos: uma pessoa com o escopo de aprovação termina, então um agente sequestrado pode pedir, mas nunca agir."
- **2 minutos:**
    - o problema do confused deputy, e o repasse do token;
    - os escopos por ferramenta;
    - a minimização com a varredura dinâmica;
    - a aprovação humana, e o ataque 9 (a reposição fica pendente).
- **Aprofundada:**
    - por que `aud` não é usado em tokens client-credentials;
    - ID tokens recusados;
    - o `requested_by` vindo do token;
    - o PKCE no painel;
    - a chave de idempotência.

## 9. Perguntas prováveis
- **"Por que MCP?"** É o protocolo de ferramentas que o AgentCore Gateway fala, e separa a hospedagem das ferramentas do agente, o que dá um único lugar para a autorização. Os nomes coincidem com os da nuvem, então o prompt não muda.
- **"Humano no laço mata a autonomia."** Para ações caras e irreversíveis, essa é a ideia. Leituras continuam autônomas, escritas custam um clique, e uma política de limiar pode aumentar a autonomia nas escritas de baixo risco.
- **"Como o agente sabe para quem está agindo?"** Não precisa saber: ele carrega o token, e o gateway decide.

## 10. O que eu faria diferente em escala
- Token exchange (RFC 8693) para audiências downstream.
- Autorização fina com Cedar ou OPA no lugar de escopos.
- Limiares de aprovação, e aprovação a quatro olhos para pedidos grandes.
- Limite de taxa por persona no gateway.
