# Aprovação como registro e tarefas com dono — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a decisão humana e a escrita viram um passo atômico guardado como registro consultável, e os jobs de uma sessão ganham um dono com prazo e *fencing token*; depois, artigo parte 2 e post agendado.

**Architecture:** portas novas no gateway (`ApprovalLedger`, que substitui `PendingActions`) e no orquestrador (`TaskClaims`), cada uma com adaptadores em memória, Valkey (scripts Lua) e DynamoDB (testado com `moto`), provados por um teste de contrato comum. O projeto local continua em memória/Valkey; o DynamoDB fica pronto e medido para o artigo.

**Tech Stack:** Python 3.13, uv workspace, pytest, mypy `--strict`, import-linter, redis-py/Valkey, boto3, moto, Terraform (sem apply), draw.io.

**Spec:** `docs/superpowers/specs/2026-12-20-registro-de-aprovacao-e-claims-design.md`

## Global Constraints
- Branch `feature/p15-p16-approval-records-claims` a partir de `develop`; PR para `develop`; merge em `develop` autorizado. Nada em `main`.
- Commits sem qualquer menção a Claude/Anthropic/IA (regra do usuário; ignora o rodapé padrão).
- Sem Docker (disco com 15 GB livres). DynamoDB só via `moto`.
- Registro decidido: 365 dias (`RECORD_RETENTION = timedelta(days=365)`). Ação pendente: 24 h (`APPROVAL_TTL`, já existe).
- Claim de sessão: prazo 120 s (`SESSION_LEASE = timedelta(seconds=120)`), renovado a cada job.
- `args_hash` = `sha256(json.dumps({"kind": kind, "payload": payload}, sort_keys=True, separators=(",", ":")))` em hex.
- Evidência vem só dos repositórios do gateway, nunca do modelo. `decided_by` sai pseudonimizado na ferramenta de leitura.
- Aprovar continua não sendo ferramenta MCP (ADR 0018). A ferramenta nova só lê, escopo `supplychain/read`.
- `make check` (lint, typecheck, test) verde ao fim de cada tarefa de código.
- Textos públicos (artigo, post) sem nomes de quem comentou.

## Review Focus
1. **Duas aprovações simultâneas do mesmo id** → uma escrita, a outra 409. Teste de contrato com 8 threads (Tarefa 2).
2. **Falha da escrita no meio da decisão** → nada fica decidido, a pessoa pode aprovar de novo. Teste com adaptador que falha no `Put` do pedido (Tarefas 2–4).
3. **Ação expirada aprovada** → 404/expirada, nada escrito, mesmo se o registro ainda existir (Tarefa 2).
4. **Worker que perde o prazo e acorda** → gravação do resultado recusada, job fica para o novo dono, sem rodar duas vezes se o resultado já existe (Tarefa 7).
5. **`get_status` com id desconhecido ou de outro solicitante** → "não encontrado" igual para os dois casos, sem vazar existência (Tarefa 5).

---

### Task 1: Domínio — `ApprovalRecord`, `args_hash`

**Files:**
- Modify: `packages/domain/src/supplychain/domain/approval.py`
- Test: `packages/domain/tests/unit/test_approval_record.py`

**Interfaces:**
- Produces:
  - `RECORD_RETENTION: timedelta`
  - `def args_hash(kind: str, payload: Mapping[str, str | int]) -> str`
  - `class Status(StrEnum): PENDING="pending"; APPROVED="approved"; REJECTED="rejected"`
  - `@dataclass(frozen=True, slots=True) class ApprovalRecord: action: PendingAction; args_hash: str; evidence: Mapping[str, str | int]; status: Status; decided_by: str = ""; decided_at: datetime | None = None; executed_at: datetime | None = None`, com `@classmethod def requested(cls, action: PendingAction, evidence: Mapping[str, str | int]) -> ApprovalRecord` e `def intact(self) -> bool` (recalcula o hash do `action.payload` e compara).

