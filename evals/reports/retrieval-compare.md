# Eval comparison: retrieval

| Metric | knn | hybrid | rerank |
|---|---|---|---|
| hit@1 | 0.969 | 0.969 | 0.938 |
| hit@4 | 1 | 1 | 0.938 |
| mrr | 0.984 | 0.984 | 0.938 |
| answerable@4 | 0.969 | 0.969 | 0.938 |
| leaks | 0 | 0 | 0 |
| latency_p50_s | 0.006 | 0.006 | 108.588 |
| latency_p95_s | 0.007 | 0.008 | 117.016 |

## Cases where they disagree (1)

| Case | Expected | knn | hybrid | rerank |
|---|---|---|---|---|
| `ret-30` |  | ✓  | ✓  | ✗  |
