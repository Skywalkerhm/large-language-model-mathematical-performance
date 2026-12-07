# Reproduction Guide

## Hardware and software

- NVIDIA GPU with at least 16 GB VRAM (the 4B backbone is loaded in bf16).
- Python 3.11+; CUDA 12.x; PyTorch 2.7+.
- Windows was used for the reported runs; Linux should work with the same commands.

## 1. Get the base model

```bash
huggingface-cli download Qwen/Qwen3.5-4B --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a --local-dir models/4b
```

The scripts expect the model at `multi_question_decision_v1_20261014/runtime/models/4b` in the original workspace. Either recreate that path or set `SEMSTATE_MATH_MODEL_DIR` / edit the `MODEL` constant in the scripts to point at your download.

## 2. Main recovery experiment (198 problems)

```bash
cd code/readerplus
python scripts/run_recovery_confirmation.py --mode smoke
python scripts/run_recovery_confirmation.py --mode primary
python scripts/run_recovery_confirmation.py --mode sensitivity
python scripts/analyze_recovery_confirmation.py
```

Outputs: `results/readerplus/study_recovery_confirm_v1/development/primary_runs.jsonl` (792 records) and `tables/results.json`.

## 3. Retention experiment (198 problems, four policies)

```bash
cd code/readerplus
python scripts/run_retention_full_198.py
python scripts/analyze_retention_full_198.py
```

Outputs: `results/readerplus/study_retention_full_v1/raw/completion_runs.jsonl` (792 records) and `tables/retention_198_results.json`.

## 4. Supplementary experiments E1–E12

See `results/readerplus/study_supplementary/CONCLUSIONS.md` for the exact commands and findings. The main entry points:

```bash
cd code/readerplus
python scripts/run_suppl_e1_deepseek_2x2.py        # DeepSeek 2x2 (requires DEEPSEEK key)
python scripts/run_suppl_e2_nontrigger_2x2.py      # non-trigger cohort
python scripts/run_suppl_e4_budget.py --budgets 256
python scripts/run_suppl_e5_position.py
python scripts/run_suppl_e6_mechanism.py
python scripts/run_suppl_e7_openended.py
python scripts/run_suppl_e12_language.py
python scripts/analyze_suppl_e3_localize.py
python scripts/analyze_suppl_e8_noninferior.py
python scripts/analyze_suppl_e10_overlap.py
python scripts/analyze_suppl_e11_scoring.py
```

DeepSeek is only used for E1. The key is read from `key.rtf` in the original workspace; substitute your own key file or environment variable.

## 5. Latent-reasoning judgment base

```bash
cd code/latent_judgment
python scripts/extract_hidden.py --shuffles 2
python scripts/train.py
python scripts/evaluate.py
```

Expected: 1,600 examples (800 questions × 2 shuffles), 599 train / 201 validation questions. Results are written to `results/latent_judgment/reports/`.

The selected checkpoint is `results/latent_judgment/model/latent_k4.pt`. To serve it:

```bash
python scripts/serve.py --port 8793
curl -X POST http://127.0.0.1:8793/evaluate -H "Content-Type: application/json" -d '{"context":"What is 2+2?","questions":[{"id":"q1","question":"Which option gives the correct final answer?","options":["3","4","5","6"]}]}'
```

## 6. Notes

- All model runs are greedy (`do_sample=False`) with thinking disabled.
- The scoring function is `code/readerplus/scripts/recovery_v2_scoring.py::score_final_answer`.
- The statistical protocol is exact McNemar + paired percentile bootstrap (seed 2026103104, 10,000 resamples) + Holm correction.
