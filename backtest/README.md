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
python run_backtest.py --symbol 7203.T --lot 100        # 日本株(トヨタ、100株単位)
python run_backtest.py --csv data/prices.csv            # 手持ちの CSV
python run_backtest.py --symbol SPY --fast 10 --slow 50 --commission 0.0005
python run_backtest.py --symbol SPY --rate-symbol ^IRX            # 現金に米国3か月国債の金利をつける
python run_backtest.py --symbol 7203.T --lot 100 --rate 0.002     # 現金に固定の年利 0.2% をつける
```

結果は画面に指標表、`output/report.png` に価格・売買点・資産推移・ドローダウンのグラフ、`output/trades.csv` に約定履歴が出力されます。比較用に Buy & Hold(最初に買って持ち続ける)も同時に計算します。

## 構成

| ファイル | 役割 |
|---|---|
| `minibt/data.py` | データ取得(CSV / Yahoo Finance / 合成データ) |
| `minibt/broker.py` | 模擬ブローカー:注文・約定・手数料・スリッページ・現金と株数の管理 |
| `minibt/strategy.py` | 戦略の基底クラスとサンプル戦略(移動平均クロス、RSI逆張り、モメンタム、Buy & Hold) |
| `minibt/engine.py` | バックテストのメインループ |
| `minibt/portfolio.py` | 複数銘柄のバックテスト(乗り換えモメンタム、均等配分、単独保有) |
| `minibt/metrics.py` | 成績指標(CAGR、シャープレシオ、最大ドローダウン、勝率など) |
| `run_backtest.py` | 実行スクリプト |
| `optimize.py` | 過剰最適化の確認(期間分割・ウォークフォワード) |
| `compare_universes.py` | 乗り換えモメンタムを、対象資産の組み合わせを変えて一括比較 |
| `regimes.py` | 上昇・レンジ・下落の局面ごとに戦略を比較(実データと合成データ) |
| `core_satellite.py` | 「普段は持ち続ける」+「下げたら買い増す」の組み合わせを局面・コア比率・売買コスト別に比較 |
| `tests/` | 動作テスト(`python -m pytest tests`) |

## 約定ルール(現実との差に注意)

- 戦略は **各日の終値が確定した後** に呼ばれ、そこで出した注文は **翌日の始値** で約定します。当日の終値を見て当日の価格で売買する「先読み」を防ぐためです。
- 成行注文のみ、現物の買いと売りのみ(空売り・信用取引なし)。株数は `--lot` で指定した売買単位の倍数(既定は1株、日本株は100株)。
- 手数料は約定代金の 0.1%、スリッページは 0.05%(どちらも変更可能)。
- 保有していない間の現金には金利をつけられます(既定は0%)。`--rate 0.04` で固定の年利、`--rate-symbol ^IRX` で米国3か月国債の日々の実績利回りを使います。前日の金利 × 暦日数 ÷ 365 を毎日加算し、マイナス金利は0として扱います。
- シャープレシオは、現金の金利を差し引いた超過リターンで計算します。金利が0のときは単純なシャープレシオと同じです。
- 板の厚み・ストップ高安・配当の受け取り・税金は考慮していません。

## 実データについて

- Yahoo Finance の **分割・配当を反映した調整済み価格** を使います。配当を再投資した場合に近いリターンになります。
- 読み込んだデータは自動で検査します。価格が0以下、高値が安値を下回る、日付が重複している、といった異常があればエラーで止めます。
- Yahoo の配当調整が壊れている銘柄があります(例:1321.T は調整後の価格がマイナスになる)。その場合は分割だけを反映した価格に切り替え、警告を出します。このときリターンに配当分は含まれません。
- 過去の価格は分割を反映して小さくなっているため、`--lot 100` で計算した「100株」は、当時の実際の売買単位の金額とは一致しない場合があります。
- 終了日(`--end`)を指定した取得は `data/cache/` に保存し、2回目以降はそれを使います。
- 短時間に何度も取得すると、Yahoo 側の回数制限(HTTP 429)にかかることがあります。

## 過剰最適化の確認(`optimize.py`)

過去データにだけ合ったパラメータを選んでいないかを確かめます。

```bash
python optimize.py --symbol SPY                          # 移動平均クロス
python optimize.py --symbol SPY --strategy rsi           # 逆張り
python optimize.py --symbol SPY --strategy momentum      # モメンタム
python optimize.py --symbol 7203.T --lot 100 --split 2021-01-01 --train-years 3
python optimize.py --symbol QQQ --metric cagr --grid1 5,10,20 --grid2 50,100,200
python optimize.py --symbol SPY --strategy rsi --rate-symbol ^IRX   # 現金に金利をつけて比較
python optimize.py --strategy rotation --rate-symbol ^IRX            # 複数銘柄の乗り換え(既定は SPY,EWJ,IEF,GLD)
python optimize.py --strategy rotation --universe SPY,EFA,TLT,GLD,VNQ --start 2005-01-01 --split 2015-01-01 --rate-symbol ^IRX
```

| `--strategy` | 内容 | 縦軸 (`--grid1`) | 横軸 (`--grid2`) |
|---|---|---|---|
| `sma`(既定) | 短期移動平均が長期を上回れば保有 | fast(短期日数) | slow(長期日数) |
| `rsi` | 逆張り。RSI が entry 未満(売られすぎ)で買い、50 を超えたら売り | period(RSIの日数) | entry(買いの基準) |
| `momentum` | 過去 lookback 日のリターンが threshold を超えていれば保有 | lookback(日数) | threshold(例 0.05 = +5%) |
| `rotation` | 複数銘柄(`--universe`)。月末に過去 lookback 日のリターン上位 top_n 銘柄へ均等に乗り換え。現金の利回りに負けている銘柄は買わず現金で持つ | lookback(日数) | top_n(保有銘柄数) |

`rotation` の比較対象は、全銘柄の均等配分(毎月末に比率を戻す)と、`--universe` の先頭銘柄の単独保有の2つです。均等配分に勝てない場合、成績の良さは乗り換えではなく分散投資によるものです。
全銘柄にデータがある日だけを使うので、銘柄の上場日や祝日の違いに注意してください(異なる国の市場の銘柄を混ぜる場合など)。

1. **期間分割**: 学習期間(既定は2019年末まで)で成績が最良のパラメータを選び、見ていない検証期間(2020年以降)で何位になるかを見ます。学習期間と検証期間の成績の順位相関も出します。
2. **ウォークフォワード**: 「直前5年で最適化して翌1年で運用」を1年ずつずらして繰り返し、その時点で知り得た情報だけで運用した場合の通算成績を出します。実運用に最も近い評価です。

`output/optimize_<銘柄>_<戦略>/overfit_report.png` に、学習期間と検証期間の成績のヒートマップ(黒枠が学習期間で最良の設定)と、ウォークフォワードの資産推移が出ます。

読み方の目安:
- 学習期間で最良の設定が、検証期間でも上位に残るか。
- 最良の設定の周り(ヒートマップの隣のマス)も成績が良いか。1マスだけ突出しているなら偶然の可能性が高いです。
- 順位相関が低い、またはマイナスの場合は、「過去に良かった設定を選ぶ」こと自体に意味がありません。
- ウォークフォワードの通算成績が、比較対象(持ち続けるだけ)に勝っているか。
- たくさんの戦略・銘柄を試すと、偶然勝つものが一定の割合で出てきます。1つだけ勝った場合は、年ごとの内訳(`walk_forward.csv`)を見て、特定の年だけで勝っていないか確認してください。

## 対象資産の組み合わせの比較(`compare_universes.py`)

乗り換えモメンタムの成績が、対象資産の選び方に左右されていないかを確かめます。

```bash
python compare_universes.py                                            # 既定の5通り
python compare_universes.py --universe "Mine=SPY,EFA,TLT" --universe "Base=SPY,EWJ,IEF,GLD"
```

組み合わせごとに、ウォークフォワード・設定固定(6か月・上位2、12か月・上位1)・均等配分・先頭銘柄の単独保有を、評価期間(既定は2010年〜)と2008年の金融危機(2007年10月〜2009年3月)で比較します。結果は画面の表、`output/universes/summary.csv`、`output/universes/universes.png` に出ます。

## 相場の局面ごとの比較(`regimes.py`)

上昇・レンジ・下落の局面で、戦略の成績がどう変わるかを調べます。パラメータはよく使われる値に固定しています。

```bash
python regimes.py                                  # 売買コスト 片道0.15%(既定)
python regimes.py --commission 0 --slippage 0      # コストなし
```

- 実データ:米国の上昇(2010〜2025)、米国のレンジ(2000〜2012)、日本の下落(1990〜2003)、日本のレンジ(2003〜2012)、中国の下落後の低迷(2007〜2025)
- 合成データ:上昇・横ばい・下落の傾向を持たせたランダムな値動き(既定は各100本)。過去の値動きに規則性がない世界なので、ここで勝てる売買ルールは原理的にありません。実データとの差が、実際の相場にある規則性の手がかりになります。
- 「タイミング効果」は、戦略の年率から「同じ平均保有比率で、売買のタイミングを取らずに持ち続けた場合」(ConstantMix)の年率を引いたものです。下落相場で損が小さいのが、単に保有が少ないせいか、売買の判断が良かったせいかを分けます。
- 日経平均・上海総合は指数なので配当を含まず、現金の金利は0%としています。

## 持ち続ける + 逆張りの組み合わせ(`core_satellite.py`)

資産のうちコア比率の分は常に株で持ち、RSI(2) が売られすぎを示したら残りの現金も使って買い増し、戻ったらコア比率まで売り戻します(`CoreReversion` 戦略)。コア比率 100% は持ち続けるだけ、0% は逆張りだけです。

```bash
python core_satellite.py
python core_satellite.py --cores 1,0.9,0.8,0.7 --costs 0,0.0002
```

局面別(`regimes.py` と同じ5期間)とコスト別に「持ち続けるだけ」との年率の差を出します。さらに、局面を選ばずに取れる限りの全期間(米国1994〜、日本1990〜、中国2000〜)を通した成績と、同じ平均保有比率で株を持つだけの場合も比べます。局面別の5期間は筆者が選んだもので、レンジ・下落の期間が多く逆張りに有利な偏りがあるため、全期間の結果と合わせて判断してください。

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
