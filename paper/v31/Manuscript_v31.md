# Candidate answers change the value of reusing unfinished mathematical drafts in a language model

Min Huang¹ and Mingyan Liu²

Both authors contributed equally to this work.

¹ The Chinese University of Hong Kong, Shenzhen, Guangdong, China

² Chronoedge Limited, Shenzhen, Guangdong, China

Corresponding author: Min Huang

Email: minhuang1@link.cuhk.edu.cn

ORCID: 0009-0007-4991-3221

Coauthor email: msfocus@gmail.com

Short title: Candidate answers and the value of unfinished drafts

# Abstract

When a language model reaches its output limit before submitting an answer, should a brief retry include the unfinished work? Candidate answers may supply some of the same clues as a draft or make a partial calculation useful. We compared four fresh requests on each of 198 mathematics problems from the MATH test set for which Qwen3.5-4B reached its limit without a parseable final submission. We varied the availability of the original draft and four candidates including the correct value. Every request required a single mathematical value. With candidates present, retaining the draft raised accuracy from 92/198 to 118/198, a gain of 13.13 percentage points (95% confidence interval 6.06 to 20.20). With the draft present, adding candidates raised accuracy from 67/198 to 118/198, a gain of 25.76 points (19.19 to 32.32). Without candidates, drafts yielded 56 gains and 7 losses. With candidates, they yielded 39 gains and 13 losses. The draft benefit fell by 11.62 points (95% interval for the interaction −19.19 to −4.04). An exploratory analysis showed that 26 problems benefited in both settings. On 13 others, only the combined request succeeded. Thus, even as candidates reduced the average benefit of reusing drafts, they also changed which problems benefited. Tracking both gains and losses reveals consequences of retry decisions that a single accuracy score obscures.

# Introduction

A mathematics tutor asks a language model to solve a problem. The model writes several lines of algebra and runs out of space before stating an answer. The tutor has room for one more short request. Should it carry forward the algebra or ask for the answer from the question alone? The decision may change if the exercise already lists possible answers.

Suppose the unfinished calculation establishes that a quantity lies between 3 and 4. This bound may identify the only plausible value on a list. Without the list it leaves many possible answers. In another exercise the list may already supply the constraint that the calculation establishes. These examples lead to a question about the value of a draft. When candidate answers reduce its average benefit, do they simply make some drafts redundant, or do different problems benefit?

Studies of partial reasoning traces ask how early an answer can be extracted and how an answer distribution evolves as a trace grows [1,2]. Work on intermediate results examines the reliability of reusing previously generated steps [3]. These questions build on evidence that eliciting intermediate steps can change performance [4] and that the relation between written reasoning and the computation producing an answer requires separate investigation [5]. Here we study a decision that arises after generation has already stopped. The available draft is whatever the first attempt left behind.

Candidate answers can influence problem solving even when the model must write a value rather than choose a label [6]. A successful retry with both a draft and candidates therefore leaves two sources of assistance entangled. And a higher score for that retry can hide problems answered correctly only when the draft is omitted. To separate these possibilities we compare the same question across requests and record every change in correctness.

We first estimate what each input adds when the other is already present. We then ask how the benefit of the draft changes without candidates and examine which problems account for the difference. Finally, we compare keeping the beginning or the end of the draft when space is limited. The retry uses the original text directly. This design isolates a decision that precedes the feedback or reflection steps used in iterative revision methods [7,8].

# Materials and methods

## Defining an unfinished attempt

The source pool contained 800 problems from seven subjects in the MATH test set [9], accessed through the EleutherAI mirror. The project split manifest records 2,096 eligible problems after filtering for numerical answers, sufficient distractors and overlap with training or previously used problems. A seeded split assigned 800 to the pool used here (S1 Appendix, Section A). This pool had already been used in the project. We included every attempt meeting the failure definition below.

For the initial attempt, Qwen3.5-4B received the problem without candidate answers and could generate up to 1,024 tokens. We used the original output before any subsequent request. A strict parser found no usable final answer in 201 attempts. An automated check identified three explicit conclusions in unsupported notation. The remaining 198 reached the output limit without a detected final conclusion. We repeated both primary comparisons on all 201 cases to assess sensitivity to these exclusions.

