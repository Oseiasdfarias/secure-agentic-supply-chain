# Eval: memory

- **store:** `semantic (bge-m3)`

| Metric | Value |
|---|---|
| hit@1 | 0.826 |
| hit@5 | 1 |
| mrr | 0.902 |
| duplicates | 0.125 |
| wrong_merges | 0 |
| consolidation_accuracy | 0.938 |

**Gate:** passed

## Failing cases (5 of 39)

| Case | Category | Detail |
|---|---|---|
| `r-an-03` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `r-an-04` | recall | `{"expected": "rank 1", "got": "rank 4"}` |
| `r-su-04` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `r-su-07` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `c-same-03` | same | `{"expected": "1 record", "got": "2 records"}` |
