# FoldX-PBL 分组件消融与工作流优化

日期：2026-11-12

## 1. 测试目的

区分以下三部分的实际贡献：

- Pro-Binary-Latch 任务画像
- FoldX 交付树
- PBL + FoldX 融合

所有实验使用同样的 tau2 工具环境、30 步、120 秒和 seed 300。

## 2. 代表难题

选取三道此前均失败的题：

- Airline 7：对话中新意图、多实体和多写操作
- Retail 41：多目标、换货、地址修改和商品选择
- Telecom mobile data：多根因设备诊断

| 方案 | 原始通过 | ready 通过 |
|---|---:|---:|
| PBL-only | 0/3 | 0/3 |
| FoldX-only | 0/3 | 0/3 |
| 融合 v1 | 0/3 | 0/3 |
| 融合 v2 | 0/3 | 0/3 |

结果说明：对这三题，单靠拆题、单靠 PBL 或简单叠加都无法解决领域内容和预算瓶颈。

## 3. 控制组

选取旧 PBL 已知更可能成功的流程：

- Airline 22：多项修改
- Retail 9：换货
- Retail 22：地址更新
- Telecom service issue：账单与线路恢复

| 方案 | 原始通过 | ready 通过 |
|---|---:|---:|
| 同条件 PBL-only | 3/4 | 3/4 |
| 融合 v2 | 1/4 | 1/4 |
| 融合 v3 初版 | 1/4 | 2/4 |

同条件 PBL-only 保住了 Retail 9、Retail 22 和 Telecom service issue；Airline 22 本轮因模型时延超时。

融合 v2 对常规流程的额外树和逐轮门控造成了明显回退。

v3 在加入 PBL 快路径后有所恢复，但仍未完全达到同条件 PBL。

## 4. 结论

当前数据不支持“所有任务都经过 FoldX 动态拆树”：

- 通用单动作任务应优先使用 PBL。
- FoldX-only 不能替代领域流程和工具执行知识。
- FoldX 的价值集中在复合、多交付、多写和新意图累积。
- 强行融合会增加上下文、动作数和 timeout 风险。

## 5. 已实施优化

### 5.1 选择性融合

工作流现在先判断是否需要结构化计划：

```text
简单/单动作/已知领域流程
  → PBL 快路径

复合/多交付/多写/新多意图
  → FoldX 任务树
```

### 5.2 PBL 快路径保真

快路径使用原始 PBL 注入格式：

- 完整 Profile
- 全量二分类判断向量
- 不附加 deliverable/gate 额外文本
- 不逐轮注入 FoldX 提示

### 5.3 动态升级

用户后续引入新的独立目标时，系统可以重新编译 Profile，并在满足多交付条件后升级到 FoldX。

### 5.4 领域计划

结构化路径新增：

- Retail 精确商品/变体选择节点
- Telecom 多根因检查节点
- Airline 多实体动作排序节点

## 6. 当前边界

这些优化解决了“何时使用 FoldX”和“如何减少无意义开销”，但不能解决：

- 商品目录中的精确内容选择
- 电信设备状态的完整领域策略
- 远程模型时延造成的 120 秒超时
- 单次运行的模型波动

下一轮应在 3 个固定 seed 上做配对测试，并单独实现 Retail 和 Telecom 领域包。

## 7. 产物

- 分组件启动器：`integration/run_tau2_fusion.py`
- FoldX-only 代理：`integration/latch_tau2_foldx_agent.py`
- 选择性融合代理：`integration/latch_tau2_fusion_agent.py`
- 融合策略：`integration/fusion_policy.py`
- 通用 ready 复核：`scripts/review_tau2_runs.py`
- 各组件结果：`reports/component_*_ready.json`

## 8. 最终工作流调整

基于以上结果，v0.3 采用：

```text
PBL 主执行
  → 正常完成
  → 结束前 FoldX 缺口审计
  → 有缺口时只做一次局部修复
```

具体实现：

- 默认不预先创建 FoldX 任务树。
- PBL 快路径使用原始 Profile 和全量二分类判断向量。
- 准备结束但没有完成请求写操作时，触发局部修复。
- 已写但缺少状态证据时，才要求验证。
- 已确认完成的任务不会被额外规划。
- 结构化任务树保留为可选模式，通过 `PBL_FUSION_UPFRONT_TREE=1` 开启。

## 9. 缺口审计冒烟

Retail 9 真实运行结果：

- 原始 reward：1.0
- DB：1.0
- Action：6/6
- 终止：正常用户结束
- 未触发不必要的修复回合

这说明默认 PBL 主执行和结束前缺口审计可以共存，并且正常完成路径不会被额外拆树打断。
