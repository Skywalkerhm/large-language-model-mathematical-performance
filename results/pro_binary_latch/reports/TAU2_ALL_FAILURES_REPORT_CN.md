# Pro-Binary-Latch：tau2 全部 77 道错题完整复跑

日期：2026-11-06

## 1. 最终结果

- 复跑范围：原 tau2 150 题中 **77 道 reward < 1 的题**
- 原始通过：**12/77**
- ready 复核通过：**25/77**
- 原失败集中已有 ready 救援：14/77
- 相对原 ready 口径新增：**14 题通过、3 题回退，净增 11 题**
- 若其余 73 道原通过题保持不变，完整 150 题口径约为：原始 **85/150（56.7%）**，ready **98/150（65.3%）**
- 二叉解析平均耗时：**0.480s**
- Profile 解析错误：**0**
- 平均不确定节点数：3.86

> 77/77 都产生了有效二叉 Profile。25 道在首轮并发时遇到 4B HTTPError，已加锁/重试后单独补跑并替换。

## 2. 分域结果

| 域 | 原失败题 | 原始通过 | ready 通过 | 原 ready 通过 | 净增 | parse-fix 补跑 |
|---|---:|---:|---:|---:|---:|---:|
| airline | 18 | 4 | 6 | 5 | +1 | 4 |
| retail | 18 | 5 | 10 | 4 | +6 | 6 |
| telecom | 41 | 3 | 9 | 5 | +4 | 15 |

终止原因分布：`{"max_steps": 45, "timeout": 16, "user_stop": 16}`。

## 3. 原始通过的题目

| 域 | task_id |
|---|---|
| airline | `12` |
| airline | `22` |
| airline | `41` |
| airline | `48` |
| retail | `9` |
| retail | `8` |
| retail | `22` |
| retail | `39` |
| retail | `44` |
| telecom | `[mobile_data_issue]data_mode_off|data_usage_exceeded[PERSONA:None]` |
| telecom | `[service_issue]contract_end_suspension|unseat_sim_card[PERSONA:Hard]` |
| telecom | `[service_issue]airplane_mode_on|lock_sim_card_pin|unseat_sim_card[PER…` |

## 4. ready 复核新增通过

这些题原始轨迹 reward=0（timeout / max_steps），但环境状态或动作已经正确，用官方 AGENT_STOP 口径复评后通过。

| 域 | task_id | 终止原因 |
|---|---|---|
| airline | `10` | timeout |
| airline | `45` | timeout |
| retail | `20` | timeout |
| retail | `30` | max_steps |
| retail | `31` | max_steps |
| retail | `29` | max_steps |
| retail | `42` | max_steps |
| telecom | `[mobile_data_issue]airplane_mode_on|bad_network_preference[PERSONA:Ha…` | max_steps |
| telecom | `[mobile_data_issue]data_usage_exceeded|user_abroad_roaming_enabled_of…` | max_steps |
| telecom | `[mobile_data_issue]data_saver_mode_on|data_usage_exceeded[PERSONA:Eas…` | max_steps |
| telecom | `[mobile_data_issue]bad_network_preference|bad_vpn|user_abroad_roaming…` | max_steps |
| telecom | `[mobile_data_issue]airplane_mode_on|bad_network_preference|user_abroa…` | max_steps |
| telecom | `[mobile_data_issue]bad_network_preference|data_mode_off|data_saver_mo…` | max_steps |

## 5. 相对原 ready 口径回退

| 域 | task_id | 新终止原因 |
|---|---|---|
| retail | `32` | max_steps |
| telecom | `[mobile_data_issue]airplane_mode_on|bad_network_preference|data_mode_…` | max_steps |
| telecom | `[service_issue]airplane_mode_on|overdue_bill_suspension[PERSONA:None]` | max_steps |

## 6. 结论

- Airline 的原失败题仍以长流程 timeout 为主，ready 口径从 5 提升到 6。
- Retail 是首版二叉 Profile 最有效的域：18 道原失败题中 ready 通过 10 道。
- Telecom 仍受 30 步上限约束：41 道题中 36 道非结束题 max_steps；Profile 能识别 diagnose，但缺少具体根因子树。
- 按完整 150 题静态拼接估算，ready 口径约为 98/150（65.3%），比原 87/150 净增 11 题；这不是重新跑完整 150 题的严格配对结果。
- 下一阶段优先补 Telecom 根因诊断子树和 Airline 多实体操作排序，并做 3 个固定 seed 的稳定性复验。

## 7. 产物

| 产物 | 路径 |
|---|---|
| 合并逐题 JSON | `reports/tau2_all_failures_combined.json` |
| 合并逐题 CSV | `reports/tau2_all_failures_combined.csv` |
| 主运行 ready 复核 | `reports/tau2_all_failures_ready_review.json` |
| parse-fix ready 复核 | `reports/tau2_parsefix_ready_review.json` |
| 二叉 Agent trace | `reports/latch_tau2_binary_trace.jsonl` |
| 原始失败清单 | `data/tau2_all_failures.json` |
