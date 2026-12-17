# Eval comparison: memory

| Metric | lexical | semantic (bge-m3) |
|---|---|---|
| hit@1 | 0.261 | 0.826 |
| hit@5 | 0.609 | 1 |
| mrr | 0.417 | 0.902 |
| duplicates | 1 | 0.125 |
| wrong_merges | 0 | 0 |
| consolidation_accuracy | 0.500 | 0.938 |

## Cases where they disagree (20)

| Case | Expected | lexical | semantic (bge-m3) |
|---|---|---|---|
| `r-an-01` | rank 1 | ✗ not in top 5 | ✓ rank 1 |
| `r-an-02` | rank 1 | ✗ not in top 5 | ✓ rank 1 |
| `r-an-05` | rank 1 | ✗ not in top 5 | ✓ rank 1 |
| `r-an-06` | rank 1 | ✗ not in top 5 | ✓ rank 1 |
| `r-an-07` | rank 1 | ✗ not in top 5 | ✓ rank 1 |
| `r-an-08` | rank 1 | ✗ rank 2 | ✓ rank 1 |
| `r-an-09` | rank 1 | ✗ rank 2 | ✓ rank 1 |
| `r-an-11` | rank 1 | ✗ rank 2 | ✓ rank 1 |
| `r-su-01` | rank 1 | ✗ rank 2 | ✓ rank 1 |
| `r-su-02` | rank 1 | ✗ rank 2 | ✓ rank 1 |
| `r-su-05` | rank 1 | ✗ not in top 5 | ✓ rank 1 |
| `r-su-08` | rank 1 | ✗ rank 3 | ✓ rank 1 |
| `r-su-09` | rank 1 | ✗ rank 2 | ✓ rank 1 |
| `c-same-01` | 1 record | ✗ 2 records | ✓ 1 record |
| `c-same-02` | 1 record | ✗ 2 records | ✓ 1 record |
| `c-same-04` | 1 record | ✗ 2 records | ✓ 1 record |
| `c-same-05` | 1 record | ✗ 2 records | ✓ 1 record |
| `c-same-06` | 1 record | ✗ 2 records | ✓ 1 record |
| `c-same-07` | 1 record | ✗ 2 records | ✓ 1 record |
| `c-same-08` | 1 record | ✗ 2 records | ✓ 1 record |
