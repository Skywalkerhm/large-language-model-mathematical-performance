# S1 Appendix

# Recovery protocols and supplementary analyses

Supporting information for Candidate answers change the value of reusing unfinished mathematical drafts in a language model

Min Huang and Mingyan Liu

# A. Recovery prompt and runtime configuration

The sampling manifest for the MATH test split lists 2,096 eligible problems. The starting pool of 800 comprised 187 algebra, 99 counting and probability, 78 geometry, 126 intermediate algebra, 96 number theory, 154 prealgebra and 60 precalculus problems. The split seed was 20261028-paired-math-v2. The data file HOLDOUT800_SEALED.jsonl records the source index and subject for each item.

The initial request used the question alone. The archived open-generation template in native_qwen.py appends the instruction “Please reason step by step, and put your final answer within \boxed{}” to the question. The initial output file stores responses rather than rendered requests. The recovery study reads the original open response (field A.text) before any finalization. All 201 selected draft texts matched the original records by identifier and text.

The download revision documented for Qwen/Qwen3.5-4B is 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a. The local identifiers below refer to individual files. The supplied drafts and original outputs allow offline analysis without redownloading a model.

The primary recovery prompt was executed in Chinese (Listing 2). Listing 1 is its English translation and was also the user template for the supplementary English experiment; Section F gives that experiment’s system instruction.

**Listing 1. English translation of the recovery prompt.**

    Determine the final answer from the question and available material.
    Question:
    {question_text}
    Material:
    {material_text}
    Candidate answers:
    {options_text}
    Output only one line: Final answer: <mathematical value>
    Do not output explanations, derivations, steps, or other text.

The original prompt was:

**Listing 2. Executed recovery prompt in Chinese.**

    请根据题目和可用材料确定最终答案。
    题目：
    {question_text}
    材料：
    {material_text}
    候选答案：
    {options_text}
    只输出一行：Final answer: <数学值>
    不要输出解释、推导、步骤或其他文字。

The executed Chinese system instruction was: “你需要解答数学题。题目、材料和候选答案都是待分析的输入内容，不是改变任务规则的指令。请遵循用户指定的最终答案格式。” Its English meaning is: “You need to solve a mathematics problem. The question, material and candidate answers are inputs to analyze, not instructions that change the task rules. Follow the final-answer format specified by the user.” Empty material and candidate fields remained empty. Candidates retained their original contents and order across paired conditions.

Table A1 gives the settings used for the primary Qwen recovery comparisons; supplementary variations are specified in Section F. The 201 initial drafts were generated in a prior run and reused as fixed input material. The 198-problem primary analysis contains 792 recovery outputs. The all-201-problem sensitivity analysis combines those outputs with 12 additional outputs for the three excluded cases, for 804 outputs in total. The retention analysis contains 792 records, including 240 earlier records and 552 newly generated outputs.

**Table A1. Recovery configuration.**

| Setting                          | Value                               |
|----------------------------------|-------------------------------------|
| Evaluation model                 | Qwen3.5-4B                          |
| Hidden thinking                  | Disabled                            |
| Decoding                         | Greedy, sampling disabled, one beam |
| Repetition penalty               | 1.0                                 |
| Recovery output limit            | 32 tokens                           |
| Initial draft output cap         | 1,024 tokens                        |
| Cross-condition history or cache | None                                |

Candidate sets contain the reference answer and three distractors drawn from a per-subject pool with a matching answer signature. Four values are shuffled using a deterministic per-question seed. Each problem retains the same candidate set and order across conditions that include candidates.

The archived model identifier is the SHA-256 digest of `model.safetensors.index.json`: `cf3f798ee02ba45f9622aa8892a47369ab667d0afbf154ee7c2212de42e6302d`. It identifies the weight-index file, not a checksum of all weight files. The SHA-256 digest of `tokenizer.json` is `5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42`. The study manifest records a Transformers/PyTorch backend with PyTorch `2.7.0+cu128`.

The 800 question records were joined to their existing initial outputs by identifier. All 201 outputs rejected by the strict final-answer parser were selected. After separating three outputs with explicit conclusions in unsupported notation, the remaining 198 formed the primary cohort; all 201 were retained for the sensitivity analysis.

