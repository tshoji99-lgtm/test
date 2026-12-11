"""乗り換えモメンタムを、対象資産の組み合わせを変えて同じ条件で比較する。

各組み合わせについて次を計算する:
- ウォークフォワード(直前5年で最適化 → 翌1年で運用)
- 設定を固定した場合(6か月・上位2、12か月・上位1)
- 比較対象:均等配分(毎月末に比率を戻す)、先頭銘柄(SPY)の単独保有
評価期間は 2010年〜 と、金融危機(2007年10月〜2009年3月)の2つ。

例:
  python compare_universes.py
  python compare_universes.py --universe "Mine=SPY,EFA,TLT" --universe "Base=SPY,EWJ,IEF,GLD"
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from minibt import compute_metrics
from minibt.data import load_rate, load_yahoo
from minibt.portfolio import DualMomentum, EqualWeight, HoldOne, align, run_portfolio_backtest
from optimize import STRATEGIES, walk_forward

DEFAULT_UNIVERSES = {
    "Base": "SPY,EWJ,IEF,GLD",
    "Stock/Bond": "SPY,IEF",
    "Global 5": "SPY,EFA,TLT,GLD,VNQ",
    "Equity only": "SPY,QQQ,IWM,EFA,EEM",
    "Broad 9": "SPY,EFA,EEM,IEF,TLT,LQD,GLD,DBC,VNQ",
}
COLUMNS = ["Walk-forward", "Fixed 6m/top2", "Fixed 12m/top1", "Equal weight", "Buy & Hold SPY"]
# 分類用の色(固定順。検証済みパレットの 1〜5 番)と、色に頼らないためのマーカー形状
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
MARKERS = ["o", "s", "^", "D", "v"]
CRISIS = ("2007-10-01", "2009-03-31")


def evaluate(symbols, start, end, eval_start, train_years, kw):
    datas = align({s: load_yahoo(s, start, end) for s in symbols})
    index = next(iter(datas.values())).index

    def run(strategy, a, b):
        return run_portfolio_backtest(datas, strategy, start=a, end=b, **kw)

    strategies = {
        "Fixed 6m/top2": lambda: DualMomentum(126, 2),
        "Fixed 12m/top1": lambda: DualMomentum(252, 1),
        "Equal weight": EqualWeight,
        "Buy & Hold SPY": lambda: HoldOne(symbols[0]),
    }
    spec = STRATEGIES["rotation"]
    g1 = [float(x) for x in spec["grid1"].split(",")]
    g2 = [float(x) for x in spec["grid2"].split(",")]
    eval_year = pd.Timestamp(eval_start).year
    _, rets = walk_forward(run, index, spec, g1, g2, eval_year, index[-1].year, train_years,
                           "シャープレシオ", {})
    wf = compute_metrics((1 + rets["wf"]).cumprod(), rf=rets["rf"])

    rows = {"Walk-forward": wf}
    for name, make in strategies.items():
        rows[name] = run(make(), eval_start, None).metrics
    crisis = {}
    if index[0] <= pd.Timestamp(CRISIS[0]) - pd.Timedelta(days=380):  # 12か月分の助走があるときだけ
        for name, make in strategies.items():
            crisis[name] = run(make(), *CRISIS).metrics["総リターン"]
    return index[0], rows, crisis


def main():
    p = argparse.ArgumentParser(description="対象資産を変えた乗り換えモメンタムの比較")
    p.add_argument("--universe", action="append", help='"名前=銘柄,銘柄,..."(先頭を単独保有の比較対象にする)。複数指定可')
    p.add_argument("--start", default="2005-01-01")
    p.add_argument("--end", default="2025-12-01")
    p.add_argument("--eval-start", default="2010-01-01", help="評価期間の開始(ウォークフォワードもこの年から)")
    p.add_argument("--train-years", type=int, default=5)
    p.add_argument("--rate-symbol", default="^IRX")
    p.add_argument("--out", default="output/universes")
    a = p.parse_args()

    universes = dict(u.split("=", 1) for u in a.universe) if a.universe else DEFAULT_UNIVERSES
    kw = dict(cash_rate=load_rate(a.rate_symbol, a.start, a.end) if a.rate_symbol else 0.0)
    records = []
    for name, syms in universes.items():
        symbols = [s.strip() for s in syms.split(",")]
        first, rows, crisis = evaluate(symbols, a.start, a.end, a.eval_start, a.train_years, kw)
        print(f"\n=== {name}: {', '.join(symbols)}(全銘柄そろうのは {first.date()} 〜)")
        print(f"    {'':16}{'年率':>8}{'シャープ':>8}{'最大DD':>9}{'金融危機':>9}")
        for col in COLUMNS:
            m = rows[col]
            c = crisis.get(col)
            print(f"    {col:16}{m['年率リターン(CAGR)']:>8.1%}{m['シャープレシオ']:>9.2f}"
                  f"{m['最大ドローダウン']:>9.1%}{'' if c is None else f'{c:>+10.1%}'}")
            records.append({"universe": name, "symbols": syms, "strategy": col,
                            "cagr": m["年率リターン(CAGR)"], "sharpe": m["シャープレシオ"],
                            "max_drawdown": m["最大ドローダウン"], "crisis_return": c})

    df = pd.DataFrame(records)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "summary.csv", index=False)

    # ---- 図: 左=評価期間のシャープレシオ、右=金融危機中の総リターン(別の量なので別の図) ----
    names = list(universes)
    fig, axes = plt.subplots(1, 2, figsize=(12, 1.2 + 1.1 * len(names)), sharey=True)
    for ax, field, title, fmt in ((axes[0], "sharpe", f"Sharpe ratio, {a.eval_start[:4]}–{a.end[:4]}", "{:.2f}"),
                                  (axes[1], "crisis_return", "Total return in 2008 crisis (Oct 2007–Mar 2009)", "{:+.0%}")):
        for k, col in enumerate(COLUMNS):
            sub = df[df["strategy"] == col].set_index("universe").reindex(names)
            y = [i + (k - 2) * 0.14 for i in range(len(names))]
            vals = sub[field].astype(float)
            ax.scatter(vals, y, s=64, color=COLORS[k], marker=MARKERS[k], label=col,
                       edgecolors="white", linewidths=2, zorder=3)
            for v, yy in zip(vals, y):
                if pd.notna(v):
                    ax.text(v, yy, "  " + fmt.format(v), va="center", fontsize=7, color="#555555")
        ax.axvline(0, color="#bbbbbb", lw=1, zorder=1)
        ax.set_title(title, fontsize=11)
        ax.grid(axis="x", color="#eeeeee", zorder=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[1].xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    axes[0].set_yticks(range(len(names)),
                       [f"{n}\n{universes[n].replace(',', ' ')}" for n in names], fontsize=8)
    axes[0].invert_yaxis()
    axes[0].legend(loc="upper center", bbox_to_anchor=(1.05, -0.08), ncol=5, fontsize=8, frameon=False)
    fig.subplots_adjust(wspace=0.12)
    fig.savefig(out / "universes.png", dpi=110, bbox_inches="tight")
    print(f"\n出力: {out}/summary.csv, {out}/universes.png")


if __name__ == "__main__":
    main()
