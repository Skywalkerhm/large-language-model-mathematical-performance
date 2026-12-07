# Task presentation and execution paths shape large language model mathematical performance

Min Huang¹ and Mingyan Liu²

Both authors contributed equally to this work.

¹ The Chinese University of Hong Kong, Shenzhen, Guangdong, China

² Chronoedge Limited, Shenzhen, Guangdong, China

Corresponding author: Min Huang

Email: minhuang1@link.cuhk.edu.cn

ORCID: 0009-0007-4991-3221

Coauthor email: msfocus@gmail.com

Short title: Reusing unfinished mathematical work

# Abstract

A language model can generate substantial mathematical work without submitting a usable final answer. We investigate whether that work remains useful and how its contribution depends on candidate answers and material retention. Same-problem paired comparisons separate output requirements, draft availability and candidate availability. On 65 development problems, instructions permitting continued derivation yielded no valid final answers in 390 calls with a 32-token output limit. Requiring a single-line answer yielded 390 format-valid outputs, of which 389 were parseable. Under the fixed submission protocol, recovery accuracy on 198 problems with failed initial submissions was 9.09% with the question alone, 33.84% with its draft, 46.46% with candidates, and 59.60% with both. With candidates fixed, drafts added 13.13 percentage points (95% confidence interval 6.06–19.70); with drafts fixed, candidates added 25.76 points (18.69–32.83). Both paired effects remained significant after Holm correction, and their accuracy gains were subadditive. In a subsequent retention analysis of the same cohort, trailing excerpts outperformed leading excerpts of similar average length by 10.10 points (95% confidence interval 3.03–17.17; Holm-adjusted p = 0.02722). A second completion model showed the same directions of input effects on the fixed recovery materials. These results show that a failed submission can leave useful text, but its downstream value depends on the other information supplied and the material retained. Mathematical performance should therefore be interpreted in relation to the complete answering process. For users, the findings support evaluating explicit answer submission, draft reuse and retention choices separately rather than treating an unsuccessful response as devoid of value.

# Introduction

A language model can produce a substantial mathematical derivation without delivering a usable final answer. The attempt is scored as unsuccessful, yet its text may contain calculations or candidate solutions that help a later request. A user must then decide what to carry forward and what to ask for next. Treating the attempt only as a failure gives little guidance for those decisions: it does not reveal whether the generated work remains useful, whether candidates supply the missing assistance, or whether a shorter record preserves that assistance.

This question connects task presentation to the model's execution path. Candidate answers change the available information; output instructions shape whether a call develops a derivation or submits a result; and the material passed between calls determines what the next request can use. Accuracy measures the outcome of this entire process. To explain a change in performance, the contributions of these choices must be separated.

We organize the analysis around input presentation, text generation, intermediate-material reuse and answer submission. Three comparisons build the argument. First, a development comparison establishes a submission instruction that produces usable final outputs within a short allowance. Second, a factorial experiment on the same 198 problems independently varies draft and candidate availability, distinguishing the value of unsuccessful work from assistance supplied by the candidates. Third, a retention comparison asks whether that value survives when only the beginning or end of the draft is passed forward. Supplementary comparisons examine a second completion model and changes in the initial-submission status, recovery allowance and instruction language.

The central finding is that generated text has a conditional downstream value. With candidates fixed, preserving an unsuccessful draft improves accuracy by 13.13 percentage points. With drafts fixed, candidates add 25.76 points, and the two contributions are subadditive. Retaining the end of a draft produces 20 more correct answers than retaining its beginning at a similar average length. These comparisons link performance to specific decisions in the answering process: what information is supplied, which generated material survives, and what the next call is asked to deliver.

The contribution is a controlled characterization of the downstream value of failed-submission text. Prior work has studied answer extraction from partial traces and the reuse of intermediate results [1–3]. We connect these questions through paired interventions that separate draft availability from candidate availability, then compare which part of the draft is retained. This approach links each measured difference to a choice a user can make in a subsequent call. It also offers a way to evaluate answering workflows: assess what each input contributes under a common submission protocol, rather than attributing the final score to the model or to the retained draft alone.