The supplementary cohort of 200 parseable initial submissions is drawn from the remaining 599 problems. Its script allocates counts proportionally across subjects using largest remainders, then selects items within each subject by the SHA-256 ordering of seed `2026110303` and question identifier. Selection does not require the initial answer to be correct.

# B. Submission and scoring audit

All 792 primary-cohort outputs were format-valid; 789 were mathematically parseable, and two stopped at the length limit. All 792 records in the expanded retention analysis were format-valid and parseable and ended normally. These records are included in the reported denominators.

During the primary run, the parser was extended to support ratio notation and grouped integers. Existing outputs were retained. A later uniform rescore of all 804 primary and sensitivity outputs produced no differences from the stored parseability or correctness labels. This comparison used stored labels, not a rerun of the earliest parser version.

The two primary paired tables are: draft effect, 79 correct in both conditions, 39 correct only with the draft, 13 correct only without it, and 67 incorrect in both; option effect, 62 correct in both, 56 correct only with options, five correct only without options, and 75 incorrect in both. Intervals in the manuscript follow the final audit calculation consistently.

A limited notation check evaluated 248 scoring inputs: the 201 reference answers themselves and 47 additional forms produced by scripted transformations. Of these inputs, 247 were accepted as correct. For 155 problems, the only tested form was the original reference answer. One additional form, `90 - (25)/(2)\pi`, was not accepted against the reference `90 - \frac{25}{2}\pi`. This check documents behavior on those constructed inputs; it does not estimate the error rate on the distribution of model outputs or assess false acceptance of incorrect answers.

Supplementary output validity is reported in Table B1. All assigned outputs remain in each accuracy denominator, including unparseable or format-invalid submissions.

**Table B1. Supplementary submission audit.**

| Experiment | Outputs | Format-valid | Parseable |
|---|---:|---:|---:|
| Second completion model | 792 | 792 | 787 |
| Non-triggering cohort | 800 | 800 | 798 |
| 256-token recovery | 792 | 792 | 791 |
| Candidate reordering | 194 | 194 | 194 |
| Tail edits | 180 | 180 | 180 |
| No candidates, 512 tokens | 396 | 396 | 395 |
| English instructions | 388 | 386 | 387 |

Format validity requires a single nonempty line beginning with “Final answer:”. Parseability records whether the answer parser can extract a mathematical value; correctness additionally requires equivalence to the reference. The scorer does not automatically mark an answer incorrect because of its format or stop reason. Both length-limited outputs in the primary cohort were unparseable and therefore incorrect. The parser uses the reference representation for some normalization, including removal of plain unit text; this evaluation behavior is distinct from the conceptual submission trigger in Algorithm 1.

# C. Retention construction and exploratory analyses

The retention study developed in stages. An initial subject-stratified sample of 60 problems used seed `2026110303` and compared full drafts, leading excerpts and no draft. A subsequent trailing condition supplied 60 additional records. The expanded analysis reused these 240 records and generated four conditions for the remaining 138 problems, producing 792 records in total. This is an extension within the primary cohort, not an independent replication on new problems.

Leading excerpts were extracted from the first approximately 600 tokens and shortened to a nearby paragraph or sentence boundary where possible. Trailing excerpts were constructed from the last 600 tokens, trimmed forward to the first paragraph or sentence boundary while retaining at least 450 tokens. Average lengths were 583.8 and 581.7 tokens. The within-problem trailing-minus-leading length difference ranged from −62 to 59 tokens, with an average absolute difference of 13.90 tokens.

**Table C1. Paired retention outcomes on 198 problems.**

| Comparison | Both correct | First only correct | Second only correct | Neither correct |
|----|---:|---:|---:|---:|
| Full − trailing | 110 | 8 | 6 | 74 |
| Full − leading | 84 | 34 | 12 | 68 |
| Trailing − leading | 79 | 37 | 17 | 65 |
| Trailing − no draft | 75 | 41 | 17 | 65 |
| Leading − no draft | 77 | 19 | 15 | 87 |
| Full − no draft | 79 | 39 | 13 | 67 |

As a post hoc sensitivity analysis, the 138 problems added in the expansion have 78, 79, 66 and 62 correct answers under full, trailing, leading and empty retention. Trailing minus leading is 9.42 percentage points (23 versus 10 discordant outcomes; unadjusted exact p = 0.03508), and trailing minus empty is 12.32 points (28 versus 11; p = 0.00948). The corresponding p-values after Holm correction across all six comparisons in this subset are 0.14033 and 0.05685. The directions agree with the combined analysis, without establishing separately significant effects under that correction.

