# Offline validation 2026-12-07

First validated against archive commit `c93590f05fab63264f3e168ee4fd7cd7073025b2`; subsequently integrated with the scope-cleanup commit `f7617294734963fa49ea0a6968be97533b5531f2`, using a clean Python 3.14 environment with `requirements-analysis.txt`.

- Re-scored 5,788 recorded model responses, including all main and completed supplementary calls used by the offline entry point.
- No scoring differences in the primary, sensitivity, retention or supplementary records. Two development records containing `8 kPa` differ from the old flags exactly as documented by the historical scoring amendment; final short-output parseability is 389/390.
- Recomputed 15 archived JSON result files: all structural values, counts and reported statistics agree. Floating-point differences below 1e-12 relative / 1e-15 absolute tolerance are allowed; the initial exact comparison showed only machine-roundoff p-value differences.
- Every file under `data/` and `results/` retained its original SHA-256 after analysis.
- No model calls, inference, training, new data collection or paid API use.

Machine-readable evidence: [checks](validation/verification.json), [scoring counts](validation/scoring_summary.json), [old-to-final scoring changes](validation/scoring_differences.json).

Native inference dependencies are restored for source completeness; GPU inference was not re-executed. Historical `run_*.py` scripts remain archived, and the portable supported entry point is `code/reproduce.py`.
