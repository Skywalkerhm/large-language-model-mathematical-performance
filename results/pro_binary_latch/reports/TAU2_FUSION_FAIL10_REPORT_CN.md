# FoldX-PBL 融合工作流：tau2 失败题 10 题试跑

日期：2026-11-12  
样本：原 Pro-Binary-Latch Pilot 使用的 10 道真实 tau2 失败题  
设置：30 steps、120 秒、seed 300、并发 2

## 1. 结论

融合 MVP 已完成真实 tau2 工具链运行。

- 官方原始通过：3/10
- timeout/max_steps 后进行 ready 状态复核：5/10
- 与旧 Pro-Binary-Latch Pilot 的 ready 结果相同，均为 5/10
- 通过题目集合发生变化：新增 Airline 35，丢失 Telecom service issue

这说明“PBL 画像 + FoldX 式任务树 + 硬门”可以运行并完成部分复杂任务，但当前版本没有提高总体通过数。主要瓶颈是：

1. 初始用户消息不足以稳定判出最终任务，PBL 画像需要随对话更新。
2. 多交付长流程仍受 30 步和 120 秒预算限制。
3. 重复注入完整约束会增加上下文和推理开销。
4. Telecom 仍缺少细粒度的设备根因诊断子树。
5. Retail 仍缺少准确的商品替换选择流程。

## 2. 逐题结果

| 域 | Task | 原始结果 | 终止原因 | ready 结果 | 说明 |
|---|---|---:|---|---:|---|
| Airline | 7 | ❌ | max_steps | ❌ | 已查到两个订单并部分处理，但未完成全部新意图 |
| Airline | 14 | ❌ | timeout | ❌ | 多轮搜索、改签和支付拆分未能收尾 |
| Airline | 22 | ✅ | user_stop | ✅ | 三个写操作全部正确 |
| Airline | 35 | ❌ | timeout | ✅ | 最终 DB 和沟通状态正确，但超时 |
| Retail | 9 | ✅ | user_stop | ✅ | 换货动作和 DB 正确 |
| Retail | 22 | ❌ | timeout | ✅ | 用户和订单地址最终状态正确 |
| Retail | 39 | ✅ | user_stop | ✅ | 地址修改与最低价 T 恤回答正确 |
| Retail | 41 | ❌ | timeout | ❌ | 已完成多项地址和换货写操作，但最终状态仍不符 |
| Telecom | mobile_data_issue | ❌ | max_steps | ❌ | 设备最终状态未满足全部断言 |
| Telecom | service_issue | ❌ | max_steps | ❌ | 支付和恢复线路已执行，但最终状态仍不符 |

## 3. 与旧 PBL Pilot 对比

旧 Pilot：

| 域 | 旧 PBL |
|---|---:|
| Airline | 1/4 |
| Retail | 3/4 |
| Telecom | 1/2 |
| 合计 | 5/10 |

融合 MVP：

| 域 | 原始 | ready |
|---|---:|---:|
| Airline | 1/4 | 2/4 |
| Retail | 2/4 | 3/4 |
| Telecom | 0/2 | 0/2 |
| 合计 | 3/10 | 5/10 |

差异：

- Airline 35 是新增的 ready 通过。
- Retail 22 原始运行超时，但最终状态正确。
- Telecom service issue 从旧 PBL 的通过变为失败。
- Telecom 两个复杂诊断题仍需要专用根因子树。

## 4. 融合工作流实际表现

### 已生效的能力

- PBL 首轮画像成功生成并编译成 `FusionTaskEnvelope`。
- FoldX 风格任务树被注入 tau2 agent。
- 首轮 lookup 门能够推动 agent 先查用户、订单或设备。
- 多写任务能够按顺序执行。
- 写入后能够触发部分状态重读。
- Retail 9、Airline 22、Retail 39 等常规流程保持正确。

### 暴露的问题

#### 4.1 初始画像噪声大

多条轨迹的首轮 PBL 主意图被识别为 `read_only`，但实际后续需要取消、换货、改签或修改地址。

