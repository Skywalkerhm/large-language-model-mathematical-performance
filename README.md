# Task presentation and execution paths shape LLM mathematical performance

Reproducibility package for the paper **"Task presentation and execution paths shape LLM mathematical performance"** (Mingyan Liu, Min Huang).

## What this repository contains

This release covers three lines of work that share one frozen Qwen3.5-4B backbone:

1. **Recovery experiments** — how submission instructions, drafts, and candidate answers shape mathematical accuracy.
2. **Retention experiments** — which part of a draft (leading vs trailing excerpt) preserves the benefit.
3. **Supplementary robustness experiments** — multi-model replication (DeepSeek), non-trigger cohort, budget, language, candidate order, scoring audit, and a latent-reasoning judgment base.

```
paper/     manuscript (DOCX + PDF)
code/      readerplus experiments, latent-reasoning judgment base, Pro-Binary-Latch framework
data/      processed question sets and hidden states (JSONL; no private data)
results/   aggregate tables and per-question outputs
docs/      reproduction guide, data notes, license notes
```

## Key results

**Main 2×2 (198 problems, frozen Qwen3.5-4B, 32-token brief submission)**

| Condition | Accuracy |
|---|---:|
| Question only | 9.09% |
| Question + draft | 33.84% |
| Question + candidates | 46.46% |
| Question + draft + candidates | 59.60% |

Draft gain with candidates fixed **+13.13 pp** (p = 0.00041); candidate gain with draft fixed **+25.76 pp** (p ≈ 1.1e-11); interaction **−11.62 pp** (p = 0.003).

**Retention (same 198 problems)**

| Material | Accuracy |
|---|---:|
| Full draft | 59.60% |
| Trailing excerpt (~582 tokens) | 58.59% |
| Leading excerpt (~584 tokens) | 48.48% |
| No draft | 46.46% |

Trailing − leading **+10.10 pp** (Holm-adjusted p = 0.027 across six comparisons).

**Supplementary replication (DeepSeek, 198 problems)**

Draft **+9.60 pp**, candidates **+30.30 pp**, interaction **−11.62 pp** — the factorial structure replicates on a second, stronger model.

**Latent-reasoning judgment base (MATH 4-way, 402 held-out samples)**

Direct readout 48.01%; 4 latent reasoning rounds 49.00% (Δ +1.00 pp, 95% CI [−2.74, 4.73]). On GLUE RTE dev 277: 92.42% vs 88.45% for the previous 4B judgment base.

## Reproduction

### 1. Environment

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

The experiments use a frozen **Qwen/Qwen3.5-4B** checkpoint (Apache-2.0). Model weights are not included; download the pinned revision from Hugging Face (see `docs/REPRODUCE.md`).

### 2. Main recovery and retention experiments

```bash
cd code/readerplus
python scripts/run_recovery_confirmation.py --mode smoke
python scripts/run_recovery_confirmation.py --mode primary
python scripts/run_retention_full_198.py
python scripts/analyze_recovery_confirmation.py
```

### 3. Supplementary experiments E1–E12

```bash
cd code/readerplus
python scripts/run_suppl_e1_deepseek_2x2.py
python scripts/run_suppl_e2_nontrigger_2x2.py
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

See `results/readerplus/study_supplementary/CONCLUSIONS.md` for the consolidated findings.

### 4. Latent-reasoning judgment base

```bash
cd code/latent_judgment
python scripts/extract_hidden.py --shuffles 2
python scripts/train.py
python scripts/evaluate.py
```

The selected checkpoint (`k=4`) is in `results/latent_judgment/model/latent_k4.pt`. See `code/latent_judgment/README.md`.

## Data and licensing

- Code: **Apache-2.0** (`LICENSE`).
- Processed data and results: **CC-BY-4.0** (`DATA_LICENSE.md`).
- Question sources: Hendrycks MATH (MIT), GLUE RTE (CC-BY-4.0). See `THIRD_PARTY_NOTICES.md`.
- No private consumer-complaint (CFPB) text, API keys, or raw model weights are included.

## Citation

See `CITATION.cff`.
