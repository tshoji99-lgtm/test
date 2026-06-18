#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
週次金融相場可視化ツール / Weekly Financial Market Visualizer

使い方:
  python generate_report.py                         # 今週のレポートを生成
  python generate_report.py --start 2026-05-12      # 開始日を指定
  python generate_report.py --end   2026-05-16      # 終了日を指定
  python generate_report.py --top 20 --output report.html

出力: market_report_YYYYMMDD.html をブラウザで開く
"""

import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta, date
import argparse
import os
import random
import warnings
warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────────────────────────────────────
# 銘柄・指数リスト
# ─────────────────────────────────────────────────────────────────────────────

TOPIX_STOCKS = {
    "トヨタ自動車":       "7203.T",
    "ソニーグループ":      "6758.T",
    "ソフトバンクG":      "9984.T",
    "キーエンス":         "6861.T",
    "三菱UFJ FG":        "8306.T",
    "信越化学":           "4063.T",
    "任天堂":             "7974.T",
    "NTT":               "9432.T",
    "リクルートHD":       "6098.T",
    "三菱商事":           "8058.T",
    "ダイキン工業":        "6367.T",
    "武田薬品":           "4502.T",
    "東京エレクトロン":    "8035.T",
    "KDDI":              "9433.T",
    "日立製作所":         "6501.T",
    "JT":                "2914.T",
    "第一三共":           "4568.T",
    "富士通":             "6702.T",
    "本田技研工業":        "7267.T",
    "キヤノン":           "7751.T",
    "セブン&アイHD":      "3382.T",
    "伊藤忠商事":         "8001.T",
    "ブリヂストン":        "5108.T",
    "JR東日本":          "9020.T",
    "デンソー":           "6902.T",
    "三菱地所":           "8802.T",
    "三井住友FG":         "8316.T",
    "OLC(TDR)":          "4661.T",
    "アサヒグループHD":    "2502.T",
    "中外製薬":           "4519.T",
    "JR東海":            "9022.T",
    "ファナック":         "6954.T",
    "オムロン":           "6645.T",
    "コマツ":             "6301.T",
    "日産自動車":         "7201.T",
    "スズキ":             "7269.T",
    "テルモ":             "4543.T",
    "三菱重工業":         "7011.T",
    "東京海上HD":         "8766.T",
    "旭化成":             "3407.T",
    "味の素":             "2802.T",
    "HOYA":              "7741.T",
    "パナソニックHD":     "6752.T",
    "村田製作所":         "6981.T",
    "住友商事":           "8053.T",
    "丸紅":               "8002.T",
    "野村HD":            "8604.T",
    "みずほFG":          "8411.T",
    "住友電工":           "5802.T",
    "AGC":               "5201.T",
    "TDK":               "6762.T",
    "京セラ":             "6971.T",
}

SP500_STOCKS = {
    "Apple":             "AAPL",
    "Microsoft":         "MSFT",
    "NVIDIA":            "NVDA",
    "Amazon":            "AMZN",
    "Alphabet (A)":      "GOOGL",
    "Meta":              "META",
    "Berkshire B":       "BRK-B",
    "Tesla":             "TSLA",
    "Eli Lilly":         "LLY",
    "Broadcom":          "AVGO",
    "JPMorgan":          "JPM",
    "Visa":              "V",
    "UnitedHealth":      "UNH",
    "ExxonMobil":        "XOM",
    "Walmart":           "WMT",
    "Mastercard":        "MA",
    "J&J":               "JNJ",
    "P&G":               "PG",
    "Home Depot":        "HD",
    "Costco":            "COST",
    "Chevron":           "CVX",
    "AMD":               "AMD",
    "Salesforce":        "CRM",
    "Netflix":           "NFLX",
    "Oracle":            "ORCL",
    "Abbott":            "ABT",
    "Merck":             "MRK",
    "Pfizer":            "PFE",
    "AbbVie":            "ABBV",
    "Qualcomm":          "QCOM",
    "McDonald's":        "MCD",
    "Boeing":            "BA",
    "Goldman Sachs":     "GS",
    "Morgan Stanley":    "MS",
    "Caterpillar":       "CAT",
    "IBM":               "IBM",
    "Cisco":             "CSCO",
    "Intel":             "INTC",
    "Nike":              "NKE",
    "Disney":            "DIS",
    "PayPal":            "PYPL",
    "Starbucks":         "SBUX",
    "Intuit":            "INTU",
    "Booking Holdings":  "BKNG",
    "Lam Research":      "LRCX",
    "Appl. Materials":   "AMAT",
    "T-Mobile":          "TMUS",
    "Comcast":           "CMCSA",
    "GE Aerospace":      "GE",
    "ServiceNow":        "NOW",
    "Palo Alto":         "PANW",
}

NASDAQ100_STOCKS = {
    "Apple":             "AAPL",
    "Microsoft":         "MSFT",
    "NVIDIA":            "NVDA",
    "Amazon":            "AMZN",
    "Meta":              "META",
    "Alphabet (A)":      "GOOGL",
    "Tesla":             "TSLA",
    "Broadcom":          "AVGO",
    "Costco":            "COST",
    "ASML":              "ASML",
    "Netflix":           "NFLX",
    "AMD":               "AMD",
    "Qualcomm":          "QCOM",
    "Intel":             "INTC",
    "Intuit":            "INTU",
    "Appl. Materials":   "AMAT",
    "Starbucks":         "SBUX",
    "Cisco":             "CSCO",
    "Adobe":             "ADBE",
    "Intuitive Surgical":"ISRG",
    "ADP":               "ADP",
    "Gilead":            "GILD",
    "Booking Holdings":  "BKNG",
    "Analog Devices":    "ADI",
    "Mondelez":          "MDLZ",
    "Regeneron":         "REGN",
    "Moderna":           "MRNA",
    "Palo Alto":         "PANW",
    "Lam Research":      "LRCX",
    "Micron":            "MU",
    "Synopsys":          "SNPS",
    "Cadence":           "CDNS",
    "KLA Corp":          "KLAC",
    "MercadoLibre":      "MELI",
    "T-Mobile":          "TMUS",
    "Airbnb":            "ABNB",
    "CrowdStrike":       "CRWD",
    "Workday":           "WDAY",
    "Fortinet":          "FTNT",
    "Datadog":           "DDOG",
    "ServiceNow":        "NOW",
    "Snowflake":         "SNOW",
    "MongoDB":           "MDB",
    "Cloudflare":        "NET",
    "Zoom":              "ZM",
    "Marvell":           "MRVL",
    "ON Semi":           "ON",
    "NXP Semi":          "NXPI",
    "Arm Holdings":      "ARM",
    "Super Micro":       "SMCI",
}

INDICES = {
    "日経225":           "^N225",
    "TOPIX(ETF)":        "1306.T",
    "S&P 500":           "^GSPC",
    "NASDAQ総合":         "^IXIC",
    "NYダウ":             "^DJI",
    "VIX":               "^VIX",
    "FTSE100":           "^FTSE",
    "DAX":               "^GDAXI",
    "上海総合":           "000001.SS",
    "香港ハンセン":        "^HSI",
}

COMMODITIES = {
    "金 (Gold)":         "GC=F",
    "WTI原油":            "CL=F",
    "銀 (Silver)":       "SI=F",
    "天然ガス":           "NG=F",
    "銅":                "HG=F",
    "小麦":              "ZW=F",
    "大豆":              "ZS=F",
    "Bitcoin":           "BTC-USD",
    "Ethereum":          "ETH-USD",
}

FX_RATES = {
    "USD/JPY":           "JPY=X",
    "EUR/USD":           "EURUSD=X",
    "EUR/JPY":           "EURJPY=X",
    "GBP/USD":           "GBPUSD=X",
    "AUD/USD":           "AUDUSD=X",
    "CNY/JPY":           "CNYJPY=X",
}

# ─────────────────────────────────────────────────────────────────────────────
# デモデータ生成（--demo フラグ用）
# ─────────────────────────────────────────────────────────────────────────────

def _make_demo_df(ticker_dict: dict, mu: float = 0.0, sigma: float = 3.5, seed_offset: int = 0) -> pd.DataFrame:
    """ランダムな騰落率を持つデモ用 DataFrame を返す"""
    random.seed(42 + seed_offset)
    rows = []
    for name, ticker in ticker_dict.items():
        pct = random.gauss(mu, sigma)
        base = 1000.0
        rows.append({
            "name":       name,
            "ticker":     ticker,
            "open_price": round(base, 2),
            "last_price": round(base * (1 + pct / 100), 2),
            "change_pct": round(pct, 2),
        })
    return pd.DataFrame(rows).sort_values("change_pct", ascending=False).reset_index(drop=True)


def _make_demo_close(ticker_dict: dict, start: date, end: date, mu: float = 0.0, sigma: float = 2.0, seed_offset: int = 0) -> pd.DataFrame:
    """デモ用の日次Close価格 DataFrame を返す"""
    random.seed(7 + seed_offset)
    dates = pd.bdate_range(start=start, end=end)
    if len(dates) == 0:
        dates = pd.bdate_range(start=start, periods=5)
    records = {}
    for ticker in ticker_dict.values():
        base = 1000.0
        prices = [base]
        for _ in range(len(dates) - 1):
            prices.append(prices[-1] * (1 + random.gauss(mu / 100, sigma / 100)))
        records[ticker] = prices
    return pd.DataFrame(records, index=dates)


# ─────────────────────────────────────────────────────────────────────────────
# データ取得・集計
# ─────────────────────────────────────────────────────────────────────────────

def get_default_range():
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    return monday, today


def download_prices(ticker_dict: dict, start: date, end: date) -> pd.DataFrame:
    """指定期間のClose価格を一括取得して DataFrame で返す (列=ticker)"""
    tickers = list(ticker_dict.values())
    end_fetch = end + timedelta(days=3)  # weekend buffer

    try:
        raw = yf.download(
            tickers,
            start=start.strftime("%Y-%m-%d"),
            end=end_fetch.strftime("%Y-%m-%d"),
            progress=False,
            auto_adjust=True,
        )
    except Exception as exc:
        print(f"  ⚠ 取得エラー: {exc}")
        return pd.DataFrame()

    if raw is None or raw.empty:
        return pd.DataFrame()

    # yfinance の MultiIndex/FlatIndex 両方に対応
    if isinstance(raw.columns, pd.MultiIndex):
        lvl0 = raw.columns.get_level_values(0).unique().tolist()
        if "Close" in lvl0:
            close = raw["Close"]
        else:
            close = raw.xs(lvl0[0], axis=1, level=0)
    else:
        if "Close" in raw.columns:
            close = raw[["Close"]]
            close.columns = [tickers[0]]
        else:
            return pd.DataFrame()

    # 日付範囲をトリム
    close = close.loc[
        close.index.normalize() >= pd.Timestamp(start),
        :,
    ]
    close = close.loc[
        close.index.normalize() <= pd.Timestamp(end),
        :,
    ]
    return close


def calc_changes(close_df: pd.DataFrame, ticker_dict: dict) -> pd.DataFrame:
    """週次騰落率 (%) を計算"""
    ticker_to_name = {v: k for k, v in ticker_dict.items()}
    rows = []

    for ticker in close_df.columns:
        series = close_df[ticker].dropna()
        if len(series) < 2:
            continue
        open_p = float(series.iloc[0])
        close_p = float(series.iloc[-1])
        pct = (close_p - open_p) / open_p * 100
        rows.append({
            "name":       ticker_to_name.get(ticker, ticker),
            "ticker":     ticker,
            "open_price": round(open_p, 4),
            "last_price": round(close_p, 4),
            "change_pct": round(pct, 2),
        })

    if not rows:
        return pd.DataFrame(columns=["name", "ticker", "open_price", "last_price", "change_pct"])

    return (
        pd.DataFrame(rows)
        .sort_values("change_pct", ascending=False)
        .reset_index(drop=True)
    )


# ─────────────────────────────────────────────────────────────────────────────
# チャート生成
# ─────────────────────────────────────────────────────────────────────────────

_BG     = "#0d1117"
_CARD   = "#161b22"
_GRID   = "#21262d"
_GREEN  = "#3fb950"
_RED    = "#f85149"
_ZERO   = "#58a6ff"
_TEXT   = "#e6edf3"
_MUTED  = "#8b949e"


def _bar_colors(values):
    return [_GREEN if v >= 0 else _RED for v in values]


def _base_layout(**extra):
    layout = dict(
        paper_bgcolor=_BG,
        plot_bgcolor=_CARD,
        font=dict(color=_TEXT, family="-apple-system, 'Segoe UI', sans-serif", size=12),
        margin=dict(l=10, r=40, t=50, b=30),
    )
    layout.update(extra)
    return layout


def make_indices_line(close_df: pd.DataFrame, indices_dict: dict) -> go.Figure:
    """主要指数の週次パフォーマンス（週初=0%基準）折れ線グラフ"""
    ticker_to_name = {v: k for k, v in indices_dict.items()}
    fig = go.Figure()

    for ticker in close_df.columns:
        series = close_df[ticker].dropna()
        if len(series) < 2:
            continue
        norm = (series / series.iloc[0] - 1) * 100
        name = ticker_to_name.get(ticker, ticker)
        fig.add_trace(go.Scatter(
            x=norm.index,
            y=norm.values,
            mode="lines+markers",
            name=name,
            marker=dict(size=5),
            line=dict(width=2),
            hovertemplate="<b>%{fullData.name}</b><br>%{x|%m/%d(%a)}<br>%{y:.2f}%<extra></extra>",
        ))

    fig.add_hline(y=0, line_dash="dash", line_color=_MUTED, line_width=1)

    fig.update_layout(
        title=dict(text="主要指数 週次パフォーマンス（週初基準）", font=dict(size=15)),
        height=420,
        xaxis=dict(gridcolor=_GRID, tickformat="%m/%d", title="日付"),
        yaxis=dict(gridcolor=_GRID, zerolinecolor=_ZERO, ticksuffix="%", title="変化率"),
        legend=dict(bgcolor="rgba(22,27,34,0.8)", bordercolor=_GRID, borderwidth=1),
        hovermode="x unified",
        **_base_layout(),
    )
    return fig


def make_top20_chart(df: pd.DataFrame, title: str, top_n: int = 20) -> go.Figure:
    """上昇 Top N / 下落 Top N を横棒グラフで並べる"""
    if df.empty:
        fig = go.Figure()
        fig.update_layout(title=title + "（データなし）", **_base_layout(height=200))
        return fig

    gainers = df.head(top_n).copy()
    losers  = df.tail(top_n).copy().sort_values("change_pct", ascending=True)

    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=[f"▲ 上昇 Top {top_n}", f"▼ 下落 Top {top_n}"],
        horizontal_spacing=0.08,
    )

    def _bar(data, col):
        signs = [f"+{v:.2f}%" if v >= 0 else f"{v:.2f}%" for v in data["change_pct"]]
        fig.add_trace(go.Bar(
            y=data["name"],
            x=data["change_pct"],
            orientation="h",
            marker=dict(color=_bar_colors(data["change_pct"]), line=dict(width=0)),
            text=signs,
            textposition="outside",
            textfont=dict(size=10, color=_TEXT),
            hovertemplate=(
                "<b>%{y}</b><br>"
                "変化率: %{x:.2f}%<br>"
                "<extra></extra>"
            ),
            customdata=data[["ticker", "open_price", "last_price"]].values,
            showlegend=False,
        ), row=1, col=col)

    _bar(gainers, 1)
    _bar(losers, 2)

    h = max(550, top_n * 30)
    fig.update_layout(
        title=dict(text=title, font=dict(size=15)),
        height=h,
        **_base_layout(),
    )
    for c in [1, 2]:
        fig.update_xaxes(
            gridcolor=_GRID, zerolinecolor=_ZERO,
            ticksuffix="%", tickformat=".1f",
            row=1, col=c,
        )
        fig.update_yaxes(gridcolor=_GRID, tickfont=dict(size=10), row=1, col=c)

    for ann in fig.layout.annotations:
        ann.font = dict(color=_MUTED, size=13)

    return fig


def make_bar_chart(df: pd.DataFrame, title: str) -> go.Figure:
    """シンプルな横棒グラフ（指数・コモディティ・FX 用）"""
    if df.empty:
        fig = go.Figure()
        fig.update_layout(title=title + "（データなし）", **_base_layout(height=200))
        return fig

    df = df.sort_values("change_pct", ascending=True)
    signs = [f"+{v:.2f}%" if v >= 0 else f"{v:.2f}%" for v in df["change_pct"]]

    fig = go.Figure(go.Bar(
        y=df["name"],
        x=df["change_pct"],
        orientation="h",
        marker=dict(color=_bar_colors(df["change_pct"]), line=dict(width=0)),
        text=signs,
        textposition="outside",
        textfont=dict(size=11, color=_TEXT),
        hovertemplate="<b>%{y}</b><br>%{x:.2f}%<extra></extra>",
    ))

    h = max(280, len(df) * 38 + 80)
    fig.update_layout(
        title=dict(text=title, font=dict(size=15)),
        height=h,
        xaxis=dict(gridcolor=_GRID, zerolinecolor=_ZERO, ticksuffix="%", tickformat=".1f"),
        yaxis=dict(gridcolor=_GRID, tickfont=dict(size=11)),
        **_base_layout(),
    )
    return fig


# ─────────────────────────────────────────────────────────────────────────────
# HTML 出力
# ─────────────────────────────────────────────────────────────────────────────

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>週次相場レポート {date_range}</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
:root{{
  --bg:#0d1117;--card:#161b22;--border:#30363d;
  --text:#e6edf3;--muted:#8b949e;
  --green:#3fb950;--red:#f85149;--accent:#58a6ff;
}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--bg);color:var(--text);font-family:-apple-system,'Segoe UI',sans-serif;font-size:14px}}
.header{{background:var(--card);border-bottom:1px solid var(--border);padding:16px 24px;display:flex;align-items:center;gap:16px;flex-wrap:wrap}}
.header h1{{font-size:20px;font-weight:700;color:var(--accent)}}
.header .sub{{color:var(--muted);font-size:13px;margin-top:2px}}
.header .ts{{margin-left:auto;font-size:12px;color:var(--muted)}}
.cards{{display:flex;gap:10px;padding:16px 24px;flex-wrap:wrap;border-bottom:1px solid var(--border)}}
.card{{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:12px 16px;min-width:120px;flex:1}}
.card .lbl{{font-size:11px;color:var(--muted);margin-bottom:4px;text-transform:uppercase;letter-spacing:.05em}}
.card .val{{font-size:20px;font-weight:700}}
.card .prc{{font-size:12px;color:var(--muted);margin-top:2px}}
.pos{{color:var(--green)}}.neg{{color:var(--red)}}.neu{{color:var(--muted)}}
.tabs{{display:flex;gap:0;padding:0 24px;border-bottom:1px solid var(--border);background:var(--card);overflow-x:auto}}
.tab-btn{{padding:12px 20px;background:none;border:none;color:var(--muted);cursor:pointer;font-size:13px;font-weight:500;border-bottom:2px solid transparent;white-space:nowrap;transition:color .15s}}
.tab-btn:hover{{color:var(--text)}}
.tab-btn.active{{color:var(--accent);border-bottom-color:var(--accent)}}
.tab-content{{display:none;padding:20px 24px}}
.tab-content.active{{display:block}}
.sec-title{{font-size:14px;font-weight:600;color:var(--muted);margin:20px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--border);text-transform:uppercase;letter-spacing:.08em}}
.sec-title:first-child{{margin-top:0}}
.chart-wrap{{background:var(--card);border:1px solid var(--border);border-radius:8px;overflow:hidden;margin-bottom:16px}}
.note{{font-size:11px;color:var(--muted);padding:8px 0}}
.footer{{text-align:center;padding:20px;color:var(--muted);font-size:11px;border-top:1px solid var(--border)}}
</style>
</head>
<body>
<div class="header">
  <div>
    <h1>📊 週次金融相場レポート</h1>
    <div class="sub">対象期間: {date_range}</div>
  </div>
  <div class="ts">生成: {generated_at}</div>
</div>

<div class="cards">
{summary_cards}
</div>

<div class="tabs">
  <button class="tab-btn active"  onclick="showTab(event,'overview')">概要 (指数)</button>
  <button class="tab-btn"         onclick="showTab(event,'topix')">日本株</button>
  <button class="tab-btn"         onclick="showTab(event,'sp500')">S&amp;P500</button>
  <button class="tab-btn"         onclick="showTab(event,'nasdaq')">NASDAQ100</button>
  <button class="tab-btn"         onclick="showTab(event,'comm')">コモディティ・FX</button>
</div>

<div id="tab-overview" class="tab-content active">
  <div class="sec-title">主要指数 週次パフォーマンス</div>
  <div class="chart-wrap">{indices_line}</div>
  <div class="sec-title">指数 週次騰落率</div>
  <div class="chart-wrap">{indices_bar}</div>
</div>

<div id="tab-topix" class="tab-content">
  <div class="sec-title">日本株 (Nikkei225/TOPIX主要銘柄) 上昇・下落 Top {top_n}</div>
  <div class="chart-wrap">{topix_chart}</div>
</div>

<div id="tab-sp500" class="tab-content">
  <div class="sec-title">S&amp;P500 構成銘柄 上昇・下落 Top {top_n}</div>
  <div class="chart-wrap">{sp500_chart}</div>
</div>

<div id="tab-nasdaq" class="tab-content">
  <div class="sec-title">NASDAQ100 構成銘柄 上昇・下落 Top {top_n}</div>
  <div class="chart-wrap">{nasdaq_chart}</div>
</div>

<div id="tab-comm" class="tab-content">
  <div class="sec-title">コモディティ・暗号資産</div>
  <div class="chart-wrap">{comm_chart}</div>
  <div class="sec-title">為替 (FX)</div>
  <div class="chart-wrap">{fx_chart}</div>
</div>

<div class="footer">
  データ出典: Yahoo Finance (yfinance) &nbsp;|&nbsp;
  本レポートは情報提供のみを目的としており、投資アドバイスではありません
</div>

<script>
function showTab(e, name) {{
  document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  e.currentTarget.classList.add('active');
  // Plotly レスポンシブ再レンダリング
  window.dispatchEvent(new Event('resize'));
}}
</script>
</body>
</html>
"""