原因是 tau2 用户往往逐步披露目标。对完整对话的静态首轮分类，不能代表后续任务状态。

#### 4.2 画像没有随用户新意图刷新

当用户中途增加、取消或修改目标时，当前融合 envelope 没有重新编译。Airline 7 和 14 因而容易漏掉新交付或继续按旧计划推进。

#### 4.3 长流程仍然受预算限制

Airline 7、14、35，Retail 22、41 和两道 Telecom 题都受 `max_steps` 或 timeout 限制。

融合门控增加了必要动作，但没有同步提供更强的预算感知执行。

#### 4.4 通用约束重复注入

首轮完整任务树有价值，但后续每轮重复完整 plan、profile 和 24 节点判断会增加上下文负担。

#### 4.5 领域专用交付不足

- Retail 41 已经执行地址和换货相关工具，但商品选择最终不一致。
- Telecom mobile data 已经执行多项网络修复，但最终设备状态仍未满足全部断言。
- Telecom service issue 已经支付账单和恢复线路，但 SIM/状态链仍未闭环。

## 5. 下一版必须修改

### 5.1 动态重编译 Profile

每次用户消息新增明确目标时，重新解析或增量更新：

- 新意图
- 多实体
- 新写操作
- 目标变化
- 新的缺失信息

已完成交付不能被新计划删除，只更新尚未完成的部分。

### 5.2 压缩后续轮次约束

第一轮保留完整 plan；后续只注入：

- 尚未完成的交付
- 当前未满足的硬门
- 最近一次工具结果摘要
- 下一步必须验证的内容

### 5.3 区分“验证事实”和“额外工具调用”

写工具成功返回并不总是足够证明最终状态。但也不应无条件要求每个写操作后重新读取。

只对领域策略明确要求、或工具返回不足以确认状态的对象增加强制回读。

### 5.4 增加领域执行包

Retail：

- 商品替代选择
- 精确 variant 对比
- 换货前后价格差异

Telecom：

- 网络偏好
- VPN
- 数据节省模式
- 流量余额与加油包
- 境外漫游
- SIM 状态
- 账单暂停与恢复

Airline：

- 多实体排序
- 改签/取消/新订单的拆除选择
- 支付方式组合与拆单

### 5.5 预算感知调度

在剩余步骤不足时：

- 优先完成外部状态修改
- 合并低价值只读检查
- 在时间耗尽前明确收尾
- 避免已正确状态被后续多余操作破坏

## 6. 评测卫生

当前用户模拟器会在首轮偶发直接返回 `STOP`。该问题与旧报告中的无效 Retail 对照一致。

本次启动器只对以下情况做重试：

- 首轮
- 尚没有任何用户诉求
- 用户模拟器直接返回 STOP

若连续 5 次仍失败，使用当前任务的 `Reason for call` 作为确定性的首轮诉求。该处理不修改任务、预期动作、工具环境或官方评分器。

## 7. 产物

- 融合代理：`integration/latch_tau2_fusion_agent.py`
- 约束编译器：`integration/fusion_policy.py`
- tau2 启动器：`integration/run_tau2_fusion.py`
- 失败题运行器：`scripts/run_tau2_fusion_fail10.py`
- ready 复核：`scripts/review_tau2_fusion_fail10.py`
- 融合 trace：`reports/latch_tau2_fusion_trace.jsonl`
- ready 结果：`reports/tau2_fusion_fail10_ready_review.json`
- 原始运行结果：`tau2-bench-main/data/simulations/pro_fusion_fail10_20261112_*`

## 8. 最终判断

这次实验证明融合工作流已经能实际驱动 tau2 agent，但当前版本只是可运行的 MVP，不是完成品。

当前最值得继续做的是“动态画像刷新 + 紧凑运行时门控 + 领域执行包”，而不是继续增加通用规则。下一步应在保持官方 30 步/120 秒预算的情况下重跑同一 10 题，验证是否能超过 5/10 的 ready 通过数。
