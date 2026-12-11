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


def rsi(closes: np.ndarray, period: int) -> float:
    """直近 period 日の値上がり幅と値下がり幅から計算する RSI(0〜100、単純平均版)。"""
    diff = np.diff(closes[-(period + 1):])
    gain, loss = diff[diff > 0].sum(), -diff[diff < 0].sum()
    if gain + loss == 0:
        return 50.0
    return 100.0 * gain / (gain + loss)


class RsiReversion(Strategy):
    """逆張り: RSI が entry を下回る(売られすぎ)と全力買い、exit を上回る(平均まで戻る)と全部売り。"""

    def __init__(self, period: int = 2, entry: float = 10, exit: float = 50):
        if not 0 < entry < exit < 100:
            raise ValueError("0 < entry < exit < 100 にしてください")
        self.period, self.entry, self.exit = int(period), entry, exit
        self.name = f"RSI Reversion ({self.period}, <{entry:g} / >{exit:g})"

    def on_bar(self, ctx):
        closes = ctx.history("Close")
        if len(closes) <= self.period:
            return
        r = rsi(closes, self.period)
        if r < self.entry and ctx.position == 0:
            ctx.order_target_percent(1.0)
        elif r > self.exit and ctx.position > 0:
            ctx.broker.submit(-ctx.position)


class Momentum(Strategy):
    """モメンタム(順張り): 過去 lookback 日のリターンが threshold を上回っていれば保有、下回れば手放す。"""

    def __init__(self, lookback: int = 250, threshold: float = 0.0):
        self.lookback, self.threshold = int(lookback), threshold
        self.name = f"Momentum ({self.lookback}d, >{threshold:+.0%})"

    def on_bar(self, ctx):
        closes = ctx.history("Close")
        if len(closes) <= self.lookback:
            return
        ret = closes[-1] / closes[-1 - self.lookback] - 1
        if ret > self.threshold and ctx.position == 0:
            ctx.order_target_percent(1.0)
        elif ret <= self.threshold and ctx.position > 0:
            ctx.broker.submit(-ctx.position)


class ConstantMix(Strategy):
    """資産の weight(0〜1)を常に株で持ち、残りは現金。月初に比率を戻す(ずれが tolerance 未満なら何もしない)。
    「売買のタイミング」を一切取らずに、保有比率だけを下げた場合の比較対象。"""

    def __init__(self, weight: float, tolerance: float = 0.02):
        self.weight, self.tolerance = weight, tolerance
        self.name = f"Constant {weight:.0%} stock"
        self._last_month = None

    def on_bar(self, ctx):
        month = (ctx.date.year, ctx.date.month)
        if month == self._last_month:
            return
        self._last_month = month
        eq = ctx.broker.equity(ctx.close)
        current = ctx.position * ctx.close / eq if eq > 0 else 0.0
        if abs(current - self.weight) >= self.tolerance:
            ctx.order_target_percent(self.weight)


class CoreReversion(Strategy):
    """「普段は持ち続ける」+「下げたら買い増す」の組み合わせ。

    資産の core(0〜1)を常に株で持つ(コア)。RSI が entry を下回ったら残りの現金も使って 100% にし、
    RSI が exit を上回ったら core まで売り戻す。コア部分は月初にずれが tolerance 以上なら比率を戻す。
    core=1 なら持ち続けるだけ、core=0 なら RsiReversion と同じ。"""

    def __init__(self, core: float = 0.5, period: int = 2, entry: float = 10, exit: float = 50,
                 tolerance: float = 0.05):
        self.core, self.period, self.entry, self.exit, self.tolerance = core, int(period), entry, exit, tolerance
        self.name = f"Core {core:.0%} + RSI({self.period})"
        self._in = False
        self._last_month = None

    def on_bar(self, ctx):
        closes = ctx.history("Close")
        month = (ctx.date.year, ctx.date.month)
        new_month, self._last_month = month != self._last_month, month
        if len(closes) > self.period:
            r = rsi(closes, self.period)
            if not self._in and r < self.entry and self.core < 1:
                self._in = True
                ctx.order_target_percent(1.0)
                return
            if self._in and r > self.exit:
                self._in = False
                ctx.order_target_percent(self.core)
                return
        if not self._in and new_month and self.core > 0:
            eq = ctx.broker.equity(ctx.close)
            current = ctx.position * ctx.close / eq if eq > 0 else 0.0
            if abs(current - self.core) >= self.tolerance or ctx.position == 0:
                ctx.order_target_percent(self.core)
