# Confirmation smoke check

- Status: **PASS**
- Runs: 40/40

| Condition | Submit | Parsed | Correct | Length | Mean tokens | Mean s | Pass |
|---|---:|---:|---:|---:|---:|---:|---|
| DRAFT_OPT_32 | 10/10 | 10/10 | 10/10 | 0/10 | 11.50 | 0.870 | PASS |
| DRAFT_NOOPT_32 | 10/10 | 10/10 | 6/10 | 0/10 | 10.00 | 0.762 | PASS |
| EMPTY_OPT_32 | 10/10 | 10/10 | 6/10 | 0/10 | 11.50 | 0.671 | PASS |
| EMPTY_NOOPT_32 | 10/10 | 10/10 | 0/10 | 0/10 | 9.80 | 0.592 | PASS |

## Raw samples

### DRAFT_OPT_32

- `paired_math_v2/geometry/60.json` (eos): 'Final answer: 2 \\sqrt{3}'
- `paired_math_v2/geometry/410.json` (eos): 'Final answer: 72'

### DRAFT_NOOPT_32

- `paired_math_v2/geometry/60.json` (eos): 'Final answer: 2'
- `paired_math_v2/geometry/410.json` (eos): 'Final answer: 72'

### EMPTY_OPT_32

- `paired_math_v2/geometry/60.json` (eos): 'Final answer: 2\\sqrt{3}'
- `paired_math_v2/geometry/410.json` (eos): 'Final answer: 72'

### EMPTY_NOOPT_32

- `paired_math_v2/geometry/60.json` (eos): 'Final answer: 2'
- `paired_math_v2/geometry/410.json` (eos): 'Final answer: 36'
