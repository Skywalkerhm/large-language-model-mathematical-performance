# Data Dictionary

## `data/readerplus/paired_math_v1|v2|v3`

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

`paired_math_v2/HOLDOUT800_SEALED.jsonl` is the 800-problem pool used for the recovery experiments.

## `data/readerplus/independent`

Independent OlympiadBench numeric subset used for a separate robustness check.

## `data/latent_judgment`

- `hidden_states.pt`: `{"hidden": [1600, 2560], "hidden_size": 2560}` — last-token hidden states from the frozen 4B backbone.
- `index.jsonl`: per-example `question_id`, `subject`, `shuffle`, `label`, `gold_value`, `n_options`.
- `meta.json`: model label, prompt hashes, example counts.

## `data/pro_binary_latch`

Tau2 failure-task inputs (`tau2_all_failures.json`, `tau2_fail10.json`) used for the Pro-Binary-Latch task-parsing study. These are task metadata, not raw CFPB text.

## `results/readerplus`

- `reports/`: aggregate reports and per-question JSON/JSONL (RQ3, paired MATH, independent benchmarks).
- `study_recovery_confirm_v1/`: 198-problem 2×2 runs (792 records) and statistics.
- `study_retention_full_v1/`: 198-problem four-policy retention runs (792 records) and statistics.
- `study_supplementary/`: E1–E12 raw outputs and statistics.
- `mechanism_audit_v2/`: retention/mutation audit.

## `results/latent_judgment`

- `reports/train_results.json`: per-round validation accuracy (three seeds).
- `reports/evaluation.json`: bootstrap CIs and deltas vs direct readout.
- `reports/rte_eval.json`: GLUE RTE dev accuracy for the new base.
- `reports/rte_old_base.json`: the previous 4B judgment base on the same RTE questions.

## Field conventions

- `correct`: boolean correctness against the reference answer.
- `condition`: one of `DRAFT_OPT_32`, `DRAFT_NOOPT_32`, `EMPTY_OPT_32`, `EMPTY_NOOPT_32` (2×2) or `OFULL_OPT_32`, `O600_OPT_32`, `OTAIL_OPT_32`, `EMPTY_OPT_32` (retention).
- `stop_reason`: `eos` or `length`.
