# athena-ett

Athena Technologies の ML エンジニア選考課題。ETT のオイル温度（OT）予測の PoC を作り、コードと報告スライド（PDF）を提出する。このリポジトリは Public で公開する。

## 課題資料

- 課題の資料は `~/private/Athena/assignment-main/README.pdf`。作業の前に全ページを読む。新しいセッションでも読み直す
- 読むときは `pdftotext -layout <path> -` でテキストにする。画像として読み込まない
- README.pdf は第三者への開示が禁止されている。リポジトリに入れない（`.gitignore` 済み）。引用もしない
- データは `data/` にある（ETTh1・ETTh2・ETTm1・ETTm2）。元は `~/private/Athena/assignment-main/data/`。`data/` は `.gitignore` に入れてあり、コミットしない

## 開発

- Python 3.12 と uv。`uv sync` で環境を作る
- 処理は `src/ett_forecast/`、テストは `tests/`、Notebook は `notebooks/`。設計判断は `docs/adr/`
- 確認は `uv run ruff check .`、`uv run ruff format --check .`、`uv run mypy`、`uv run pytest`。CI（GitHub Actions）も同じものを回す
- 基準の予測と LightGBM の評価は `uv run python -m ett_forecast.report --data-dir data --output-dir results`（5 分ほどかかる。点予測と 95% 上側の見積もりの両方を出す。`results/` は `.gitignore` 済み）
- 報告スライドは `uv run python -m ett_forecast.slide_data`（`results/` から `slides/deck_data.json` を作る）→ `npm install --prefix slides` → `npm run build --prefix slides` → `npm run pdf --prefix slides`。グラフと本文の数字は JSON から読む（ADR 0009）
- worktree には `data/` が無い。作ったら元のチェックアウトの `data/` をコピーする（`.gitignore` 済み）
- Notebook は `../data` を読む。実行は `uv run python -m ipykernel install --sys-prefix` を一度行ってから、`JUPYTER_PATH=.venv/share/jupyter uv run jupyter nbconvert --to notebook --execute --inplace notebooks/<name>.ipynb`。ユーザー側の kernelspec が別の Python を指すため、`JUPYTER_PATH` で venv の kernel を優先させる

## 要件のコメント

課題の資料の決まり。`~/private/myprojects/CLAUDE.md` の「コメントは書かない」より、こちらを優先する。

- 利用者の指示に基づいてコードを追加・変更したら、変更した箇所に、その指示を原文のまま「要件」として書く。要約・翻訳・言い換えをしない。誤字も直さない
- 対象は、利用者がチャットでコードの追加・変更を直接指示したときだけ。AskUserQuestion の選択肢から選んでもらった判断（バージョン、道具、データの選択など）には書かない。判断の理由は ADR とコミットメッセージに書く
- 1 つの指示で複数の箇所を変えたら、各箇所に同じ指示を書く
- 関数・クラスは、docstring の末尾に `要件:` の段落を設けて書く
- 関数・クラスの外のコードと Jupyter Notebook のセルでは、変更した箇所の直前に `# 要件: ` で始まるコメントで書く。複数行なら 2 行目以降を `#   ` で字下げする
- 指示にパスワード・API キー・アクセストークンが入っていたら `[REDACTED]` に置き換える

## 提出

- 提出物は、実装したプログラムと、クライアント向けの PoC 報告スライド（PDF、メッセージ＆ボディ構成）
- Public リポジトリの URL を担当者に連絡する。期限は「1 週間程度」。12/15 を提出の目標にする
- 課題の内容に関する質問は受け付けられない。分からない所は仮定を置き、その仮定を報告に書く
- 追加データを使うなら出典を書く
