"""バックテストのメインループ。"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .broker import SimBroker
from .metrics import compute_metrics
from .strategy import Context, Strategy


@dataclass
class BacktestResult:
    strategy_name: str
    equity: pd.Series          # 日次の資産評価額(終値ベース)
    position: pd.Series        # 日次の保有株数
    trades: pd.DataFrame       # 約定履歴
    metrics: dict = field(default_factory=dict)


def run_backtest(data: pd.DataFrame, strategy: Strategy, **broker_kwargs) -> BacktestResult:
    """各足について
    1. 前の足で出された注文を、この足の始値で約定
    2. 終値で資産を評価
    3. 戦略を呼ぶ(ここで出た注文は次の足で約定)
    最後の足で出た注文は約定しない。
    """
    broker = SimBroker(**broker_kwargs)
    opens = data["Open"].to_numpy()
    closes = data["Close"].to_numpy()
    equity, position = [], []

    for i, date in enumerate(data.index):
        broker.execute_pending(date, float(opens[i]))
        equity.append(broker.equity(float(closes[i])))
        position.append(broker.position)
        strategy.on_bar(Context(data, broker, i))

    trades = pd.DataFrame([f.__dict__ for f in broker.fills],
                          columns=["date", "side", "qty", "price", "commission", "realized_pnl"])
    eq = pd.Series(equity, index=data.index, name="equity")
    result = BacktestResult(strategy.name, eq, pd.Series(position, index=data.index, name="position"), trades)
    result.metrics = compute_metrics(eq, trades)
    return result