## Relationship to previous work

Intermediate text can be studied at several points in a model’s answering process. Chain-of-thought prompting asks whether eliciting intermediate steps improves reasoning. Faithfulness studies ask whether subsequent answers depend on the stated reasoning, including through interventions that alter it. These questions establish why the content of a derivation matters, but they also distinguish the usefulness of text from an explanation of the model’s internal computation [4,5].

Partial-trace recovery is especially close to our setting. Wang and Zhu [1] compare free continuation and forced extraction from reasoning prefixes, including comparisons with no prefix. Ballon et al. [2] truncate generated traces at token percentiles and reintroduce them to the same or a different model, probing answer distributions across reasoning benchmarks. These studies establish the importance of when and how generated text is read. We focus on drafts left by attempts that reached their output limit without a parseable final submission. Under a common mathematical-value output requirement, we independently vary draft and candidate availability, then compare leading and trailing retention at similar average lengths.

Options require their own control because they change the information available to the model. Raman et al. study how and when options are exposed and how models exploit their contents. In a recovery setting, attributing the success of a draft-plus-options request entirely to the draft would therefore conflate two inputs. Our factorial comparison separates them while requiring the same mathematical-value output in every condition [6].

Multi-call methods differ in what they carry forward. Self-Refine uses feedback to revise an output, and Reflexion carries linguistic feedback into later attempts [7,8]. Liu et al. [3] study the reliability and computational cost of intermediate-result reuse in composite mathematics and arithmetic, including how retained answers and reasoning affect subsequent subproblems. Our unit of analysis is another submission for the same problem using its original unfinished text. The factorial controls measure what that text adds alongside candidates; the retention controls measure how its value changes when only its beginning or end is supplied.

# Materials and methods

## Model and study cohorts

The primary experiments use a fixed Qwen3.5-4B checkpoint and tokenizer, greedy decoding and disabled hidden thinking. Recovery calls use fresh sessions, with earlier text supplied explicitly. They request one final mathematical value within 32 tokens; unused input fields remain empty. Supplementary comparisons change the completion model, allowance or instruction language as specified in the supplementary comparisons in Results and S1 Appendix, Section F.

The primary cohort comes from an existing 800-problem collection spanning seven mathematical subjects. Among 201 initial attempts without a strictly parseable final answer, an automated audit identifies three explicit conclusions in unsupported notation and classifies the remaining 198 outputs, which reached the 1,024-token limit, as intermediate-only. The 198 form the primary analysis; all 201 are included in a sensitivity analysis. This automated classification concerns submission status and does not exclude answer cues within the drafts.

The primary cohort and the 65 development problems are disjoint by identifier and normalized question hash. The source collection had previously been used in the project. The two primary contrasts were specified in a local study plan before recovery calls; the retention and supplementary analyses were developed subsequently. The reported primary accuracies are recovery rates conditional on initial submission failure, rather than accuracy estimates for the full 800-problem collection. S1 Appendix, Section A documents the archived sample selection and runtime provenance.

## Observable stages of mathematical answering

We distinguish four operations in the interaction with the model. **Input presentation** supplies the question and, when available, candidate answers. **Text generation** produces a working record under an output allowance. **Material reuse** passes all, part or none of that record to a fresh call. **Answer submission** specifies the final mathematical value to be returned.

This separation makes the comparisons interpretable. Candidate availability changes while the requested output remains a mathematical value, so it does not switch the task to producing an option label. Drafts are retained exactly as generated and may contain partial calculations, answer cues or errors. Their value is measured by the change in subsequent accuracy when they are supplied or removed. Format validity, parseability and mathematical correctness are recorded separately.

## An answering procedure with material reuse

Algorithm 1 makes the transition from unfinished work to a final submission explicit. It checks whether the initial output contains a parseable answer and, if not, supplies the existing text to a fresh request for that answer. The conceptual trigger concerns whether an answer was submitted, rather than whether it is correct. In the experiments, reference answers are used to construct candidate sets and to score responses; the scoring parser also uses the reference representation when normalizing some answer forms. The experiments examine the recovery branch by varying the materials passed through it.

