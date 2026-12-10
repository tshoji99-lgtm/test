# minibt — 最小構成のバックテスト環境

自動売買ロジックを、実際のお金を使わずに過去データで検証するための最小限の仕組みです。

## セットアップ

```bash
cd backtest
pip install -r requirements.txt
```

## 実行

```bash
python run_backtest.py                                  # 合成データ(ネット不要)
python run_backtest.py --symbol SPY --start 2015-01-01  # Yahoo Finance の実データ
python run_backtest.py --symbol 7203.T                  # 日本株(トヨタ)
python run_backtest.py --csv data/prices.csv            # 手持ちの CSV
python run_backtest.py --symbol SPY --fast 10 --slow 50 --commission 0.0005
```

結果は画面に指標表、`output/report.png` に価格・売買点・資産推移・ドローダウンのグラフ、`output/trades.csv` に約定履歴が出力されます。比較用に Buy & Hold(最初に買って持ち続ける)も同時に計算します。

## 構成

| ファイル | 役割 |
|---|---|
| `minibt/data.py` | データ取得(CSV / Yahoo Finance / 合成データ) |
| `minibt/broker.py` | 模擬ブローカー:注文・約定・手数料・スリッページ・現金と株数の管理 |
| `minibt/strategy.py` | 戦略の基底クラスとサンプル戦略(移動平均クロス、Buy & Hold) |
| `minibt/engine.py` | バックテストのメインループ |
| `minibt/metrics.py` | 成績指標(CAGR、シャープレシオ、最大ドローダウン、勝率など) |
| `run_backtest.py` | 実行スクリプト |
| `tests/` | 動作テスト(`python -m pytest tests`) |

## 約定ルール(現実との差に注意)

- 戦略は **各日の終値が確定した後** に呼ばれ、そこで出した注文は **翌日の始値** で約定します。当日の終値を見て当日の価格で売買する「先読み」を防ぐためです。
- 成行注文のみ、現物の買いと売りのみ(空売り・信用取引なし)、株数は整数。
- 手数料は約定代金の 0.1%、スリッページは 0.05%(どちらも変更可能)。
- 板の厚み・ストップ高安・配当の受け取り・税金は考慮していません。

## 自分の戦略を作る

```python
from minibt import Strategy, run_backtest
from minibt.data import load_yahoo

class MyStrategy(Strategy):
    name = "My Strategy"
    def on_bar(self, ctx):
        closes = ctx.history("Close")   # 今日までの終値(未来は見えない)
        if len(closes) < 5:
            return
        if closes[-1] < closes[-5] * 0.95 and ctx.position == 0:   # 5日で5%下落したら買い
            ctx.order_target_percent(1.0)
        elif closes[-1] > closes[-5] * 1.05 and ctx.position > 0:  # 5日で5%上昇したら売り
            ctx.broker.submit(-ctx.position)

result = run_backtest(load_yahoo("SPY", "2015-01-01"), MyStrategy())
print(result.metrics)
```

## 結果を読むときの注意

- **合成データ** はランダムに作った価格で、シード値によって上昇相場にも下落相場にもなります。仕組みの確認用であり、戦略の良し悪しは判断できません。
- 一つの銘柄・期間で良い成績が出ても、パラメータが過去に合いすぎている(過剰最適化)可能性があります。別の期間や銘柄でも確認してください。