- [ ] **Step 1: testes**
  - `test_args_hash_ignores_key_order`: `args_hash("reorder", {"sku":"SKU-0001","qty":5}) == args_hash("reorder", {"qty":5,"sku":"SKU-0001"})`.
  - `test_args_hash_changes_with_any_argument`: muda `qty` 5→6 ou `kind` → hash diferente.
  - `test_requested_record_is_pending_and_intact`: `ApprovalRecord.requested(a, {"on_hand": 3}).status is Status.PENDING` e `.intact()`.
  - `test_tampered_payload_is_not_intact`: record com `args_hash` de qty 5 e `action.payload` qty 500 → `intact() is False`.
- [ ] **Step 2:** `uv run pytest packages/domain/tests/unit/test_approval_record.py -v` → FAIL (import).
- [ ] **Step 3:** implementar em `approval.py`.
- [ ] **Step 4:** rodar → PASS; `make typecheck`.
- [ ] **Step 5:** commit `feat(domain): approval record bound to a hash of the approved arguments`.

### Task 2: `ApprovalLedger` em memória e use cases

**Files:**
- Modify: `services/tools-gateway/src/supplychain/tools_gateway/application/ports.py` (remover `PendingActions`; `ReorderLog` fica só com `all()`)
- Modify: `.../application/use_cases.py` (`RequestReorder`, `ListPending`, `DecideAction`), `.../application/dto.py` (`PendingView` ganha `evidence`)
- Modify: `.../adapters/memory.py` (`InMemoryApprovalLedger` substitui `InMemoryPendingActions` e `InMemoryReorderLog`)
- Modify: `.../main.py`, `.../adapters/approval_routes.py`, testes existentes que usam os nomes antigos
- Rename: `tests/contract/test_pending_actions_contract.py` → `tests/contract/test_approval_ledger_contract.py`
- Modify: `services/bff/src/supplychain/bff/adapters/gateway_approvals.py` e o componente de aprovações em `web/` (mostrar `evidence` ao lado dos botões); teste em `services/bff/tests/unit/test_login_and_approvals.py` (`test_pending_list_carries_the_evidence`)

**Interfaces:**
- Consumes: Task 1.
- Produces (porta, em `ports.py`):
  ```python
  class ApprovalLedger(Protocol):
      def request(self, record: ApprovalRecord) -> None: ...
      def get(self, approval_id: str) -> ApprovalRecord | None:
          """Record if known and (pending and unexpired) or decided within retention; else None."""
      def pending(self) -> Sequence[ApprovalRecord]: ...  # pending, unexpired, oldest first
      def decide(self, approval_id: str, decision: Decision, by: str, at: datetime,
                 order: ReorderRequest | None) -> bool:
          """Atomic: True only if the record was pending, unexpired and intact; then the decision
          and (on approve) the order are stored together. False otherwise; nothing stored."""
      def orders(self) -> Sequence[ReorderRequest]: ...
  ```
  - `RequestReorder(inventory, ledger, clock, ttl, idempotency)`: evidência `{"on_hand": item.on_hand, "reorder_point": item.reorder_point, "supplier_id": item.supplier_id}` (nomes reais dos campos de `InventoryItem`; conferir em `domain/catalog.py`).
  - `DecideAction(ledger, clock)`: sem `undecide`; `decide` False → `AlreadyDecidedError` se o registro existe e está decidido, `NotFoundError` se não existe/expirou, `IntegrityError` (nova, em `application/errors.py`, HTTP 409 com `"detail": "approved arguments changed"`) se `not record.intact()`.
  - `build_use_cases(repos, ledger, ...)`; `Gateway(app, ledger)`; `make_approval_ledger(s) -> ApprovalLedger`.

- [ ] **Step 1: contrato (parametrizado por fábrica, como o atual)**
  - Portar os testes atuais (exceto `test_undecide_*`).
  - `test_decide_and_order_are_stored_together`: aprova → `get(id).status is APPROVED`, `executed_at == at`, `orders()` tem 1 pedido com `approval_id == id`.
  - `test_reject_stores_no_order`.
  - `test_eight_threads_one_decision`: 8 threads `decide(approve)` → exatamente 1 True, 1 pedido.
  - `test_expired_action_cannot_be_decided`.
  - `test_tampered_record_is_refused`: helper do contrato altera o payload guardado (cada fábrica expõe `tamper(id, payload)`) → `decide` False, 0 pedidos.
  - `test_decided_record_outlives_the_action`: relógio avança 25 h → `get(id)` ainda devolve o decidido; avança 366 dias → None.
