"""複数銘柄のバックテスト。

単一銘柄版(engine.py / broker.py)と同じルール:
- 戦略は各日の終値確定後に呼ばれ、注文は翌日の始値で約定する。
- 手数料・スリッページ・売買単位・現金の金利も同じ。
注文は「各銘柄の目標株数」で出す。約定時は売りを先に行い、空いた現金で買う。
現金が足りないときは、買う株数を同じ割合で減らす。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .broker import Fill
from .engine import BacktestResult, rate_array
from .metrics import compute_metrics


class PortfolioBroker:
    def __init__(self, symbols, cash: float = 1_000_000, commission_rate: float = 0.001,
                 min_commission: float = 0.0, slippage: float = 0.0005, lot_size: int = 1):
        self.symbols = list(symbols)
        self.cash = float(cash)
        self.commission_rate, self.min_commission = commission_rate, min_commission
        self.slippage, self.lot_size = slippage, int(lot_size)
        self.positions = {s: 0 for s in self.symbols}
        self.avg_cost = {s: 0.0 for s in self.symbols}
        self.target: dict[str, int] | None = None
        self.fills: list[Fill] = []
        self.interest = 0.0

    def _fee(self, notional):
        return max(notional * self.commission_rate, self.min_commission)

    def _round(self, qty):
        return int(qty / self.lot_size) * self.lot_size

    def set_target(self, target: dict[str, int]) -> None:
        """各銘柄の目標株数(載っていない銘柄は 0)。翌日の始値で約定。"""
        self.target = {s: max(0, self._round(target.get(s, 0))) for s in self.symbols}

    def accrue_interest(self, annual_rate, days):
        if self.cash > 0 and annual_rate > 0 and days > 0:
            amount = self.cash * annual_rate * days / 365
            self.cash += amount
            self.interest += amount

    def execute_pending(self, date, opens: dict[str, float]) -> None:
        if self.target is None:
            return
        target, self.target = self.target, None
        # 売り
        for s in self.symbols:
            qty = self.positions[s] - target[s]
            if qty > 0:
                price = opens[s] * (1 - self.slippage)
                notional = qty * price
                fee = self._fee(notional)
                self.cash += notional - fee
                pnl = notional - fee - self.avg_cost[s] * qty
                self.positions[s] -= qty
                if self.positions[s] == 0:
                    self.avg_cost[s] = 0.0
                self.fills.append(Fill(date, "SELL", qty, price, fee, pnl, s))
        # 買い(現金が足りなければ同じ割合で縮小)
        buys = {s: target[s] - self.positions[s] for s in self.symbols if target[s] > self.positions[s]}
        prices = {s: opens[s] * (1 + self.slippage) for s in buys}
        need = sum(q * prices[s] for s, q in buys.items()) * (1 + self.commission_rate)
        scale = min(1.0, self.cash / need) if need > 0 else 1.0
        for s, q in buys.items():
            q = self._round(q * scale)
            while q > 0 and q * prices[s] + self._fee(q * prices[s]) > self.cash:
                q -= self.lot_size
            if q <= 0:
                continue
            notional = q * prices[s]
            fee = self._fee(notional)
            self.cash -= notional + fee
            self.avg_cost[s] = (self.avg_cost[s] * self.positions[s] + notional + fee) / (self.positions[s] + q)
            self.positions[s] += q
            self.fills.append(Fill(date, "BUY", q, prices[s], fee, 0.0, s))

    def equity(self, prices: dict[str, float]) -> float:
        return self.cash + sum(self.positions[s] * prices[s] for s in self.symbols)


class PortfolioContext:
    """戦略に渡す情報。現在の足までのデータしか見えない。"""

    def __init__(self, index, arrays, broker, i, first, cash_rate):
        self._index, self._arrays, self.broker, self.i = index, arrays, broker, i
        self.is_first = first          # この期間の最初の足か
        self.cash_rate = cash_rate     # 現在の現金の年利

    symbols = property(lambda self: self.broker.symbols)
    date = property(lambda self: self._index[self.i])

    @property
    def is_month_end(self) -> bool:
        """今日が月の最終営業日か(取引所の営業日カレンダーは事前に分かっている前提)。"""
        i = self.i
        return i + 1 < len(self._index) and self._index[i + 1].month != self._index[i].month

    def history(self, symbol: str, column: str = "Close") -> np.ndarray:
        return self._arrays[symbol][column][: self.i + 1]

    def close(self, symbol: str) -> float:
        return float(self._arrays[symbol]["Close"][self.i])

    def equity(self) -> float:
        return self.broker.equity({s: self.close(s) for s in self.symbols})

    def order_target_weights(self, weights: dict[str, float], min_trade: float = 0.01) -> None:
        """資産全体に対する各銘柄の比率を指定(合計 1 以下、残りは現金)。
        今の比率との差が min_trade 未満の銘柄は、手数料の無駄を避けるため動かさない(0 にする場合は除く)。"""
        eq = self.equity()
        target = {}
        for s in self.symbols:
            w = weights.get(s, 0.0)
            cur = self.broker.positions[s]
            want = int(eq * w / self.close(s))
            if w > 0 and abs(want - cur) * self.close(s) < min_trade * eq:
                want = cur
            target[s] = want
        self.broker.set_target(target)


class PortfolioStrategy:
    name = "PortfolioStrategy"

    def on_bar(self, ctx: PortfolioContext) -> None:
        raise NotImplementedError


class EqualWeight(PortfolioStrategy):
    """全銘柄に均等配分し、毎月末に比率を戻す(リバランス)。"""
    name = "Equal weight"

    def on_bar(self, ctx):
        if ctx.is_first or ctx.is_month_end:
            ctx.order_target_weights({s: 1 / len(ctx.symbols) for s in ctx.symbols})


class HoldOne(PortfolioStrategy):
    """1銘柄だけを買って持ち続ける(比較用)。"""

    def __init__(self, symbol):
        self.symbol, self.name = symbol, f"Buy & Hold {symbol}"

    def on_bar(self, ctx):
        if ctx.is_first:
            ctx.order_target_weights({self.symbol: 1.0})


class DualMomentum(PortfolioStrategy):
    """乗り換えモメンタム。月末に過去 lookback 日のリターンで順位をつけ、上位 top_n 銘柄に均等配分。
    ただし、そのリターンが同じ期間の現金の利回りを下回る銘柄は買わず、その枠は現金で持つ。"""

    def __init__(self, lookback: int = 126, top_n: int = 1, absolute: bool = True):
        self.lookback, self.top_n, self.absolute = int(lookback), int(top_n), absolute
        self.name = f"Dual momentum ({self.lookback}d, top {self.top_n})"

    def on_bar(self, ctx):
        if not (ctx.is_first or ctx.is_month_end):
            return
        rets = {}
        for s in ctx.symbols:
            c = ctx.history(s)
            if len(c) <= self.lookback:
                return
            rets[s] = c[-1] / c[-1 - self.lookback] - 1
        hurdle = max(ctx.cash_rate, 0) * self.lookback / 252 if self.absolute else -np.inf
        top = sorted(rets, key=rets.get, reverse=True)[: self.top_n]
        ctx.order_target_weights({s: 1 / self.top_n for s in top if rets[s] > hurdle})


def align(datas: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """全銘柄にデータがある日だけにそろえる。"""
    common = None
    for df in datas.values():
        common = df.index if common is None else common.intersection(df.index)
    return {s: df.loc[common] for s, df in datas.items()}


def run_portfolio_backtest(datas: dict[str, pd.DataFrame], strategy: PortfolioStrategy,
                           start=None, end=None, cash_rate=0.0, **broker_kwargs) -> BacktestResult:
    datas = align(datas)
    symbols = list(datas)
    index = next(iter(datas.values())).index
    arrays = {s: {c: df[c].to_numpy() for c in ("Open", "Close")} for s, df in datas.items()}
    broker = PortfolioBroker(symbols, **broker_kwargs)
    s0 = 0 if start is None else int(index.searchsorted(pd.Timestamp(start), side="left"))
    e0 = len(index) if end is None else int(index.searchsorted(pd.Timestamp(end), side="right"))
    if e0 - s0 < 2:
        raise ValueError("指定期間のデータが足りません")
    rates = rate_array(cash_rate, index)
    days = np.diff(index.values).astype("timedelta64[D]").astype(float)
    rf = np.zeros(e0 - s0)
    equity, exposure = [], []

    for i in range(s0, e0):
        if i > s0:
            rf[i - s0] = rates[i - 1] * days[i - 1] / 365 if rates[i - 1] > 0 else 0.0
            broker.accrue_interest(rates[i - 1], days[i - 1])
        broker.execute_pending(index[i], {s: float(arrays[s]["Open"][i]) for s in symbols})
        closes = {s: float(arrays[s]["Close"][i]) for s in symbols}
        eq = broker.equity(closes)
        equity.append(eq)
        exposure.append((eq - broker.cash) / eq)
        strategy.on_bar(PortfolioContext(index, arrays, broker, i, i == s0, rates[i]))

    idx = index[s0:e0]
    trades = pd.DataFrame([f.__dict__ for f in broker.fills],
                          columns=["date", "symbol", "side", "qty", "price", "commission", "realized_pnl"])
    eq_s = pd.Series(equity, index=idx, name="equity")
    rf_s = pd.Series(rf, index=idx, name="rf")
    res = BacktestResult(strategy.name, eq_s, pd.Series(exposure, index=idx, name="exposure"), trades, rf=rf_s)
    res.metrics = compute_metrics(eq_s, trades, rf_s)
    res.metrics["受取利息"] = broker.interest
    return res
