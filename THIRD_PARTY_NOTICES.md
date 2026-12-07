# Third-Party Notices

This repository builds on the following third-party assets and data. Their licenses apply to the corresponding components.

## Base model

- **Qwen/Qwen3.5-4B**, revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`, licensed under **Apache-2.0**.
- Model weights are **not** included in this repository. Download them from the official Hugging Face repository and verify the pinned revision.

## Datasets

- **Hendrycks MATH** (EleutherAI `hendrycks_math` mirror), **MIT License**. The processed question sets in `data/readerplus/paired_math_*` and `data/readerplus/independent` are derivatives of this dataset.
- **GLUE RTE**, **CC-BY-4.0**. The 277 RTE dev questions were used for the judgment-base comparison.

## Libraries

PyTorch, Hugging Face Transformers, safetensors, NumPy, SciPy, and related packages are used under their own licenses (see `requirements.txt`).

## Excluded assets

- The CFPB complaint dataset is not redistributed; only aggregate and paired results are included.
- No API keys, credentials, or private user data are included.