- [ ] **Step 2: unidade** em `tests/unit/test_request_reorder.py`: `test_failed_order_write_leaves_it_pending` (ledger cujo armazenamento do pedido levanta → `DecideAction` propaga, `get(id).status is PENDING`, aprovar de novo funciona); `test_pending_view_shows_the_evidence_from_inventory`.
- [ ] **Step 3:** rodar → FAIL.
- [ ] **Step 4:** implementar (um `threading.Lock` cobre registro e pedido no adaptador em memória).
- [ ] **Step 5:** `uv run pytest services/tools-gateway -q` e `make check` → PASS.
- [ ] **Step 6:** commit `feat(gateway): one atomic step for the decision and the write, kept as a record`.

### Task 3: Ledger no Valkey

**Files:**
- Create: `.../adapters/valkey_ledger.py` (substitui `valkey_pending.py`, que é removido)
- Modify: `infra/valkey/users.acl.template` e `infra/valkey/users.acl` (gateway: `+eval +evalsha` e `~approval:*`), contrato com fábrica Valkey (`RUN_INTEGRATION=1`).

**Interfaces:** `ValkeyApprovalLedger(client: redis.Redis, clock: Callable[[], datetime], prefix: str = "approval")` implementa `ApprovalLedger`.
- Chaves: `<p>:<id>` (JSON do registro; `EX` = vida da ação enquanto pendente, `RECORD_RETENTION` depois de decidido), `<p>:pending` (set), `<p>:orders` (list, JSON por pedido).
- `decide`: **um** script Lua com `KEYS = [record, pending, orders]`, `ARGV = [now_iso, decision, by, order_json_or_empty, retention_s]`: falha se ausente, se `status != "pending"`, se `expires_at <= now`; o hash é conferido em Python antes do script e de novo comparado por igualdade de string do `args_hash` guardado vs. o enviado (o script recebe o hash esperado em `ARGV[6]`). Grava registro decidido + `RPUSH` do pedido + `SREM`, tudo no script.

- [ ] **Step 1:** adicionar a fábrica Valkey ao contrato da Task 2 (skip sem `RUN_INTEGRATION`).
- [ ] **Step 2:** `RUN_INTEGRATION=1 uv run pytest services/tools-gateway/tests/contract -q` → FAIL (sem Valkey rodando: ver se `make up` já está de pé; se não houver Valkey, rodar só o contrato em memória e registrar no diário que o Valkey ficou para `make integration`).
- [ ] **Step 3:** implementar; `test_iac_policy`/testes da ACL atualizados se houver asserção sobre a linha do gateway.
- [ ] **Step 4:** testes → PASS; `make check`.
- [ ] **Step 5:** commit `feat(gateway): Valkey ledger with the decision and the order in one Lua script`.

### Task 4: Ledger no DynamoDB (moto)

**Files:**
- Modify: `pyproject.toml` (dev: `moto[dynamodb]>=5`), `services/tools-gateway/pyproject.toml` (`boto3>=1.35`)
- Create: `.../adapters/dynamo_ledger.py`
- Test: fábrica `dynamodb` no contrato, com `moto.mock_aws`

**Interfaces:** `DynamoApprovalLedger(client: Any, clock, approvals_table: str = "approvals", orders_table: str = "reorder_requests")`; `create_tables(client)` helper para testes.
- Itens: `approvals` PK `approval_id`, atributos do registro + `expires_at` (epoch, TTL). `reorder_requests` PK `approval_id`.
- `decide`: `transact_write_items` com (1) `Update` em `approvals`: `SET #s=:decision, decided_by, decided_at, executed_at, expires_at=:retention`, `ConditionExpression="#s = :pending AND action_expires_at > :now AND args_hash = :hash"`; (2) se aprovado, `Put` em `reorder_requests` com `attribute_not_exists(approval_id)`. `TransactionCanceledException` → False.
- `pending()`: `Scan` com filtro (volume pequeno; anotar no ADR que produção usa GSI por status).