**Algorithm 1. An answering path with draft reuse and explicit submission**

    Input: problem q, initial output d, available options C,
           model F, final-answer parser P, recovery output limit B

    1. If P(d) contains a parseable final submission, return it.
    2. Otherwise, create a fresh request containing:
           the original problem q;
           the full generated text d as working material;
           the available options C, or an empty options field;
           an instruction to submit only the final mathematical value.
    3. Generate one response with model F and output limit B.
    4. Return its parsed answer, or mark the submission unresolved.

The algorithm specifies the workflow whose recovery branch we evaluate. Its trigger is an absent parseable submission, so it does not attempt to correct valid but incorrect initial answers. Candidate sets are constructed from reference answers and distractors. A full draft is all text produced before the initial output limit, not a completed solution.

## Comparison design and attribution

The primary design crosses draft visibility with option visibility. The four requests contain the question alone, the question and draft, the question and options, or all three. Each problem receives every request, so differences in problem difficulty cannot explain the comparison between conditions. The question-only condition measures what another call can achieve under the same brief-submission protocol. The options-without-draft condition measures recovery from candidate information alone. Together, these controls distinguish the contribution of retained text from the opportunity to answer again and from assistance supplied by options.

Comparing the two conditions with options holds candidate information fixed and estimates the draft’s incremental contribution. Comparing the two conditions with a draft holds prior text fixed and estimates the contribution of options. The interaction asks whether either gain changes when the other input is present. All four conditions require a mathematical value, keeping the deliverable constant as the available information changes. Fresh sessions ensure that a removed input is not still available through conversation history.

The subsequent retention comparison asks which version of the draft supports submission. It keeps the question, candidates and final-answer instruction fixed while supplying the full draft, a leading excerpt, a trailing excerpt or no draft. Full versus empty measures the benefit of reuse; full versus leading measures the cost of retaining only the beginning. Leading versus trailing compares two retention choices with similar average token budgets, asking whether the quantity of retained text is enough to account for their performance. The comparison changes the selected content along with its original location in the draft, so it evaluates a retention policy rather than isolating position as an internal model mechanism.

## Statistical analysis

Correctness is scored by mathematical equivalence to the reference answer. All assigned problems remain in the denominator. Missing or unparseable answers are scored as incorrect. Format compliance and the generation stop reason are recorded separately; correctness depends on whether the extracted answer is mathematically equivalent to the reference, not on those flags alone. The two primary contrasts use two-sided exact McNemar tests with Holm correction and 95% intervals from 10,000 item-level paired bootstrap resamples. The accuracy-scale interaction is a secondary one-sample t-test on item-level contrasts. Retention uses a separate six-comparison Holm family; each supplementary factorial analysis uses a two-contrast family, with interaction p-values reported unadjusted. S1 Appendix, Sections A, B and F provide execution and scoring details.

The problem is the paired unit of analysis. For each contrast, the effect is the mean within-problem difference in binary correctness, reported in percentage points. Exact McNemar tests use only discordant pairs. Bootstrap intervals resample problems with replacement while retaining all paired condition outcomes. The interaction is the mean of correctness with both inputs minus correctness with the draft alone minus correctness with candidates alone plus correctness with neither input. Reported significance is evaluated at 0.05 using the stated adjustment family; interaction tests are secondary and unadjusted.

# Results

## Making final submission possible

On each of 65 development problems, six conditions crossed three material settings (the existing draft, no material, and control text) with candidate availability, giving 390 calls under an instruction permitting continued derivation and a 32-token output allowance. These are repeated conditions on 65 problems, not 390 independent problems. None delivered a format-valid final answer. After the instruction was changed to require a single-line final answer without explanation, all 390 calls produced format-valid outputs and 389 were mathematically parseable. The original requests used the short allowance to begin or continue a derivation before reaching submission.

