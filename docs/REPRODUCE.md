# Reproduce recorded results

## Supported offline entry point

Install `requirements-analysis.txt` in a clean virtual environment, then run `python code/reproduce.py --output reproduced` from the repository root. Output directories must be new. No API calls, downloads of model weights, training or model inference occur.

The entry point creates a separate workspace, copies archived data/results and code, restores the original relative layout, and rewrites only the copied Windows-specific ROOT constants. It does not modify source data, recorded responses or their original scoring flags. Historical scripts should be used through this entry point, not run directly against the reorganized repository layout.

The scorer's historical mathematical parser and native runtime dependencies were recovered from the authors' earlier research archive. `RESTORED_DEPENDENCIES.json` identifies the archive, source members and checksums. Lazy package imports permit CPU-only scoring without importing torch or loading a model. The scoring algorithm and statistical tests have not been redesigned.

## Outputs and acceptance

- `rescored/`: each recorded response's final score, parseability, format validity and original flags.
- `scoring_differences.json`: two known development-stage changes for `8 kPa`, at 32 and 512 tokens. No primary or supplementary scoring changes are expected.
- `scoring_summary.json`: per-file counts.
- `workspace/readerplus/`: regenerated original tables.
- `verification.json`: comparisons of regenerated JSON tables to archived tables, plus source-data checksum preservation. Integers/strings must match exactly; floating values allow relative tolerance 1e-12 and absolute tolerance 1e-15 for platform arithmetic. This is not a tolerance on effect size or scoring.

Bootstrap uses the archived Python random algorithm, seed 2026103104 and 10,000 paired resamples. Primary comparisons use Holm across two tests; retention reporting uses Holm across six. Supplementary archived JSON may contain raw p-values: manuscript-adjusted values are documented in the table map. Interaction uses paired per-question differences and a one-sample t test, as in the manuscript.

## Optional historical inference code

Original `run_*.py` scripts are preserved for methodological inspection. They require a CUDA environment, original data layout and model weights; DeepSeek E1 additionally needs an independently supplied credential. They are not part of the offline reproduction command. The restored `demo/native_qwen.py` and `demo/model_profile.py` support `SEMSTATE_MATH_MODEL_DIR` for a local checkpoint. Historical key-file references are not credentials and should be replaced locally if a researcher elects to run new calls. No inference rerun was performed or claimed for this release.

The base model is Qwen3.5-4B; the previously documented download revision is `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`. Recorded runs also contain local model/tokenizer hashes. A repository revision and local artifact hashes describe different objects; no equality between them is implied. See the paper for greedy decoding, thinking disabled and output allowances. Analysis dependency pins describe the validated reanalysis environment, not a retroactive claim about the original inference environment.
