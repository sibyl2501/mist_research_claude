# 卒論の図表計画（第1〜4章＋付録）

文章だけでは50ページを埋めにくいため、図表を中心にしたページを多くする（2026-11-30 ユーザーの要望）。
目安：第1〜4章で図表を合計15〜20点、ページの半分程度を図表が占めるようにする。数値は `results/csv/` の CSV と照合する。

## 新しく作る図（`thesis/scripts/make_figs.py` → `thesis/figs/`）

### 第2章（理論）
- 湿り空気線図の簡易版（気温15〜40℃、相対湿度の曲線、湿球温度が一定の線）に、実験日の外気（`results/csv/features.csv` の Ta, RH）を重ねる
- 飽和水蒸気圧の曲線
- 熱抵抗の直列回路図（容器 → R_in → センサー → 1/h → 湿球温度）
- 一次遅れ系の応答（時定数 τ = RC、`results/csv/timeseries_coef.csv` から約65〜107秒）
- 層構成の模式図（容器壁／シリコン布／センサー／ビニール／作業服素材）

### 第3章（方法）
- センサー配置の模式図（容器2基、前＝ファン側、P1〜P8）
- 実験日ごとの噴霧スケジュール（ガントチャート、`data/events_notes.csv`。5分と10分で色分けし、距離も示す）
- 実験日ごとの気温・湿度・湿球温度の表と棒グラフ（`results/csv/features.csv`）
- 写真は仮置きの枠：［写真：装置全体］［写真：ミストファン］［写真：熱画像］

### 第4章（データ処理）
- 時刻補正の図（`results/figures/B_timing.png`）と、日ごとの時刻のずれの表（`results/csv/timing_check.csv`）
- 基準区間・噴霧区間・回復区間の定義を示す模式図（`results/csv/timeseries_windows.csv` の1系列を使う）
- 外気計の選び方を示す図（噴霧中の湿度変化の比較。`results/csv/features.csv` の amb/plume 列）
- 1日抜きの交差検証の模式図

## 付録（`thesis/99_appendix.qmd`）
- `results/figures/overview/*.png`（日ごとの全体図11枚）と `results/figures/events/*.png`（噴霧回ごとの拡大図6枚）を、1図1ページで載せる
- 噴霧区間の一覧表（`data/events_notes.csv`）
