"""成績指標。"""
from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def max_drawdown(equity: pd.Series) -> float:
    return float((equity / equity.cummax() - 1).min())


def compute_metrics(equity: pd.Series, trades: pd.DataFrame | None = None,
                    rf: pd.Series | None = None) -> dict:
    """rf: 各日の現金の利回り(その日1日分。年率ではない)。シャープレシオはこれを差し引いた超過リターンで計算する。"""
    rets = equity.pct_change().dropna()
    excess = rets - (rf.reindex(rets.index).fillna(0) if rf is not None else 0)
    years = len(equity) / TRADING_DAYS
    total = equity.iloc[-1] / equity.iloc[0] - 1
    vol = rets.std() * np.sqrt(TRADING_DAYS)
    m = {
        "最終資産": float(equity.iloc[-1]),
        "総リターン": float(total),
        "年率リターン(CAGR)": float((1 + total) ** (1 / years) - 1) if years > 0 else 0.0,
        "年率ボラティリティ": float(vol),
        "シャープレシオ": float(excess.mean() * TRADING_DAYS / vol) if vol > 0 else 0.0,
        "最大ドローダウン": max_drawdown(equity),
    }
    if trades is not None and len(trades):
        sells = trades[trades["side"] == "SELL"]
        m["約定回数"] = int(len(trades))
        m["決済回数"] = int(len(sells))
        m["勝率"] = float((sells["realized_pnl"] > 0).mean()) if len(sells) else float("nan")
        m["手数料合計"] = float(trades["commission"].sum())
    return m
