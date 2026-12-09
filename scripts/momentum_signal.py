import argparse
import calendar
import csv
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

CHINEXT = "159915.SZ"
SSE = "000001.SH"
THRESHOLD = Decimal("0.1")


def parse_args():
    parser = argparse.ArgumentParser(description="计算 ETF 三资产近一个月动量轮动信号")
    parser.add_argument("--prices", required=True, help="stock_finance_data_get_price 生成的 CSV")
    parser.add_argument("--nasdaq-code", required=True, help="已筛选的纳指 ETF 代码")
    parser.add_argument("--nasdaq-premium", required=True, help="所选纳指 ETF 最新 IOPV 溢折率，单位 %")
    parser.add_argument("--as-of", help="目标日期 YYYY-MM-DD，默认取最新共同交易日")
    return parser.parse_args()


def parse_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"无效日期：{value}") from exc


def one_month_before(value):
    year = value.year
    month = value.month - 1
    if month == 0:
        year -= 1
        month = 12
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def load_prices(path, tickers):
    rows = {ticker: {} for ticker in tickers}
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"close", "thscode", "time"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"CSV 缺少必要列：{', '.join(sorted(required))}")
        for row in reader:
            ticker = row["thscode"].strip()
            if ticker not in rows:
                continue
            trading_date = parse_date(row["time"].strip()[:10])
            if trading_date in rows[ticker]:
                raise ValueError(f"{ticker} 在 {trading_date} 有重复记录")
            try:
                close = Decimal(row["close"].strip())
            except InvalidOperation as exc:
                raise ValueError(f"{ticker} 在 {trading_date} 的收盘价无效") from exc
            if close <= 0:
                raise ValueError(f"{ticker} 在 {trading_date} 的收盘价必须大于 0")
            rows[ticker][trading_date] = close
    missing = [ticker for ticker, values in rows.items() if not values]
    if missing:
        raise ValueError(f"CSV 没有这些代码的行情：{', '.join(missing)}")
    return rows


def calculate(rows, nasdaq_code, nasdaq_premium, as_of):
    tickers = [CHINEXT, nasdaq_code, SSE]
    common_dates = set.intersection(*(set(rows[ticker]) for ticker in tickers))
    if as_of:
        common_dates = {value for value in common_dates if value <= as_of}
    if not common_dates:
        raise ValueError("三个资产没有目标日期之前共同的交易日，不能比较")

    current_date = max(common_dates)
    base_target = one_month_before(current_date)
    calculations = []
    for ticker in tickers:
        base_candidates = [value for value in rows[ticker] if value <= base_target]
        if not base_candidates:
            raise ValueError(f"{ticker} 缺少 {base_target} 或之前的基准收盘价")
        base_date = max(base_candidates)
        base_price = rows[ticker][base_date]
        current_price = rows[ticker][current_date]
        return_pct = (current_price / base_price - Decimal("1")) * Decimal("100")
        calculations.append({
            "ticker": ticker,
            "base_date": base_date,
            "base_price": base_price,
            "current_price": current_price,
            "return_pct": return_pct,
        })

    calculations.sort(key=lambda item: item["return_pct"], reverse=True)
    leader = calculations[0]
    unique_leader = leader["return_pct"] > calculations[1]["return_pct"]
    above_threshold = leader["return_pct"] > THRESHOLD

    if not unique_leader:
        signal = "NO_UNIQUE_LEADER"
        action = "第一名并列，无唯一领涨资产，空仓并复核数据"
    elif not above_threshold:
        signal = "CASH"
        action = "第一名近一个月涨幅未严格大于 0.1%，空仓"
    elif leader["ticker"] == CHINEXT:
        signal = "BUY_CHINEXT"
        action = "满仓创业板ETF（159915.SZ）"
    elif leader["ticker"] == nasdaq_code:
        signal = "BUY_NASDAQ"
        action = f"满仓纳指ETF（{nasdaq_code}）"
    else:
        signal = "CASH"
        action = "上证指数领涨但仅作比较指标，不生成买入信号，空仓"

    return {
        "current_date": current_date.isoformat(),
        "base_target_date": base_target.isoformat(),
        "threshold_pct": float(THRESHOLD),
        "threshold_rule": "strictly_greater_than",
        "nasdaq_selection": {
            "ticker": nasdaq_code,
            "iopv_premium_pct": float(nasdaq_premium),
        },
        "ranking": [
            {
                "rank": index,
                "ticker": item["ticker"],
                "base_date": item["base_date"].isoformat(),
                "base_price": float(item["base_price"]),
                "current_price": float(item["current_price"]),
                "return_pct": float(item["return_pct"].quantize(Decimal("0.0001"))),
            }
            for index, item in enumerate(calculations, start=1)
        ],
        "signal": signal,
        "action": action,
        "disclaimer": "仅为既定规则计算结果，不自动下单",
    }


def main():
    args = parse_args()
    nasdaq_code = args.nasdaq_code.strip().upper()
    if nasdaq_code in {CHINEXT, SSE}:
        raise ValueError("纳指 ETF 代码不能与创业板 ETF 或上证指数相同")
    try:
        nasdaq_premium = Decimal(args.nasdaq_premium)
    except InvalidOperation as exc:
        raise ValueError("纳指 ETF 溢折率无效") from exc
    as_of = parse_date(args.as_of) if args.as_of else None
    tickers = [CHINEXT, nasdaq_code, SSE]
    rows = load_prices(args.prices, tickers)
    result = calculate(rows, nasdaq_code, nasdaq_premium, as_of)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