This comparison concerns successful delivery, not mathematical correctness. It demonstrates that changing the submission instruction can change answer delivery under the tested fixed output allowance. We fixed the revised submission instruction for the subsequent experiments so that differences between draft and option conditions could be interpreted under a common output requirement. S1 Appendix, Section A gives the executed prompt.

## Measuring what drafts and candidates contribute

The most direct alternative explanation is that a second call can succeed from the question and options alone. The no-draft condition measures that possibility. Retaining the draft nevertheless produces an additional improvement (Table 1).

**Table 1. Accuracy on 198 problems with unsuccessful initial submissions.**

| **Recovery input**         | **Correct / 198** |   **Accuracy** |
|----------------------------|------------------:|---------------:|
| Question only              |                18 |  9.09% |
| Question + draft           |                67 | 33.84% |
| Question + options         |                92 | 46.46% |
| Question + draft + options |               118 | 59.60% |

With options held fixed, the draft changes 39 problems from incorrect to correct and 13 from correct to incorrect. The net gain is 26 correct answers, or 13.13 percentage points. Thus, the draft improves submission beyond what the question and candidates alone provide (Table 2).

**Table 2. Primary paired effects.**

| **Change to the recovery input** | **Gain (percentage points)** | **95% interval** | **Holm-adjusted p** |
|----|---:|----|---:|
| Retain draft, options fixed | 13.13 | \[6.06, 19.70\] | 0.000410 |
| Add options, draft fixed | 25.76 | \[18.69, 32.83\] | 1.13 × 10⁻¹¹ |

Failure to submit an answer therefore does not exhaust the value of the generated text. The gain is an average over both helpful and harmful drafts: the 13 reversals show that retention can also steer individual responses away from a correct answer. Including the three identified explicit-but-unparseable conclusions yields a draft gain of 13.43 percentage points and an option gain of 26.37 percentage points (95% interval \[19.40, 33.33\], Holm-adjusted p = 3.3 × 10⁻¹²), so those cases do not account for either result.

**Contribution of options and interaction.**

With the draft held fixed, options increase accuracy from 33.84% to 59.60%. They correct 56 problems and worsen five. Since both conditions output a mathematical value, this gain arises from changing the information presented rather than switching the deliverable to an option label.

The four inputs also reveal how their benefits combine. Options add 37.37 percentage points without a draft and 25.76 points with one. Conversely, the draft adds 24.75 points without options and 13.13 with them. The resulting accuracy-scale interaction is −11.62 points, with a 95% interval of \[−19.19, −4.04\] and secondary-test p = 0.00301.

Each input provides a smaller marginal gain when the other is present. The negative interaction therefore identifies a dependency between the inputs on the accuracy scale: their observed benefits cannot be added as independent improvements. This subadditivity describes the measured accuracies; it does not by itself identify informational redundancy, because bounded accuracy and overlapping successes can also shape the interaction. This is an average relationship, with both helpful and harmful combinations at the item level (S1 Appendix, Section E). Together, the paired contrasts establish that failed submissions leave useful text and that its contribution depends on the other information supplied.

## Preserving useful material when shortening a draft

The draft effect establishes that prior text can help. It does not establish that any excerpt will preserve that help. We therefore compare full drafts with their beginnings and ends, using the same question, candidates and submission instruction in every condition.

This follow-up analysis covers all 198 primary problems. It combines 240 existing records from four retention conditions on 60 problems with 552 new calls on the remaining 138 problems. The leading and trailing excerpts contain an average of 583.8 and 581.7 tokens, respectively, compared with 1,023.9 tokens for the full draft. Boundaries follow nearby sentences or paragraphs where possible. Thus, the excerpts have similar average lengths, although their lengths are not identical within every problem. S1 Appendix, Section C describes construction and record provenance.

**Table 3. Recovery accuracy under four material-retention policies.**

| Retained material    | Correct / 198 | Accuracy |
|----------------------|--------------:|---------:|
| Full generated draft |           118 |   59.60% |
| Trailing excerpt     |           116 |   58.59% |
| Leading excerpt      |            96 |   48.48% |
| No draft             |            92 |   46.46% |

