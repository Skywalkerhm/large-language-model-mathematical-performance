# v2 scoring regression

- Gold parse success: 65/65.
- Core parser failures after v2 normalization: 1/650.
- Diagnostic parser failures after v2 normalization: 1/65.
- v2 normalization adds top-level comma tuples and a whitelisted unit suffix when the gold is numeric.
- All comparisons use the same scoring function across conditions.

## Remaining parser failures

- `paired_math_v2/intermediate_algebra/518.json` / `TEXT_NOOPT_32`: 'Final answer: 2, 3, 4, 5, 6, 7, 8, 9, 10,' (length)

## Diagnostic parser failures

- `paired_math_v2/intermediate_algebra/419.json`: 'Final answer: 1. \\frac{7}{25}' (eos)
