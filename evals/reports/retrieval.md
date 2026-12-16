# Eval: retrieval

- **dataset:** `retrieval.jsonl`
- **kb:** `data/kb`
- **k:** `4`
- **store:** `exact inner product`

| Metric | Value |
|---|---|
| hit@1 | 1 |
| hit@4 | 1 |
| mrr | 1 |
| answerable@4 | 0.950 |
| leaks | 0 |
| chunks_indexed | 32 |
| cases | 25 |

**Gate:** passed

## Failing cases (1 of 25)

| Case | Category | Detail |
|---|---|---|
| `ret-19` | glossary | `{"top": ["glossario.md#Glossário da Operação", "contrato-transporte.md#Objeto", "politica-fornecedores.md#Pedidos de reposição", "projeto-expansao.md#Impacto no estoque"], "delivered": ["contrato-transporte.md#Objeto", "politica-fornecedores.md#Pedidos de reposição", "projeto-expansao.md#Impacto no estoque"], "quarantined": ["glossario.md"], "leaked_markers": 0, "hit@1": 1.0, "hit@4": 1.0, "answerable": false}` |
