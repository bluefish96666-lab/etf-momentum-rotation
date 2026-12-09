---
name: etf-momentum-rotation
version: 1.0.0
description: "创业板ETF、纳指ETF与上证指数的近一个月动量轮动信号。每日14:50左右比较涨幅，筛选低溢价纳指ETF，第一名严格大于0.1%时给出对应满仓信号，否则空仓。当用户提到ETF轮动、创业板ETF 159915、纳指ETF择时、三资产动量或每日14:50调仓信号时使用。"
metadata:
  requires:
    bins: ["py"]
---

# ETF 三资产动量轮动

只计算并展示既定规则的信号，不自动下单，不承诺收益。默认比较：

- 创业板ETF：`159915.SZ`，可交易。
- 纳指ETF：从 `513100.SH`、`159941.SZ`、`513300.SH`、`159632.SZ` 中选择最新 IOPV 溢折率最低的一只，可交易。
- 上证指数：`000001.SH`，只参与排名，不映射 ETF。

## 规则

1. 近一个月涨幅 =（当前最新价 ÷ 一个月前基准收盘价 - 1）× 100%。
2. “一个月前”按自然月回退；当日非交易日时，取该日或之前最近一个交易日的未复权收盘价。
3. 三个资产必须使用同一当前行情日期。盘中使用当日最新快照，盘后使用当日收盘价。
4. 涨幅唯一第一且严格大于 `0.1%` 时：
   - 创业板ETF领涨：给出满仓 `159915.SZ` 信号。
   - 纳指ETF领涨：给出满仓所选低溢价纳指ETF信号。
   - 上证指数领涨：不生成买入信号，空仓。
5. 第一名涨幅小于或等于 `0.1%`、第一名并列或数据无效时，空仓或停止计算，不猜测数据。
6. 阈值是严格大于 `0.1%`，不是大于等于，也不是 `0.1` 倍。

## 执行流程

用户指定历史日期时按该日期计算；否则获取当前北京时间。Windows 环境不要依赖 `TZ=Asia/Shanghai date`，使用：

```bash
py -c "from datetime import datetime,timezone,timedelta; print(datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds'))"
```

建议在交易日 14:50 左右运行。其他时间也可计算，但结果必须注明实际行情日期，不能称为“14:50 信号”。

### 1. 选择低溢价纳指ETF

先调用 `get_data_source_desc("dongcai")`，再调用 `dongcai_mx_finance_data`：

```json
{
  "data_source_name": "dongcai",
  "api_name": "dongcai_mx_finance_data",
  "params": {
    "query": "513100、159941、513300、159632的最新IOPV溢折率",
    "indicators": "IOPV溢折率",
    "file_path": "D:/Ai/claude/agent-tmp/etf-momentum/nasdaq-iopv-premium.csv"
  }
}
```

读取最新日期的数据，剔除缺失值、非数值和日期不一致的记录，选择溢折率最低者。并列最低时再查询这些 ETF 的最新成交额，选成交额较高者。不要把“基金诊断”“新闻”或历史净值当作最新溢折率。

如果四只均缺少有效溢折率，停止并报告，不得默认选用 `513100`。用户明确指定其他纳指ETF候选池时，以用户候选池替代默认四只。

### 2. 获取三资产行情

先调用 `get_data_source_desc("stock_finance_data")`，再调用 `stock_finance_data_get_price`。`ticker` 中的纳指代码替换为上一步所选代码：

```json
{
  "data_source_name": "stock_finance_data",
  "api_name": "stock_finance_data_get_price",
  "params": {
    "ticker": "159915.SZ,159632.SZ,000001.SH",
    "start_date": "<当前日期减一个自然月，再提前10天>",
    "end_date": "<当前日期>",
    "interval": "D",
    "adjust": "none",
    "file_path": "D:/Ai/claude/agent-tmp/etf-momentum/prices.csv",
    "format": "json"
  }
}
```

检查三个代码都存在当前目标日期的记录。若盘中当日记录尚未生成、任一资产停更、价格为非正值或 CSV 为空，停止并报告数据问题，不得用不同日期的价格强行排名。历史复盘可共同回退到不晚于目标日的最近共同交易日，并明确标注。

### 3. 计算信号

将 `<SKILL_DIR>` 替换为本 Skill 的绝对目录，运行：

```bash
PYTHONIOENCODING=utf-8 py "<SKILL_DIR>/scripts/momentum_signal.py" \
  --prices "D:/Ai/claude/agent-tmp/etf-momentum/prices.csv" \
  --nasdaq-code "159632.SZ" \
  --nasdaq-premium "14.9516" \
  --as-of "2026-12-09"
```

`--nasdaq-code`、`--nasdaq-premium` 和日期必须替换为本次真实值。脚本只使用 Python 标准库，输出 JSON；不得用示例值生成真实结论。

## 输出格式

```markdown
## ETF 动量轮动信号

行情时间：{北京时间；盘中快照/收盘}
基准目标日：{一个月前日期}

| 排名 | 资产 | 代码 | 基准交易日 | 基准价 | 最新价 | 近一个月涨幅 |
|---|---|---|---|---:|---:|---:|
| 1 | ... | ... | ... | ... | ... | ...% |

纳指ETF选择：{代码}，最新 IOPV 溢折率 {值}%，为有效候选中最低。
阈值判断：第一名 {涨幅}%，{大于/不大于} 0.1%。

**信号：{满仓159915 / 满仓所选纳指ETF / 空仓}**
原因：{领涨资产、阈值或并列情况}
```

末尾固定写：“以上仅为既定规则的计算结果，未自动下单。”数据不足时用“无法生成有效信号”替代买入或空仓结论，并列出缺失项。
