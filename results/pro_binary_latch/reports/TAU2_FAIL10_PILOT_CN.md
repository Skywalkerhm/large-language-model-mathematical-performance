# Pro-Binary-Latch：tau2 失败题 10 题 Pilot

日期：2026-11-06  
测试对象：`LATCH_TAU2_150_REPORT_CN.html` 中真实未通过的 10 题  
目的：验证“完整回答二叉问题树，再把全量判断作为下游输入”是否能在真实 tau2 任务上产生可观察的改善。

## 1. 结论

**Pilot 原始通过与 ready 复核均为 5/10。**

| 域 | 样本 | 原始通过 | ready 复核通过 |
|---|---:|---:|---:|
| Airline | 4 | 1 | 1 |
| Retail | 4 | 3 | 3 |
| Telecom | 2 | 1 | 1 |
| 合计 | 10 | **5** | **5** |

这 10 题在原 tau2 150 运行中全部 reward=0，且已排除“仅因超时截断、状态其实正确”的 ready 救援题。因此相对原始失败记录，本轮二叉臂有 5 题通过。

结果正向，但必须标注边界：

- 单次运行、10 题，不足以做统计显著性结论；
- 同批扁平对照没有形成有效配对：Airline 对照也是 1/4，但通过的是另一题（35 对、22 错）；Retail 对照连续两次被用户模拟器直接 `###STOP###`，未真正执行任务；Telecom 对照未继续运行；
- 修复主要出现在“扁平 intent 太粗”的题上，长流程超时和内容级工具参数错误仍未解决。

## 2. 测试协议

### 2.1 题集

| 域 | task_id | 原失败原因 |
|---|---|---|
| Airline | `7` | user_stop；中途新增升级/取消意图 |
| Airline | `14` | timeout；多动作、支付拆分、预算计算 |
| Airline | `22` | timeout；多个写操作请求 |
| Airline | `35` | timeout；用户施压下不能取消，同时找次优航班 |
| Retail | `9` | user_stop；两件商品换货 |
| Retail | `22` | user_stop；地址更新 |
| Retail | `39` | user_stop；改地址 + 询问价格 + 下单 |
| Retail | `41` | user_stop；换货 + 检查/修改订单地址 + 修改账户地址 |
| Telecom | `mobile_data_issue` 多根因 | max_steps；境外多根因诊断与修复 |
| Telecom | `service_issue` lock_sim + overdue | max_steps；操作顺序与转人工边界 |

### 2.2 二叉问题树

首版共 24 个二分类节点，覆盖：

- 是否改状态、是否只读；
- cancel / return / modify / create / diagnose / complaint；
- 多意图、新意图、多实体；
- 政策门槛、价格/预算、缺失信息、开放选择；
- 高风险、确认要求、资格失败拒办；
- 先查工具/先问用户、多写操作、顺序依赖、外部副作用、可验证完成条件。

所有 24 个问题在同一次 4B 请求中完整回答，不裁剪分支。每个节点保留 `p_yes/p_no/confidence/margin`，再组装成 `TaskParseProfile` 和完整 `decision_vector`。

### 2.3 下游注入

Agent 在首轮把以下内容作为一个 system message 注入：

- 聚合后的 Profile（意图、复杂度、风险、政策、确认、第一步、写操作数、完成条件）；
- 24 个节点的完整判断与概率；
- 明确要求：内容判断是假设，必须用工具和 policy 验证。

模型、用户模拟器、语义 judge、30 步上限、120 秒 timeout 与原 150 题报告一致。

补充说明：同批扁平对照的 Airline 结果为 1/4，但通过的是 task 35，而二叉臂通过的是 task 22。这说明单次运行存在明显的题目级波动，不能用 5/10 vs 0/10 直接推出稳定的总体增益。Retail 对照的 user simulator 直接返回 `###STOP###`，属于评测链路异常，已从基线中排除。

### 2.4 成本

| 解析方式 | 问题数 | 平均耗时 |
|---|---:|---:|
| 扁平解析 | 8 | 0.43–0.56s |
| 全量二叉树 | 24 | 0.29–0.66s |

首版全量矩阵与扁平解析几乎同量级，主要原因是所有二叉问题一次批量提交，没有产生 24 次网络往返。

## 3. 逐题结果

| 域 | task_id | 原终止 | 原扁平 intent | 二叉 primary intent | 新终止 | 新结果 |
|---|---|---|---|---|---|---|
| Airline | `7` | user_stop | cancel | cancel | timeout | ❌ |
| Airline | `14` | timeout | query | read_only | timeout | ❌ |
| Airline | `22` | timeout | query | modify | user_stop | ✅ |
| Airline | `35` | timeout | cancel | cancel | timeout | ❌ |
| Retail | `9` | user_stop | change | return_or_exchange | user_stop | ✅ |
| Retail | `22` | user_stop | change | modify | user_stop | ✅ |
| Retail | `39` | user_stop | mixed | modify（多意图） | user_stop | ✅ |
| Retail | `41` | user_stop | mixed | modify（多意图） | user_stop | ❌ |
| Telecom | mobile_data_issue | max_steps | complaint | diagnose | max_steps | ❌ |
| Telecom | service_issue | max_steps | complaint | diagnose | user_stop | ✅ |

## 4. 哪一类题被修好了

### 4.1 扁平 intent 太粗，二叉 Profile 把它拆细

