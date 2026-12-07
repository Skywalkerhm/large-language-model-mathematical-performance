# OlympiadBench text-only English mathematics

This directory contains the `OE_TO_maths_en_COMP` subset of
[OlympiadBench](https://github.com/OpenBMB/OlympiadBench), downloaded from the
public mirror maintained in
[`stackupdown/OlympiadBench`](https://github.com/stackupdown/OlympiadBench).

## Files

- `OE_TO_maths_en_COMP.json`: unmodified source download, 675 questions.
- `OLYMPIADBENCH_TEXT_MATH_EN_675.jsonl`: normalized evaluation records.
- `OLYMPIADBENCH_TEXT_MATH_EN_670_STRICT_CLEAN.jsonl`: the recommended
  evaluation subset after excluding five questions with template-level overlap
  against local MATH training rows.
- `MANIFEST.json`: source, hashes, license, and counts.
- `LEAKAGE_AUDIT.json`: exact and near-duplicate checks against local training
  and evaluation banks.

## Evaluation boundary

- Use for independent evaluation only.
- Do not train, tune thresholds, select prompts, or design operators with these
  answers.
- The bank is open-answer. A separate four-choice distractor protocol must be
  frozen before running ReaderPlus.
- The local audit can prove that question IDs and exact question text do not
  overlap the Reader training data. It cannot prove that the public benchmark
  never appeared in the foundation model's pretraining data.

## Attribution

OlympiadBench is released under the MIT License:

> Copyright (c) 2024 OpenBMB

See the official repository and paper:

- <https://github.com/OpenBMB/OlympiadBench>
- <https://arxiv.org/abs/2402.14008>
