---
name: quant-lab-research
description: 使用本机 Quant Lab MCP 查询沪深 A 股历史行情与基本面，按需用只读 SQL 和隔离 Python 脚本进行自定义分析，执行策略回测、事件研究、时序预测、机器学习或约束资产配置，复核并保存研究。适用于用户要求使用 Quant Lab、Final_Project 行情库或本地股票研究工具的任务。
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

## 现有工具不足时

优先组合注册工具。遇到自定义分组、跨表连接或窗口统计，直接调用 MCP 的 `query_sql`。需要特殊估计量、模拟或图表时用 `run_python`。两者独立于 `run_tool`，需要本机 Docker 和最新研究镜像，详见[自定义计算](https://github.com/maozy-leo/GroupAssignment_FinancialDataAnalysis/blob/financial-research-platform/Final_Project/README.md#自定义计算)。容器不可用时报告原因，不能在宿主机直接执行生成的脚本。

1. **取数。** `query_sql(sql, params)` 支持单条 DuckDB `SELECT`，可用非递归 `WITH` 和窗口函数。省略 `study_id` 新建研究。表为 `prices`（行情、`adj_open`、`adj_close`、`tradable`、`is_st`）、`fundamentals`（如 `pe_ttm`、`pb_mrq`、`industry`）、`stock_names`（`stock_name`）。前两张按 `date, symbol` 连接，简称按 `symbol` 连接。用 `?` 绑定值，明确时间边界、停牌口径和排序。禁用表函数、外部读写及多语句。结果限 10 万行、100 列、8 MiB，超限先聚合。用 `preview_rows` 控制预览（0–20）。
2. **复用。** 返回的 `study_id` 和 `artifact_id` 直接传给下一步。`artifact_id` 也可以是 `prepare_dataset` 的 `dataset_id` 或本研究已生成的 Parquet 表 ID。将两个编号同时传给 `query_sql`，即可用 `input_table` 连接或汇总该表。需要对齐同一研究的 2–8 张表时，传 `study_id` 和有序数组 `artifact_ids`，省略 `artifact_id`。SQL 用 `input_1`、`input_2` 等表名按顺序引用。检查连接键唯一性、实际匹配数、丢失行和时点，再把合并表的 `artifact_id` 交给 `run_python`。不要把任意 SQL 表当成标准行情。日收益要在筛选评分期前按股票计算前收，确认缺失值与样本数。
3. **计算。** `run_python(study_id, artifact_id, source, tests)` 只接收本研究的一张表。先核对实际列名。`source` 为 Python 3.11 模块，定义 `research(prices: pd.DataFrame) -> dict[str, int | float]`，返回 1–32 个有限数值，指标名用简短英文标识符。可用 pandas、NumPy、SciPy、statsmodels、sklearn、arch、Matplotlib。不要自写主入口、读取本机文件、发起网络请求或安装依赖。按需在工作目录生成带表头的 UTF-8 CSV 和 PNG，用不同的英文文件名。CSV 会转为可读表。
4. **验证。** `tests` 从 `study` 导入 `research`，在顶层用小型合成数据调用它。用独立公式和数值容差断言预期结果，覆盖边界和时序。先通过测试再执行正式计算。检查 `provenance.assertions_run`、警告及返回的表图。用另一种计算方法或已注册工具交叉核验关键指标。报告和归档仅保留成功步骤、最终脚本和测试，说明方法局限。

例如要统计日内上涨比例，可先调用 `query_sql`。

```json
{"sql":"SELECT date, adj_close / adj_open - 1 AS r FROM prices WHERE symbol = ? AND date BETWEEN ? AND ? AND tradable AND adj_open > 0 AND adj_close IS NOT NULL ORDER BY date","params":["600036.SH","2025-01-01","2025-12-31"]}
```

再把两个返回编号填入 `run_python` 的外层参数，以下为最小示例。

```json
{
  "study_id": "<study_id>",
  "artifact_id": "<artifact_id>",
  "source": "import pandas as pd\n\ndef research(prices: pd.DataFrame) -> dict[str, float]:\n    return {'up_share': float((prices['r'] > 0).mean())}",
  "tests": "import pandas as pd\nfrom study import research\nsample = pd.DataFrame({'r': [-0.1, 0.0, 0.2, 0.3]})\nassert research(sample)['up_share'] == 0.5"
}
```

## 保存和复查

需要留档时，在全部实验完成后调用 `save_research(study_id, title, question, conclusion)`。写明结论的依据、局限和必要的对照，原始参数、指标和图表由服务自动附上。向用户返回研究编号和本地 `report` 文件链接。草稿仅在当前连接有效，保存后封存。`open_research(study_id)` 可跨连接回看，传 `task_id` 可读取单步记录，表图仍通过原编号读取。调整条件时新建研究。

若找不到 `quant_lab`，检查 Codex 的 MCP 配置和 [安装说明](https://github.com/maozy-leo/GroupAssignment_FinancialDataAnalysis/blob/financial-research-platform/Final_Project/README.md)。若当前工作区已有 Final_Project，也可依照 `docs/工具协议.md` 使用 `notebooks.offline.Study` 做同口径计算，说明实际使用的入口。
