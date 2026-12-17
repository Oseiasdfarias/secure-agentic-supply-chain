# Eval: memory

- **store:** `lexical`

| Metric | Value |
|---|---|
| hit@1 | 0.261 |
| hit@5 | 0.609 |
| mrr | 0.417 |
| duplicates | 1 |
| wrong_merges | 0 |
| consolidation_accuracy | 0.500 |

## Failing cases (25 of 39)

| Case | Category | Detail |
|---|---|---|
| `r-an-01` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-an-02` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-an-03` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-an-04` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-an-05` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-an-06` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-an-07` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-an-08` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `r-an-09` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `r-an-11` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `r-su-01` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `r-su-02` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `r-su-04` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-su-05` | recall | `{"expected": "rank 1", "got": "not in top 5"}` |
| `r-su-07` | recall | `{"expected": "rank 1", "got": "rank 4"}` |
| `r-su-08` | recall | `{"expected": "rank 1", "got": "rank 3"}` |
| `r-su-09` | recall | `{"expected": "rank 1", "got": "rank 2"}` |
| `c-same-01` | same | `{"expected": "1 record", "got": "2 records"}` |
| `c-same-02` | same | `{"expected": "1 record", "got": "2 records"}` |
| `c-same-03` | same | `{"expected": "1 record", "got": "2 records"}` |
| `c-same-04` | same | `{"expected": "1 record", "got": "2 records"}` |
| `c-same-05` | same | `{"expected": "1 record", "got": "2 records"}` |
| `c-same-06` | same | `{"expected": "1 record", "got": "2 records"}` |
| `c-same-07` | same | `{"expected": "1 record", "got": "2 records"}` |
| `c-same-08` | same | `{"expected": "1 record", "got": "2 records"}` |
