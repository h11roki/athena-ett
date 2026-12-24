# 変圧器の油温予測 PoC

電力用変圧器の油温を 1〜24 時間先まで予測し、負荷運用で取っている余裕を、同じ安全度のままどれだけ減らせるかを確かめた PoC です。データは公開ベンチマークの [ETT](https://github.com/zhouhaoyi/ETDataset) を使っています。

報告スライド: [slides/report.pdf](slides/report.pdf)（全 16 ページ）

## 結論

- **年平均で同じ 95% の安全度なら、19 時間先まで経験則より余裕を減らせる。** 12 時間先の余裕は、時刻ごとの経験則と比べて変圧器 2 で 6.41℃ → 5.45℃（−0.96℃）、変圧器 1 で 3.17℃ → 2.77℃（−0.40℃）に減る。1〜19 時間先は、2 台とも差の 95% 区間が 0 を含まない。この境目は区間の求め方で動くため、19 時間は目安とみる（[ADR 0004](docs/adr/0004-value-metrics.md)）
- **変圧器 2 の午後は注意が要る。** 安全度は年平均で揃えている。油温が高い 12〜17 時に限ると、変圧器 2 の被覆率は 6 時間先で 89.5%、12 時間先で 92.5% に下がる（経験則は 94.6% と 95.2%）。この時間帯の実測で 95% に揃え直すと（参考値）、12 時間先の差は 0.20℃ に縮み、差があるとは言えない。当面は変圧器 2 の午後だけ経験則を使うのがよい。それでも 19 時間先までは経験則だけより余裕が小さく、12 時間先は年平均で 0.68℃ 減る
- **負荷の情報の効きは小さい。** 負荷の列を全て外したモデルと比べると、変圧器 1 の MAE の改善は最も大きい 24 時間先で 0.25℃（1.95℃ → 1.70℃、うち計画負荷の分は 0.17℃）。変圧器 2 は、負荷の列を全て外した方が 19 時間先まで誤差が小さく、差の 95% 区間も 0 を含まない（12 時間先で 2.58℃ 対 2.67℃）。油温の動きの多くは、データに無い外気温や日射によると考えられる
- **確かめたのは余裕（℃）まで。** 流せる負荷への換算はしていない。変圧器 2 では負荷の情報が予測の助けになっていないため、負荷を増やしたときの油温は見積もれない恐れがある

検証は 2017-07〜2018-06 の 12 か月を対象に、毎月、その月より前のデータだけで学習し直して行いました。差の 95% 区間は、週を単位に再標本化して求めています。特徴量・補正・モデルの組み方は評価期間の結果も見て直したため、数字はやや良く出ている恐れがあります（[ADR 0003](docs/adr/0003-evaluation-design.md)）。

### 取っている余裕（℃、小さいほど良い）

実測がその値以下に収まる割合（被覆率）が 95% になるように「上側の見積もり」を作り、実測をどれだけ上回っているかの平均を比べたものです。どの手法も、年平均の被覆率は 95% 前後（94.0〜96.3%）に揃っています。

| 変圧器 | 手法 | 1h | 3h | 6h | 12h | 24h |
|---|---|---|---|---|---|---|
| 1 | 今の油温 ＋ 一定の余裕 | 1.19 | 2.17 | 3.00 | 3.81 | 3.64 |
| 1 | 今の油温 ＋ 時刻ごとの余裕（経験則） | 1.10 | 1.84 | 2.46 | 3.17 | 3.65 |
| 1 | LightGBM の 95% 分位点 | **1.05** | **1.69** | **2.23** | **2.77** | **3.37** |
| 2 | 今の油温 ＋ 一定の余裕 | 2.60 | 7.05 | 11.88 | 12.56 | **6.17** |
| 2 | 今の油温 ＋ 時刻ごとの余裕（経験則） | 1.17 | 2.92 | 4.74 | 6.41 | 6.27 |
| 2 | LightGBM の 95% 分位点 | **0.84** | **2.37** | **3.95** | **5.45** | 6.36 |

### 点予測の誤差（MAE、℃）

「負荷なし」は負荷の列を全て外したモデル、「計画負荷なし」は今と過去の負荷だけを入れたモデルです。

| 変圧器 | 手法 | 1h | 3h | 6h | 12h | 24h |
|---|---|---|---|---|---|---|
| 1 | 今の油温が続く | 0.50 | 0.91 | 1.32 | 1.74 | 1.75 |
| 1 | 前日同時刻の油温 | 1.76 | 1.76 | 1.76 | 1.75 | 1.75 |
| 1 | LightGBM（負荷なし） | **0.47** | 0.78 | 1.09 | 1.47 | 1.95 |
| 1 | LightGBM（計画負荷なし） | **0.47** | 0.78 | 1.07 | 1.45 | 1.87 |
| 1 | LightGBM（計画負荷あり） | **0.47** | **0.76** | **1.04** | **1.39** | **1.70** |
| 2 | 今の油温が続く | 0.90 | 2.51 | 4.36 | 5.99 | **3.12** |
| 2 | 前日同時刻の油温 | 3.12 | 3.12 | 3.12 | 3.12 | **3.12** |
| 2 | LightGBM（負荷なし） | **0.38** | **1.00** | **1.73** | **2.58** | 3.17 |
| 2 | LightGBM（計画負荷なし） | **0.38** | 1.02 | 1.83 | 2.74 | 3.37 |
| 2 | LightGBM（計画負荷あり） | **0.38** | 1.03 | 1.81 | 2.67 | 3.16 |

## 進め方

1. **データを整える。** 穴埋めされた日、止まったセンサーの値、1 点だけの外れを欠損にする。欠損にした油温は学習と採点の正解から外す（[ADR 0007](docs/adr/0007-unreliable-values.md)）
2. **変化量を予測する。** 今の油温からの変化量を目的変数にし、過去の油温も今との差で入れる。変圧器 1 は 2 年目に油温の水準が下がっており、水準のまま入れると前の年に引っ張られるため（[ADR 0008](docs/adr/0008-lightgbm-design.md)）
3. **何時間先かごとに予測する。** 1〜24 時間先のそれぞれに LightGBM を学習し、点予測と 95% 分位点を作る。1 つのモデルにまとめると、直近で「今の油温が続く」とみなす予測に負けたため（[ADR 0010](docs/adr/0010-model-per-horizon.md)）。予測する時刻までの負荷は、計画値として入力に使う（[ADR 0001](docs/adr/0001-forecast-horizon.md)）
4. **毎月学習し直して検証する。** 学習にはその月より前のデータだけを渡す。未来の油温を書き換えても予測が変わらないことをテストで確かめる（[ADR 0003](docs/adr/0003-evaluation-design.md)）
5. **安全度を揃えて比べる。** 評価する月より前の 60 日で補正量を決め、全ての上側の見積もりに同じ補正をかけて、年平均の被覆率を 95% 前後に揃えてから余裕の幅を比べる。評価する月の実測は使わない（[ADR 0004](docs/adr/0004-value-metrics.md)）

置いた仮定はスライドの 4 ページ、限界は 14 ページにまとめています。

## 構成

| 場所 | 内容 |
|---|---|
| `src/ett_forecast/dataset.py`、`cleaning.py` | 読み込みと検査、信頼できない値を欠損にする処理 |
| `src/ett_forecast/features.py`、`lightgbm_model.py` | 特徴量と LightGBM の予測 |
| `src/ett_forecast/baselines.py`、`calibration.py`、`quantiles.py` | 比べる相手の予測、被覆率を揃える補正、分位点の値の確認 |
| `src/ett_forecast/evaluation.py`、`report.py` | ローリング検証と、全ての手法を評価するコマンド |
| `src/ett_forecast/slide_data.py`、`slides/` | スライドに使う数字の集計と、スライドを作るスクリプト |
| `notebooks/01_eda.ipynb` | EDA（図と結果つき） |
| `docs/adr/` | 設計判断の記録。採らなかった案と理由も書いている |
| `tests/` | テスト |

## 再現の手順

[uv](https://docs.astral.sh/uv/) が必要です。Python 3.12 と依存パッケージは uv が用意します。LightGBM のために、macOS では `brew install libomp`、最小構成の Linux では `libgomp1` も必要です。

```sh
git clone https://github.com/h11roki/athena-ett.git
cd athena-ett
uv sync
```

データはリポジトリに含めていません。公開元から `data/` に置きます。

```sh
mkdir -p data
for name in ETTh1 ETTh2 ETTm1 ETTm2; do
  curl -fL -o "data/$name.csv" "https://raw.githubusercontent.com/zhouhaoyi/ETDataset/main/ETT-small/$name.csv"
done
```

評価を実行すると、上の表の数字が表示され、予測値が `results/` に保存されます。12 コアの Mac で 5 分ほどかかります。

```sh
uv run python -m ett_forecast.report --data-dir data --output-dir results
```

Notebook を実行し直す場合は、次のようにします。結果は `/tmp` に出し、リポジトリの Notebook は書き換えません。

```sh
uv run python -m ipykernel install --sys-prefix
JUPYTER_PATH=.venv/share/jupyter uv run jupyter nbconvert --to notebook --execute --output-dir /tmp notebooks/01_eda.ipynb
```

スライドも作り直す場合は、Node.js、zip、LibreOffice（`soffice` に PATH を通す）が必要です。フォントは macOS の Hiragino Sans を使っており、ほかの環境では置き換わって見た目が変わります。数字は評価の結果から読み込みます。ただし、EDA の相関（−0.12）、採らなかった特徴量の偏り（1.65℃）、モデルの組み方を比べた MAE（0.94℃、1.12℃、0.40℃）の 3 つは、出典を付けて `slide_data.py` に書いています。

```sh
uv run python -m ett_forecast.slide_data
npm install --prefix slides
npm run build --prefix slides
npm run pdf --prefix slides
```

コードの検査は次のとおりです。GitHub Actions でも同じものを実行しています。

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

## データの出典

ETT（Electricity Transformer Temperature）データセット: [zhouhaoyi/ETDataset](https://github.com/zhouhaoyi/ETDataset)（CC BY-ND 4.0）。1 時間ごとの ETTh1・ETTh2 を学習と評価に使い、15 分ごとの ETTm1・ETTm2 は外れ値の確認にだけ使いました。ほかのデータは使っていません。

> Haoyi Zhou, Shanghang Zhang, Jieqi Peng, Shuai Zhang, Jianxin Li, Hui Xiong, Wancai Zhang. "Informer: Beyond Efficient Transformer for Long Sequence Time-Series Forecasting." AAAI 2021.
