# ミスト服研究：Claude による再解析（作業用）

2026-11-30 作成。2025年の屋外ミスト噴霧実験（作業服模擬装置の熱流束・温度）の再解析です。

- 報告書：`report/report.html`（Word版 `report/report.docx`、原稿 `report/report.qmd`）
  - 第I部：解析の過程（ChatGPT版の整理、データ監査、解析1〜4）
  - 第II部：論文の荒削りな下書き
- 卒論の下書き：`thesis/`（Quarto book。Word 版は `thesis/_book/thesis_draft.docx`）
- 生データは含みません。スクリプトは、このフォルダの1つ上（`2025ミスト服/`）に元データがある前提で動きます。

## フォルダの置き方

`mistlib.py` の `ROOT` は「このリポジトリの1つ上のフォルダ」です。元データのフォルダ（`2025ミスト服/`、`250818☆/` などの日付フォルダを含む）の中に、このリポジトリを `claude_work` という名前で置いてください。出力先も `ROOT / "claude_work/out"` のように書いているので、名前は `claude_work` にそろえる必要があります。

```sh
cd 2025ミスト服
git clone https://github.com/sibyl2501/mist_research_claude.git claude_work
cd claude_work
```

## 実行順

```sh
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python pandas numpy scipy matplotlib openpyxl
.venv/bin/python 01_overview.py      # 日ごとの全体図
.venv/bin/python 02_event_zoom.py    # 噴霧回ごとの拡大図
.venv/bin/python 04_timing_check.py  # メモ時刻と熱流束の変化時刻の照合（03より先）
.venv/bin/python 03_features.py      # 噴霧回×位置の特徴量（時刻補正込み）
.venv/bin/python 05_indoor.py        # 室内測定
.venv/bin/python 06_wetbulb.py       # 湿球温度差モデル
.venv/bin/python 07_inner_model.py   # 容器側の熱収支モデル vs ChatGPT式
.venv/bin/python 09_h_wet.py          # 噴霧中の熱流束と h(Ts − Twb)
.venv/bin/python 10_persistence.py    # 停止後の持続
.venv/bin/python 11_checks.py         # 送風だけの区間、9/26での検証
.venv/bin/python 08_figures.py       # 報告書の図
cd report && quarto render report.qmd
```

注：04_timing_check.py は events_notes.csv の時刻をそのまま使うため、03 より先に実行します。

### 12 以降（2026-12-01〜12-03 に追加）

```sh
.venv/bin/python 12_jma.py              # 気象庁（大阪）の10分値・1時間値を取得（ネットに接続。結果は out/jma_*.csv）
.venv/bin/python 13_weather_h.py        # 風速・日射と回ごとの h
.venv/bin/python 14_solar.py            # 日射を加えた式（9/26 の予測）
.venv/bin/python 15_baseline_models.py  # 噴霧前の熱流束を入れた式の比較（9/26 を含む7日）
.venv/bin/python 16_drying_0926.py      # 9/26 の停止後の乾き方（10 の結果を使う）
.venv/bin/python 17_fig_0926.py         # 図H（15・16 の結果から）
.venv/bin/python 18_water_model.py fit  # 服の水の量のモデル：晴れの6日で当てはめ（数分）
.venv/bin/python 18_water_model.py loo  # 同、1日抜き（並列。時間がかかる）
.venv/bin/python 18_water_model.py fit_sep && .venv/bin/python 18_water_model.py loo_sep  # 9月の4日だけで決める版
.venv/bin/python 19_water_eval.py       # 水のモデルの評価（6日版。9月4日版は 19_water_eval.py sep）
.venv/bin/python 20_fig_0926_day.py     # 図J（9/26 の一日の流れ）
.venv/bin/python 21_uncertainty_mc.py   # 不確かさのモンテカルロ計算と、日ごとのまとまりを考えた検定（元データも読む）
.venv/bin/python 22_sensor_order_check.py  # 熱流束センサーの感度定数の並びの確認（05 の室内の結果を使う）
.venv/bin/python 23_persistence_timing.py  # 停止後の残存率の、噴霧の時刻のずれに対する確かさ（10・15・16 の結果と元データを使う。1分半ほど）
```

12〜23 は、01〜11 の出力（`out/features.csv`、`out/mist_phase_points.csv`、`out/indoor_phases.csv`、`out/persistence.csv` など）を使います。
まとめのメモは `report/` にあります（`0926_baseline_note.md`、`uncertainty_note.md`）。

## 卒論の下書きを作る

Quarto（1.5 以降）が必要です。図と表を作ってから render します。

```sh
.venv/bin/python thesis/make_figs.py          # 第1〜4章の図と表（thesis/figs、thesis/tables）
.venv/bin/python thesis/make_figs_results.py  # 第5〜7章の追加の図
.venv/bin/python thesis/check_numbers.py      # 本文の数値と out/ の CSV の照合（「問題 0 件」になること）
cd thesis && quarto render --to docx          # Word 版：thesis/_book/thesis_draft.docx
quarto render                                 # HTML 版も（thesis/_book/）
quarto render --profile pdf --to typst        # PDF 版（Typst）
```

本文は、リポジトリ直下の `fig/` の図も `../fig/xxx.png` で参照します（HTML と PDF の出力では `copy_figs.py`・`prepare_pdf_figs.py` がコピーします）。
