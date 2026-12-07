# Recovery v2 smoke check

- Status: **PASS**
- Runs: 100/100
- Gate: each condition n=10, format-valid final submission >= 90%, length_stop < 20%

| Condition | Submit | Submit rate | Parsed | Correct | Length stop | Mean out tokens | Mean s | Pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| DRAFT_OPT_32 | 10/10 | 100.0% | 10/10 | 7/10 | 0/10 | 11.1 | 0.78 | PASS |
| DRAFT_NOOPT_32 | 10/10 | 100.0% | 10/10 | 4/10 | 0/10 | 10.0 | 0.73 | PASS |
| EMPTY_OPT_32 | 10/10 | 100.0% | 10/10 | 3/10 | 0/10 | 10.4 | 0.66 | PASS |
| EMPTY_NOOPT_32 | 10/10 | 100.0% | 10/10 | 2/10 | 0/10 | 9.9 | 0.60 | PASS |
| TEXT_OPT_32 | 10/10 | 100.0% | 10/10 | 5/10 | 0/10 | 10.5 | 0.76 | PASS |
| TEXT_NOOPT_32 | 10/10 | 100.0% | 10/10 | 2/10 | 0/10 | 9.5 | 0.72 | PASS |
| DRAFT_OPT_512 | 10/10 | 100.0% | 10/10 | 7/10 | 0/10 | 11.1 | 0.79 | PASS |
| DRAFT_NOOPT_512 | 10/10 | 100.0% | 10/10 | 4/10 | 0/10 | 10.0 | 0.73 | PASS |
| EMPTY_OPT_512 | 10/10 | 100.0% | 10/10 | 3/10 | 0/10 | 10.4 | 0.62 | PASS |
| EMPTY_NOOPT_512 | 10/10 | 100.0% | 10/10 | 2/10 | 0/10 | 9.9 | 0.60 | PASS |

## Raw samples

### DRAFT_OPT_32

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 4096 \sqrt{2}
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 6
```

### DRAFT_NOOPT_32

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 1
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 6
```

### EMPTY_OPT_32

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 4096 \sqrt{2}
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 4
```

### EMPTY_NOOPT_32

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 1
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 0
```

### TEXT_OPT_32

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 4096 \sqrt{2}
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 4
```

### TEXT_NOOPT_32

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 1
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 0
```

### DRAFT_OPT_512

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 4096 \sqrt{2}
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 6
```

### DRAFT_NOOPT_512

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 1
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 6
```

### EMPTY_OPT_512

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 4096 \sqrt{2}
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 4
```

### EMPTY_NOOPT_512

- `paired_math_v2/precalculus/474.json` (eos):
```text
Final answer: 1
```
- `paired_math_v2/intermediate_algebra/82.json` (eos):
```text
Final answer: 0
```