We call the complete visible text of each of these 198 attempts its draft. The submission rule can miss a value embedded in a calculation. It also excludes attempts that submitted a parseable but incorrect value. Our estimates therefore concern recovery after a particular kind of failure.

## Establishing a common way to ask for the answer

A short retry can fail because the model starts another explanation. To select an instruction that would yield scorable answers, we used 65 development problems disjoint from the primary cohort by identifier and normalized question hash. Three material conditions (draft, control text or empty material) crossed with the presence or absence of candidates gave six calls per problem for each instruction.

Under a 32-token limit, an instruction permitting continued derivation yielded no format-valid submission in 390 calls. Requiring only a single line with the final mathematical value yielded 390 format-valid submissions, of which 389 were parseable. These counts measure output compliance on 65 problems. We used the single-line instruction throughout the primary comparison.

## Holding the second request fixed

For every problem we started four fresh sessions. Each received the original question. We filled or left empty two fields, one for the original draft and one for candidates. The four combinations were question alone, question with draft, question with candidates, and question with both. All four calls used the same checkpoint and tokenizer, greedy decoding, disabled hidden thinking, Chinese instructions and a 32-token response limit. The requested output was a mathematical value even when candidates were present. S1 Appendix gives the executed prompt and runtime details.

Each candidate set contained the reference value and three distractors drawn from the same subject and matched by answer form. A deterministic shuffle fixed their order for each problem. Holding the four values and their order fixed isolates what passing on the draft adds to the retry. Holding the draft fixed measures the contribution of showing the values. The question-only request measures what a brief retry can achieve unaided.

We scored one response per problem and condition using mathematical equivalence to the reference, with reference-assisted normalization for some answer forms. Format compliance, parseability and correctness were recorded separately. Missing and unparseable responses counted as incorrect. The parser was extended during the study to handle ratios and grouped integers. Uniform rescoring of the 804 responses covering all 201 problems preserved every stored correctness and parseability label (S1 Appendix, Section B).

## Statistical analysis

Two comparisons were specified in a local study plan before the recovery calls. The first added the draft with candidates present. The second added candidates with the draft present. For each comparison, a gain means the response was incorrect without the added input and correct with it. A loss is the reverse. These are comparisons of separate calls on the same problem. The net difference in percentage points is 100 times the difference between gains and losses divided by the number of problems.

We used two-sided exact McNemar tests with Holm correction across the two primary comparisons. For the secondary interaction, we subtracted the draft effect without candidates from the draft effect with candidates on each problem and used a two-sided one-sample t test against zero. We report its unadjusted p-value. The significance threshold was 0.05.

For each contrast, 10,000 paired bootstrap draws resampled whole problems with replacement. We report unadjusted 95% percentile intervals. These quantify variation across problems under the observed protocol. Each condition produced one response per problem, so the intervals do not estimate variation across repeated generations. We reproduced the analyses using Python 3.14.6, including SciPy 1.16.3 for the independent checks in S2 File. S1 Appendix, Section G gives the random seed and interval construction.

In an exploratory reanalysis, we classified the effect of retaining the draft on each problem as a gain, unchanged correctness or a loss. Cross-tabulating these classifications with and without candidates uses all four observations per problem. It shows whether the smaller set of gains is contained in the larger set. We used this table descriptively.

## Comparing shorter records

A subsequent analysis held candidates fixed and compared the full draft, its beginning, its end and an empty field. We took about 600 tokens from either end and adjusted boundaries to avoid splitting sentences where possible. The leading and trailing excerpts averaged 583.8 and 581.7 tokens, respectively. Their mean absolute within-problem length difference was 13.90 tokens.

This analysis expanded an initial 60-problem comparison by retaining 240 existing observations and collecting four conditions for the remaining 138 problems. It covers the same 198 problems. We applied Holm correction across all six paired comparisons within this analysis. Supplementary factorial comparisons each used their own two-test family. S1 Appendix describes sample selection and the additional settings.

# Results

