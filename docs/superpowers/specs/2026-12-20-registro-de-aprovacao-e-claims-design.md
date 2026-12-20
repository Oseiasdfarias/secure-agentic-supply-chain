# Aprovação como registro e tarefas com dono (P15 e P16)

**Objetivo:** responder, com código que roda e números medidos, às três perguntas que os leitores deixaram no
artigo "Architecting Agentic Systems on AWS" (Builder Center, 2026-12-18) e no post do LinkedIn:
1. **Onde a aprovação fica guardada** para uma execução futura consultar, sem reinterpretar (pergunta do George).
2. **Decisão e escrita podem divergir**: decidida e não executada, ou o inverso (a lacuna do dual-write que o
   Mukunda apontou no código do artigo, e que o próprio [ADR 0018](../../adr/0018-human-approval-of-writes.md)
   registra em "Consequences").
3. **Dois agentes no mesmo trabalho**, cada um achando que a tarefa está aberta (o desacordo descrito pelo George;
   aqui ele já existe como limite conhecido no [ADR 0019](../../adr/0019-async-execution-and-idempotency.md):
   dois workers podem pegar dois jobs da mesma sessão).

O resultado vira a **parte 2 do artigo** e um post no LinkedIn agendado para **terça, 2026-12-22**.

## Estado atual (com evidência)
- `RequestReorder` não escreve: cria uma `PendingAction(id, kind, payload, requested_by, created_at, expires_at)`
  com 24 h de vida (`packages/domain/.../approval.py`, `tools_gateway/application/use_cases.py`).
- `DecideAction` grava a decisão com `SET NX` e **depois** escreve o `ReorderRequest`. Se a escrita falha, chama
  `undecide`. São dois passos: se o processo cair entre eles, fica "aprovado e não executado" sem ninguém ver.
- A decisão vive no Valkey com o mesmo TTL da ação (`approval:<id>:decision`) e num log de auditoria. Passadas 24 h
  não há o que consultar. Nada guarda **o que a pessoa viu** para decidir.
- O agente não tem como perguntar "isso foi aprovado, e exatamente o quê?": não há ferramenta de leitura.
- O worker (`orchestrator/worker.py`) serializa os jobs de uma sessão **dentro de um processo**. Com dois workers,
  dois jobs da mesma sessão podem rodar ao mesmo tempo e fora de ordem.

## Abordagens consideradas
| | Como | Prós | Contras |
|---|---|---|---|
| A | Só Valkey e memória; AWS descrita em texto | rápido, segue o ADR 0001 | o artigo é sobre AWS e mostraria código Valkey |
| **B (escolhida)** | Portas novas com três adaptadores: memória, Valkey e **DynamoDB testado com `moto`** | o mesmo teste de contrato prova os três; o código do artigo usa escrita condicional e `TransactWriteItems` de verdade | `moto` imita a API, não a latência nem os limites reais |
| C | Implantar na conta AWS | prova máxima | custo, credenciais, não cabe até terça |

Escolha feita por mim, com a delegação do usuário ("pode implementar"). Sem Docker: o disco tem 15 GB livres,
abaixo do limite de 20 GB da regra do usuário, então nada de DynamoDB Local em contêiner.

## Decisões

### P15 · Aprovação como registro (ADR 0027)
- **`ApprovalRecord` no domínio**: `approval_id`, `kind`, `payload`, `args_hash`, `requested_by`, `requested_at`,
  `evidence`, `decision` (`pending|approved|rejected`), `decided_by`, `decided_at`, `executed_at`.
  - `args_hash` = SHA-256 do JSON canônico (`sort_keys`, sem espaços) de `kind` + `payload`. É o que a pessoa aprovou.
  - `evidence`: fatos que **o gateway** lê dos próprios repositórios no momento do pedido (estoque atual, ponto de
    reposição, fornecedor). Nunca texto do modelo. O painel mostra a evidência ao lado do botão.
- **Decidir e escrever num passo só.** A porta `ApprovalLedger` substitui `PendingActions`:
  - `request(record)`: grava o pedido (`pending`), com a ação expirando em 24 h como hoje;
  - `decide(approval_id, decision, by, at, write)`: **atômico**. Se `approve`, grava a decisão e o `ReorderRequest`
    juntos, com a condição "ainda está `pending`" e "o `args_hash` guardado bate com o recalculado do payload".
    Se a condição falha, nada é escrito (conflito, 409, como hoje). `undecide` deixa de existir.
  - Adaptadores: memória (lock), Valkey (script Lua que confere e grava as duas chaves), DynamoDB
    (`TransactWriteItems`: `Update` condicional no registro + `Put` do pedido de reposição com
    `attribute_not_exists`).
  - **O registro não expira junto com a ação.** A ação pendente vale 24 h; o registro decidido fica 365 dias
    (TTL do DynamoDB / `EX` do Valkey), que é o histórico que uma execução futura consulta.
- **Leitura pelo agente**: ferramenta MCP somente leitura `approvals___get_status(approval_id)` com escopo
  `supplychain/read`. Devolve status, `kind`, payload aprovado, `args_hash`, quando foi decidido e
  `executed: bool`. `decided_by` sai pseudonimizado como os outros dados pessoais. Uma execução de amanhã que
  pergunta "meu pedido foi feito?" consulta o registro, não a própria memória.