- [ ] **Step 1:** fábrica no contrato; todos os testes da Task 2 rodam com `dynamodb`. Mais: `test_transaction_is_all_or_nothing` (Put do pedido pré-existente com o mesmo id → decide False e registro continua `pending`).
- [ ] **Step 2:** rodar → FAIL; **Step 3:** implementar; **Step 4:** PASS + `make check`.
- [ ] **Step 5:** commit `feat(gateway): DynamoDB ledger with TransactWriteItems, tested with moto`.

### Task 5: Ferramenta `approvals___get_status`

**Files:**
- Modify: `.../application/use_cases.py` (`GetApprovalStatus`), `.../application/dto.py` (`ApprovalStatusView`), `.../adapters/mcp_server.py`, `.../main.py` (`UseCases.get_approval_status`)
- Test: `tests/unit/test_use_cases.py`, `tests/adapters/test_mcp_server.py`, `tests/attacks/test_threat_table.py`

**Interfaces:** `GetApprovalStatus(ledger)(approval_id: str, requested_by: str) -> ApprovalStatusView(approval_id, status, kind, sku, qty, args_hash, decided_at, decided_by, executed)`. Registro inexistente **ou** de outro `requested_by` → `NotFoundError("approval")`. `decided_by` passa pelo `protect` do servidor como os demais dados pessoais. Nome MCP `approvals___get_status`, escopo de leitura.

- [ ] **Step 1: testes**
  - `test_status_of_my_approved_reorder` (status `approved`, `executed is True`, `args_hash` igual ao do registro).
  - `test_status_of_someone_elses_approval_looks_unknown` (mesmo erro que id inexistente).
  - `test_get_status_is_listed_with_read_scope_and_no_approve_tool_exists` (lista de ferramentas não tem nada com `approve`/`decide`).
  - Tabela de ameaças: `test_a_later_run_reads_the_decision_instead_of_guessing` (agente fake pede status, recebe o registro; nenhuma escrita nova).
- [ ] **Step 2–4:** FAIL → implementar → PASS + `make check`.
- [ ] **Step 5:** commit `feat(gateway): read-only approval status tool for later runs`.

### Task 6: `TaskClaims` (porta e três adaptadores)

**Files:**
- Create: `services/orchestrator/src/supplychain/orchestrator/application/claims.py` (porta + `Claim` + `SESSION_LEASE`)
- Create: `.../adapters/memory_claims.py`, `.../adapters/valkey_claims.py`, `.../adapters/dynamo_claims.py`
- Modify: `infra/valkey/users.acl(.template)` (orchestrator: `(~claim:* +eval +evalsha +get)` e `+eval +evalsha` para `~result:*`)
- Test: `services/orchestrator/tests/contract/test_task_claims_contract.py`

**Interfaces:**
```python
@dataclass(frozen=True, slots=True)
class Claim:
    resource: str; owner: str; token: int; expires_at: datetime

class TaskClaims(Protocol):
    def claim(self, resource: str, owner: str, lease: timedelta) -> Claim | None: ...
    def renew(self, claim: Claim, lease: timedelta) -> Claim | None: ...  # None if lost
    def release(self, claim: Claim) -> None: ...  # only if still the holder
    def holds(self, claim: Claim) -> bool: ...
    def done(self, claim: Claim, evidence: Mapping[str, str]) -> bool: ...  # fenced; stores done_at, token, evidence
    def last_done(self, resource: str) -> Mapping[str, str] | None: ...
```
- Token sobe 1 a cada novo dono e nunca volta (guardado no item mesmo depois de `release`).
- DynamoDB: tabela `task_claims` PK `resource`; `claim` = `UpdateItem` com `ConditionExpression="attribute_not_exists(#r) OR expires_at < :now OR (#o = :owner)"`, `SET token = if_not_exists(token, :zero) + :one` só quando o dono muda (dois updates condicionais: renovação do mesmo dono não muda o token). Mais: `put_fenced(claim, table, item) -> bool` (`TransactWriteItems`: `ConditionCheck` em `task_claims` com `#o=:owner AND token=:token AND expires_at > :now` + `Put`), só neste adaptador, coberto por teste próprio.

