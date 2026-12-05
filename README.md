# ミストで濡れた作業服の冷却効果の測定：卒業研究の解析

ミストファンで作業服が濡れると、体からの放熱はどれだけ増えるのか。
2025年の夏に屋外で行ったミスト噴霧実験のデータを解析し、卒業論文にまとめるためのリポジトリです。

- **卒論題目**：作業服素材を通したミストの熱ストレスに対する冷却効果の測定
  （Measurement of the Cooling Effect of Mist on Heat Stress Through Work Clothing Fabrics）
- **今の版**：卒業論文（仮）v.2（2026-12-04）。このリポジトリの CSV と図は、この版の数値と同じです。
- **含まないもの**：生データ（ロガーの CSV）、実験写真、卒論の Word・PDF 版。生データは別のフォルダに置き、スクリプトから読みます（[再現の手順](#再現の手順)）。

## 目次

1. [研究の概要](#研究の概要)
2. [フォルダ構成](#フォルダ構成)
3. [論文の章と、スクリプト・図・CSV の対応](#論文の章とスクリプト図csv-の対応)
4. [解析スクリプトの一覧](#解析スクリプトの一覧)
5. [再現の手順](#再現の手順)
6. [解析の前提（データの扱い）](#解析の前提データの扱い)
7. [文書について](#文書について)
8. [経緯](#経緯)

## 研究の概要

### 問い

伝熱の基本の式は $Q = h(T_1 - T_2)$ の形をしています。乾いた服なら $T_2$ に気温を使えばよいのですが、**ミストで濡れた服では $T_2$ に何を使えばよいのか**は自明ではありません。
本研究では、次の4点をデータで確かめました。

1. 服に付いたミストが、体側の熱流束をどれだけ増やすか（噴霧中の増え方と、停止後の戻り方）
2. 熱流束の増え方を、外気のどの量（気温・湿度・湿球温度など）で表せるか
3. 噴霧を止めた後に、冷却がどれだけ続くか（素材による違い）
4. 測定装置そのものの応答が、測定値にどう現れるか

### 実験

- **装置**：37 ℃ 近傍の温水を循環させた容器2基（A・B）に、シリコン布、熱流束・温度センサー（M55A）、作業服素材を重ねた人体模擬装置。素材は **A＝ポリエステル、B＝綿**。各容器の前面（ファン側）と背面に2点ずつ、計8位置で測りました。
- **噴霧**：ミストファン（CLJ-300）で5分または10分噴霧し、服の内側の熱流束と温度を1秒間隔で記録しました（データロガー GL840・GL820、温湿度計は10秒間隔）。
- **データ**：主解析は屋外の **7日・33回・8位置**。ほかに、式を決めるのに使わない検証日（曇りの 9/26）と、室内でミストを使わない基準測定（2日）があります。

| 日付 | 区分 | 噴霧回数 | 外気の湿球温度 [℃] | 使い方 |
|---|---|---:|---|---|
| 7/21 | 屋外（メモなし） | 2 | — | 湿球温度の確認だけ（装置の構成が違った可能性があるため、熱流束の解析には入れない） |
| 8/1 | 屋外（メモなし） | 1 | 27.2 | 主解析（熱流束の跳ねから検出した1回） |
| 8/18 | 屋外 | 4 | 25.9〜26.7 | 主解析 |
| 8/22 | 屋外 | 5 | 26.4〜26.9 | 主解析 |
| 9/6 | 屋外 | 4 | 22.4〜22.9 | 主解析 |
| 9/19 | 屋外 | 7 | 21.3〜22.2 | 主解析 |
| 9/22 | 屋外 | 8 | 15.8〜16.4 | 主解析 |
| 9/26 | 屋外（メモなし・曇り） | 6 | 24.3〜24.6 | 検証日（式を決めるのには使わない） |
| 9/27 | 屋外 | 4 | 18.8〜19.6 | 主解析 |
| 10/24・10/28 | 室内（ミストなし） | — | — | 装置の熱特性を求める基準測定 |

噴霧回の一覧は [`data/events_notes.csv`](data/events_notes.csv)、日ごとの全体図は [`results/figures/overview/`](results/figures/overview/) にあります。

![9/19 第4回（10分噴霧）の記録。噴霧が始まると前側の熱流束がすぐに増え、温度は数分かけて下がる](results/figures/A_example_event.png)

*噴霧への応答の例（9/19 第4回）。上：熱流束、中：センサー面の温度、下：濡れた熱電対・温湿度計の気温と、外気の湿球温度。*

### 主な結果（卒業論文（仮）v.2 より）

1. **噴霧で熱流束は大きく増えた。** よく当たる前側では、噴霧中の熱流束が噴霧前より中央値で約93 W/m² 増え、後側（約20 W/m²）の約5倍でした。熱流束は数十秒で増え、温度は数分遅れて下がりました。
2. **ミストで冷えるのは、外気の湿球温度まで。** ミストを浴びた空気は、気温が6 K 以上下がっても外気と同じ湿球温度を保ち（差は平均0.3 K）、十分に濡れた熱電対は湿球温度付近まで下がりました。
3. **噴霧中の熱流束は、気温ではなく湿球温度との差で表せた。** $q = h(T_s - T_{wb})$ とすると、前側で $h ≈ 13$ W/(m²K)。湿球温度が約16〜27 ℃ と異なる7日間で、日ごとの $h$ は10.8〜13.6 W/(m²K) に収まりました。服の内側が気温より冷たくても熱は外へ流れており、気温との差では説明できません。誤差を乱数で振った計算（5,000回）でも、この判断は変わりませんでした。
4. **噴霧を止めた後も冷却は続いた。** 停止後10分間の追加の放熱は、噴霧中の追加の放熱の約半分でした。8/18・8/22 では、ポリエステル（A）の冷却は1〜2分で終わり、綿（B）は5分以上続きました。
5. **曇りの 9/26 は式から外れた。** 1回目の噴霧は日射を加えた式と合いましたが、2回目以降は噴霧前の熱流束が回を追って上がりました。服に残った水が乾ききらずに積み上がったためと考えられます。
6. **測定値に含まれる装置の性質を分けて評価できた。** 容器側の熱抵抗は約0.02〜0.05 m²K/W、熱容量は約1,900〜4,500 J/(m²K)、時定数は65〜110秒でした。

**結論**：ミストで濡れた服の冷却効果は、気温ではなく外気の湿球温度で評価するべきである。

![噴霧中の熱流束と、湿球温度との差（左）・気温との差（右）。左は右上がりだが、右には関係が見えない](results/figures/F_hwet.png)

*噴霧中の熱流束（前側4位置×33回）。左：センサー温度と外気の湿球温度の差。右：センサー温度と気温の差。*

## フォルダ構成

```
.
├── README.md
├── requirements.txt        Python のパッケージ
├── data/
│   └── events_notes.csv    噴霧回の一覧（実験メモの時刻・距離など。手で作った入力）
├── analysis/               解析スクリプト（番号順に実行する）
│   ├── mistlib.py          共通の読み込み関数（ロガーの時計の補正、湿球温度の計算など）
│   ├── 01_overview.py 〜 23_persistence_timing.py
│   └── viz_0926/           9/26 を見るための可視化ページ（補助）
├── results/
│   ├── csv/                解析結果の表（スクリプトが書き出す）
│   └── figures/            解析の図（overview/：日ごとの全体図、events/：噴霧回ごとの拡大図）
├── thesis/                 卒論の下書き（Quarto）
│   ├── *.qmd               本文（章ごと）
│   ├── figs/  tables/      卒論用に作った図と表
│   ├── scripts/            図表を作るスクリプト、本文の数値の照合、render の前後処理
│   ├── notes/              章立て案、図表計画
│   └── _quarto.yml ほか    Quarto の設定、文献（references.bib）、Word のひな形
└── report/                 解析の過程ノートと、まとめのメモ
```

## 論文の章と、スクリプト・図・CSV の対応

章立ては卒業論文（仮）v.2 のものです。図は `results/figures/`（`R/`）と `thesis/figs/`（`T/`）、表は `thesis/tables/` にあります。

| 章 | 内容 | スクリプト（`analysis/`） | 図・表 | 主な CSV（`results/csv/`） |
|---|---|---|---|---|
| 第2章 理論 | 熱流束と熱抵抗、湿り空気、濡れた面の蒸発冷却 | `thesis/scripts/make_figs.py` | T/`fig2_*`、`tab2_psychro` | — |
| 第3章 実験計画 | 装置、センサーの配置、実験日、気象条件 | `thesis/scripts/make_figs.py` | T/`fig3_*`、`tab3_*` | `features.csv` |
| 第4章 データの処理 | ロガーの時計の照合、噴霧区間、外気計の選び方、不確かさ | `04` `03` `21` `22` | R/`B_timing`、R/`K_uncertainty`、T/`fig4_*`、`tab4_timing` | `timing_check` `features` `mc_summary` `cluster_tests` `sensor_order_*` |
| 第5章 結果1 | 噴霧への応答、位置と噴霧時間による違い、湿球温度 | `03` `08` | R/`A_example_event`、R/`C_wetbulb_check`、T/`fig5_position` | `features` |
| 第6章 結果2 | 噴霧中の熱流束と湿球温度差（$h$）、風と日射、9/26 での確認 | `06` `09` `11` `12`〜`19` | R/`wetbulb_scatter`、R/`F_hwet`、R/`H_0926_explained`、T/`fig6_*` | `wetbulb_cv` `h_wet_*` `mist_phase_points` `weather_h_by_run` `solar_model_*` `holdout_0926` `baseline_model_*` `water_*` |
| 第7章 結果3 | 停止後の冷却の持続、A と B（素材）の違い、時刻のずれへの頑健性 | `10` `16` `23` | R/`G_persistence`、T/`fig7_ab` | `persistence*` `drying_*` `persistence_timing` |
| 第8章 結果4 | 室内の基準測定、センサーのばらつき、装置の熱特性 | `05` `07` `22` | R/`D_indoor`、R/`E_inner_model` | `indoor_phases` `timeseries_*` `sensor_order_*` |
| 第9章 考察 | 冷却の上限、$T_2$ に何を使うか、運転への示唆 | `thesis/scripts/make_figs_results.py` | T/`fig9_map` | — |
| 付録A | 全測定日の時系列と噴霧区間の一覧 | `01` `02` | R/`overview/`、R/`events/`、`tabA_events` | `data/events_notes.csv` |

## 解析スクリプトの一覧

番号は作った順で、ほぼ実行する順です（`04` は `03` より先、`08` は `11` の後に実行します）。12 以降は 01〜11 の出力を使います。

**前処理と特徴量**

| スクリプト | 内容 | 主な出力 |
|---|---|---|
| `04_timing_check.py` | メモの噴霧時刻と、熱流束が跳ねた時刻のずれを調べる（03 より先に実行） | `timing_check.csv` |
| `03_features.py` | 噴霧回×位置ごとの特徴量（時刻の補正、外気計の自動選択、湿球温度を含む） | `features.csv` |
| `01_overview.py` | 日ごとの全体図（探索用・付録） | `figures/overview/` |
| `02_event_zoom.py` | 噴霧回ごとの拡大図（探索用・付録） | `figures/events/` |

**主解析**

| スクリプト | 内容 | 主な出力 |
|---|---|---|
| `05_indoor.py` | 室内の基準測定（10/24・10/28）：ゼロ点と段差 | `indoor_phases.csv`、`indoor.png` |
| `06_wetbulb.py` | 噴霧前からの増加 Δq と外気条件（気温・湿度・飽差・湿球温度）の比較 | `wetbulb_cv.csv`、`wetbulb_k.csv` |
| `07_inner_model.py` | 容器側の熱収支モデルと、予備解析の経験式の比較 | `timeseries_*.csv` |
| `09_h_wet.py` | 噴霧中の熱流束を $q = h(T_s - T_{wb})$ で表せるか | `h_wet_*.csv`、`mist_phase_points.csv` |
| `10_persistence.py` | 停止後の冷却の持続（残存率） | `persistence*.csv` |
| `11_checks.py` | 送風だけの区間の確認、9/26 での検証 | `fan_only_check.csv`、`holdout_0926.csv` |
| `08_figures.py` | 図 A〜G（報告書・卒論用） | `A_example_event.png` 〜 `G_persistence.png` |

**気象と 9/26 の検証**

| スクリプト | 内容 | 主な出力 |
|---|---|---|
| `12_jma.py` | 気象庁（大阪）の10分値・1時間値を取得する（ネット接続が必要） | `jma_10min.csv`、`jma_hourly.csv` |
| `13_weather_h.py` | 風速・日射と、回ごとの $h$ の関係 | `weather_h_by_run.csv` |
| `14_solar.py` | 日射を加えた式（9/26 の予測） | `solar_model_*.csv` |
| `15_baseline_models.py` | 噴霧前の熱流束を入れた式の比較（9/26 を含む） | `baseline_*.csv` |
| `16_drying_0926.py` | 9/26 の停止後の乾き方 | `drying_*.csv` |
| `17_fig_0926.py` | 図H：9/26 の外れの内訳 | `H_0926_explained.png`、`fig_H_runs.csv` |
| `18_water_model.py` | 服の水の量を状態にもつ物理モデルの当てはめ（数分〜。`loo` は時間がかかる） | `water_params_*.csv` |
| `19_water_eval.py` | 水の量のモデルの評価と、もしもの計算 | `water_eval_*.csv`、`I_water_model*.png` |
| `20_fig_0926_day.py` | 図J：9/26 の一日の流れ | `J_0926_day.png` |

**不確かさと頑健性**

| スクリプト | 内容 | 主な出力 |
|---|---|---|
| `21_uncertainty_mc.py` | 不確かさのモンテカルロ計算と、日ごとのまとまりを考えた検定 | `mc_*.csv`、`cluster_tests.csv`、`K_uncertainty.png` |
| `22_sensor_order_check.py` | 熱流束センサーの感度定数と位置の対応の確認（05 の結果を使う） | `sensor_order_*.csv` |
| `23_persistence_timing.py` | 停止後の残存率の、噴霧の時刻のずれに対する頑健性（10・15・16 の結果を使う） | `persistence_timing.csv` |

## 再現の手順

### 1. 準備

Python 3.12 と [uv](https://docs.astral.sh/uv/) を使います。卒論の下書きを作るときは [Quarto](https://quarto.org/)（1.5 以降）も必要です。
図の日本語フォントは Mac のヒラギノ（Hiragino Sans）を使います。

```sh
git clone https://github.com/sibyl2501/mist_research_claude.git
cd mist_research_claude
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
```

### 2. 元データの場所を指定する

生データはリポジトリに入れていません。元データのフォルダは次の形です。

```
2025ミスト服/                                元データのフォルダ
├── 250721☆/ 250801☆/ 250818☆/ 250822☆/      屋外の各日（GL840・GL820・温湿度計の CSV）
├── 250906☆/ 250919☆/ 250922☆/ 250927☆/
├── temp250926/                              9/26 の温湿度計
└── どれかがミストを使わずに室内でやったやつ/    9/22・9/26 の GL840 の原本と、室内測定（10/24・10/28）
```

スクリプトは、環境変数 `MIST_DATA` のフォルダから元データを読みます。
指定しなければ、**リポジトリの1つ上のフォルダ**を元データのフォルダとみなします（元データのフォルダの中にリポジトリを置けば、指定は要りません）。
リポジトリのフォルダ名は何でもかまいません。

```sh
export MIST_DATA="$HOME/Desktop/2025ミスト服"   # 元データのフォルダの外に置いた場合
```

元データのファイル名と実験日の対応は [`analysis/mistlib.py`](analysis/mistlib.py) の `GL840`・`GL820`・`ENV_DIR` にあります。

### 3. 解析を実行する

リポジトリの直下で、次の順に実行します。結果は `results/csv/` と `results/figures/` に上書きされます。

```sh
# 前処理と主解析（1〜2分）
for s in 04_timing_check 03_features 01_overview 02_event_zoom 05_indoor 06_wetbulb \
         07_inner_model 09_h_wet 10_persistence 11_checks 08_figures; do
  .venv/bin/python analysis/$s.py || break
done

# 気象と 9/26 の検証
.venv/bin/python analysis/12_jma.py              # 気象庁のデータを取り直すときだけ（結果は results/csv/jma_*.csv に保存済み）
for s in 13_weather_h 14_solar 15_baseline_models 16_drying_0926 17_fig_0926; do
  .venv/bin/python analysis/$s.py || break
done
.venv/bin/python analysis/18_water_model.py fit  # 晴れの6日で当てはめ（数分）
.venv/bin/python analysis/18_water_model.py loo  # 同、1日抜き（並列。時間がかかる）
.venv/bin/python analysis/18_water_model.py fit_sep && .venv/bin/python analysis/18_water_model.py loo_sep  # 9月の4日だけで決める版
.venv/bin/python analysis/19_water_eval.py       # 6日版（9月4日版は 19_water_eval.py sep）
.venv/bin/python analysis/20_fig_0926_day.py

# 不確かさと頑健性（21 と 23 は元データを読み直すので、それぞれ1分ほど）
.venv/bin/python analysis/22_sensor_order_check.py
.venv/bin/python analysis/23_persistence_timing.py
.venv/bin/python analysis/21_uncertainty_mc.py
```

### 4. 卒論の図表と下書き（Quarto）

```sh
.venv/bin/python thesis/scripts/make_figs.py          # 第1〜4章の図と表（thesis/figs、thesis/tables）
.venv/bin/python thesis/scripts/make_figs_results.py  # 第5〜9章の追加の図
.venv/bin/python thesis/scripts/check_numbers.py      # 本文（.qmd）の数値と results/csv/ の照合（下の注を参照）
cd thesis
quarto render --to docx                               # Word 版：thesis/_book/thesis_draft.docx
quarto render                                         # HTML 版も（thesis/_book/）
quarto render --profile pdf --to typst                # PDF 版（Typst）
```

- `check_numbers.py` は、本文の数値が CSV と合っているかを確かめます。本文（`.qmd`）は v4.4 のままなので、今は v.2 での変更（6日・32回 → 7日・33回など）の分、13件の不一致が出ます。
- 実験写真（`thesis/photos/`）は公開しないためリポジトリに入れていません。写真がないと、Word 版では写真の代わりに説明文が入り、PDF 版は止まります。
- 本文は `results/figures/` の図を `../results/figures/xxx.png` で参照しています。HTML と PDF の出力では、`thesis/scripts/copy_figs.py`・`prepare_pdf_figs.py` が図を出力先にコピーします（`_quarto.yml` から自動で呼ばれます）。

### 5. 9/26 の可視化ページ（任意）

```sh
.venv/bin/python analysis/viz_0926/prep_0926.py   # データを作る
.venv/bin/python analysis/viz_0926/build_page.py  # ページを組み立てる
```

生データから作るページなので、出力（`9月26日のデータ.html`）はリポジトリの外、元データのフォルダの `viz_0926/` に書き出します。

## 解析の前提（データの扱い）

コードを読むときに知っておくとよい、データの癖と決めごとです。詳しくは卒論の第3・4章にあります。

- **GL840 の日付のずれ**：8/22 以降、GL840 の内部時計の日付が8日進んでいました（GL820 と記録の開始時刻が1秒以内で一致することで確認）。`mistlib.py` で8日引いて読みます。
- **8/18 の時計の遅れ**：8/18 は GL840・GL820 の時計が約100秒遅れていました（別の時計を持つ温湿度計 T2 で確認）。メモの時刻に、日ごとの補正（熱流束の跳ねとのずれの中央値）を足して使います（`04_timing_check.py` → `03_features.py`）。
- **「どれかがミストを使わずに室内でやったやつ」フォルダ**：日付を8日戻すと、9/22・9/26・9/27 の屋外と、10/24・10/28 の室内測定でした。9/22 は、表計算ソフトで保存し直して秒が消えた ☆フォルダ版ではなく、このフォルダの原本を使います。
- **位置の名前**：P1・P2＝A前、P3・P4＝A後、P5・P6＝B後、P7・P8＝B前。「値が高い方が前（ファン側）」として決めました。左右は区別できないので1・2で表します。7/21・8/1 は容器 B で第5・6組の方が大きく応答したので、B の前後の組を入れ替えています（`mistlib.SWAP_B`）。
- **外気の温湿度計**：どの日もいずれか1台がミストを浴びていたので、噴霧中の湿度の変化が最も小さい1台を日ごとに自動で「外気」に選びます（`mistlib.ambient_sensor`）。
- **熱流束**：出力電圧を、センサーのラベルの感度定数で割って求めます（`mistlib.S`）。感度定数と位置の対応は、室内の一様な状態の電圧の比で確かめました（`22_sensor_order_check.py`）。
- **湿球温度**：外気計の気温と相対湿度から Stull（2011）の近似式で求めます（`mistlib.wet_bulb`）。
- **噴霧の時刻**：メモのない日（7/21・8/1・9/26）は、熱流束の跳ねから噴霧区間を検出しました。

## 文書について

- **`thesis/`**：卒論の Quarto 原稿です。本文（`.qmd`）は「全章ラフ v4.4」（2026-12-03）の時点のものです。v.1 以降は Word で直接編集しているため、v.2 での本文の変更（8/1 の追加で7日・33回になったことなど）は `.qmd` には入っていません。図表（`thesis/figs/`・`thesis/tables/`）は v.2 の解析で作り直してあります。Word 版・PDF 版は写真と個人情報を含むので、リポジトリには入れていません。
- **`report/report.qmd`**（`.html`・`.docx`）：解析の過程ノート v0.3（2026-11-30）。第I部は「何をどう調べたか」（予備解析の整理、データの監査、解析1〜4）、第II部は論文の荒い下書きです。この時点のスナップショットで、12 以降の解析と 8/1 の追加は入っていません。
- **`report/0926_baseline_note.md`**：9/26 の外れの内訳と、噴霧前の熱流束を入れた式の検証のまとめ（2026-12-02）。
- **`report/uncertainty_note.md`**：不確かさのモンテカルロ計算と、感度定数の並びの確認のまとめ（2026-12-03）。

## 経緯

解析は Claude（Anthropic の AI）と一緒に進めました（リポジトリ名の由来）。

| 日付 | 内容 |
|---|---|
| 2026-11-30 | 予備解析を整理し直し、データを監査（ロガーの時計のずれを発見）。再解析と過程ノート v0.1〜v0.3 |
| 2026-12-01 | 卒論の章立てと下書き（第1〜10章、ラフ v1〜v3）。気象庁のデータを追加 |
| 2026-12-02 | 9/26 の解析（日射、噴霧前の熱流束、服の水の量のモデル）→ ラフ v4 |
| 2026-12-03 | 不確かさのモンテカルロ計算、感度定数の並びの確認、外部レビューへの対応 → ラフ v4.1〜v4.4 |
| 2026-12-04 | 7/21・8/1 の見直し（8/1 の1回を主解析に追加し、7日・33回に）→ 卒業論文（仮）v.1・v.2（Word） |
| 2026-12-05 | リポジトリのファイルとフォルダを整理し、README を書き直した |