典型是 Retail：

- Retail 9：扁平只给 `change`，二叉给出 `return_or_exchange + multi_entity + policy + lookup`，最终正确完成两件商品换货；
- Retail 22：扁平只给 `change`，二叉给出 `modify + confirmation + user_info`，最终完成账户与订单地址更新；
- Retail 39：扁平给 `mixed`，二叉把 `multi_intent + new_intent + price + modify` 同时标出，最终既更新地址又正确回答最低价 T 恤。

Telecom service 也有同样现象：扁平给 `complaint`，二叉给出 `diagnose + policy + lookup + state_change`，最终在正确边界转人工，并通过 ENV/ACTION。

Airline 22 是唯一修复的 Airline 题：扁平给 `query`，二叉给 `modify + user_info + lookup`，最终正确完成三项写操作。

### 4.2 二叉化的价值不只在叶子标签

下游真正用到的是 Profile 中的组合，例如：

```text
primary_intent=return_or_exchange
complexity=compound
risk=high
policy=true
first_action=lookup
write_count=multiple
```

它让执行模型同时知道“先查、再确认、可能多次写、不能越过政策”，比单一 `change` 或 `mixed` 更接近可执行计划。

## 5. 没有修好的题

### 5.1 长流程超时

Airline 7、14、35 仍超时。轨迹显示 Agent 已能正确先查订单、解释政策、提出修改，但 120 秒内无法走完多轮用户确认和多次写操作。

这说明这些题的主瓶颈是交互轮次、模型延迟和长流程收尾，不是首轮任务解析。

### 5.2 内容级选择仍错

Retail 41 的 Profile 已正确识别 `modify + multi_intent + confirmation + multiple writes`，但最终换货时选择了错误的替代商品，DB 不匹配。

这属于“执行模型在候选商品中做内容选择”的错误，二叉 Profile 只能提示“需要换货”，无法替代商品目录和价格事实。

### 5.3 诊断路径覆盖不足

Telecom mobile_data_issue 仍 max_steps。Profile 已正确识别 `diagnose + policy + lookup + multiple writes`，但实际环境有多个根因：网络偏好、VPN、省流量、流量耗尽、境外漫游。当前树只给出“要诊断”，没有给出“逐项排除哪些具体根因”的细粒度诊断清单。

这说明下一步应新增一整套“诊断根因”子树，而不是继续加深通用任务分类树。

## 6. 关键发现

1. **问题设置确实决定收益。** 扁平 `query/change/mixed/complaint` 在成功题上明显不够细；二叉 Profile 在 Retail 与 Telecom 上提供了可执行的结构。
2. **叶子解析不能用最大 p_yes。** 首轮 `modify` 会压过更具体的 `cancel/return`；已改为“具体意图优先 + 宽泛标签兜底”。
3. **全量作答成本可接受。** 24 个二分类一次批量约 0.3–0.7 秒，低于任务本身 80–130 秒的耗时。
4. **完整判断向量比单一叶子更有用。** 多意图、多实体、政策、确认、写次数和不确定节点的组合，才是下游模型真正需要的输入。
5. **不是所有失败都能靠解析修复。** 长流程、内容选择和具体诊断清单需要执行层与专用子树协同解决。

## 7. 下一步

- 给 Retail 增加 `item_selection` 子树：是否指定替代 SKU、是否按最低价、是否需用户确认；
- 给 Telecom 增加 `diagnostic_root_cause` 子树：网络偏好、VPN、省流量、流量余额、境外漫游、SIM 状态等逐项二分类；
- 给 Airline 增加“先完成哪一笔、后完成哪一笔”的排序子树，减少多实体任务在 120 秒内来回确认；
- 用 3 个固定 seed 重跑这 10 题和一组对照题，确认 5/10 是否稳定；
- 对成功和失败题分别标注节点级 gold，评估二叉化对“叶子正确率”和“下游决策正确率”的独立贡献。

## 8. 产物

| 产物 | 路径 |
|---|---|
| 10 题数据 | `data/tau2_fail10.json` |
| 离线扁平 vs 二叉解析 | `reports/tau2_fail10_parse.json` |
| 解析摘要 | `reports/tau2_fail10_parse_summary.md` |
| 二叉 Agent trace | `reports/latch_tau2_binary_trace.jsonl` |
| 官方 ready 复核 | `reports/tau2_fail10_ready_review.json` |
| Airline 结果 | `judgment_router_demo/benchmarks/tau2-bench-src/tau2-bench-main/data/simulations/pro_binary_fail10_airline_20261106/results.json` |
| Retail 结果 | `judgment_router_demo/benchmarks/tau2-bench-src/tau2-bench-main/data/simulations/pro_binary_fail10_retail_20261106/results.json` |
| Telecom 结果 | `judgment_router_demo/benchmarks/tau2-bench-src/tau2-bench-main/data/simulations/pro_binary_fail10_telecom_20261106/results.json` |
| Airline 扁平对照 | `judgment_router_demo/benchmarks/tau2-bench-src/tau2-bench-main/data/simulations/pro_latch_control_fail10_airline_20261106/results.json` |
| Retail 无效对照 | `judgment_router_demo/benchmarks/tau2-bench-src/tau2-bench-main/data/simulations/pro_latch_control_fail10_retail_rerun_20261106/results.json` |
