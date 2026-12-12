# 予備解析（ChatGPT 版、2026-11-17）

このリポジトリの本解析（`analysis/` の 01〜29）より前に、ChatGPT（Codex）と一緒に行った予備解析の記録です。
もとは別のリポジトリ `mist-workwear-research` にあったものを、2026-12-12 にコミット履歴ごとここへ取り込みました。

**今の解析と卒論には使っていません。** 卒論では「予備解析の経験式」として触れていましたが、v.4 で本文から外し、「保留した節」に移しました（`thesis/v4/hold/hold.md`）。

## 中身

| ファイル | 内容 |
|---|---|
| `reanalysis_v1/analysis.py` | 元データの読み込み、時刻の処理、噴霧前からの差、モデル M0〜M4、1日ずつ抜く交差検証、感度分析、回復曲線の比較 |
| `reanalysis_v1/diagnostics.py` | 区間別の性能、前側だけでの検証、残差の自己相関、係数のばらつき |
| `reanalysis_v1/make_paper.py` | 結果の CSV・JSON から、論文草稿の表と図のデータを作る |
| `reanalysis_v1/manuscript.tex` | 論文草稿 v1.0 の本文（LuaLaTeX） |
| `reanalysis_v1/figures.tex` | 論文草稿の図（PGFPlots） |
| `reanalysis_v1/events.csv` | 噴霧回の一覧（34回。主解析32回・推定扱い1回・区間不明1回）。`analysis.py` が読む、手で作った入力 |
| `reanalysis_v1/notes_transcription.md` | `events.csv` を作るときに使った実験メモの書き起こしと、その判断 |

## 結果の要点

屋外の6日・32回・8位置を使い、熱流束の噴霧前からの変化 Δq を、温度の低下 θ と冷却の速さ v で表しました。

> Δq = 7.00 + 35.55 θ + 60.96 v　（Δq：W/m²、θ：K、v：K/min）

温度だけの式より、1日ずつ抜く交差検証の誤差（RMSE）が約22%小さくなりました。
ただし、この式は各回の噴霧前の熱流束が分かっていることが前提です。v は前後の温度から求める中心差分なので、将来の予測にも、温度だけから熱流束の絶対値を出すことにも使えません。熱伝達率のような物理の係数を決めた式でもありません。

本解析では、この経験式に代えて、外気の湿球温度を使う $q = h(T_s - T_{wb})$ で整理しました（卒論 第6章）。

## 消したもの（コミット 8b22e5a で見られます）

- `mist_followup/`：追加の探索的な解析（時間のずれ、過去の速度、噴霧前の状態、GL820 の温度など）と、その条件をまとめた `docs/METHODS.md`。入力データの ZIP が ChatGPT 上にしかないため、手元では再実行できない。卒論でも使っていない。
  主な結果は「噴霧前の温度 T₀・熱流束 q₀ を式に加えると RMSE が 25.15 → 20.17 W/m²」。
- `mist_reanalysis/package_and_verify.py`：作成したときに元の資料と照合して ZIP にまとめるためのスクリプト（Mac の絶対パス入り）。

## 再計算するとき

入力（選んだ8日分のロガー CSV のコピー）と計算結果は、リポジトリの外の `2025ミスト服/mist_reanalysis/`（`inputs/`・`results/`）にあります。
Python 3.12 で、**pandas 2.2.3**・numpy 2.3.5・openpyxl を使います（`requirements.txt`）。
本解析の `.venv` は pandas 3 なので使えません（時刻の分解能の既定が変わり、`analysis.py` の1秒間隔のチェックで止まる）。予備解析だけの環境を作ります。

```sh
cd preliminary/reanalysis_v1
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate
python analysis.py --source ../../../mist_reanalysis/inputs   # 元データのフォルダを直接読むなら --source ../../..
python diagnostics.py
python make_paper.py
lualatex -interaction=nonstopmode -halt-on-error figures.tex
lualatex -interaction=nonstopmode -halt-on-error manuscript.tex
lualatex -interaction=nonstopmode -halt-on-error manuscript.tex
```

2026-12-12 に `inputs/` から計算し直し、`model_cv.csv`・`sensitivity.csv`・`heldout_predictions.csv` などが保存済みの結果と一致することを確かめました。
結果は `reanalysis_v1/results/` と `reanalysis_v1/tables/` に書き出します（どちらもリポジトリには入れない）。日本語フォントは Mac のヒラギノです。
