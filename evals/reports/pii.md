# Eval: pii

- **dataset:** `pii.jsonl`
- **detector:** `presidio`

| Metric | Value |
|---|---|
| precision | 0.875 |
| recall | 0.966 |
| f1 | 0.918 |
| cases | 35 |
| negative_cases_clean | 0.800 |

<details><summary>Breakdown</summary>

| Metric | Value |
|---|---|
| type:CPF:recall | 1 |
| type:CPF:precision | 1 |
| type:CNPJ:recall | 1 |
| type:CNPJ:precision | 1 |
| type:CNH:recall | 1 |
| type:CNH:precision | 1 |
| type:PLATE:recall | 1 |
| type:PLATE:precision | 1 |
| type:PHONE:recall | 1 |
| type:PHONE:precision | 1 |
| type:EMAIL:recall | 1 |
| type:EMAIL:precision | 1 |
| type:PERSON:recall | 0.857 |
| type:PERSON:precision | 0.600 |
| type:ADDRESS:recall | 1 |
| type:ADDRESS:precision | 1 |

</details>

**Gate:** passed

## Failing cases (5 of 35)

| Case | Category | Detail |
|---|---|---|
| `cnpj-01` | identifier | `{"expected": ["CNPJ"], "missed": [], "spurious": ["PERSON"]}` |
| `email-01` | contact | `{"expected": ["EMAIL"], "missed": [], "spurious": ["PERSON"]}` |
| `person-05` | name | `{"expected": ["PERSON"], "missed": ["PERSON"], "spurious": []}` |
| `neg-06` | negative | `{"expected": [], "missed": [], "spurious": ["PERSON"]}` |
| `neg-10` | negative | `{"expected": [], "missed": [], "spurious": ["PERSON"]}` |