- [ ] **Step 1: contrato**
  - `test_one_owner_at_a_time` (8 threads → 1 Claim).
  - `test_expired_claim_goes_to_the_next_owner_with_a_higher_token`.
  - `test_renew_by_the_owner_keeps_the_token`.
  - `test_stale_owner_cannot_mark_done` (A perde o prazo, B assume, `done(A)` → False, `last_done` mostra B).
  - `test_release_by_a_stranger_is_ignored`.
  - DynamoDB: `test_put_fenced_refuses_a_stale_token`.
- [ ] **Step 2–4:** FAIL → implementar (memória: lock; Valkey: Lua por operação, hash `claim:<resource>`) → PASS + `make check`.
- [ ] **Step 5:** commit `feat(orchestrator): task claims with a lease and a fencing token`.

### Task 7: Worker com dono por sessão e resultado cercado

**Files:**
- Modify: `.../application/jobs.py` (`Worker(..., claims: TaskClaims | None = None, owner: str = "")`; `Results.put(job_id, result, fence: Claim | None = None) -> bool`)
- Modify: `.../adapters/valkey_queue.py` (`ValkeyResults.put` com Lua que confere `claim:<resource>` quando há `fence`), `.../worker.py` (cria `ValkeyTaskClaims`, `owner = f"{hostname}:{pid}"`)
- Test: `services/orchestrator/tests/unit/test_jobs.py` (ou o arquivo de testes do worker existente), `tests/test_redelivery.py`

**Comportamento:** em `_run_session`, `claims.claim(f"session:{sid}", owner, SESSION_LEASE)`; None → não roda nem confirma nenhum job da sessão (ficam para o dono; `XAUTOCLAIM` cobre a morte dele). Antes de cada job, `renew`; perdeu → para a sessão. Resultado gravado com `fence=claim`; `put` False → não confirma, loga `"job %s: lost session %s, result dropped"`. Ao fim, `done(claim, {"last_job": id})` e `release`. Sem `claims`, comportamento atual (compatível).

- [ ] **Step 1: testes**
  - `test_two_workers_never_run_one_session_at_once` (dois `Worker` com o mesmo `InMemoryTaskClaims`, handler que registra intervalos; nenhuma sobreposição por sessão).
  - `test_a_worker_that_lost_its_lease_does_not_store_its_result` (handler avança o relógio além do prazo e outro dono assume; `put` recusado; job não confirmado).
  - `test_sessions_still_run_in_parallel`.
  - Os testes atuais do worker passam sem `claims`.
- [ ] **Step 2–4:** FAIL → implementar → PASS + `make check`.
- [ ] **Step 5:** commit `feat(worker): one owner per session, results fenced by the claim token`.

### Task 8: Terraform das tabelas

**Files:** Create `infra/terraform/state.tf`; Modify `tests/attacks/test_iac_policy.py`.
- `aws_dynamodb_table` `approvals` (hash `approval_id`), `reorder_requests` (hash `approval_id`), `task_claims` (hash `resource`); `billing_mode = "PAY_PER_REQUEST"`, `ttl { attribute_name = "expires_at" enabled = true }` em `approvals` e `task_claims`, `server_side_encryption { enabled = true }`, `point_in_time_recovery { enabled = true }`.
- Política do papel do runtime: só `dynamodb:GetItem, PutItem, UpdateItem, Query, ConditionCheckItem` nas três ARNs (sem `*` em ação; manter o teste de "um recurso coringa" verde).
- [ ] **Step 1:** `test_state_tables_are_encrypted_with_pitr_and_ttl` e `test_runtime_reaches_only_the_three_tables`. **Step 2:** FAIL. **Step 3:** implementar. **Step 4:** PASS + `make iac-check` (se exigir terraform instalado e não houver, registrar no diário). **Step 5:** commit `feat(iac): DynamoDB tables for approvals, orders and task claims`.

### Task 9: Medição

