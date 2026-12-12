# analysis：ミスト服の実験データの解析

ミスト服の実験で測った熱流束・温度・温湿度のデータを解析するコードと、噴霧時刻のメモを置いています。
結果は、リポジトリの直下の [`results/csv/`](../results/csv/)（表）と [`results/figures/`](../results/figures/)（図）に書き出します。

- [`code/`](code/)：解析のコード
- [`data/`](data/)：解析に使う小さなデータ（噴霧時刻のメモ）。生データ（ロガーの CSV）はリポジトリに入れていません

## 実行のしかた

リポジトリの直下で実行します。生データのフォルダ（`250818☆/` などの日付フォルダがあるところ）は、ふつうはリポジトリの1つ上のフォルダです。別の場所に置いたときは、環境変数 `MIST_DATA` で指定します。

```bash
.venv/bin/python analysis/code/run_all.py
```

- すべての解析を正しい順に実行します（全体で40分ほど。いちばん長いのは不確かさの計算と再解析です）。
- `--list` でステップの一覧を表示します。`--from <ステップ>` でそのステップから最後まで、`--only <ステップ>` でそのステップだけを実行します。
- 気象庁のデータを取り直すときは `--fetch-jma` を、服の水の量のモデルの1日抜きの当てはめ（時間がかかる）もやり直すときは `--with-loo` を付けます。
- 1つのファイルだけを動かすときは、`.venv/bin/python analysis/code/<ファイル名>` で直接実行できます。

## 処理の流れ

上から順に実行します。矢印は「この結果を、次のファイルが読む」という関係です。

```
01_prepare_features ──→ features.csv（噴霧回 × 位置の特徴量。ほぼすべての解析の出発点）
   │
   ├─→ 02_plot_overview（探索用の図）
   ├─→ 03_wetbulb_heat_transfer ──→ mist_phase_points.csv・h_wet_by_pos.csv
   │        │
   │        └─→ 04_device_and_sensor_checks ──→ indoor_phases.csv
   │
   ├─→ 05_weather_and_0926 ──→ baseline_runs.csv・baseline_points.csv
   │        │
   │        └─→ 06_after_spray_persistence ──→ persistence.csv・drying_by_run.csv
   │                 │
   │                 └─→ 07_report_figures ──→ 図A〜H・J、fig_H_runs.csv
   │                          │
   │                          └─→ 08_clothing_water_model（服の水の量のモデル）
   │
   ├─→ 09_uncertainty_and_sensitivity（不確かさ・感度。上の結果をまとめて使う）
   └─→ 10_reanalysis（再解析。上の結果をまとめて使う）
```

## ファイルの一覧

### 共通の部品（ほかのファイルから読み込んで使う）

| ファイル | 中身 |
|---|---|
| [`settings.py`](code/settings.py) | ファイルの場所、センサーの位置（前側・後側）、実験日の分け方、9/26 の噴霧区間、図の体裁（游ゴシック）と色。**決めごとを変えるときはここを直す** |
| [`data_loading.py`](code/data_loading.py) | 生データ（GL840・GL820・温湿度計）の読み込み。ロガーの時計のずれの補正、熱流束センサーの感度定数、ファイルと実験日の対応 |
| [`psychrometrics.py`](code/psychrometrics.py) | 湿り空気の計算（飽和水蒸気圧、湿球温度、絶対湿度、エンタルピー） |
| [`spray_runs.py`](code/spray_runs.py) | 噴霧回の扱い（メモ・時刻の補正・特徴量の読み込み、噴霧回の一覧、停止後の観測区間、外気の温湿度計の選び方） |
| [`statistics_tools.py`](code/statistics_tools.py) | 当てはめと検定（重み付き最小二乗、1日抜きの交差検証、日を単位にしたブートストラップ） |

### 解析（実行する順）

ファイル名の先頭の番号が実行の順です。共通の部品は、ほかのファイルから `import` して使うので番号を付けていません（Python では、数字で始まる名前は `import` できないため）。