## What did a draft add to a second request?

With candidates alone the model answered 92 problems correctly. Supplying the draft preserved 79 of those answers and lost 13. Of the 106 problems answered incorrectly with candidates alone, 39 became correct and 67 remained incorrect. The net gain was 26 correct answers (Table 1). The gain of 13.13 percentage points had a 95% confidence interval of 6.06 to 20.20 (Holm-adjusted p = 0.000410).

**Table 1. What changed when one input was added to the same brief request?**

| Added input | Other input held fixed | Correct before | Correct after | Gains | Losses | Net change (pp) |
|---|---|---:|---:|---:|---:|---:|
| Draft | Candidates present | 92 | 118 | 39 | 13 | +13.13 |
| Candidates | Draft present | 67 | 118 | 56 | 5 | +25.76 |
| Draft | Candidates absent | 18 | 67 | 56 | 7 | +24.75 |
| Candidates | Draft absent | 18 | 92 | 76 | 2 | +37.37 |

Each row compares 198 paired responses. Before and after denote absence and presence of the added input. The first two rows are the planned comparisons. Differences in percentage points (pp) use unrounded proportions.

With the draft already present, adding candidates increased accuracy from 33.84% to 59.60% (difference 25.76 points, 95% interval 19.19 to 32.32, Holm-adjusted p = 1.13 × 10⁻¹¹). The question alone yielded 9.09% correct and candidates alone yielded 46.46%. Attributing the entire increase from 9.09% to 59.60% to reusing the draft would therefore include substantial help from the supplied values. Including the three excluded submissions gave gains of 13.43 points for drafts and 26.37 for candidates in the two planned contrasts.

## Did candidates simply make some drafts unnecessary?

Without candidates, the draft yielded 56 gains and seven losses. With candidates, it yielded 39 gains and 13 losses. The net gain fell by 23 problems, or 11.62 percentage points (interaction −11.62, 95% interval −19.19 to −4.04, t(197) = −3.004, unadjusted p = 0.00301). Both fewer gains and more losses contributed to the smaller average benefit.

The exploratory comparison in Table 2 shows why the smaller gain cannot be read as a simple narrowing of the original set of successes. Of the 39 problems helped by a draft with candidates, 26 also benefited without candidates. On the other 13, only the request containing both inputs was correct. Conversely, of the 56 problems helped without candidates, 28 showed unchanged correctness with candidates and two showed a loss.

**Table 2. How the effect of retaining a draft changed across candidate settings.**

| Draft effect without candidates | Gain with candidates | Unchanged with candidates | Loss with candidates | Total |
|---|---:|---:|---:|---:|
| Gain | 26 | 28 | 2 | 56 |
| Unchanged | 13 | 114 | 8 | 135 |
| Loss | 0 | 4 | 3 | 7 |
| Total | 39 | 146 | 13 | 198 |

Each problem occupies one cell. Unchanged includes pairs of correct responses and pairs of incorrect responses. S2 File gives the joint counts and calculation.

The 13 gains unique to the combined request and the 13 losses in the last column concern different problems. Among the losses, three occurred on problems where the draft also led to an incorrect response without candidates.

## How much can the score conceal?

A supplementary comparison changed the order of the same four candidates on 97 problems (S1 Appendix, Section D). Without drafts, the model answered 44 problems correctly in each order. Yet eight responses became correct and eight became incorrect. With drafts, seven improved and six worsened, moving the total from 56 to 57. The main comparison holds order fixed within each pair. This additional check illustrates why the specific problems that benefit under one presentation may change under another.

## Which part of a draft was worth keeping?

With candidates available, the model answered 96 problems correctly from the beginning of the draft (48.48%) and 116 from the end (58.59%). Switching from the beginning to the end gained 37 correct answers and lost 17. The net difference was 10.10 points (Table 3). Relative to an empty field, the leading excerpt added four correct answers on balance and the trailing excerpt added 24.

**Table 3. Paired changes when replacing one record with another, with candidates fixed.**

