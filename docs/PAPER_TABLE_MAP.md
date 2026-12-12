# Manuscript v31 to data map

Run `python paper/v31/S2_File/reproduce_v31.py check_v31 .` in the repository root. The input scoring files and original experiments are unchanged from 07878f830d43f29551d5fa4f3ae0a1dc6f5f5845.

| Result | Scores in S2 paired.csv | Output |
|---|---|---|
| Table 1, four contrasts | both, draft, candidates, question | table1.csv |
| Table 2, exploratory | rows draft minus question, columns both minus candidates | table2.csv |
| Secondary interaction | column effect minus row effect | interaction.csv |
| Table 3, six retention contrasts | full, beginning, end, empty | table3.csv |

S1 Sections A and B cover selection and scoring. Section C reports the added 138 problems. Section D and the main order comparison use the E5 records. Sections E and F document exploratory and supplementary analyses. Section G gives the statistical implementation.

Paths below are under `results/readerplus/`. Recompute them with the single command in REPRODUCE.md; regenerated paths retain the same suffix under `reproduced/workspace/readerplus/`.

| Paper result | Recorded evidence | Analysis |
|---|---|---|
| Development submission protocol | `study_recovery_core_v1/development/completion_runs.jsonl`; v2 counterpart | `analyze_recovery_study_v2.py`; final v2 scoring exported in `rescored/` |
| Main four-condition rates, paired effects and sensitivity | `study_recovery_confirm_v1/development/{primary_runs,sensitivity_runs,questions}.jsonl` | `analyze_recovery_confirmation.py`; `development/tables/results.json` |
| Full/leading/trailing/no-draft retention and contingency tables | `study_retention_full_v1/raw/completion_runs.jsonl`; `materials/retention_materials.jsonl` | `analyze_retention_full_198.py`; `tables/retention_198_results.json` |
| Second completion model | `study_supplementary/e1/raw/e1_runs.jsonl` | `analyze_suppl_e1.py`; `e1/e1_results.json` |
| Parseable-initial-submission cohort | `study_supplementary/e2/raw/e2_runs.jsonl` | `analyze_suppl_2x2_generic.py`; `e2/e2_results.json` |
| Budget 256 | `study_supplementary/e4/raw/e4_runs.jsonl` | generic factorial analysis; `e4/e4_256_results.json` |
| Candidate positions | `study_supplementary/e5/raw/e5_runs.jsonl`; `e5/order_map.json` | `analyze_suppl_e5_position.py` |
| Tail edits | `study_supplementary/e6/raw/e6_runs.jsonl`; variants | pairwise analysis; `e6/e6_orig_vs_{para,mut}.json` |
| No candidates at 512 tokens | `study_supplementary/e7/raw/e7_runs.jsonl` | pairwise analysis; `e7/e7_results.json` |
| English instructions | `study_supplementary/e12/raw/e12_runs.jsonl` | generic factorial analysis; `e12/e12_results.json` |
| Localization / noninferiority / overlap / notation checks | `study_supplementary/e{3,8,10,11}` plus main and retention records | corresponding `analyze_suppl_e*.py` scripts |

Original supplementary factorial scripts export unadjusted test p-values. To recover the manuscript's two-test Holm values: sort the two p-values, multiply the smaller by two (cap at 1), then take the maximum of that adjusted value and the larger p-value for the second test. Do not apply the retention six-test family to these two-test comparisons.

The original historical reports sometimes use stronger interpretations than the current paper. Use the manuscript and S1 Appendix for the final claims; original reports are retained as archival records.
