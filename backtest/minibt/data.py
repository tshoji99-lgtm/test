"""価格データの取得。返り値はいずれも Open/High/Low/Close/Volume 列を持つ日足 DataFrame。"""
from __future__ import annotations

import numpy as np
import pandas as pd

COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):  # yfinance は (項目, 銘柄) の2段列を返すことがある
        df = df.droplevel(1, axis=1)
    df = df.rename(columns=str.title)
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"必要な列がありません: {missing}")
    df = df[COLUMNS].dropna().sort_index()
    df.index = pd.to_datetime(df.index)
    df.index.name = "Date"
    return df


def load_csv(path: str) -> pd.DataFrame:
    """Date, Open, High, Low, Close, Volume 列を持つ CSV を読み込む。"""
    return _normalize(pd.read_csv(path, index_col=0, parse_dates=True))


def load_yahoo(symbol: str, start: str, end: str | None = None) -> pd.DataFrame:
    """Yahoo Finance から日足を取得(分割・配当調整済み)。要 yfinance とネット接続。"""
    import yfinance as yf

    df = yf.download(symbol, start=start, end=end, progress=False, auto_adjust=True)
    if df.empty:
        raise RuntimeError(f"{symbol} のデータを取得できませんでした(ネットワーク・銘柄コードを確認してください)")
    return _normalize(df)


def generate_synthetic(
    n_days: int = 252 * 10,
    start_price: float = 100.0,
    annual_drift: float = 0.07,
    annual_vol: float = 0.20,
    seed: int | None = 42,
    start: str = "2015-01-02",
) -> pd.DataFrame:
    """幾何ブラウン運動による合成の日足データ。ネット接続なしで試すため。"""
    rng = np.random.default_rng(seed)
    dt = 1 / 252
    rets = rng.normal((annual_drift - 0.5 * annual_vol**2) * dt, annual_vol * np.sqrt(dt), n_days)
    close = start_price * np.exp(np.cumsum(rets))
    prev_close = np.concatenate([[start_price], close[:-1]])
    open_ = prev_close * np.exp(rng.normal(0, annual_vol * np.sqrt(dt) * 0.3, n_days))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.005, n_days)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.005, n_days)))
    volume = rng.integers(1_000_000, 5_000_000, n_days)
    idx = pd.bdate_range(start=start, periods=n_days, name="Date")
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume}, index=idx
    )