| Replacement | Gains | Losses | Net change (pp) | 95% interval (pp) | Adjusted p |
|---|---:|---:|---:|---|---:|
| Beginning to end | 37 | 17 | 10.10 | 3.03 to 17.17 | 0.02722 |
| Empty to beginning | 19 | 15 | 2.02 | −3.54 to 8.08 | 1.00000 |
| Empty to end | 41 | 17 | 12.12 | 4.55 to 19.70 | 0.00893 |
| Beginning to full | 34 | 12 | 11.11 | 4.55 to 17.68 | 0.00821 |
| End to full | 8 | 6 | 1.01 | −2.53 to 5.05 | 1.00000 |
| Empty to full | 39 | 13 | 13.13 | 6.06 to 20.20 | 0.00246 |

Each row includes 198 problems. The last row repeats the primary draft contrast within the six-comparison retention family, which accounts for its different adjusted p-value.

The full draft produced two more correct answers than the trailing excerpt, but correctness differed on 14 problems. The interval for the difference allows an advantage for either policy. In a post hoc check restricted to the 138 problems added after the initial subset, the trailing excerpt gained 23 and lost 10 relative to the leading excerpt (9.42 points, Holm-adjusted p = 0.14033). The direction agreed with the pooled result. The added subset alone did not establish a difference after adjustment (S1 Appendix, Section C).

## How far did the pattern extend?

We passed the same Qwen drafts and questions to a second completion model. The API request used deepseek-chat and all responses identified deepseek-flash. With candidates present, adding drafts changed 32 responses to correct and 13 to incorrect, raising the count from 137 to 156 of 198 (9.60 points, adjusted p = 0.00661). With drafts present, adding candidates raised the count from 96 to 156 (30.30 points, adjusted p = 5.46 × 10⁻¹⁷). This comparison changes the reader of the drafts while preserving their source.

Increasing the Qwen response limit to 256 tokens under the single-line instruction left correctness unchanged for every problem in all four conditions. With English instructions on 97 problems, adding candidates to drafts yielded a gain of 22.68 points (adjusted p = 2.10 × 10⁻⁵). The draft contrast with candidates was uncertain (7.22 points, 95% interval −3.09 to 17.53, adjusted p = 0.265). In a separate sample of 200 attempts with parseable first submissions, the model answered 192 correctly with the prior text in each candidate setting. That sample differs in problem composition and in the availability of an explicit answer.

# Discussion

## What a failed submission leaves behind

The first attempt left no usable final submission on any of the 198 problems. Nevertheless, when a fresh request already contained four candidates, including the draft increased the number of correct answers by 26. A retry without a draft had exactly the same opportunity to answer and saw exactly the same candidate values. Those two advantages alone cannot account for the difference.

Of the 118 correct responses with both inputs, 79 were also correct with candidates alone. Crediting all 118 to the draft would overstate its contribution. Counting only the remaining 39 would miss the 13 problems where omitting the draft gave the better result. Both directions matter when selecting a retry policy before knowing the answer.

## Why the available alternatives matter

The average result and the problem-level result answer different questions. A list containing the correct value left less room for the draft to improve accuracy. Yet a smaller average gain did not imply that candidates simply removed the need for a draft on some problems. The 13 successes unique to the combined request are consistent with a partial calculation becoming useful in light of the available alternatives. This is the situation illustrated by the numerical bound in the introduction.

Several explanations remain possible. The two inputs may supply overlapping clues, a higher baseline leaves fewer opportunities to improve, and showing alternatives may change how the model approaches the problem. The order comparison shows that even the same alternatives can yield different individual successes. The data identify changes in observed correctness, without establishing a stable classification of problems or a particular internal computation.

## What to preserve in practice

Consider a tutor storing a partial solution under a context limit. Keeping the first several paragraphs preserves the setup but may discard a later simplification. In this study an equally short record on average performed better when taken from the end. The excerpt comparison changes both content and original location. A search for reference values found more matches unique to the end than to the beginning, but incidental numerical matches and inconclusive local edits prevent us from attributing the difference to answer copying or to a particular reasoning step (S1 Appendix).

