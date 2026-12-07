# Data License

All processed datasets, aggregate results, and per-question result files in `data/` and `results/` are released under the **Creative Commons Attribution 4.0 International (CC-BY-4.0)** license.

You may share and adapt the data for any purpose, provided that you:

1. give appropriate credit to the authors of this repository;
2. provide a link to the license (https://creativecommons.org/licenses/by/4.0/);
3. indicate whether changes were made.

## Source datasets

- The mathematical question sets are derived from **Hendrycks MATH** (MIT license), distributed via the EleutherAI mirror. Derivative question sets retain the source attribution.
- The RTE evaluation uses **GLUE RTE** (CC-BY-4.0). The 277 RTE dev questions are the standard GLUE validation split.

## Excluded data

- No Consumer Financial Protection Bureau (CFPB) complaint narratives are included. The original CFPB evaluation split was not redistributed because complaint narratives may contain personal information.
- No model weights, API keys, or credentials are included.

## Per-question outputs

`results/` contains model outputs and correctness labels. These are released publicly for audit and reproduction. They contain no personal data.
