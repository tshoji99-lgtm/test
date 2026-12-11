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
    validate(df)
    return df


def validate(df: pd.DataFrame) -> None:
    """明らかに壊れたデータで計算を続けないための検査。問題があれば ValueError。"""
    problems = []
    prices = df[["Open", "High", "Low", "Close"]]
    if (bad := int((prices <= 0).any(axis=1).sum())):
        problems.append(f"価格が0以下の行: {bad}")
    if (bad := int((df["High"] < df["Low"]).sum())):
        problems.append(f"高値 < 安値 の行: {bad}")
    if df.index.duplicated().any():
        problems.append("日付の重複あり")
    if len(df) < 2:
        problems.append("データが2行未満")
    if problems:
        raise ValueError("データに異常があります: " + " / ".join(problems))


def load_csv(path: str) -> pd.DataFrame:
    """Date, Open, High, Low, Close, Volume 列を持つ CSV を読み込む。"""
    return _normalize(pd.read_csv(path, index_col=0, parse_dates=True))


def load_yahoo(symbol: str, start: str, end: str | None = None,
               cache_dir: str | None = "data/cache") -> pd.DataFrame:
    """Yahoo Finance から日足を取得。要 yfinance とネット接続。

    原則は分割・配当を反映した調整済み価格を使う。ただし Yahoo の配当調整が
    壊れている銘柄(調整後価格が0以下になる等)は、分割のみ反映の価格に切り替えて警告する。
    """
    import warnings
    from pathlib import Path

    cache = None
    if cache_dir and end:  # 終了日が決まっている取得だけ保存して再利用する(再現性と回数制限対策)
        cache = Path(cache_dir) / f"{symbol}_{start}_{end}.csv".replace("^", "_")
        if cache.exists():
            return load_csv(str(cache))

    import yfinance as yf

    raw = yf.download(symbol, start=start, end=end, progress=False, auto_adjust=False)
    if raw.empty:
        raise RuntimeError(f"{symbol} のデータを取得できませんでした(ネットワーク・銘柄コードを確認してください)")
    if isinstance(raw.columns, pd.MultiIndex):
        raw = raw.droplevel(1, axis=1)
    raw = raw.dropna(subset=["Close", "Adj Close"])

    factor = raw["Adj Close"] / raw["Close"]
    if (factor > 0).all() and (factor <= 1.0001).all():
        adj = raw.copy()
        for c in ("Open", "High", "Low", "Close"):
            adj[c] = raw[c] * factor
    else:
        warnings.warn(
            f"{symbol}: Yahoo の配当調整済み価格が異常なため、分割のみ反映した価格を使います"
            "(配当分のリターンは含まれません)", stacklevel=2)
        adj = raw
    df = _normalize(adj.drop(columns="Adj Close"))
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(cache)
    return df


def load_rate(symbol: str = "^IRX", start: str = "2010-01-01", end: str | None = None,
              cache_dir: str | None = "data/cache") -> pd.Series:
    """金利を Yahoo Finance から取得し、年利の小数(4.5% → 0.045)の Series で返す。

    既定の ^IRX は米国3か月国債の利回り(%表示)。米国株の現金金利の目安になる。
    """
    from pathlib import Path

    cache = Path(cache_dir) / f"rate{symbol}_{start}_{end}.csv".replace("^", "_") if cache_dir and end else None
    if cache and cache.exists():
        s = pd.read_csv(cache, index_col=0, parse_dates=True).iloc[:, 0]
    else:
        import yfinance as yf

        raw = yf.download(symbol, start=start, end=end, progress=False, auto_adjust=False)
        if raw.empty:
            raise RuntimeError(f"金利 {symbol} を取得できませんでした")
        s = raw["Close"].squeeze().dropna() / 100
        s.index = pd.to_datetime(s.index)
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            s.rename("rate").to_csv(cache)
    s.name = "rate"
    return s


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