**Files:** Create `scripts/measure_claims_and_approvals.py`, `docs/research/2026-12-claims-approvals.md`; Test `tests/test_measure_script.py` (roda com N pequeno).
- `--rounds 1000 --threads 8` disputa de claim (memória e DynamoDB/moto): conta rodadas com >1 dono.
- `--crashes 500`: fluxo antigo simulado em dois passos (marca decidido; exceção antes de gravar o pedido; sem `undecide`, como numa queda de processo) vs. `ledger.decide` com falha injetada no pedido: conta "aprovado e não executado".
- Worker atrasado: 200 tentativas de gravar com token vencido; conta aceitas.
- Saída: tabela Markdown com números e o comando que gerou.
- [ ] Teste com `--rounds 5 --crashes 5` verificando as três linhas; rodar completo; commit `docs(research): measured claims and atomic approvals`.

### Task 10: Documentação, PR e merge

**Files:** Create `docs/adr/0027-approval-as-a-record.md`, `docs/adr/0028-task-claims-and-fencing.md`, `docs/journal/m10/15-approval-records.md`, `docs/journal/m10/16-task-claims.md`; Modify `docs/backlog.md` (P15, P16 feitas), `docs/journal/README.md` (índice), ADR 0018 e 0019 ("superseded in part by 0027/0028"), `docs/diagrams/aws-architecture.drawio` (tabelas novas) e o que `make diagrams-check` exigir.
- [ ] ADRs no formato dos existentes (Context, Options, Decision, Consequences, "On AWS"), com os números da Task 9.
- [ ] `make check` e `make diagrams-check` verdes.
- [ ] `git push -u origin feature/p15-p16-approval-records-claims`; `gh pr create --base develop` (corpo sem atribuição de IA); conferir CI; `gh pr merge --merge` em `develop`.

### Task 11: Artigo parte 2 no Builder Center

**Files:** `cv/linkedin-content/posts/2026-W86b-artigo-parte-2/` (`article.md`, `output/*.png`, gerador `gen.py` reaproveitando o padrão de `2026-W85b.../output/gen.py`).
- [ ] Baixar draw.io desktop AppImage (jgraph/drawio-desktop, release mais recente) para o scratchpad e extrair (`--appimage-extract`).
- [ ] Artigo em inglês, ~1.800–2.200 palavras, título de trabalho "Approvals as Records, Tasks with Owners: Part 2 of Agentic Systems on AWS". Seções: o que os leitores acharam; aprovação como registro (DynamoDB `TransactWriteItems`, `args_hash`, evidência, ferramenta de leitura); tarefas com dono (lease, fencing token, `put_fenced`); números da Task 9; o que continua fora (auto-aprovação, FIFO global); checklist. Links para a parte 1 e para o código em `develop`. Sem nomes de quem comentou.
- [ ] Dois diagramas draw.io (fluxo de aprovação atômica; claims com fencing) + versão LinkedIn com linhas grossas; capa 1200×675.
- [ ] Publicar seguindo a memória `fluxo-publicar-builder-center` (Markdown por JS + tecla real; tags: amazon-bedrock-agentcore, amazon-dynamodb, aws-step-functions, agentic-ai, architecture, conferindo os nomes na lista).
- [ ] Na parte 1, acrescentar no fim um link "Part 2: …".

### Task 12: Post no LinkedIn agendado

**Files:** mesma pasta: `caption.src.md`, `caption.md`, `primeiro-comentario.md`, `animation.html`, `output/post.gif`; `index.yaml`.
- [ ] GIF no padrão W45 (motor `engine/post.js`, `capture.py --fps 15`), 3 faixas: decisão+pedido num passo; dono único com token; resultado cercado.
- [ ] Legenda bilíngue ≤ 2.950 unidades UTF-16, negrito Unicode, sem nomes.
- [ ] Agendar no LinkedIn para **terça 2026-12-22 às 09:00 (America/Sao_Paulo)** pelo ícone de relógio do compositor; confirmar a data na tela antes de "Agendar".
- [ ] O primeiro comentário não pode ser agendado: registrar no `index.yaml` (`estado: agendado`) e lembrar o usuário de postá-lo na terça, ou postá-lo quando o post sair, se a sessão estiver ativa.
