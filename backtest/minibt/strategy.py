"""戦略の基底クラスとサンプル戦略。"""
from __future__ import annotations

import numpy as np


class Context:
    """戦略に渡す情報。現在の足までのデータしか見えない(未来は見えない)。"""

    def __init__(self, data, broker, i, arrays=None):
        self._data = data
        self._arrays = arrays if arrays is not None else {c: data[c].to_numpy() for c in data.columns}
        self.broker = broker
        self.i = i

    @property
    def date(self):
        return self._data.index[self.i]

    def history(self, column: str = "Close") -> np.ndarray:
        """現在の足までの値(最新が末尾)。"""
        return self._arrays[column][: self.i + 1]

    @property
    def close(self) -> float:
        return float(self._arrays["Close"][self.i])

    @property
    def position(self) -> int:
        return self.broker.position

    def order_target_percent(self, pct: float) -> None:
        """資産全体に対するポジション比率を pct(0〜1)にするよう注文。"""
        equity = self.broker.equity(self.close)
        target = int(equity * pct / self.close)
        self.broker.submit(target - self.position)


class Strategy:
    name = "Strategy"

    def on_bar(self, ctx: Context) -> None:
        """各足の終値確定後に呼ばれる。ここで注文を出すと次の足の始値で約定する。"""
        raise NotImplementedError


class BuyAndHold(Strategy):
    name = "Buy & Hold"

    def on_bar(self, ctx):
        if ctx.position == 0 and not ctx.broker.fills and not ctx.broker.pending:
            ctx.order_target_percent(1.0)  # 最初の足で一度だけ買う


class SmaCross(Strategy):
    """短期移動平均が長期移動平均を上回ったら全力買い、下回ったら全部売り。"""

    def __init__(self, fast: int = 20, slow: int = 60):
        if fast >= slow:
            raise ValueError("fast は slow より小さくしてください")
        self.fast, self.slow = fast, slow
        self.name = f"SMA Cross ({fast}/{slow})"

    def on_bar(self, ctx):
        closes = ctx.history("Close")
        if len(closes) < self.slow:
            return
        fast_ma = closes[-self.fast:].mean()
        slow_ma = closes[-self.slow:].mean()
        if fast_ma > slow_ma and ctx.position == 0:
            ctx.order_target_percent(1.0)
        elif fast_ma < slow_ma and ctx.position > 0:
            ctx.broker.submit(-ctx.position)
