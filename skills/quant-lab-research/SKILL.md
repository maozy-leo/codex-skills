---
name: quant-lab-research
description: 使用本机 Quant Lab MCP 查询沪深 A 股历史行情与基本面，执行金融数据分析、策略回测、事件研究、时序预测、机器学习或约束资产配置，复核并保存研究。适用于用户要求使用 Quant Lab、Final_Project 行情库或本地股票研究工具的任务。
---

# Quant Lab 本地研究

通过 `quant_lab` MCP 操作 [Final_Project](https://github.com/maozy-leo/GroupAssignment_FinancialDataAnalysis/tree/financial-research-platform/Final_Project)。由 Codex 规划、分析和解释，工具读本地 DuckDB 并计算。直接调用不启动项目的 DeepSeek 对话或独立审查。只把必要的指标、行和图读入对话。

## 选择样本

- 名称或简称用 `search_stocks(keyword)` 消歧。按连续字串匹配，口语缩写无结果时改用证券简称，例如将“招行”换成“招商银行”。`inspect_data()` 查询库的起止日，`inspect_data(symbol)` 查个股。用实际覆盖日期解释“最近”。历史股票名称来自最新收录的简称。
- `list_tools(keyword)` 搜索注册工具，`describe_tool(tool)` 查询所需的 `input_schema` 和产物类型。名称、枚举、窗口与默认参数以此为准。
- 多次比较用 `prepare_dataset(universe, start, end, warmup, include_fundamentals)` 冻结共同样本。代码带交易所后缀，日期为 YYYY-MM-DD，起止日均包含。记录返回的 `study_id` 与 `dataset_id`。前者标识研究，后者引用行情表。核对实际预热日数和警告，`is_evaluation=false` 的历史不计入绩效。估值、行业和市值缺少可核验的逐项披露时刻。
- 仅查询几行行情时，准备小区间、`warmup=0`，用 `read_table` 读取 `artifact_id=dataset_id`。大表先选列和小页，`limit` 最多 100，沿 `next_offset` 翻页。

## 组合工具与复核

`run_tool` 的 `study_id` 放在外层，`dataset_id` 或上游 `artifact_id` 放在 `inputs` 内。示例中的两个占位符分别替换为同一次取数的返回值。

```json
{
  "study_id": "<study_id>",
  "tool": "forecast_ar",
  "inputs": {"dataset_id": "<dataset_id>", "oos_start": "2024-01-01", "window": 504, "lags": 5}
}
```

按问题选择检查项。多种方案尽量固定样本和基准，一次改变一个条件。

- **时间序列**　指定样本外起点，诊断限于训练期。AR 对照零收益预测，方差模型在相同日期比较 QLIKE 和 VaR 超损率。价格相关性与协整分开解释。
- **机器学习**　检查 `tree_folds` 中标签实现日期是否早于测试折。概率校准分别比较 `raw`、`calibrated` 和 `full` 的 Brier，区分校准效果与留样成本。合并 AUC 与逐折均值分开报告。
- **资产配置与回测**　核对满仓、单股及分组目标上限和实际调仓日。权重、收益下限和策略费率用小数，滚动配置 `cost_bps` 用单边基点。静态估计与样本外费后表现分开。滚动等权对照不受优化约束。
- **全市场事件**　可从 `run_tool(tool="detect_events", inputs=...)` 开始，省略 `study_id` 创建研究。后续用同一个 `study_id`，依次传 `events`、`event_features`、`matches` 的表 ID，核对匹配平衡、样本流失和共同窗口。

先检查 `status`、`warnings` 和 `metrics`。失败时根据 `error` 更正输入，不能擅自放宽用户约束。按 `artifacts[].type` 选择表或图，使用对应的 `id` 调用 `read_table` 或 `read_figure`。研究编号和表编号不能混用。报告实际样本、方法、对照、指标及关键限制，避免把历史比较表述为未来收益承诺。

## 保存和复查

需要留档时，在全部实验完成后调用 `save_research(study_id, title, question, conclusion)`。写明结论的依据、局限和必要的对照，原始参数、指标和图表由服务自动附上。向用户返回研究编号和本地 `report` 文件链接。草稿仅在当前连接有效，保存后封存。`open_research(study_id)` 可跨连接回看，传 `task_id` 可读取单步记录，表图仍通过原编号读取。调整条件时新建研究。

若找不到 `quant_lab`，检查 Codex 的 MCP 配置和 [安装说明](https://github.com/maozy-leo/GroupAssignment_FinancialDataAnalysis/blob/financial-research-platform/Final_Project/README.md)。若当前工作区已有 Final_Project，也可依照 `docs/工具协议.md` 使用 `notebooks.offline.Study` 做同口径计算，说明实际使用的入口。
