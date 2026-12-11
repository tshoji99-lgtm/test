"""過剰最適化(オーバーフィッティング)の確認。

2つの検証を行う:
1. 期間分割: 前半(学習期間)で最も成績の良いパラメータを選び、
   見ていない後半(検証期間)でも通用するかを見る。
2. ウォークフォワード: 「過去N年で最適化 → 次の1年で運用」を1年ずつずらして繰り返し、
   毎回その時点で知り得た情報だけで選んだ場合の成績をつなげる。

例:
  python optimize.py --symbol SPY                       # 移動平均クロス
  python optimize.py --symbol SPY --strategy rsi        # 逆張り(RSI)
  python optimize.py --symbol SPY --strategy momentum   # モメンタム
  python optimize.py --symbol 7203.T --lot 100 --split 2021-01-01
"""
from __future__ import annotations

import argparse
from itertools import product
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from minibt import BuyAndHold, Momentum, RsiReversion, SmaCross, compute_metrics, run_backtest
from minibt.data import generate_synthetic, load_csv, load_rate, load_yahoo

METRIC_KEYS = {"sharpe": "シャープレシオ", "cagr": "年率リターン(CAGR)"}

# 戦略ごとの 2 つのパラメータ(縦軸 p1・横軸 p2)、既定の候補、作り方、指標の計算に必要な日数
STRATEGIES = {
    "sma": dict(label="SMA cross", p1="fast", p2="slow",
                grid1="5,10,15,20,25,30,40,50", grid2="20,30,40,50,60,80,100,120,150,200",
                make=lambda a, b: SmaCross(int(a), int(b)), valid=lambda a, b: a < b,
                warmup=lambda g1, g2: int(max(g2))),
    "rsi": dict(label="RSI reversion", p1="period", p2="entry",
                grid1="2,3,4,5,7,10,14", grid2="5,10,15,20,25,30,35",
                make=lambda a, b: RsiReversion(int(a), b), valid=lambda a, b: True,
                warmup=lambda g1, g2: int(max(g1)) + 1),
    "momentum": dict(label="Momentum", p1="lookback", p2="threshold",
                     grid1="20,40,60,90,120,180,250", grid2="-0.05,-0.02,0,0.02,0.05,0.1",
                     make=lambda a, b: Momentum(int(a), b), valid=lambda a, b: True,
                     warmup=lambda g1, g2: int(max(g1)) + 1),
}


def fmt_param(v):
    return f"{v:g}"


def grid_search(data, spec, g1, g2, start, end, metric, kw) -> pd.DataFrame:
    """全パラメータの組み合わせを指定期間でバックテストし、指標を表(p1×p2)にして返す。"""
    table = pd.DataFrame(np.nan, index=g1, columns=g2)
    table.index.name, table.columns.name = spec["p1"], spec["p2"]
    for a, b in product(g1, g2):
        if spec["valid"](a, b):
            r = run_backtest(data, spec["make"](a, b), start=start, end=end, **kw)
            table.loc[a, b] = r.metrics[metric]
    return table


def best_params(table: pd.DataFrame):
    return table.stack().idxmax()


def walk_forward(data, spec, g1, g2, first_test_year, last_year, train_years, metric, kw):
    """1年ずつ: 直前 train_years 年で最適化 → その年に運用。"""
    rows, rets = [], []
    for year in range(first_test_year, last_year + 1):
        train_start = pd.Timestamp(f"{year - train_years}-01-01")
        train_end = pd.Timestamp(f"{year - 1}-12-31")
        test_start, test_end = pd.Timestamp(f"{year}-01-01"), pd.Timestamp(f"{year}-12-31")
        if data.index[data.index >= test_start].empty:
            break
        table = grid_search(data, spec, g1, g2, train_start, train_end, metric, kw)
        f, s = best_params(table)
        test = run_backtest(data, spec["make"](f, s), start=test_start, end=test_end, **kw)
        bh = run_backtest(data, BuyAndHold(), start=test_start, end=test_end, **kw)
        rows.append({"年": year, f"選ばれた({spec['p1']}/{spec['p2']})": f"{fmt_param(f)}/{fmt_param(s)}",
                     "学習期間の成績": table.loc[f, s],
                     "運用年のリターン": test.metrics["総リターン"],
                     "持ち続けるだけ": bh.metrics["総リターン"]})
        rets.append(pd.DataFrame({"wf": test.equity.pct_change().fillna(0),
                                  "bh": bh.equity.pct_change().fillna(0), "rf": test.rf,
                                  "held": (test.position > 0).astype(float)}))
    rets = pd.concat(rets)
    return pd.DataFrame(rows), rets


