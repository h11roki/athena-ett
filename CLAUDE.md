# athena-ett

ETT のオイル温度（OT）予測の PoC。コードと報告スライド（PDF）を置く。このリポジトリは Public で公開する。

## データと手元の設定

- 手元だけの設定は `CLAUDE.local.md`（コミットしない）に置く。あれば作業の前に読む
- データは `data/` に置く（ETTh1・ETTh2・ETTm1・ETTm2）。`data/` は `.gitignore` に入れてあり、コミットしない

## 開発

- Python 3.12 と uv。`uv sync` で環境を作る
- 処理は `src/ett_forecast/`、テストは `tests/`、Notebook は `notebooks/`。設計判断は `docs/adr/`
- 確認は `uv run ruff check .`、`uv run ruff format --check .`、`uv run mypy`、`uv run pytest`。CI（GitHub Actions）も同じものを回す
- 基準の予測と LightGBM の評価は `uv run python -m ett_forecast.report --data-dir data --output-dir results`（5 分ほどかかる。点予測と 95% 上側の見積もりの両方を出す。`results/` は `.gitignore` 済み）
- 報告スライドは `uv run python -m ett_forecast.slide_data`（`results/` から `slides/deck_data.json` を作る）→ `npm install --prefix slides` → `npm run build --prefix slides` → `npm run pdf --prefix slides`。グラフと本文の数字は JSON から読む（ADR 0009）
- worktree には `data/` と `CLAUDE.local.md` が無い。作ったら元のチェックアウトからコピーする（どちらも `.gitignore` 済み）
- Notebook は `../data` を読む。実行は `uv run python -m ipykernel install --sys-prefix` を一度行ってから、`JUPYTER_PATH=.venv/share/jupyter uv run jupyter nbconvert --to notebook --execute --inplace notebooks/<name>.ipynb`。ユーザー側の kernelspec が別の Python を指すため、`JUPYTER_PATH` で venv の kernel を優先させる