The full-draft and no-draft conditions have the same item-level correctness outcomes as their counterparts in the factorial experiment. Relative to retaining the full draft, retaining its beginning loses 22 correct answers on balance. The trailing excerpt answers 20 more problems correctly than the leading excerpt, despite their similar average lengths (Table 4).

**Table 4. Paired effects of retention policy.**

| Comparison | Difference in percentage points | 95% interval | Holm-adjusted p |
|----|---:|----|---:|
| Full − leading | 11.11 | \[4.55, 17.68\] | 0.00821 |
| Full − trailing | 1.01 | \[−2.53, 5.05\] | 1.00000 |
| Trailing − leading | 10.10 | \[3.03, 17.17\] | 0.02722 |
| Trailing − no draft | 12.12 | \[4.55, 19.70\] | 0.00893 |
| Leading − no draft | 2.02 | \[−3.54, 8.08\] | 1.00000 |
| Full − no draft | 13.13 | \[6.06, 20.20\] | 0.00246 |

Intervals use item-level paired percentile bootstrapping; exact McNemar p-values are Holm-adjusted across six comparisons. Separate resampling explains the small interval-endpoint differences from the primary analysis for full versus no draft.

Trailing rather than leading retention changes 37 answers from incorrect to correct and 17 from correct to incorrect. Against no draft, the corresponding counts are 41 and 17. Thus, the trailing policy improves on both a similar-length excerpt and answering without prior material. The full draft answers two more problems correctly than the trailing excerpt; their difference interval [−2.53, 5.05] does not establish equivalence.

The consequence for reuse is specific: preserving a roughly equal quantity of text does not preserve equal downstream value. In this setting, retaining the end is more effective than retaining the beginning. These policies change both the content and its source location; the experiment identifies their performance difference. Exploratory attempts to attribute that difference to particular content are reported in S1 Appendix, Section E.

## The contribution of information across answering conditions

The main experiment concerns one completion model and drafts left by failed initial submissions. We next examine whether the input effects extend to a second completion model and how they change when a parseable initial answer is already available. Table 5 separates these two questions from checks on the output allowance and prompt language.

**Table 5. Supplementary accuracy comparisons.**

| Completion setting | n | Draft and candidates | Draft only | Candidates only | Question only |
|---|---:|---:|---:|---:|---:|
| Second model, fixed Qwen drafts | 198 | 156 (78.79%) | 96 (48.48%) | 137 (69.19%) | 54 (27.27%) |
| Qwen, parseable initial submissions | 200 | 192 (96.00%) | 192 (96.00%) | 115 (57.50%) | 61 (30.50%) |
| Qwen, 256-token recovery limit | 198 | 118 (59.60%) | 67 (33.84%) | 92 (46.46%) | 18 (9.09%) |
| Qwen, English recovery prompt | 97 | 57 (58.76%) | 35 (36.08%) | 50 (51.55%) | 7 (7.22%) |

Cells report correct answers and percentages. The cohort with parseable initial submissions is selected irrespective of initial correctness. The English row uses a 97-problem subset; other rows use Chinese instructions. The second model receives the original Qwen drafts and candidates.

**A second completion model.** On the same 198 problems and fixed materials, the second model gains 9.60 percentage points from drafts with candidates fixed and 30.30 points from candidates with drafts fixed. The paired transitions are 32 versus 13 and 61 versus one, respectively; Holm-adjusted p-values are 0.00661 and 5.46 × 10⁻¹⁷. The interaction is −11.62 points (secondary p = 0.00213). These results extend the input-effect pattern to a second completion model on the same fixed recovery materials. The API request alias was `deepseek-chat`; all response identifiers were `deepseek-flash`.

**Availability of an initial submission.** On 200 problems with parseable initial submissions, adding candidates to the supplied draft produces no change in item-level correctness: both conditions answer 192 problems correctly. When the draft is absent, candidates increase the correct count from 61 to 115, a gain of 27 percentage points. Candidate information therefore remains useful in this cohort, with its incremental value depending on whether the previous draft is available. Cohort composition and draft content also differ from the failure cohort, so the between-cohort contrast does not isolate the presence of a final answer.

