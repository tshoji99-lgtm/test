"""模擬ブローカー(取引所)。

ルール(最小構成):
- 成行注文のみ。注文は「出した次の足の始値」で約定する(未来の情報を使わないため)。
- 買いはスリッページ分だけ不利な価格(高く)、売りは安く約定する。
- 手数料 = 約定代金 × commission_rate(最低 min_commission)。
- 現物ロングのみ。空売り不可、現金を超える買いは買える株数まで縮小する。
- 株数は lot_size(売買単位)の倍数。日本株は通常 100。
- 現金には金利がつく(accrue_interest。年率 × 暦日数 / 365 の単利を毎日加算)。
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class Fill:
    date: pd.Timestamp
    side: str          # "BUY" / "SELL"
    qty: int
    price: float       # スリッページ込みの約定単価
    commission: float
    realized_pnl: float = 0.0  # 売りのときの実現損益(手数料込み)
    symbol: str = ""           # 複数銘柄のときの銘柄コード


class SimBroker:
    def __init__(self, cash: float = 1_000_000, commission_rate: float = 0.001,
                 min_commission: float = 0.0, slippage: float = 0.0005, lot_size: int = 1):
        self.initial_cash = cash
        self.cash = float(cash)
        self.commission_rate = commission_rate
        self.min_commission = min_commission
        self.slippage = slippage
        self.lot_size = int(lot_size)
        self.position = 0
        self.avg_cost = 0.0           # 手数料込みの平均取得単価
        self.pending: list[int] = []  # 未約定の注文(正=買い株数, 負=売り株数)
        self.fills: list[Fill] = []
        self.interest = 0.0           # 受け取った利息の累計

    # --- 戦略から呼ばれる ---
    def submit(self, qty: int) -> None:
        """成行注文を出す。qty>0 で買い、qty<0 で売り。次の足の始値で約定。"""
        qty = int(qty / self.lot_size) * self.lot_size  # 売買単位に切り捨て(0方向)
        if qty != 0:
            self.pending.append(qty)

    # --- エンジンから呼ばれる ---
    def accrue_interest(self, annual_rate: float, days: float) -> None:
        """現金に days 日分の利息をつける。マイナス金利は個人の預り金には適用されない想定で 0 とする。"""
        if self.cash > 0 and annual_rate > 0 and days > 0:
            amount = self.cash * annual_rate * days / 365
            self.cash += amount
            self.interest += amount

    def _commission(self, notional: float) -> float:
        return max(notional * self.commission_rate, self.min_commission)

    def execute_pending(self, date: pd.Timestamp, open_price: float) -> None:
        orders, self.pending = self.pending, []
        for qty in orders:
            if qty > 0:
                self._buy(date, qty, open_price * (1 + self.slippage))
            else:
                self._sell(date, -qty, open_price * (1 - self.slippage))

    def _buy(self, date, qty, price):
        # 手数料込みで現金に収まる株数まで減らす
        affordable = int(self.cash / (price * (1 + self.commission_rate)))
        qty = min(qty, affordable) // self.lot_size * self.lot_size
        while qty > 0 and qty * price + self._commission(qty * price) > self.cash:
            qty -= self.lot_size  # 最低手数料がある場合の微調整
        if qty <= 0:
            return
        notional = qty * price
        fee = self._commission(notional)
        self.cash -= notional + fee
        self.avg_cost = (self.avg_cost * self.position + notional + fee) / (self.position + qty)
        self.position += qty
        self.fills.append(Fill(date, "BUY", qty, price, fee))

    def _sell(self, date, qty, price):
        qty = min(qty, self.position)  # 空売りはしない
        if qty <= 0:
            return
        notional = qty * price
        fee = self._commission(notional)
        self.cash += notional - fee
        pnl = notional - fee - self.avg_cost * qty
        self.position -= qty
        if self.position == 0:
            self.avg_cost = 0.0
        self.fills.append(Fill(date, "SELL", qty, price, fee, pnl))

    def equity(self, mark_price: float) -> float:
        return self.cash + self.position * mark_price
