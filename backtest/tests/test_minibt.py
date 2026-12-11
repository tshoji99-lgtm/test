import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from minibt import BuyAndHold, SimBroker, SmaCross, Strategy, run_backtest  # noqa: E402
from minibt.data import generate_synthetic  # noqa: E402


def make_data(opens, closes):
    idx = pd.bdate_range("2020-01-01", periods=len(opens))
    o, c = np.array(opens, float), np.array(closes, float)
    return pd.DataFrame({"Open": o, "High": np.maximum(o, c), "Low": np.minimum(o, c),
                         "Close": c, "Volume": 1000}, index=idx)


def test_order_fills_at_next_open():
    """注文は出した足ではなく、次の足の始値で約定する(先読み防止)。"""
    data = make_data([10, 20, 30], [11, 21, 31])
    r = run_backtest(data, BuyAndHold(), cash=1000, commission_rate=0, slippage=0)
    fill = r.trades.iloc[0]
    assert fill["date"] == data.index[1]
    assert fill["price"] == 20
    assert r.position.iloc[0] == 0 and r.position.iloc[1] > 0


def test_strategy_cannot_see_future():
    seen = []

    class Spy(Strategy):
        def on_bar(self, ctx):
            seen.append(len(ctx.history()))

    run_backtest(make_data([1] * 5, [1] * 5), Spy())
    assert seen == [1, 2, 3, 4, 5]


def test_commission_and_slippage():
    b = SimBroker(cash=10_000, commission_rate=0.01, slippage=0.01)
    b.submit(10)
    b.execute_pending(pd.Timestamp("2020-01-01"), 100)
    assert b.position == 10
    assert b.cash == pytest.approx(10_000 - 10 * 101 - 10 * 101 * 0.01)
    b.submit(-10)
    b.execute_pending(pd.Timestamp("2020-01-02"), 100)
    assert b.position == 0
    assert b.fills[-1].realized_pnl < 0  # 同値で売買すればコスト分だけ損


def test_buy_limited_by_cash_and_no_short():
    b = SimBroker(cash=1000, commission_rate=0.001, slippage=0)
    b.submit(1000)
    b.execute_pending(pd.Timestamp("2020-01-01"), 100)
    assert b.position == 9 and b.cash >= 0
    b.submit(-50)
    b.execute_pending(pd.Timestamp("2020-01-02"), 100)
    assert b.position == 0


def test_sma_cross_runs_and_equity_consistent():
    data = generate_synthetic(n_days=500, seed=1)
    r = run_backtest(data, SmaCross(10, 30))
    assert len(r.equity) == len(data)
    assert (r.position >= 0).all()
    assert r.metrics["最大ドローダウン"] <= 0


def test_lot_size_rounds_down():
    b = SimBroker(cash=100_000, commission_rate=0, slippage=0, lot_size=100)
    b.submit(250)
    b.execute_pending(pd.Timestamp("2020-01-01"), 100)
    assert b.position == 200
    b2 = SimBroker(cash=15_000, commission_rate=0, slippage=0, lot_size=100)
    b2.submit(1000)
    b2.execute_pending(pd.Timestamp("2020-01-01"), 100)
    assert b2.position == 100  # 現金不足でも単位の倍数に収める


def test_validate_rejects_broken_prices():
    from minibt.data import validate
    data = make_data([10, -1, 12], [11, 12, 13])
    with pytest.raises(ValueError, match="0以下"):
        validate(data)


def test_start_end_uses_prior_history_without_trading_before_start():
    data = generate_synthetic(n_days=300, seed=3)
    start = data.index[100]
    seen = []

    class Spy(Strategy):
        def on_bar(self, ctx):
            seen.append(len(ctx.history()))

    r = run_backtest(data, Spy(), start=start, end=data.index[199])
    assert seen[0] == 101          # 開始時点で過去100本+当日が見えている
    assert len(r.equity) == 100
    assert r.equity.index[0] == start

    bh = run_backtest(data, BuyAndHold(), start=start)
    assert bh.trades["date"].min() > start  # 開始前には約定しない


def test_rsi_values():
    from minibt.strategy import rsi
    assert rsi(np.array([1, 2, 3, 4.0]), 3) == 100
    assert rsi(np.array([4, 3, 2, 1.0]), 3) == 0
    assert rsi(np.array([1, 2, 1, 2.0]), 3) == pytest.approx(200 / 3)


def test_rsi_reversion_buys_after_drop_and_sells_on_recovery():
    from minibt import RsiReversion
    closes = [100, 99, 98, 97, 96, 97, 98, 99, 100, 101]
    data = make_data(closes, closes)
    r = run_backtest(data, RsiReversion(period=3, entry=10, exit=60), cash=10_000, commission_rate=0, slippage=0)
    sides = list(r.trades["side"])
    assert sides[:2] == ["BUY", "SELL"]
    assert r.trades["date"].iloc[0] == data.index[4]  # 下落3日目(index 3)の翌日に買う


