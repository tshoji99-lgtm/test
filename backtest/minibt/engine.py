"""バックテストのメインループ。"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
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
    rf: pd.Series | None = None  # 各日の現金の利回り(1日分)


def run_backtest(data: pd.DataFrame, strategy: Strategy, start=None, end=None,
                 cash_rate: float | pd.Series = 0.0, **broker_kwargs) -> BacktestResult:
    """各足について
    1. 前の足で出された注文を、この足の始値で約定
    2. 終値で資産を評価
    3. 戦略を呼ぶ(ここで出た注文は次の足で約定)
    最後の足で出た注文は約定しない。

    start / end(日付)を指定すると、その期間だけ売買・評価する。
    start より前のデータは移動平均などの計算用に「過去」として見えるが、売買はしない。

    cash_rate: 現金の年利(0.04 = 4%)。固定値か、日付インデックスの Series(各日の年利)。
    前の足から今の足までの暦日数分の利息を、各足の最初に現金へ加える。
    """
    broker = SimBroker(**broker_kwargs)
    arrays = {c: data[c].to_numpy() for c in data.columns}
    opens, closes = arrays["Open"], arrays["Close"]
    s = 0 if start is None else int(data.index.searchsorted(pd.Timestamp(start), side="left"))
    e = len(data) if end is None else int(data.index.searchsorted(pd.Timestamp(end), side="right"))
    if e - s < 2:
        raise ValueError("指定期間のデータが足りません")
    index = data.index[s:e]
    rates = rate_array(cash_rate, data.index)
    days = np.diff(data.index.values).astype("timedelta64[D]").astype(float)
    rf = np.zeros(e - s)  # 各日の現金の利回り(指標計算用)
    equity, position = [], []

    for i in range(s, e):
        date = data.index[i]
        if i > s:
            rf[i - s] = rates[i - 1] * days[i - 1] / 365 if rates[i - 1] > 0 else 0.0
            broker.accrue_interest(rates[i - 1], days[i - 1])
        broker.execute_pending(date, float(opens[i]))
        equity.append(broker.equity(float(closes[i])))
        position.append(broker.position)
        strategy.on_bar(Context(data, broker, i, arrays))

    trades = pd.DataFrame([f.__dict__ for f in broker.fills],
                          columns=["date", "side", "qty", "price", "commission", "realized_pnl"])
    eq = pd.Series(equity, index=index, name="equity")
    rf_s = pd.Series(rf, index=index, name="rf")
    result = BacktestResult(strategy.name, eq, pd.Series(position, index=index, name="position"), trades, rf=rf_s)
    result.metrics = compute_metrics(eq, trades, rf_s)
    result.metrics["受取利息"] = broker.interest
    return result


def rate_array(cash_rate, index: pd.DatetimeIndex) -> np.ndarray:
    """固定値または Series の年利を、データの日付にそろえた配列にする(欠けた日は直前の値)。"""
    if isinstance(cash_rate, pd.Series):
        return cash_rate.sort_index().reindex(index, method="ffill").bfill().fillna(0).to_numpy(float)
    return np.full(len(index), float(cash_rate))