A tutor designer can evaluate the choice offline on previously interrupted problems with known answers. Issue matched retries with and without the original text, keeping the intended candidate list, order and response limit fixed. Count the corrections and losses separately. If storage is limited, test the actual excerpt that would reach the next request. This procedure evaluates a policy before deployment, when the designer can still inspect both outcomes against a reference.

The candidate comparison applies to tasks with a known set of alternatives containing the answer. Generating options for an open problem introduces a different risk because the correct value may be missing. A longer fresh solution is also a different comparator from the brief request studied here. Reusing text adds input tokens, and the study does not estimate a benefit at equal total computational cost. The results support testing retention decisions in the intended setting before deploying them.

# Conclusions

A failed submission can leave text that improves a later answer. In this cohort, candidates reduced the average benefit of carrying that text forward, yet 13 problems were solved only when both inputs were available. Evaluating the same problems under both retry policies reveals which successes are gained and which are lost.

# Acknowledgments

OpenAI Codex in the Codex desktop application assisted with English drafting, literature searches, revision, analysis code and preparation of the supporting files. Checks included matching the selected drafts to the initial records, rescoring archived responses with the study code, rebuilding the three tables from paired outcomes and comparing the estimates with the archived analyses. Bibliographic checks used publication and preprint records. The authors are responsible for the analysis and interpretation.

# References

1. Wang H, Zhu M. The detection–extraction gap: Models know the answer before they can say it. arXiv:2604.06613 [Preprint]. 2026 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2604.06613. doi: 10.48550/arXiv.2604.06613.

2. Ballon M, Verbeken BF, Ginis V, Algaba A. Probing the trajectories of reasoning traces in large language models. arXiv:2601.23163 [Preprint]. 2026 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2601.23163. doi: 10.48550/arXiv.2601.23163.

3. Liu D, Wang Z, Liu X, Li J, Hu Y, Tang M, et al. When can LLM reasoning reliably reuse intermediate results? arXiv:2610.27662 [Preprint]. 2026 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2610.27662. doi: 10.48550/arXiv.2610.27662.

4. Wei J, Wang X, Schuurmans D, Bosma M, Ichter B, Xia F, et al. Chain-of-thought prompting elicits reasoning in large language models. arXiv:2201.11903 [Preprint]. 2022 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2201.11903. doi: 10.48550/arXiv.2201.11903.

5. Lanham T, Chen A, Radhakrishnan A, Steiner B, Denison C, Hernandez D, et al. Measuring faithfulness in chain-of-thought reasoning. arXiv:2307.13702 [Preprint]. 2023 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2307.13702. doi: 10.48550/arXiv.2307.13702.

6. Raman NK, Lundy T, Leyton-Brown K. Reasoning models are test exploiters: Rethinking multiple choice. Proceedings of the 43rd International Conference on Machine Learning. Proceedings of Machine Learning Research. 2026;306:103497–103518. Available from: https://proceedings.mlr.press/v306/raman26a.html.

7. Madaan A, Tandon N, Gupta P, Hallinan S, Gao L, Wiegreffe S, et al. Self-Refine: Iterative refinement with self-feedback. arXiv:2303.17651 [Preprint]. 2023 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2303.17651. doi: 10.48550/arXiv.2303.17651.

8. Shinn N, Cassano F, Berman E, Gopinath A, Narasimhan K, Yao S. Reflexion: Language agents with verbal reinforcement learning. arXiv:2303.11366 [Preprint]. 2023 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2303.11366. doi: 10.48550/arXiv.2303.11366.

9. Hendrycks D, Burns C, Kadavath S, Arora A, Basart S, Tang E, et al. Measuring mathematical problem solving with the MATH dataset. arXiv:2103.03874 [Preprint]. 2021 [cited 2026 Dec 12]. Available from: https://arxiv.org/abs/2103.03874.

# Supporting information

**S1 Appendix. Recovery protocols and supplementary analyses.** Executed prompts, runtime settings, sample selection, submission and scoring audits, retention construction, candidate-position checks and supplementary comparisons.

**S2 File. Paired responses and reproducible analyses.** Problem identifiers, binary scores, Python code, table outputs and a guide to reproducing Tables 1–3 and the interaction.
