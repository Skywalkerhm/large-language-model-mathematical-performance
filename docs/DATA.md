# Data Dictionary

## `data/readerplus/paired_math_v2`

Question sets built from Hendrycks MATH test problems with four numeric candidates each.

| Field | Meaning |
|---|---|
| `id` | Question identifier |
| `subject` | MATH subject (algebra, geometry, number_theory, ...) |
| `question` | Problem text |
| `boxed_answer` | Reference answer |
| `candidates` | Four candidate answers |
| `candidate_canonical` | Canonical numeric forms |
| `gold_index` | Index of the correct candidate (0–3) |

`HOLDOUT800_SEALED.jsonl` is the 800-problem pool used for the recovery experiments.

## `results/readerplus`

- `reports/READERPLUS_HOLDOUT800_RQ3.jsonl`: the initial-draft source for the confirm study.
- `reports/audit/CONCLUSIONS_LOG.md`: phase conclusion log.
- `study_recovery_confirm_v1/`: 198-problem 2×2 runs (792 records) and statistics.
- `study_retention_full_v1/`: 198-problem four-policy retention runs (792 records) and statistics.
- `study_retention_tail_v1/`: the 60-problem tail-control study.
- `study_supplementary/`: E1–E12 raw outputs and statistics.
- `mechanism_audit_v2/`: retention/mutation audit.

## Field conventions

- `correct`: boolean correctness against the reference answer.
- `condition`: one of `DRAFT_OPT_32`, `DRAFT_NOOPT_32`, `EMPTY_OPT_32`, `EMPTY_NOOPT_32` (2×2) or `OFULL_OPT_32`, `O600_OPT_32`, `OTAIL_OPT_32`, `EMPTY_OPT_32` (retention).
- `stop_reason`: `eos` or `length`.

Final-scoring version changes are documented in REPRODUCE.md; preserve original per-call flags when reading historical data.
