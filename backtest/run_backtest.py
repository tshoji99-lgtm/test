"""バックテストの実行スクリプト。

例:
  python run_backtest.py                          # 合成データで実行(ネット不要)
  python run_backtest.py --symbol SPY --start 2015-01-01   # Yahoo Finance のデータで実行
  python run_backtest.py --csv data/my_prices.csv --fast 10 --slow 50
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from minibt import BuyAndHold, SmaCross, run_backtest
from minibt.data import generate_synthetic, load_csv, load_rate, load_yahoo


def fmt(key, v):
    if isinstance(v, float) and any(k in key for k in ("リターン", "ボラ", "ドローダウン", "勝率")):
        return f"{v:8.2%}"
    if key in ("最終資産", "手数料合計", "受取利息"):
        return f"{v:14,.0f}"
    if isinstance(v, float):
        return f"{v:8.2f}"
    return str(v)


def main():
    p = argparse.ArgumentParser(description="最小構成のバックテスト")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--symbol", help="Yahoo Finance の銘柄コード (例: SPY, AAPL, 7203.T)")
    src.add_argument("--csv", help="Date,Open,High,Low,Close,Volume 形式の CSV")
    p.add_argument("--start", default="2015-01-01")
    p.add_argument("--end", default=None)
    p.add_argument("--fast", type=int, default=20)
    p.add_argument("--slow", type=int, default=60)
    p.add_argument("--cash", type=float, default=1_000_000)
    p.add_argument("--commission", type=float, default=0.001, help="手数料率 (0.001 = 0.1%%)")
    p.add_argument("--slippage", type=float, default=0.0005, help="スリッページ率")
    p.add_argument("--lot", type=int, default=1, help="売買単位(日本株は 100)")
    rate = p.add_mutually_exclusive_group()
    rate.add_argument("--rate", type=float, default=0.0, help="現金の年利(固定。0.04 = 4%%)")
    rate.add_argument("--rate-symbol", help="現金の金利を Yahoo から取得(米国株なら ^IRX)")
    p.add_argument("--seed", type=int, default=42, help="合成データの乱数シード")
    p.add_argument("--out", default="output")
    a = p.parse_args()

    if a.symbol:
        data, label = load_yahoo(a.symbol, a.start, a.end), a.symbol
    elif a.csv:
        data, label = load_csv(a.csv), Path(a.csv).stem
    else:
        data, label = generate_synthetic(seed=a.seed, start=a.start), f"合成データ(seed={a.seed})"

    cash_rate = load_rate(a.rate_symbol, a.start, a.end) if a.rate_symbol else a.rate
    kw = dict(cash=a.cash, commission_rate=a.commission, slippage=a.slippage, lot_size=a.lot,
              cash_rate=cash_rate)
    results = [run_backtest(data, SmaCross(a.fast, a.slow), **kw), run_backtest(data, BuyAndHold(), **kw)]

    print(f"\nデータ: {label}  {data.index[0].date()} 〜 {data.index[-1].date()}  ({len(data)} 本)")
    keys = list(dict.fromkeys(k for r in results for k in r.metrics))
    print(f"{'':22}" + "".join(f"{r.strategy_name:>20}" for r in results))
    for k in keys:
        print(f"{k:22}" + "".join(f"{fmt(k, r.metrics[k]) if k in r.metrics else '-':>20}" for r in results))

    out = Path(a.out)
    out.mkdir(exist_ok=True)
    results[0].trades.to_csv(out / "trades.csv", index=False)

    # グラフの文字は環境依存のフォント問題を避けるため英語
    plot_label = label if label.isascii() else f"synthetic (seed={a.seed})"
    fig, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True, gridspec_kw={"height_ratios": [3, 2, 1]})
    ax = axes[0]
    ax.plot(data.index, data["Close"], color="0.4", lw=1, label="Close")
    ax.plot(data.index, data["Close"].rolling(a.fast).mean(), lw=1, label=f"SMA{a.fast}")
    ax.plot(data.index, data["Close"].rolling(a.slow).mean(), lw=1, label=f"SMA{a.slow}")
    tr = results[0].trades
    for side, marker, color in (("BUY", "^", "tab:green"), ("SELL", "v", "tab:red")):
        t = tr[tr["side"] == side]
        ax.scatter(t["date"], t["price"], marker=marker, color=color, s=40, zorder=3, label=side)
    ax.set_title(f"{plot_label}  Price & signals")
    ax.legend(loc="upper left", fontsize=8)
    for r in results:
        axes[1].plot(r.equity.index, r.equity, label=r.strategy_name)
    axes[1].set_title("Equity")
    axes[1].legend(loc="upper left", fontsize=8)
    for r in results:
        dd = r.equity / r.equity.cummax() - 1
        axes[2].plot(dd.index, dd * 100, label=r.strategy_name)
    axes[2].set_title("Drawdown (%)")
    fig.tight_layout()
    fig.savefig(out / "report.png", dpi=110)
    print(f"\n出力: {out/'report.png'}, {out/'trades.csv'}")


if __name__ == "__main__":
    main()
