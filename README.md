# ミスト服研究：Claude による再解析（作業用）

2026-11-30 作成。2025年の屋外ミスト噴霧実験（作業服模擬装置の熱流束・温度）の再解析です。

- 報告書：`report/report.html`（Word版 `report/report.docx`、原稿 `report/report.qmd`）
  - 第I部：解析の過程（ChatGPT版の整理、データ監査、解析1〜4）
  - 第II部：論文の荒削りな下書き
- 生データは含みません。スクリプトは、このフォルダの1つ上（`2025ミスト服/`）に元データがある前提で動きます。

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
