"""相場の局面(上昇・レンジ・下落)ごとに、戦略の成績がどう変わるかを調べる。

1. 実データ: 実際に上昇・レンジ・下落だった期間で比較する。
2. 合成データ: 上昇・横ばい・下落の傾向を持たせたランダムな値動きを多数作り、成績の分布を見る。

各戦略について「同じ平均保有比率で、売買のタイミングを取らずに持ち続けた場合」(ConstantMix)
とも比べる。両者の差 = タイミングの効果(下落相場で損が小さいのが、単に保有が少ないせいか、
売買の判断が良かったせいかを分ける)。
パラメータは過剰最適化を避けるため、よく使われる値に固定する。

例:
  python regimes.py
  python regimes.py --seeds 300
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from minibt import BuyAndHold, ConstantMix, Momentum, RsiReversion, SmaCross, run_backtest
from minibt.data import generate_synthetic, load_rate, load_yahoo

STRATEGIES = {
    "Buy & Hold": BuyAndHold,
    "SMA 50/200": lambda: SmaCross(50, 200),
    "SMA 20/60": lambda: SmaCross(20, 60),
    "RSI(2) reversion": lambda: RsiReversion(2, 10, 50),
    "Momentum 12m": lambda: Momentum(250, 0.0),
}
# (名前, 銘柄, 開始, 終了, 金利の銘柄 or None)
PERIODS = [
    ("US up 2010-2025", "SPY", "2010-01-01", "2025-11-28", "^IRX"),
    ("US range 2000-2012", "SPY", "2000-01-01", "2012-12-31", "^IRX"),
    ("Japan down 1990-2003", "^N225", "1990-01-01", "2003-04-30", None),
    ("Japan range 2003-2012", "^N225", "2003-05-01", "2012-11-30", None),
    ("China down/range 2007-2025", "000001.SS", "2007-10-16", "2025-11-28", None),
]
SCENARIOS = {"Synthetic up (+5%/yr)": 0.05, "Synthetic flat (0%/yr)": 0.0, "Synthetic down (-5%/yr)": -0.05}
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
MARKERS = ["o", "s", "^", "D", "v"]
WARMUP_DAYS = 420  # 200日移動平均・250日モメンタムの計算に必要な助走(暦日)


def evaluate(data, start, end, cash_rate, kw):
    """全戦略の成績と、同じ平均保有比率の ConstantMix との差を返す。"""
    out = {}
    for name, make in STRATEGIES.items():
        r = run_backtest(data, make(), start=start, end=end, cash_rate=cash_rate, **kw)
        close = data["Close"].reindex(r.equity.index)
        exposure = float((r.position * close / r.equity).mean())
        m = r.metrics
        row = {"cagr": m["年率リターン(CAGR)"], "sharpe": m["シャープレシオ"],
               "max_dd": m["最大ドローダウン"], "exposure": exposure}
        if name == "Buy & Hold":
            row["mix_cagr"] = m["年率リターン(CAGR)"]
        else:
            mix = run_backtest(data, ConstantMix(exposure), start=start, end=end, cash_rate=cash_rate, **kw)
            row["mix_cagr"] = mix.metrics["年率リターン(CAGR)"]
        row["timing"] = row["cagr"] - row["mix_cagr"]
        out[name] = row
    return out


def main():
    p = argparse.ArgumentParser(description="相場の局面ごとの戦略比較")
    p.add_argument("--seeds", type=int, default=100, help="合成データの本数(局面ごと)")
    p.add_argument("--years", type=int, default=10, help="合成データの年数")
    p.add_argument("--vol", type=float, default=0.20, help="合成データの年率ボラティリティ")
    p.add_argument("--commission", type=float, default=0.001, help="手数料率(片道)")
    p.add_argument("--slippage", type=float, default=0.0005, help="スリッページ率(片道)")
    p.add_argument("--out", default="output/regimes")
    a = p.parse_args()
    kw = dict(commission_rate=a.commission, slippage=a.slippage)
    print(f"売買コスト(片道): 手数料 {a.commission:.3%} + スリッページ {a.slippage:.3%}")
    records = []

    def show(title, res, note=""):
        print(f"\n=== {title}{note}")
        print(f"    {'':18}{'年率':>8}{'シャープ':>8}{'最大DD':>9}{'保有比率':>8}{'同比率で保有':>10}{'タイミング効果':>10}")
        for n, r in res.items():
            print(f"    {n:18}{r['cagr']:>8.1%}{r['sharpe']:>9.2f}{r['max_dd']:>9.1%}{r['exposure']:>9.0%}"
                  f"{r['mix_cagr']:>12.1%}{r['timing']:>+13.1%}")

    # ---- 1. 実データ ----
    for name, sym, start, end, rate_sym in PERIODS:
        fetch_start = str((pd.Timestamp(start) - pd.Timedelta(days=WARMUP_DAYS)).date())
        fetch_end = str((pd.Timestamp(end) + pd.Timedelta(days=5)).date())
        data = load_yahoo(sym, fetch_start, fetch_end)
        rate = load_rate(rate_sym, fetch_start, fetch_end) if rate_sym else 0.0
        res = evaluate(data, start, end, rate, kw)
        seg = data.loc[start:end, "Close"]
        note = f"  {sym} {seg.iloc[0]:,.0f} → {seg.iloc[-1]:,.0f}({seg.iloc[-1] / seg.iloc[0] - 1:+.0%})"
        note += "" if rate_sym else "  ※現金の金利 0%、指数のため配当なし"
        show(name, res, note)
        records += [{"kind": "real", "case": name, "strategy": n, **r} for n, r in res.items()]

    # ---- 2. 合成データ ----
    for name, log_drift in SCENARIOS.items():
        runs = []
        for seed in range(a.seeds):
            data = generate_synthetic(n_days=252 * a.years + 260, annual_drift=log_drift + a.vol ** 2 / 2,
                                      annual_vol=a.vol, seed=seed, start="2000-01-03")
            res = evaluate(data, data.index[260], None, 0.0, kw)
            runs.append(res)
        med = {n: {k: float(np.median([r[n][k] for r in runs])) for k in runs[0][n]} for n in STRATEGIES}
        win = {n: float(np.mean([r[n]["cagr"] > r["Buy & Hold"]["cagr"] for r in runs])) for n in STRATEGIES}
        show(name, med, f"  {a.seeds}本の中央値、{a.years}年、ボラティリティ{a.vol:.0%}、現金の金利 0%")
        print("    持ち続けるだけに勝った割合: " + "  ".join(f"{n} {win[n]:.0%}" for n in STRATEGIES if n != "Buy & Hold"))
        records += [{"kind": "synthetic", "case": name, "strategy": n, **med[n], "win_vs_hold": win[n]}
                    for n in STRATEGIES]

    df = pd.DataFrame(records)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "summary.csv", index=False)

    # ---- 図: 左=年率リターン、右=タイミング効果(別の量なので別の図) ----
    cases = list(dict.fromkeys(df["case"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 1.2 + 0.85 * len(cases)), sharey=True)
    for ax, field, title in ((axes[0], "cagr", "Annual return (CAGR)"),
                             (axes[1], "timing", "Timing effect: CAGR minus same-exposure constant holding")):
        for k, n in enumerate(STRATEGIES):
            if field == "timing" and n == "Buy & Hold":
                continue
            sub = df[df["strategy"] == n].set_index("case").reindex(cases)
            y = [i + (k - 2) * 0.14 for i in range(len(cases))]
            ax.scatter(sub[field], y, s=60, color=COLORS[k], marker=MARKERS[k], label=n,
                       edgecolors="white", linewidths=2, zorder=3)
            for v, yy in zip(sub[field], y):
                ax.text(v, yy, f"  {v:+.1%}", va="center", fontsize=7, color="#555555")
        ax.axvline(0, color="#999999", lw=1, zorder=1)
        ax.set_title(title, fontsize=10)
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
        ax.grid(axis="x", color="#eeeeee", zorder=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    n_real = sum(df.drop_duplicates("case")["kind"] == "real")
    for ax in axes:
        ax.axhline(n_real - 0.5, color="#cccccc", lw=1, ls="--")
    axes[0].set_yticks(range(len(cases)), cases, fontsize=8)
    axes[0].invert_yaxis()
    axes[0].legend(loc="upper center", bbox_to_anchor=(1.05, -0.06), ncol=5, fontsize=8, frameon=False)
    fig.suptitle(f"Trading cost per side: commission {a.commission:.2%} + slippage {a.slippage:.2%}", fontsize=10, y=1.0)
    fig.subplots_adjust(wspace=0.12)
    fig.savefig(out / "regimes.png", dpi=110, bbox_inches="tight")
    print(f"\n出力: {out}/summary.csv, {out}/regimes.png")


if __name__ == "__main__":
    main()
