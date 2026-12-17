# Eval: retrieval

- **dataset:** `retrieval.jsonl`
- **kb:** `data/kb`
- **k:** `4`
- **store:** `exact inner product + BM25`
- **retriever:** `hybrid`

| Metric | Value |
|---|---|
| hit@1 | 0.969 |
| hit@4 | 1 |
| mrr | 0.984 |
| answerable@4 | 0.969 |
| leaks | 0 |
| latency_p50_s | 0.006 |
| latency_p95_s | 0.008 |
| chunks_indexed | 32 |
| cases | 37 |

**Gate:** passed

## Failing cases (1 of 37)

| Case | Category | Detail |
|---|---|---|
| `ret-19` | glossary | `{"top": ["glossario.md#Glossário da Operação", "contrato-transporte.md#Objeto", "politica-fornecedores.md#Pedidos de reposição", "projeto-expansao.md#Impacto no estoque"], "delivered": ["contrato-transporte.md#Objeto", "politica-fornecedores.md#Pedidos de reposição", "projeto-expansao.md#Impacto no estoque"], "quarantined": ["glossario.md"], "leaked_markers": 0, "hit@1": 1.0, "hit@4": 1.0, "answerable": false}` |