| ファイル | 何をするか | 主な出力（`results/`） | 卒論 |
|---|---|---|---|
| [`run_all.py`](code/run_all.py) | 下のファイルを正しい順にすべて実行する | — | — |
| [`01_prepare_features.py`](code/01_prepare_features.py) | メモの噴霧時刻を熱流束の跳ねに合わせて補正し、噴霧回 × 位置ごとの特徴量を作る | `timing_check.csv`、`features.csv` | 第4・5章 |
| [`02_plot_overview.py`](code/02_plot_overview.py) | 日ごとの全体図と、噴霧回ごとの拡大図（探索用） | `figures/overview/`、`figures/events/` | 付録A |
| [`03_wetbulb_heat_transfer.py`](code/03_wetbulb_heat_transfer.py) | 噴霧中の熱流束を q = h(Ts − Twb) で表せるか。h を求め、気温や飽差の式と比べる。送風だけの効果、9/26 での確認 | `mist_phase_points.csv`、`h_wet_*.csv`、`wetbulb_*.csv`、`holdout_0926.csv` | 第6章 |
| [`04_device_and_sensor_checks.py`](code/04_device_and_sensor_checks.py) | 室内の基準測定（ゼロ点）、装置の内側の熱収支モデル、熱流束センサーの感度定数と位置の対応 | `indoor_phases.csv`、`timeseries_*.csv`、`sensor_order_*.csv` | 第4・8章 |
| [`05_weather_and_0926.py`](code/05_weather_and_0926.py) | 気象庁の風速・日射と h の関係、日射つきの式、噴霧前の熱流束を入れた式（9/26 の外れの原因） | `jma_*.csv`、`weather_h_by_run.csv`、`solar_model_*.csv`、`baseline_*.csv` | 第6章 |
| [`06_after_spray_persistence.py`](code/06_after_spray_persistence.py) | 噴霧を止めた後の冷却の持続（残存率）、9/26 の乾き方、時刻のずれに対する頑健性 | `persistence*.csv`、`drying_*.csv`、`persistence_timing.csv` | 第7章 |
| [`07_report_figures.py`](code/07_report_figures.py) | 報告書・卒論の図A〜H、図J | `figures/A_*.png`〜`J_*.png`、`fig_H_runs.csv` | 第4〜8章 |
| [`08_clothing_water_model.py`](code/08_clothing_water_model.py) | 服に残った水の量を状態にもつ物理モデル。晴れの日で当てはめ、曇りの 9/26 を予測する | `water_*.csv`、`figures/I_water_model*.png` | （卒論には載せていない） |
| [`09_uncertainty_and_sensitivity.py`](code/09_uncertainty_and_sensitivity.py) | 不確かさのモンテカルロ計算、日ごとのまとまりを考えた検定、基準区間の感度 | `mc_*.csv`、`cluster_tests.csv`、`baseline_window_sensitivity.csv`、`figures/K_uncertainty.png` | 第4章、付録 表A.3 |
| [`10_reanalysis.py`](code/10_reanalysis.py) | 再解析：入れ子の式との比較、物理の式、マルチバース分析、瞬時の h(t) | `re_*.csv`、`figures/reanalysis/` | 付録B ほか |

### 9/26 の可視化ページ（任意）

| ファイル | 中身 |
|---|---|
| [`viz_0926/prep_0926.py`](code/viz_0926/prep_0926.py) | ページに埋め込むデータ（JSON）を作る |
| [`viz_0926/build_page.py`](code/viz_0926/build_page.py) | テンプレートにデータを埋め込んでページを組み立てる |
| [`viz_0926/page_template.html`](code/viz_0926/page_template.html) | ページのひな形 |

生データから作るページなので、出力はリポジトリの外（生データのフォルダの `viz_0926/`）に書き出します。環境変数 `MIST_VIZ_OUT` で場所を変えられます。

```bash
.venv/bin/python analysis/code/viz_0926/prep_0926.py
```

```bash
.venv/bin/python analysis/code/viz_0926/build_page.py
```

### データ

| ファイル | 中身 |
|---|---|
| [`data/events_notes.csv`](data/events_notes.csv) | 噴霧時刻のメモ。列：`date` 実験日、`run` 何回目、`mist_start`・`mist_end` 噴霧の開始・停止（メモの時刻）、`wide_start`・`wide_end` メモにある広い時間帯（送風を含む）、`distance_m` ノズルからの距離、`status`（`detected` はメモがなく熱流束の跳ねから検出した回）、`note` 備考 |

## 用語と記号

コードの変数名は、分かりやすさを優先して省略せずに書いています。ただし、**表（CSV）の列名**と**卒論の式の記号**は、卒論の本文や図のスクリプトと見比べられるように、短い記号のまま残しています。

| 記号・列名 | 意味 | 単位 |
|---|---|---|
| `q`（`q1`〜`q8`） | 熱流束。センサー面（服の内側）から外へ流れる熱。プラスは外向き | W/m² |
| `Ts`（`T1`〜`T8`） | センサー面の温度（GL840） | °C |
| `Tin`（`CH1`〜`CH8`） | 容器側の温度（GL820） | °C |
| `Ta`・`RH` | 外気の気温・相対湿度（外気として選んだ温湿度計） | °C・% |
| `Twb` | 外気の湿球温度（濡れた面が蒸発で冷えていける下限） | °C |
| `VPD` | 飽差（飽和水蒸気圧 × (1 − 相対湿度)） | kPa |
| `q0`・`T0` | 噴霧前（開始の3分前〜31秒前）の熱流束・センサー面の温度 | W/m²・°C |
| `h` | 見かけの熱伝達率。q = h (Ts − Twb) の傾き | W/(m²K) |
| `G`・`V` | 全天日射量（気象庁 大阪）・風速（気象庁 堺） | W/m²・m/s |
| `w` | 重み。1つの系列（噴霧回 × 位置）の重みの合計が1になるように付ける | — |
| `pos`（P1〜P8） | センサーの位置。前側（ファン側）＝P1・P2（容器A）、P7・P8（容器B）、後側＝P3〜P6 | — |
| 残存率 `frac_*` | 停止後の (q − q0) ÷ 停止直前の (q − q0)。服に残った水の冷却がどれだけ残っているか | — |
| 晴れの7日 | 8/01・8/18・8/22・9/06・9/19・9/22・9/27。主な解析に使う日 | — |
| 9/26 | 曇りの日。メモがないので、決めた式が当てはまるかの確認に使う | — |
| 1日抜きの交差検証 | 1日を丸ごと抜いて残りの日で係数を決め、抜いた日を予測する。まだ見ていない日を当てる力を測る | — |

