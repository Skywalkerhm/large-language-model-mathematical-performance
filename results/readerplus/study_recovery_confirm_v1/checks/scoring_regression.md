# Confirmation scoring regression

- Gold parse success: 201/201.
- Primary parser failures: 3/792.
- Sensitivity parser failures: 2/12.
- Added ratio-pair parsing (`1:2`) and grouped-integer parsing (`50,625`) after a mid-run gold-format failure.
- The model prompt and scheduled requests were unchanged.

## Primary parser failures

- `paired_math_v2/geometry/135.json` / `DRAFT_NOOPT_32`: 'Final answer: 2ab' (eos)
- `paired_math_v2/precalculus/406.json` / `EMPTY_NOOPT_32`: 'Final answer: 0, \\frac{\\pi}{7}, \\frac{2\\pi}{7}, \\frac{3\\pi}{7}, \\' (length)
- `paired_math_v2/precalculus/406.json` / `DRAFT_NOOPT_32`: 'Final answer: \\frac{5\\pi}{12}, \\frac{11\\pi}{12}, \\frac{17\\pi}{' (length)
