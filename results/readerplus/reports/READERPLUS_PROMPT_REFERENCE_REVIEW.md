# ReaderPlus Prompt Reference Review

日期：2026-10-21

## 结论

`semstate_math_lab` 对 ReaderPlus 有参考价值，但价值主要集中在**候选打分协议、独立求解 prompt、置信度解释和验证职责边界**，不是它依赖 SymPy 的符号执行/步骤验证。

## 可直接参考

### 1. Native 独立求解 prompt（最高优先级）

`demo/native_qwen.py::solve_choice_explain` 的写法是：

- “Solve the mathematics problem carefully.”
- “Show a concise step-by-step derivation.”
- “Then choose exactly one option.”
- “Your last line must be exactly `Final answer: N`.”
- prompt 不告诉模型 Reader 已经选了哪个答案。

ReaderPlus 当前 `generate_solution` 的写法是：

- “The Reader has selected option N.”
- “Write a derivation that justifies this selected answer.”
- 最后要求 `Final answer: N`。

这是一个确认偏差：Native 被要求证明 Reader 的答案，而不是独立求解。它会让 Reader/Native conflict 信号变弱，也会影响 slow path 和 fallback。建议新增独立求解版本，不传入 Reader 选项，再与 Reader 比较。

### 2. Reader 概率是相对分数，不是校准正确率

`demo/numeric_ranker.py` 明确说明概率是四个候选内的相对概率，不是 calibrated correctness probability。ReaderPlus 当前使用 0.40/0.70 固定阈值，应继续只在 validation 上校准，不要把 0.40 当作真实正确率。

### 3. 候选标记和顺序协议

`src/answer_ranking_features.py` 使用：

- `[END_QUESTION]`
- `Option i: $candidate$`
- `[END_CANDIDATE_i]`
- 一次 causal forward，不做 LM-head 生成

ReaderPlus 已经沿用这套 prompt 和四顺序协议，应保持不变。

### 4. analysis 的职责边界

`generate_analysis` 要求只给决策依据，不直接给最终选择；这个方向是对的。可以进一步在 Reader 的条件上下文中标注：`Decision basis (model-generated, may be wrong): ...`，避免 Reader 把 analysis 当作已验证事实。

### 5. 解析失败时的 prompt 约束

semstate 的 `Final answer` 约束更明确。ReaderPlus 可以在 `generate_solution` 中强调：

- `Final answer: N` 必须是最后一行；
- 后面不允许追加解释；
- 不能输出多个 Final answer。

## 不建议照搬

- `target_system_prompt` / `step_system_prompt`：面向 SymPy 任务/动作 DSL，不是四选一最终答案任务。
- `semstate_reader.py` 的可执行动作选择：依赖 SymPy 执行器和结构化候选，违反 ReaderPlus 当前“不使用外部工具”的约束。
- `recheck.py` 的三轮符号复核：核心是 SymPy worker，不可作为 ReaderPlus 的无工具验证器。
- 多 Reader head（single/deep/five）：semstate 自己也没有证明稳定优势；ReaderPlus 当前 4B SetReader 不是同一套 checkpoint，不能直接套用。
- 9B 特征维度和 9B checkpoint：与 ReaderPlus 的 4B hidden state/checkpoint 不兼容。

## 建议的受控实验

在 32 题 validation 上固定其他条件，只比较：

A. 当前版本：Reader-selected justification prompt。

B. 独立求解：Native 只看题目和四选项，不看 Reader 选项，输出最多 6 步和 Final answer。

C. 独立求解 + Reader analysis：Native 看题目、选项和 analysis，但仍不告诉它 Reader 选了谁。

记录：slow path 准确率、conflict 修正数、Final answer 解析率、fallback 调用数和 fallback 正确率。

若 B/C 在 validation 上稳定优于 A，再在独立 358 题和严格 1,000 题上验证。不要用测试集选 prompt。

## 参考位置

- `math/semstate_math_lab/src/answer_ranking_features.py`
- `math/semstate_math_lab/demo/native_qwen.py`
- `math/semstate_math_lab/demo/numeric_ranker.py`
- `math/semstate_math_lab/demo/recheck.py`
- `math/readerplus/src/readerplus/generator.py`


## 实测结果（2026-10-21）

在严格 1,000 题中选取四门弱学科（intermediate_algebra、counting_and_probability、number_theory、precalculus）各 25 题，共 100 题；按 ID 哈希抽样，不按对错抽样。

| 方案 | 总体 | Fast | Slow |
|---|---:|---:|---:|
| 基线 ReaderPlus | 58/100 | 35/50 | 23/50 |
| 独立求解 prompt，512 | 58/100 | 35/50 | 23/50 |
| 独立求解 prompt，1024 | **74/100** | 35/50 | **39/50** |
| DeepSeek 单顺序，同一 100 题 | 67/100 | — | — |

512 版本 50 道 slow 题中有 40 道在 Final answer 前截断；1024 版本后，slow 解析失败降到 20/50，fallback 调用 20 次、实际替换 16 次。1024 版本有 17 道结果变化：16 道改对、1 道改错。

结论：**去掉 Reader-selected justification、改用独立求解 prompt 有价值，但必须配合足够的生成预算；512 tokens 的结果不能用于判断 prompt 本身。** 该 100 题 pilot 仍需在 validation 固定后，再做完整 358/1,000 复验。


## 完整 1,000 题复验（Independent-1024）

在固定 Reader 路由、候选概率和 analysis 后，完整 1,000 题的 Independent-1024 候选达到 **790/1000 = 79.00%**；基线为 693/1000 = 69.30%，DeepSeek 单顺序为 677/1000 = 67.70%。

- Fast path：415/548 = 75.73%，与基线相同。
- Slow path：375/452 = 82.96%，基线为 278/452 = 61.50%。
- 相对基线净增 97 题；候选独有答对 106 题，基线独有答对 9 题。
- 相对 DeepSeek 单顺序：候选独有答对 217 题，DeepSeek 独有答对 104 题，McNemar p≈2.69e-10。
- Slow 解析失败 111/452；fallback 调用 111 次，实际替换 78 次。

该完整 1,000 题结果复用了 100 题 pilot 的 50 条 slow 结果；prompt 和 1024-token 预算是在看到 pilot 后选择的，因此属于 **test-informed candidate**，仍需新的独立 held-out 复验后才能升级为正式最新版。