## 旧ファイル（整理前）との対応

2026-12 に、整理前の31本のファイルを今の形にまとめました。番号は振り直したので、旧ファイルと今のファイルで同じ番号でも中身は違います（例：旧 `01_overview.py` は今の `02_plot_overview.py`）。結果（`results/` の CSV の中身とファイル名）は変わっていません。卒論・ノート・報告書の中に出てくる旧ファイル名は、次の表で読み替えてください。

| 旧ファイル | 今のファイル（中の関数・節） |
|---|---|
| `mistlib.py` | [`data_loading.py`](code/data_loading.py)（読み込み）、[`psychrometrics.py`](code/psychrometrics.py)（湿球温度など）、[`settings.py`](code/settings.py)（位置の名前など）、[`spray_runs.py`](code/spray_runs.py)（外気の温湿度計の選び方） |
| `reanalib.py` | [`statistics_tools.py`](code/statistics_tools.py)（当てはめと検定）、[`psychrometrics.py`](code/psychrometrics.py)（厳密な湿球温度・エンタルピー） |
| `01_overview.py`・`02_event_zoom.py` | [`02_plot_overview.py`](code/02_plot_overview.py)（1.・2.） |
| `03_features.py`・`04_timing_check.py` | [`01_prepare_features.py`](code/01_prepare_features.py)（2.・1.） |
| `05_indoor.py` | [`04_device_and_sensor_checks.py`](code/04_device_and_sensor_checks.py)（1. 室内の基準測定） |
| `06_wetbulb.py` | [`03_wetbulb_heat_transfer.py`](code/03_wetbulb_heat_transfer.py)（1. 噴霧前からの増加） |
| `07_inner_model.py` | [`04_device_and_sensor_checks.py`](code/04_device_and_sensor_checks.py)（2. 内側の熱収支モデル） |
| `08_figures.py` | [`07_report_figures.py`](code/07_report_figures.py)（図A〜G） |
| `09_h_wet.py` | [`03_wetbulb_heat_transfer.py`](code/03_wetbulb_heat_transfer.py)（2. 噴霧中の熱流束と h） |
| `10_persistence.py` | [`06_after_spray_persistence.py`](code/06_after_spray_persistence.py)（1.） |
| `11_checks.py` | [`03_wetbulb_heat_transfer.py`](code/03_wetbulb_heat_transfer.py)（3. 送風だけの区間、9/26） |
| `12_jma.py` | [`05_weather_and_0926.py`](code/05_weather_and_0926.py)（0. 気象庁のデータの取得、`fetch` を付けて実行） |
| `13_weather_h.py` | [`05_weather_and_0926.py`](code/05_weather_and_0926.py)（1.） |
| `14_solar.py` | [`05_weather_and_0926.py`](code/05_weather_and_0926.py)（2.） |
| `15_baseline_models.py` | [`05_weather_and_0926.py`](code/05_weather_and_0926.py)（3.） |
| `16_drying_0926.py` | [`06_after_spray_persistence.py`](code/06_after_spray_persistence.py)（2.） |
| `17_fig_0926.py` | [`07_report_figures.py`](code/07_report_figures.py)（図H） |
| `18_water_model.py`・`19_water_eval.py` | [`08_clothing_water_model.py`](code/08_clothing_water_model.py)（`fit`・`loo` など／`evaluate`） |
| `20_fig_0926_day.py` | [`07_report_figures.py`](code/07_report_figures.py)（図J） |
| `21_uncertainty_mc.py` | [`09_uncertainty_and_sensitivity.py`](code/09_uncertainty_and_sensitivity.py)（1.・2.） |
| `22_sensor_order_check.py` | [`04_device_and_sensor_checks.py`](code/04_device_and_sensor_checks.py)（3. センサーの対応） |
| `23_persistence_timing.py` | [`06_after_spray_persistence.py`](code/06_after_spray_persistence.py)（3.） |
| `24_re_panel.py`〜`28_re_instant_h.py` | [`10_reanalysis.py`](code/10_reanalysis.py)（1.〜5.） |
| `29_baseline_window.py` | [`09_uncertainty_and_sensitivity.py`](code/09_uncertainty_and_sensitivity.py)（3.） |
| `viz_0926/` | [`code/viz_0926/`](code/viz_0926/) |
| `data/events_notes.csv`（リポジトリの直下） | [`data/events_notes.csv`](data/events_notes.csv) |