**Recovery allowance.** Raising the recovery limit from 32 to 256 tokens leaves item-level correctness unchanged across all four conditions. Two output strings do change, reaching 49 and 132 tokens, and parseability improves from 789 to 791 of 792 outputs. Correctness is stable despite these changes in output behavior. Without candidates, a 512-token limit also retains the draft-only and question-only correct counts of 67 and 18, a 24.75-point difference (unadjusted paired p = 1.36 × 10⁻¹⁰). These comparisons retain the single-line submission instruction; they do not test unrestricted continuation of a derivation.

**Prompt language.** With the recovery instructions translated into English, the 97-problem subset retains a positive candidate effect of 22.68 points (Holm-adjusted p = 2.10 × 10⁻⁵) and a negative interaction of −21.65 points (secondary p = 0.000402). The draft effect is positive at 7.22 points but is not statistically established (Holm-adjusted p = 0.265; 95% interval [−3.09, 17.53]). S1 Appendix, Section F gives the executed English instructions and same-subset Chinese results. The evidence supports candidate assistance under both instruction languages, while remaining less conclusive for the English draft contrast.

# Discussion

## What the comparisons explain

The experiments distinguish two outcomes of an attempt: its submitted answer and the material it leaves for a later call. The development comparison first separates failure to deliver an answer from its mathematical correctness. Under a common submission instruction, the factorial comparison then shows that a later answer depends on which information is carried forward. Because every condition includes a fresh call, the draft gain is not explained by the mere availability of another submission attempt. Because candidates are held fixed in the primary draft contrast, candidate assistance alone does not explain that gain either. The retention comparison adds a further distinction: keeping a similar quantity of text need not preserve a similar amount of downstream usefulness.

Candidate information makes the conditional nature of that value visible. In the failure cohort, it reduces the marginal draft gain while raising overall accuracy. In the cohort with parseable initial submissions, candidates help when the draft is absent but add no correct answers when it is supplied. These outcomes support a common interpretation: an input contributes relative to the information already available, rather than carrying a fixed accuracy benefit of its own.

These findings support an account of answering as a sequence of information-dependent operations. Text produced in one call becomes an input to the next, and its value is expressed through the next call’s outcome. Partial calculations, candidate solutions and answer cues may all support that transition. The experiments identify the consequences of retaining or removing the record; they do not establish that the initial model had already internally solved every subsequently recovered problem. This distinction makes the result useful for workflow design without treating the visible draft as a complete explanation of internal computation.

## Implications for using language models

For users, the first decision is whether the failure concerns submission. If a derivation ends without a usable answer, a separate request that explicitly asks for the final value is a concrete recovery option. The development comparison shows why the requested deliverable must fit the output allowance; the factorial comparison shows why the existing draft can be worth carrying into that request. A parseable response still needs a correctness check: Algorithm 1 detects missing submissions and does not diagnose a well-formatted but incorrect answer.

The next decision is what information to supply. On the tested failure cohort, retaining the draft adds 26 correct answers on balance when candidates are already present, although it also changes 13 previously correct answers to incorrect ones. This supports evaluating draft reuse as a recovery policy rather than trusting every retained derivation. Candidate availability should also be recorded when judging performance: the tested candidates include the correct value and substantially change recovery accuracy. The result does not justify manufacturing arbitrary options for an open problem and expecting the same improvement.

When a draft must be shortened, the relevant measure is how well the retained material supports the next answer. At similar average lengths, trailing excerpts yield 20 more correct answers than leading excerpts in this cohort. This gives users a concrete retention policy to test on comparable workflows, while the full-versus-trailing result does not establish that shortening is lossless. The methodological lesson is to compare retention choices on the same tasks and final-answer requirements, rather than judge compression by token count alone.

In everyday analysis and enterprise decisions, analogous choices arise when earlier calculations, constraints and alternatives are passed to a later request for a recommendation. The study motivates testing those handoffs: compare the same downstream tasks with and without the prior analysis, then test what survives a shorter record. These are prospective uses of the experimental method. Their success rates must be measured in the target setting, where candidate alternatives may omit a satisfactory answer and correctness may require external judgment.