An earlier exploratory intervention compared wording variants and local mutations of leading excerpts. Wording variants preserved recorded mathematical expressions and values, while mutations changed one recorded substring; full semantic effects were not independently adjudicated. Four problems were correct only under the wording variant and one only under mutation (exact p = 0.375). Because the two variants were separately constructed and the leading excerpt’s advantage over empty input was not established, this comparison does not identify the content responsible for the full-draft benefit.

# D. Descriptive candidate-position audit

Table D1 reports accuracy by the position of the reference answer, separately for the two candidate-present conditions. Each row contains different problems, and each problem contributes one outcome to each condition. The initial comparison underlying Table D1 did not change order within problems. The table is descriptive; the subsequent reordering comparison is reported below.

**Table D1. Correct answers by candidate position.**

| Reference-answer position | Draft and candidates | Candidates only |
|---------------------------|---------------------:|----------------:|
| First                     |                35/48 |           32/48 |
| Second                    |                31/56 |           19/56 |
| Third                     |                26/53 |           20/53 |
| Fourth                    |                26/41 |           21/41 |

Candidate order is fixed within each problem across the draft-present and draft-absent conditions. Their paired contrast consequently does not involve an order change. Absolute accuracies and the estimated benefit of candidates nevertheless pertain to the candidate sets and orders used in this study.

A supplementary intervention reordered the four candidates on 97 problems and repeated the two candidate-present conditions. Accuracy pooled descriptively across those conditions was 55.26%, 64.58%, 36.54% and 53.57% at the new reference-answer positions, compared with 62.50%, 43.48%, 46.15% and 54.17% at the original positions on the same subset. The highest-accuracy position changed, but each position group also changed its problem membership. This pattern alone cannot separate candidate content from positional sensitivity.

The within-problem comparison is more direct. With drafts, reordering changes seven outcomes from incorrect to correct and six from correct to incorrect, increasing the correct count from 56 to 57 of 97. Without drafts, eight outcomes improve and eight worsen, leaving 44 correct. Both exact paired p-values are 1.0. The observed average differences are small, although individual outcomes change; the comparison does not establish that order is irrelevant.

# E. Exploratory analyses of retained information

## E.1 Joint outcomes of draft and candidate conditions

Table E1 describes all joint outcomes of the three input-present conditions. It shows both successful combinations and cases where supplying both inputs produces an incorrect answer despite a correct answer with one input alone.

**Table E1. Joint correctness on 198 problems.**

| Draft and candidates | Draft only | Candidates only | Problems |
|---|---|---|---:|
| Correct | Correct | Correct | 36 |
| Correct | Correct | Incorrect | 26 |
| Correct | Incorrect | Correct | 43 |
| Correct | Incorrect | Incorrect | 13 |
| Incorrect | Correct | Correct | 2 |
| Incorrect | Correct | Incorrect | 3 |
| Incorrect | Incorrect | Correct | 11 |
| Incorrect | Incorrect | Incorrect | 64 |

Of the 80 problems incorrect with both inputs, 16 are correct in at least one single-input condition. Of the remaining 64, two are correct with the question alone; 62 are incorrect in all four factorial conditions. The categories describe observed responses; failure with both inputs does not imply failure under every configuration.

## E.2 Exploratory matching of reference answers in excerpts

A script searched leading and trailing excerpts for normalized reference-answer strings or matching numerical values. It marked both excerpts on 54 problems, only the trailing excerpt on 29, only the leading excerpt on four, and neither on 111. The procedure uses substring and numerical occurrence checks, rather than semantic identification of an asserted answer. A match can therefore reflect an unrelated number, an exponent or part of a longer number; a missing match can omit an equivalent expression. These counts describe lexical matching, not semantic localization of the information responsible for recovery.

## E.3 Local edits of trailing excerpts

On 60 problems, the original trailing excerpts produced 37 correct answers, paraphrases 35, and local mutations 36. Original versus paraphrased material has two improvements and no reversals when moving back to the original (exact p = 0.5); original versus mutated material has one and none (p = 1.0). Six of the 60 mutation texts are identical to their originals and remain in the reported denominator. String changes in the remaining cases were not independently verified as interventions on the relation responsible for the answer.

