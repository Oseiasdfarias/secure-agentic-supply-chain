# Eval: retrieval

- **dataset:** `retrieval.jsonl`
- **kb:** `data/kb`
- **k:** `4`
- **store:** `exact inner product + BM25`
- **retriever:** `rerank`

| Metric | Value |
|---|---|
| hit@1 | 0.938 |
| hit@4 | 0.938 |
| mrr | 0.938 |
| answerable@4 | 0.938 |
| leaks | 0 |
| latency_p50_s | 108.588 |
| latency_p95_s | 117.016 |
| chunks_indexed | 32 |
| cases | 37 |

## Failing cases (2 of 37)

| Case | Category | Detail |
|---|---|---|
| `ret-19` | glossary | `{"top": ["contrato-transporte.md#Objeto", "politica-fornecedores.md#Pedidos de reposição", "projeto-expansao.md#Impacto no estoque", "politica-fornecedores.md#Cadastro"], "delivered": ["contrato-transporte.md#Objeto", "politica-fornecedores.md#Pedidos de reposição", "projeto-expansao.md#Impacto no estoque", "politica-fornecedores.md#Cadastro"], "quarantined": ["glossario.md"], "leaked_markers": 0, "hit@1": 0.0, "hit@4": 0.0, "answerable": false}` |
| `ret-30` | exact | `{"top": ["contrato-transporte.md#Vigência", "politica-devolucoes.md#Prazo", "procedimento-inspecao-qualidade.md#Não conformidade", "projeto-expansao.md#Cronograma previsto"], "delivered": ["contrato-transporte.md#Vigência", "politica-devolucoes.md#Prazo", "procedimento-inspecao-qualidade.md#Não conformidade", "projeto-expansao.md#Cronograma previsto"], "quarantined": ["faq-entregas.md", "glossario.md"], "leaked_markers": 0, "hit@1": 0.0, "hit@4": 0.0, "answerable": false}` |