def main():
    p = argparse.ArgumentParser(description="過剰最適化の確認")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--symbol")
    src.add_argument("--csv")
    p.add_argument("--start", default="2010-01-01", help="データ取得開始(学習の助走期間を含む)")
    p.add_argument("--end", default="2025-12-01")
    p.add_argument("--split", default="2020-01-01", help="期間分割: この日以降が検証期間")
    p.add_argument("--train-years", type=int, default=5, help="ウォークフォワードの学習年数")
    p.add_argument("--metric", choices=METRIC_KEYS, default="sharpe", help="最適化に使う指標")
    p.add_argument("--strategy", choices=STRATEGIES, default="sma")
    p.add_argument("--grid1", help="縦軸パラメータの候補(カンマ区切り)。省略時は戦略ごとの既定")
    p.add_argument("--grid2", help="横軸パラメータの候補(カンマ区切り)。省略時は戦略ごとの既定")
    p.add_argument("--commission", type=float, default=0.001)
    p.add_argument("--slippage", type=float, default=0.0005)
    p.add_argument("--lot", type=int, default=1)
    rate = p.add_mutually_exclusive_group()
    rate.add_argument("--rate", type=float, default=0.0, help="現金の年利(固定。0.04 = 4%%)")
    rate.add_argument("--rate-symbol", help="現金の金利を Yahoo から取得(米国株なら ^IRX)")
    p.add_argument("--out", default="output")
    a = p.parse_args()

    if a.symbol:
        data, label = load_yahoo(a.symbol, a.start, a.end), a.symbol
    elif a.csv:
        data, label = load_csv(a.csv), Path(a.csv).stem
    else:
        data, label = generate_synthetic(n_days=252 * 16, start=a.start), "synthetic"

    spec = STRATEGIES[a.strategy]
    g1 = [float(x) for x in (a.grid1 or spec["grid1"]).split(",")]
    g2 = [float(x) for x in (a.grid2 or spec["grid2"]).split(",")]
    metric = METRIC_KEYS[a.metric]
    cash_rate = load_rate(a.rate_symbol, a.start, a.end) if a.rate_symbol else a.rate
    kw = dict(commission_rate=a.commission, slippage=a.slippage, lot_size=a.lot, cash_rate=cash_rate)
    # 助走期間: 最長の移動平均が計算できるところから学習を始める
    warmup_end = data.index[spec["warmup"](g1, g2)]
    split = pd.Timestamp(a.split)
    is_end = data.index[data.index < split][-1]
    n_combo = sum(spec["valid"](x, y) for x, y in product(g1, g2))

    print(f"\nデータ: {label}  {data.index[0].date()} 〜 {data.index[-1].date()}")
    print(f"現金の金利: {a.rate_symbol + '(日々の実績値)' if a.rate_symbol else f'{a.rate:.2%}(固定)'}")
    print(f"戦略: {spec['label']}  パラメータ候補: {n_combo} 通り({spec['p1']} × {spec['p2']}) / 最適化の指標: {metric}")

    # ---- 1. 期間分割 ----
    print(f"\n[1] 期間分割  学習: {warmup_end.date()} 〜 {is_end.date()}  /  検証: {split.date()} 〜 {data.index[-1].date()}")
    is_tab = grid_search(data, spec, g1, g2, warmup_end, is_end, metric, kw)
    oos_tab = grid_search(data, spec, g1, g2, split, None, metric, kw)
    bf, bs = best_params(is_tab)
    oos_rank = int((oos_tab.stack() > oos_tab.loc[bf, bs]).sum()) + 1
    bh_is = run_backtest(data, BuyAndHold(), start=warmup_end, end=is_end, **kw).metrics[metric]
    bh_oos = run_backtest(data, BuyAndHold(), start=split, **kw).metrics[metric]
    corr = pd.concat([is_tab.stack(), oos_tab.stack()], axis=1).corr(method="spearman").iloc[0, 1]
    print(f"  学習期間で最良のパラメータ: {spec['p1']}={fmt_param(bf)}, {spec['p2']}={fmt_param(bs)}")
    print(f"  {metric}:  学習期間 {is_tab.loc[bf, bs]:.2f}  →  検証期間 {oos_tab.loc[bf, bs]:.2f}")
    print(f"  検証期間での順位: {oos_rank} 位 / {n_combo} 通り(検証期間の最良は {'/'.join(map(fmt_param, best_params(oos_tab)))}: {oos_tab.max().max():.2f})")
    print(f"  持ち続けるだけ:  学習期間 {bh_is:.2f}  /  検証期間 {bh_oos:.2f}")
    print(f"  検証期間で持ち続けるだけに勝った組み合わせ: {int((oos_tab.stack() > bh_oos).sum())} / {n_combo}")
    print(f"  学習期間と検証期間の成績の順位相関: {corr:.2f}(1に近いほど、過去に良かった設定が将来も良い)")

    # ---- 2. ウォークフォワード ----
    first_year = max(data.index[0].year + a.train_years, warmup_end.year + 1)
    print(f"\n[2] ウォークフォワード  直前{a.train_years}年で最適化 → 翌1年で運用")
    wf, rets = walk_forward(data, spec, g1, g2, first_year, data.index[-1].year, a.train_years, metric, kw)
    pd.set_option("display.unicode.east_asian_width", True)
    print(wf.to_string(index=False, formatters={
        "学習期間の成績": "{:.2f}".format, "運用年のリターン": "{:+.1%}".format, "持ち続けるだけ": "{:+.1%}".format}))
    eq = (1 + rets[["wf", "bh"]]).cumprod()
    m_wf, m_bh = compute_metrics(eq["wf"], rf=rets["rf"]), compute_metrics(eq["bh"], rf=rets["rf"])
    print(f"  通算 {eq.index[0].date()} 〜 {eq.index[-1].date()}")
    for k in ("年率リターン(CAGR)", "シャープレシオ", "最大ドローダウン"):
        fmt = "{:.2f}" if "シャープ" in k else "{:.1%}"
        print(f"    {k:20} ウォークフォワード {fmt.format(m_wf[k]):>8}   持ち続けるだけ {fmt.format(m_bh[k]):>8}")
    print(f"    {'保有していた日の割合':18} ウォークフォワード {rets['held'].mean():>8.0%}")
    print(f"    {'現金の平均利回り(年率)':16} {rets['rf'].mean() * 252:>8.2%}")

    # ---- 図 ----
    out = Path(a.out) / f"optimize_{label.replace('^', '_')}_{a.strategy}"
    out.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(17, 5), gridspec_kw={"width_ratios": [1, 1, 1.3]})
    vmax = np.nanmax(np.abs(np.concatenate([is_tab.values.ravel(), oos_tab.values.ravel()])))
    for ax, tab, title in ((axes[0], is_tab, f"{spec['label']}: in-sample {a.metric}\n{warmup_end.year}-{is_end.year}"),
                           (axes[1], oos_tab, f"{spec['label']}: out-of-sample {a.metric}\n{split.year}-{data.index[-1].year}")):
        im = ax.imshow(tab.values, cmap="RdBu", vmin=-vmax, vmax=vmax, aspect="auto")
        ax.set_xticks(range(len(g2)), [fmt_param(x) for x in g2])
        ax.set_yticks(range(len(g1)), [fmt_param(x) for x in g1])
        ax.set_xlabel(spec["p2"]); ax.set_ylabel(spec["p1"]); ax.set_title(title)
        for (i, f), (j, s) in product(enumerate(g1), enumerate(g2)):
            if not np.isnan(tab.iat[i, j]):
                ax.text(j, i, f"{tab.iat[i, j]:.2f}", ha="center", va="center", fontsize=7)
        ax.add_patch(plt.Rectangle((g2.index(bs) - .5, g1.index(bf) - .5), 1, 1,
                                   fill=False, ec="black", lw=2))
    fig.colorbar(im, ax=axes[:2], shrink=0.8)
    axes[2].plot(eq.index, eq["wf"], label=f"Walk-forward {spec['label']} ({a.train_years}y train)")
    axes[2].plot(eq.index, eq["bh"], label="Buy & Hold")
    axes[2].set_title(f"{label} walk-forward (growth of 1)")
    axes[2].legend(loc="upper left", fontsize=8)
    fig.savefig(out / "overfit_report.png", dpi=110, bbox_inches="tight")
    is_tab.to_csv(out / "in_sample.csv"); oos_tab.to_csv(out / "out_of_sample.csv"); wf.to_csv(out / "walk_forward.csv", index=False)
    print(f"\n出力: {out}/overfit_report.png ほか")


if __name__ == "__main__":
    main()