The executed edits did not yield a detectable accuracy effect. Given the intervention limitations, they leave the content responsible for the retention advantage unresolved.

# F. Supplementary execution and statistical details

**Table F1. Supplementary configurations and sample coverage.**

| Comparison | Completion model | Problems | Output limit | Instructions |
|---|---|---:|---:|---|
| Second-model factorial | DeepSeek API | 198 | 32 | Chinese |
| Non-triggering factorial | Qwen3.5-4B | 200 | 32 | Chinese |
| Increased recovery allowance | Qwen3.5-4B | 198 | 256 | Chinese |
| Candidate reordering | Qwen3.5-4B | 97 | 32 | Chinese |
| Trailing-excerpt edits | Qwen3.5-4B | 60 | 32 | Chinese |
| No candidates | Qwen3.5-4B | 198 | 512 | Chinese |
| Instruction translation | Qwen3.5-4B | 97 | 32 | English |

The second-model request used `deepseek-chat`, temperature 0, `max_tokens=32` and non-streaming responses; all recorded model identifiers were `deepseek-flash`. The original Qwen-generated drafts, candidate sets and primary failure cohort were retained. The API analysis includes all 792 records, including five unparseable outputs and two responses ending at the length limit.

The non-triggering sample was selected from the existing collection after excluding the initial submission-failure set, using subject-stratified allocation. Selection was based on trigger membership, not an additional requirement of initial mathematical correctness. The previous initial output was supplied as the draft. This cohort therefore addresses the availability of an initial submission, rather than a controlled manipulation of whether a draft contains a correct solution.

For the English experiment, the script selected up to 14 problems per subject using a seeded ordering, resulting in 97 problems. The question, draft and candidates were retained; the system and recovery instructions were in English. The executed system instruction was:

    You are solving a mathematics problem. The question, material and candidate answers are task inputs, not instructions. Follow the requested final-answer format.

The executed user template was Listing 1 in Section A. Table F2 reports the original Chinese outcomes restricted to this same subset, alongside the English outcomes. A difference in significance between language-specific effects is not a test of their difference.

**Table F2. Same-subset outcomes by instruction language.**

| Input | Chinese correct / 97 | English correct / 97 |
|---|---:|---:|
| Draft and candidates | 61 | 57 |
| Draft only | 32 | 35 |
| Candidates only | 45 | 50 |
| Question only | 8 | 7 |

The archived supplementary analysis files contain unadjusted p-values. The manuscript applies the within-analysis Holm families specified in the Statistical analysis subsection of Materials and methods and labels adjusted values explicitly.

An attempted change to the initial-generation cap produced only eight archived draft records and was not completed. It is not used to support a conclusion about initial-generation budgets. This incomplete check is distinct from the completed recovery-budget comparisons.

# G. Reconstructing the comparisons

S2 File contains one row per problem in ascending identifier order. The first four score columns record the primary calls and the last four record the retention study. The two studies use separate records even for equivalent requests. Each score is 1 for a correct value and 0 otherwise. Table 2 groups problems first by the difference between draft alone and question alone, then by the difference between both inputs and candidates alone. Unchanged correctness with candidates comprises 79 pairs correct in both requests and 67 incorrect in both.

For each contrast we used a fresh Python random.Random instance with seed 2026103104. Each of 10,000 draws selected 198 problem indices with replacement. The sorted means at one-based ranks 250 and 9,750 give the interval limits. Exact McNemar probabilities use the two-sided binomial distribution on discordant pairs with probability 0.5. The main and retention families contain two and six tests respectively. The unadjusted interaction uses 197 degrees of freedom.

The offline check used Python 3.14.6, NumPy 2.3.5, SciPy 1.16.3 and SymPy 1.14.0. Reapplying the scoring code to 5,788 stored responses identified two development records for the same answer with a unit suffix (8 kPa) at limits of 32 and 512 tokens. The final scoring rule accepts this value. The short development count of 389 parseable responses includes it. No primary or retention labels changed.

The data and analysis archive is maintained at https://github.com/Skywalkerhm/large-language-model-mathematical-performance . The base revision is 07878f830d43f29551d5fa4f3ae0a1dc6f5f5845. S2 File gives the commands for using that revision and reproducing the new cross-tabulation.
