"""「普段は持ち続ける」+「下げたら買い増す(RSI逆張り)」の組み合わせを、局面と売買コストを変えて比較する。

コア比率 100% = 持ち続けるだけ、0% = 逆張りだけ。
各局面で「持ち続けるだけ」との年率の差を出し、最悪の局面と平均を比べる。
局面を予測しなくても、上昇相場で大きく負けず、レンジ・下落相場で得をする比率があるかを見る。

例:
  python core_satellite.py
  python core_satellite.py --costs 0,0.0002 --cores 1,0.9,0.8,0.7
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from minibt import ConstantMix, CoreReversion, run_backtest
from minibt.data import load_rate, load_yahoo
from regimes import PERIODS, WARMUP_DAYS

# 局面を選ばず、取れる限りの全期間で通して見る
FULL_PERIODS = [
    ("US SPY 1994-2025", "SPY", "1994-01-01", "2025-11-28", "^IRX"),
    ("Japan N225 1990-2025", "^N225", "1990-01-01", "2025-11-28", None),
    ("China SSE 2000-2025", "000001.SS", "2000-01-01", "2025-11-28", None),
]
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
MARKERS = ["o", "s", "^", "D", "v"]


def main():
    p = argparse.ArgumentParser(description="コア保有 + 逆張りの組み合わせの比較")
    p.add_argument("--cores", default="1,0.75,0.5,0.25,0", help="コア比率の候補")
    p.add_argument("--costs", default="0,0.0002,0.0005,0.0015", help="片道の売買コストの候補")
    p.add_argument("--full-cost", type=float, default=0.0002, help="全期間の比較に使う片道コスト")
    p.add_argument("--out", default="output/core_satellite")
    a = p.parse_args()
    cores = [float(x) for x in a.cores.split(",")]
    costs = [float(x) for x in a.costs.split(",")]

    loaded = []
    for name, sym, start, end, rate_sym in PERIODS:
        fs = str((pd.Timestamp(start) - pd.Timedelta(days=WARMUP_DAYS)).date())
        fe = str((pd.Timestamp(end) + pd.Timedelta(days=5)).date())
        loaded.append((name, load_yahoo(sym, fs, fe), start, end, load_rate(rate_sym, fs, fe) if rate_sym else 0.0))

    rows = []
    for cost in costs:
        for name, data, start, end, rate in loaded:
            bh = None
            for core in cores:
                r = run_backtest(data, CoreReversion(core), start=start, end=end, cash_rate=rate,
                                 commission_rate=cost, slippage=0)
                close = data["Close"].reindex(r.equity.index)
                m = r.metrics
                rows.append({"cost": cost, "period": name, "core": core, "cagr": m["年率リターン(CAGR)"],
                             "sharpe": m["シャープレシオ"], "max_dd": m["最大ドローダウン"],
                             "exposure": float((r.position * close / r.equity).mean()),
                             "trades_per_year": len(r.trades) / (len(r.equity) / 252)})
    df = pd.DataFrame(rows)
    bh = df[df["core"] == 1.0].set_index(["cost", "period"])["cagr"]
    df["vs_hold"] = df["cagr"] - [bh[(c, p)] for c, p in zip(df["cost"], df["period"])]

    periods = [x[0] for x in PERIODS]
    for cost in costs:
        sub = df[df["cost"] == cost]
        print(f"\n=== 片道コスト {cost:.2%}  (各局面の年率。カッコ内は持ち続けるだけとの差)")
        print(f"    {'コア比率':8}" + "".join(f"{p[:18]:>22}" for p in periods) + f"{'最悪の差':>10}{'平均の差':>10}{'売買/年':>8}")
        for core in cores:
            c = sub[sub["core"] == core].set_index("period").reindex(periods)
            cells = "".join(f"{v:>9.1%} ({d:+5.1%})     " for v, d in zip(c["cagr"], c["vs_hold"]))
            print(f"    {core:>6.0%}  {cells}{c['vs_hold'].min():>+9.1%}{c['vs_hold'].mean():>+10.1%}"
                  f"{c['trades_per_year'].mean():>8.0f}")

    print("\n最大ドローダウン(片道コスト 0.02% の場合)")
    sub = df[df["cost"] == min(costs, key=lambda c: abs(c - 0.0002))]
    print(sub.pivot(index="core", columns="period", values="max_dd")[periods]
          .sort_index(ascending=False).map(lambda v: f"{v:.0%}").to_string())

    # ---- 全期間(局面を選ばない)+ 同じ平均保有比率でただ持った場合との比較 ----
    print(f"\n=== 全期間を通して(局面を選ばない)  片道コスト {a.full_cost:.2%}")
    print(f"    {'':22}{'コア':>6}{'年率':>8}{'最大DD':>8}{'保有比率':>8}  |  同じ比率で持つだけ:{'年率':>7}{'最大DD':>8}")
    full_rows = []
    for name, sym, start, end, rate_sym in FULL_PERIODS:
        fs = str((pd.Timestamp(start) - pd.Timedelta(days=WARMUP_DAYS)).date())
        fe = str((pd.Timestamp(end) + pd.Timedelta(days=5)).date())
        data = load_yahoo(sym, fs, fe)
        rate = load_rate(rate_sym, fs, fe) if rate_sym else 0.0
        for core in cores:
            r = run_backtest(data, CoreReversion(core), start=start, end=end, cash_rate=rate,
                             commission_rate=a.full_cost, slippage=0)
            e = float((r.position * data["Close"].reindex(r.equity.index) / r.equity).mean())
            mix = run_backtest(data, ConstantMix(e), start=start, end=end, cash_rate=rate,
                               commission_rate=a.full_cost, slippage=0).metrics
            m = r.metrics
            print(f"    {name:22}{core:>6.0%}{m['年率リターン(CAGR)']:>8.1%}{m['最大ドローダウン']:>8.0%}{e:>9.0%}"
                  f"  |  {'':18}{mix['年率リターン(CAGR)']:>7.1%}{mix['最大ドローダウン']:>8.0%}")
            full_rows.append({"period": name, "core": core, "cagr": m["年率リターン(CAGR)"],
                              "max_dd": m["最大ドローダウン"], "exposure": e,
                              "same_exposure_cagr": mix["年率リターン(CAGR)"],
                              "same_exposure_max_dd": mix["最大ドローダウン"]})

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "summary.csv", index=False)
    pd.DataFrame(full_rows).to_csv(out / "full_history.csv", index=False)

    # ---- 図: コスト別の小さな図を並べる。横軸=コア比率、縦軸=持ち続けるだけとの年率の差 ----
    fig, axes = plt.subplots(1, len(costs), figsize=(3.6 * len(costs), 4.2), sharey=True)
    for ax, cost in zip(axes, costs):
        sub = df[df["cost"] == cost]
        for k, pname in enumerate(periods):
            c = sub[sub["period"] == pname].sort_values("core")
            ax.plot(c["core"] * 100, c["vs_hold"] * 100, color=COLORS[k], lw=2, marker=MARKERS[k],
                    markersize=7, markeredgecolor="white", markeredgewidth=1.5, label=pname)
        ax.axhline(0, color="#999999", lw=1)
        ax.set_title(f"cost {cost:.2%} per side", fontsize=10)
        ax.set_xlabel("core holding (%)   ← more hold | more contrarian →", fontsize=8)
        ax.invert_xaxis()
        ax.grid(color="#eeeeee")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("CAGR minus Buy & Hold (% points)")
    axes[0].legend(loc="upper center", bbox_to_anchor=(len(costs) / 2 + 0.1, -0.18), ncol=5, fontsize=8, frameon=False)
    fig.suptitle("Core holding + RSI(2) contrarian: gain vs. Buy & Hold by market regime", fontsize=11)
    fig.savefig(out / "core_satellite.png", dpi=110, bbox_inches="tight")
    print(f"\n出力: {out}/summary.csv, {out}/core_satellite.png")


if __name__ == "__main__":
    main()