## Scope of the explanation

The strongest evidence concerns paired input changes on a fixed cohort of initially unsuccessful mathematical submissions. A second completion model extends the factorial result on those same drafts; the retention advantage is established in the original Qwen setting. The source collection had previously been used, and the automated submission-status classification does not exclude answer cues in the drafts. The procedure is evaluated under explicit brief-submission instructions, so its measured contributions do not rank it against restarting or continuing with a larger reasoning budget. Supplying drafts also increases input length and computation; the comparisons measure the effect of the tested workflows, not their efficiency at equal total computational cost.

# Conclusions

A failed mathematical submission can leave text that improves a later answer. The same-problem comparisons show that this value depends on the candidates supplied and on the material retained: drafts and candidates each contribute, their gains are subadditive, and trailing excerpts outperform leading excerpts of similar average length. The study connects a practical problem—what to do with unfinished work—to a method for measuring the contribution of each step in the answering process. For users, it supports treating final submission, draft reuse and retention as choices to evaluate explicitly. For evaluation, it shows why a single success-or-failure score cannot fully characterize the useful material produced along the way.

# Acknowledgments

OpenAI Codex, accessed through the Codex desktop application, assisted with English drafting, narrative revision, literature searches, consistency checks and analysis of supplied experiment records. Numerical checks used item-level records and analysis scripts; automated consistency judgments did not replace those checks.

# References

1. Wang H, Zhu M. The detection–extraction gap: Models know the answer before they can say it. arXiv:2604.06613 [Preprint]. 2026 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2604.06613. doi: 10.48550/arXiv.2604.06613.

2. Ballon M, Verbeken BF, Ginis V, Algaba A. Probing the trajectories of reasoning traces in large language models. arXiv:2601.23163 [Preprint]. 2026 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2601.23163. doi: 10.48550/arXiv.2601.23163.

3. Liu D, Wang Z, Liu X, Li J, Hu Y, Tang M, et al. When can LLM reasoning reliably reuse intermediate results? arXiv:2610.27662 [Preprint]. 2026 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2610.27662. doi: 10.48550/arXiv.2610.27662.

4. Wei J, Wang X, Schuurmans D, Bosma M, Ichter B, Xia F, et al. Chain-of-thought prompting elicits reasoning in large language models. arXiv:2201.11903 [Preprint]. 2022 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2201.11903. doi: 10.48550/arXiv.2201.11903.

5. Lanham T, Chen A, Radhakrishnan A, Steiner B, Denison C, Hernandez D, et al. Measuring faithfulness in chain-of-thought reasoning. arXiv:2307.13702 [Preprint]. 2023 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2307.13702. doi: 10.48550/arXiv.2307.13702.

6. Raman NK, Lundy T, Leyton-Brown K. Reasoning models are test exploiters: Rethinking multiple choice. Proceedings of the 43rd International Conference on Machine Learning. Proceedings of Machine Learning Research. 2026;306:103497–103518. Available from: https://proceedings.mlr.press/v306/raman26a.html.

7. Madaan A, Tandon N, Gupta P, Hallinan S, Gao L, Wiegreffe S, et al. Self-Refine: Iterative refinement with self-feedback. arXiv:2303.17651 [Preprint]. 2023 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2303.17651. doi: 10.48550/arXiv.2303.17651.

8. Shinn N, Cassano F, Berman E, Gopinath A, Narasimhan K, Yao S. Reflexion: Language agents with verbal reinforcement learning. arXiv:2303.11366 [Preprint]. 2023 [cited 2026 Dec 5]. Available from: https://arxiv.org/abs/2303.11366. doi: 10.48550/arXiv.2303.11366.

# Supporting information

**S1 Appendix. Recovery protocols and supplementary analyses.** Executed prompts, runtime settings, sample selection, submission and scoring audits, retention construction, candidate-position checks and supplementary comparisons.