def test_momentum_holds_only_in_uptrend():
    from minibt import Momentum
    closes = list(range(100, 110)) + list(range(110, 100, -1))
    data = make_data(closes, closes)
    r = run_backtest(data, Momentum(lookback=3, threshold=0.0), cash=10_000, commission_rate=0, slippage=0)
    assert list(r.trades["side"]) == ["BUY", "SELL"]
    assert r.position.iloc[-1] == 0


def test_cash_interest_accrues_by_calendar_days():
    data = make_data([10] * 6, [10] * 6)  # 平日6日(週末をはさむ)
    class Idle(Strategy):
        def on_bar(self, ctx):
            pass
    r = run_backtest(data, Idle(), cash=1_000_000, cash_rate=0.0365)
    days = (data.index[-1] - data.index[0]).days
    assert r.equity.iloc[-1] == pytest.approx(1_000_000 * np.prod([1 + 0.0365 * d / 365 for d in np.diff(data.index).astype("timedelta64[D]").astype(int)]))
    assert r.metrics["受取利息"] == pytest.approx(r.equity.iloc[-1] - 1_000_000)
    assert days == 7
    # 金利分しか増えていないので、超過リターンで測るシャープレシオはほぼ 0
    assert abs(r.metrics["シャープレシオ"]) < 1e-6


def test_rate_series_and_negative_rate_ignored():
    data = make_data([10] * 4, [10] * 4)
    rates = pd.Series([-0.01, -0.01, 0.0365, 0.0365], index=data.index)
    class Idle(Strategy):
        def on_bar(self, ctx):
            pass
    r = run_backtest(data, Idle(), cash=1000, cash_rate=rates)
    assert r.equity.iloc[1] == 1000 and r.equity.iloc[2] == 1000  # マイナス金利は 0 扱い
    assert r.equity.iloc[3] > 1000


def test_portfolio_rotation_picks_strongest_and_goes_to_cash():
    from minibt.portfolio import DualMomentum, run_portfolio_backtest
    idx = pd.bdate_range("2020-01-01", "2020-04-30")
    n = len(idx)
    up = np.linspace(100, 150, n)
    flat = np.full(n, 100.0)
    down = np.linspace(100, 60, n)
    mk = lambda c: pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": 1}, index=idx)
    datas = {"UP": mk(up), "FLAT": mk(flat), "DOWN": mk(down)}
    r = run_portfolio_backtest(datas, DualMomentum(lookback=10, top_n=1), cash=100_000,
                               commission_rate=0, slippage=0)
    assert set(r.trades["symbol"]) == {"UP"}
    # 全銘柄が下落なら現金
    r2 = run_portfolio_backtest({"DOWN": mk(down), "FLAT": mk(flat)}, DualMomentum(lookback=10, top_n=1),
                                cash=100_000, cash_rate=0.05, commission_rate=0, slippage=0)
    assert r2.trades.empty
    assert r2.equity.iloc[-1] > 100_000  # 金利だけ増える


def test_portfolio_trades_next_open_and_sells_before_buys():
    from minibt.portfolio import PortfolioBroker
    b = PortfolioBroker(["A", "B"], cash=1000, commission_rate=0, slippage=0)
    b.set_target({"A": 10})
    b.execute_pending(pd.Timestamp("2020-01-01"), {"A": 100, "B": 50})
    assert b.positions == {"A": 10, "B": 0} and b.cash == 0
    b.set_target({"B": 20})  # A を売った代金で B を買う
    b.execute_pending(pd.Timestamp("2020-01-02"), {"A": 100, "B": 50})
    assert b.positions == {"A": 0, "B": 20} and b.cash == 0


def test_constant_mix_keeps_weight():
    from minibt import ConstantMix
    idx = pd.bdate_range("2020-01-01", "2020-06-30")
    c = np.linspace(100, 200, len(idx))
    data = pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": 1}, index=idx)
    r = run_backtest(data, ConstantMix(0.5), cash=1_000_000, commission_rate=0, slippage=0)
    w = r.position * data["Close"] / r.equity
    assert w.iloc[30:].between(0.45, 0.55).all()


def test_core_reversion_extremes_match_simple_strategies():
    from minibt import CoreReversion, RsiReversion
    data = generate_synthetic(n_days=400, seed=5)
    kw = dict(cash=1_000_000, commission_rate=0, slippage=0)
    pure = run_backtest(data, RsiReversion(2, 10, 50), **kw)
    core0 = run_backtest(data, CoreReversion(0.0, 2, 10, 50), **kw)
    assert core0.equity.iloc[-1] == pytest.approx(pure.equity.iloc[-1], rel=1e-9)
    core1 = run_backtest(data, CoreReversion(1.0), **kw)
    assert len(core1.trades) == 1  # 最初に買うだけ


def test_core_reversion_keeps_core_between_trades():
    from minibt import CoreReversion
    data = generate_synthetic(n_days=500, seed=9)
    r = run_backtest(data, CoreReversion(0.6), commission_rate=0, slippage=0)
    w = (r.position * data["Close"] / r.equity).iloc[30:]
    assert (w > 0.5).all() and (w < 1.01).all()
