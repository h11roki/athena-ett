# 0009. 報告スライドは pptxgenjs で .pptx を作り、PDF に変換する

- 状態: 採用
- 日付: 2026-12-12

## 背景

提出物の 1 つは、クライアント向けの PoC 報告スライド（PDF、メッセージ & ボディ構成）である。数字はローリング検証の結果から取り、結果を直したらスライドも作り直せる必要がある。最初は Marp（Markdown → PDF）を選んだが、高橋さんから Anthropic の pptx スキルを使うよう指示があった。

## 決定

- pptx スキルのやり方に沿い、`slides/build_deck.js`（pptxgenjs）で `slides/report.pptx` を作り、LibreOffice で `slides/report.pdf` に変換する
- スライドの数字は `ett_forecast.slide_data` が評価結果から `slides/deck_data.json` にまとめ、スクリプトはそこから読む。本文の数字も JSON から組み立て、手で書き写さない
- グラフは画像ではなく PowerPoint のグラフの部品で作る。数字を差し替えればそのまま直せる
- 各スライドは上にメッセージ（言い切りの 1〜2 文）、下にボディ（グラフ・表・図）を置く。見出しの下の線や縁取りの帯は使わない
- 色は油を思わせる深い青緑を基調に、熱を思わせる銅色をアクセントにする。日本語のフォントは Hiragino Sans
- 色は 16 進で直接指定し、スキルの `apply_theme.js` は使わない。リポジトリの外のファイルに頼らずに作り直せるようにするため

## 検討した案

| 案 | 採らなかった理由 |
|---|---|
| Marp（Markdown → PDF） | 高橋さんの指示で pptx スキルに切り替えた。グラフが画像になり、PowerPoint で数字を直せない |
| Claude の Slides で作り PDF を書き出す | スライドの元がリポジトリに残らず、作り直せない |

## 影響

- PDF の見た目は LibreOffice と Hiragino Sans に依存する。別の環境で作り直すとフォントが置き換わることがある
- `slides/node_modules` は `.gitignore` に入れ、`npm install --prefix slides` で入れ直す