- **Aprovar continua não sendo ferramenta** (ADR 0018 fica de pé). A nova ferramenta só lê.

### P16 · Tarefas com dono (ADR 0028)
- **Porta `TaskClaims`**: `claim(resource, owner, lease) -> Claim | None`, `renew(claim)`, `release(claim)`,
  `holds(claim) -> bool`. `Claim` tem `resource`, `owner`, `token` (inteiro que só cresce: *fencing token*) e
  `expires_at`.
  - Ganha quem grava primeiro, se não há dono ou se o prazo do anterior venceu. O `token` sobe a cada novo dono.
  - Adaptadores: memória, Valkey (Lua) e DynamoDB (`PutItem`/`UpdateItem` com
    `attribute_not_exists(resource) OR expires_at < :now`, `token = token + 1`).
- **Uso real no worker**: antes de rodar os jobs de uma sessão, o worker pede o claim `session:<id>` com prazo de
  2 min, renovado a cada job. Sem o claim, ele não roda nem confirma o job: deixa para o dono, e o `XAUTOCLAIM`
  existente devolve o job se o dono morrer.
- **A cerca na hora de gravar**: o resultado do job só é gravado se o claim ainda for do worker com o mesmo
  `token` (conferido no mesmo script/transação da gravação). Um worker que travou, perdeu o prazo e acordou depois
  não sobrescreve o trabalho do novo dono.
- **Evidência do trabalho** (a outra metade do "registro compartilhado" do George): ao terminar, o claim guarda
  `done_at`, o id do resultado e o `token`. Quem chega depois lê que o trabalho foi feito, por quem e com que token.

### Medição para o artigo (`scripts/measure_claims_and_approvals.py`)
Roda contra os adaptadores de memória e DynamoDB (`moto`) e grava `docs/research/2026-12-claims-approvals.md`:
- 1.000 rodadas de 8 threads disputando o mesmo claim: quantos donos ao mesmo tempo (esperado: sempre 1).
- 500 falhas injetadas entre decidir e escrever, no código antigo e no novo: quantas ficam "aprovado e não
  executado" (antigo: medir; novo: esperado 0).
- Um worker que "dorme" além do prazo tenta gravar: gravações recusadas pela cerca (esperado: todas).

### Infraestrutura
Duas tabelas no Terraform existente (`infra/terraform`): `approvals` (PK `approval_id`, TTL `expires_at`) e
`task_claims` (PK `resource`, TTL `expires_at`), com criptografia KMS e PITR, seguindo as regras de
`tests/attacks/test_iac_policy.py`. **Sem `apply`.**

## Fora do escopo
- Implantação real na AWS; Step Functions de verdade (o artigo mostra a definição, o projeto roda o fluxo local).
- Aprovação automática abaixo de um limite (decisão de produto, já registrada no ADR 0018).
- Ordem global entre sessões; FIFO do SQS (o claim por sessão resolve a ordem dentro da sessão).

## Etapas
1. Domínio: `ApprovalRecord`, `args_hash` canônico, `Claim`. Testes de unidade.
2. `ApprovalLedger`: porta, adaptador de memória, migração de `RequestReorder`/`DecideAction`/`ListPending`,
   evidência no pedido. Teste de contrato.
3. Adaptadores Valkey (Lua) e DynamoDB (`moto`) do ledger; contrato nos três; ACL do Valkey atualizada.
4. Ferramenta `approvals___get_status` + teste de escopo + linha nova na tabela de ameaças.
5. `TaskClaims`: porta, três adaptadores, contrato; claim de sessão e cerca no worker.
6. Terraform das duas tabelas + teste de política.
7. Script de medição e relatório.
8. ADRs 0027 e 0028, backlog P15/P16, diário M10 · 15 e 16, diagrama atualizado.
9. Artigo parte 2 (inglês) no Builder Center, com diagramas draw.io no padrão do ADR 0013.
10. Post no LinkedIn (EN + PT-BR, GIF no padrão do `linkedin-content`), agendado para terça 2026-12-22.

## Casos de atenção (cada um com teste)
- Duas pessoas aprovam ao mesmo tempo: uma escrita, a outra recebe 409.
- Falha na escrita do pedido: a decisão também não fica (atômico), e a pessoa pode aprovar de novo.
- Payload alterado no armazenamento depois do pedido: `args_hash` não bate, nada é escrito, auditoria registra.
- Agente pede status de uma aprovação de outra pessoa: recebe só o que o escopo de leitura permite, com
  `decided_by` pseudonimizado.
- Agente sequestrado tenta usar `get_status` para aprovar: impossível, ferramenta só lê (linha da tabela de ameaças).
- Claim vencido: o próximo dono recebe `token` maior, e a gravação do dono antigo é recusada.
- Worker morre com o claim: em até 2 min outro worker assume a sessão, sem rodar o mesmo job duas vezes
  (o resultado já gravado continua sendo o "feito" do ADR 0019).

## Chamadas que fiz sem perguntar (confira)
- DynamoDB com `moto` em vez de DynamoDB Local (disco) ou conta AWS (custo e prazo).
- Registro decidido fica 365 dias; prazo do claim 2 min.
- `decided_by` pseudonimizado na ferramenta de leitura.
- Evidência vem só dos repositórios do gateway, nunca do modelo.
- Trabalho em branch `feature/p15-p16-approval-records-claims` a partir de `develop`.