def _fig_div(fig: go.Figure) -> str:
    return fig.to_html(
        full_html=False,
        include_plotlyjs=False,
        config={"displayModeBar": True, "scrollZoom": True, "responsive": True},
    )


def _summary_card(label: str, pct: float, price: float | None = None, fmt: str = ",.2f") -> str:
    cls = "pos" if pct >= 0 else "neg"
    sign = "+" if pct >= 0 else ""
    prc_html = f'<div class="prc">{price:{fmt}}</div>' if price is not None else ""
    return (
        f'<div class="card">'
        f'<div class="lbl">{label}</div>'
        f'<div class="val {cls}">{sign}{pct:.2f}%</div>'
        f'{prc_html}'
        f'</div>'
    )


# ─────────────────────────────────────────────────────────────────────────────
# メイン
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="週次金融相場可視化ツール")
    parser.add_argument("--start",  help="開始日 YYYY-MM-DD", default=None)
    parser.add_argument("--end",    help="終了日 YYYY-MM-DD", default=None)
    parser.add_argument("--output", "-o", help="出力HTMLファイル名", default=None)
    parser.add_argument("--top",    type=int, default=20, help="表示銘柄数 (default: 20)")
    parser.add_argument("--demo",   action="store_true", help="デモデータで生成（ネット不要）")
    args = parser.parse_args()

    # 期間確定
    def_start, def_end = get_default_range()
    start = datetime.strptime(args.start, "%Y-%m-%d").date() if args.start else def_start
    end   = datetime.strptime(args.end,   "%Y-%m-%d").date() if args.end   else def_end
    top_n = args.top

    demo_label = " 【デモデータ】" if args.demo else ""
    date_str = f"{start.strftime('%Y年%m月%d日')} ～ {end.strftime('%Y年%m月%d日')}{demo_label}"
    print(f"\n📅 レポート期間: {date_str}")

    if args.demo:
        # ─── デモデータ ──────────────────────────────────────────────────────
        print("🎲 デモデータを生成中...")
        idx_close = _make_demo_close(INDICES,          start, end, mu=0.15, sigma=0.8,  seed_offset=0)
        jp_close  = _make_demo_close(TOPIX_STOCKS,     start, end, mu=0.10, sigma=1.2,  seed_offset=1)
        sp_close  = _make_demo_close(SP500_STOCKS,     start, end, mu=0.12, sigma=1.5,  seed_offset=2)
        nq_close  = _make_demo_close(NASDAQ100_STOCKS, start, end, mu=0.18, sigma=1.8,  seed_offset=3)
        cm_close  = _make_demo_close(COMMODITIES,      start, end, mu=0.05, sigma=2.0,  seed_offset=4)
        fx_close  = _make_demo_close(FX_RATES,         start, end, mu=0.02, sigma=0.5,  seed_offset=5)
        idx_df = calc_changes(idx_close, INDICES)
        jp_df  = calc_changes(jp_close,  TOPIX_STOCKS)
        sp_df  = calc_changes(sp_close,  SP500_STOCKS)
        nq_df  = calc_changes(nq_close,  NASDAQ100_STOCKS)
        cm_df  = calc_changes(cm_close,  COMMODITIES)
        fx_df  = calc_changes(fx_close,  FX_RATES)
    else:
        # ─── データ取得 ──────────────────────────────────────────────────────
        print("📥 主要指数データを取得中...")
        idx_close  = download_prices(INDICES,          start, end)

        print("📥 日本株データを取得中...")
        jp_close   = download_prices(TOPIX_STOCKS,     start, end)

        print("📥 S&P500データを取得中...")
        sp_close   = download_prices(SP500_STOCKS,     start, end)

        print("📥 NASDAQ100データを取得中...")
        nq_close   = download_prices(NASDAQ100_STOCKS, start, end)

        print("📥 コモディティ・FXデータを取得中...")
        cm_close   = download_prices(COMMODITIES, start, end)
        fx_close   = download_prices(FX_RATES,    start, end)

        # ─── 騰落率計算 ──────────────────────────────────────────────────────
        print("📊 騰落率を計算中...")
        idx_df = calc_changes(idx_close, INDICES)
        jp_df  = calc_changes(jp_close,  TOPIX_STOCKS)
        sp_df  = calc_changes(sp_close,  SP500_STOCKS)
        nq_df  = calc_changes(nq_close,  NASDAQ100_STOCKS)
        cm_df  = calc_changes(cm_close,  COMMODITIES)
        fx_df  = calc_changes(fx_close,  FX_RATES)

    # ─── サマリーカード ──────────────────────────────────────────────────────
    SUMMARY_KEYS = [
        ("日経225",   idx_df),
        ("S&P 500",   idx_df),
        ("NASDAQ総合", idx_df),
        ("VIX",       idx_df),
        ("金 (Gold)", cm_df),
        ("WTI原油",    cm_df),
        ("Bitcoin",   cm_df),
        ("USD/JPY",   fx_df),
    ]
    cards_html = ""
    for key, df in SUMMARY_KEYS:
        row = df[df["name"] == key]
        if not row.empty:
            r = row.iloc[0]
            cards_html += _summary_card(key, r["change_pct"], r["last_price"])

    # ─── チャート生成 ────────────────────────────────────────────────────────
    print("🎨 チャートを生成中...")
    idx_line  = make_indices_line(idx_close, INDICES)
    idx_bar   = make_bar_chart(idx_df,  "主要指数 週次騰落率")
    jp_chart  = make_top20_chart(jp_df,  f"日本株 週次騰落率  Top {top_n}", top_n)
    sp_chart  = make_top20_chart(sp_df,  f"S&P500 週次騰落率  Top {top_n}", top_n)
    nq_chart  = make_top20_chart(nq_df,  f"NASDAQ100 週次騰落率  Top {top_n}", top_n)
    cm_chart  = make_bar_chart(cm_df,   "コモディティ・暗号資産 週次騰落率")
    fx_chart  = make_bar_chart(fx_df,   "為替 (FX) 週次変化率")

    # ─── HTML 組み立て ───────────────────────────────────────────────────────
    print("📝 HTMLを生成中...")
    html = HTML_TEMPLATE.format(
        date_range    = date_str,
        generated_at  = datetime.now().strftime("%Y年%m月%d日 %H:%M"),
        summary_cards = cards_html,
        indices_line  = _fig_div(idx_line),
        indices_bar   = _fig_div(idx_bar),
        topix_chart   = _fig_div(jp_chart),
        sp500_chart   = _fig_div(sp_chart),
        nasdaq_chart  = _fig_div(nq_chart),
        comm_chart    = _fig_div(cm_chart),
        fx_chart      = _fig_div(fx_chart),
        top_n         = top_n,
    )

    # ─── ファイル保存 ────────────────────────────────────────────────────────
    out = args.output or f"market_report_{end.strftime('%Y%m%d')}.html"
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)

    abs_path = os.path.abspath(out)
    print(f"\n✅ レポート生成完了: {out}")
    print(f"   ブラウザで開く: file://{abs_path}")
    print(f"   サイズ: {os.path.getsize(out) / 1024:.0f} KB\n")


if __name__ == "__main__":
    main()
