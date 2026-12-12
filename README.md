# Candidate answers change the value of reusing unfinished mathematical drafts in a language model

**Min Huang and Mingyan Liu**

[Manuscript v31](paper/v31/Manuscript_v31.md) · [PDF](paper/v31/Manuscript_v31.pdf) · [Word](paper/v31/Manuscript_v31.docx) · [S1 Appendix](paper/v31/S1_Appendix_v31.md) · [S2 paired data and code](paper/v31/S2_File/) · [Earlier preprint](https://arxiv.org/abs/2611.11102)

In 198 problems with interrupted initial responses, retaining the draft produced 56 gains and 7 losses without candidates, and 39 gains and 13 losses with candidates. Only 26 gains were shared. The cross-tabulation is exploratory. This revision uses the same experimental records.

## Reproduce Tables 1–3 and the interaction

With requirements-analysis.txt installed, run the following from the repository root using a fresh output directory.

    python paper/v31/S2_File/reproduce_v31.py check_v31 .

The script checks the paired data against the archived records. Compare the results with [expected outputs](paper/v31/S2_File/expected/). The [table map](docs/PAPER_TABLE_MAP.md) identifies the sources of the additional comparisons.

## Reproduce the paper offline

Python 3.11–3.14 is recommended. No GPU, model weights or API key is needed to re-score the recorded answers and recompute the tables.

```bash
python -m venv .venv
# Activate .venv using your platform's activation command.
python -m pip install -r requirements-analysis.txt
python code/reproduce.py --output reproduced
```

Use a new output directory for each run. The command preserves `data/` and `results/`, reconstructs the original folder layout in a disposable copy, re-scores 5,788 recorded outputs and reruns the archived statistical analyses. Outputs include `verification.json`, `scoring_summary.json`, `scoring_differences.json`, per-record final scores under `rescored/`, and reconstructed tables under `workspace/readerplus/`. See [reproduction guide](docs/REPRODUCE.md), [table map](docs/PAPER_TABLE_MAP.md) and [validation report](docs/VALIDATION_20261207.md).

## What the records support

On the same 198 failed-initial-submission problems, correct counts are 18 with the question alone, 67 with its draft, 92 with candidate answers, and 118 with both. With candidates fixed, drafts add 13.13 percentage points; with drafts fixed, candidates add 25.76 points. The corresponding Holm-adjusted exact McNemar p-values are 0.00040954 and 1.1291e-11. The accuracy-scale interaction is −11.62 points.

Retaining a trailing excerpt yields 116 correct answers, compared with 96 for a leading excerpt; the paired difference is 10.10 points (six-comparison Holm p=0.02722). Full drafts yield 118 and no draft 92. These are conditional recovery results, not estimates of general mathematical accuracy or proof of a unique internal reasoning mechanism.

The second completion model uses the same fixed original drafts. Non-triggering-cohort, budget, candidate-order and instruction-language checks are provided in the supplementary materials.

## Scoring versions

Raw development records retain the original parser flags. Final scoring accepts `Final answer: 8 kPa` under the documented numeric unit-suffix rule. This produces 389/390 parseable short-output calls, while all 390 are format-valid. The reproduction command exports both original and final fields and reports the two affected development records (one each at 32 and 512 tokens); raw outputs are never rewritten.

## Repository scope

- `paper/`: current manuscript and supplementary appendix; old v19 in `paper/archive/`.
- `data/readerplus/` and `results/readerplus/`: archived questions, materials, calls and analyses.
- `code/readerplus/`: original experiment and analysis scripts.
- `code/semstate_math_lab/`: recovered source dependencies, with [archive provenance](docs/RESTORED_DEPENDENCIES.json).
- `code/reproduce.py`: supported portable offline entry point.

Only the recovery, retention and supplementary analyses used by this paper belong to this release. Earlier unrelated studies have been removed from the current tree and remain in Git history.

## Licensing and citation

Code is Apache-2.0. Author-produced processed data/results are offered under CC-BY-4.0, subject to underlying third-party rights; see [data license](DATA_LICENSE.md) and [third-party notices](THIRD_PARTY_NOTICES.md). Citation metadata is in [CITATION.cff](CITATION.cff). The preprint is [arXiv:2611.11102](https://arxiv.org/abs/2611.11102).
