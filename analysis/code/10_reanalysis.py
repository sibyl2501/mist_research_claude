"""再解析（2026-12-05〜）：卒論の主な結論を、別の見方や厳しい比べ方で確かめ直す

評価資料「ミスト服研究_分析と考察の体系化と評価」の改善策 A2〜A7 を確かめる追加の解析。
ほかのスクリプトの結果は変えない。出力のファイル名はすべて re_ で始まる。

  1. 土台のデータ（A2〜A6 の共通）：噴霧回ごとに「開始4分前〜停止12分後」の10秒値をまとめる
  2. 入れ子の式との比較（A2・A3）：湿球温度の式を、それを含む広い式と比べる。日ごとの勝敗と、日を単位にした検定
  3. 物理の構造を入れた式と、日内・日間の傾きの分解（A6・A3）
  4. マルチバース分析（A4）：解析の分かれ道をすべて組み合わせて（432通り）、主な数値がどれだけ動くか
  5. 瞬時の見かけの熱伝達率 h(t)（A5）：装置の応答を含まない「濡れ始め」と「乾き」の速さ

入力   results/csv/features.csv, mist_phase_points.csv, baseline_runs.csv, indoor_phases.csv, jma_*_10min.csv、
       元データ（GL840・GL820・温湿度計）
出力   1. re_panel.csv（点）, re_runs.csv（回）
       2. re_nested_cv.csv, re_daywise.csv, re_plume_cv.csv, re_daywise_wins.csv, re_nested_coef.csv,
          re_identification.csv, figures/reanalysis/re_daywise.png
       3. re_physics_cv.csv, re_physics_coef.csv, re_physics_daywise.csv, re_within_between.csv
       4. re_multiverse.csv, figures/reanalysis/re_multiverse.png
       5. re_instant_h_runs.csv, re_instant_h_curves.csv, re_instant_h_fit2.csv, figures/reanalysis/re_instant_h.png
卒論   v.3 付録B（マルチバース分析）ほか
実行   .venv/bin/python analysis/code/10_reanalysis.py              # 1〜5 をすべて
       .venv/bin/python analysis/code/10_reanalysis.py 4 5          # 一部だけ（1 の結果が先にある必要がある）

re_panel.csv の列
  time, date, run, pos : 時刻・実験日・何回目・位置
  t_rel, t_post        : 噴霧開始からの秒数、停止からの秒数（区間を選ぶのに使う）
  q, Ts, Tin           : 熱流束、センサー面の温度、容器側の温度（GL820 がある日だけ）
re_runs.csv の主な列
  Ta, RH, Twb          : 卒論の外気計の値（features.csv と同じ）
  Ta_jma, RH_jma, P_jma: 気象庁の10分値（気温・湿度は堺、気圧は大阪）
  Ta_plume, RH_plume   : ミストを浴びた温湿度計の値（ある日だけ）
  Twb_exact など       : 気圧を入れた厳密な湿球温度
  G, V, gap_min        : 日射・風速・前の噴霧からの間隔（baseline_runs.csv から）
"""
from __future__ import annotations

import itertools
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import curve_fit, least_squares

from data_loading import GL820_FILES, read_gl820, read_gl840, read_thermohygrometers
from psychrometrics import (humidity_ratio, moist_air_enthalpy, saturated_air_enthalpy, saturation_vapor_pressure_kpa,
                            wet_bulb_temperature, wet_bulb_temperature_exact)
from settings import (BACK_POSITIONS, CSV_DIR, DAY_0926, FRONT_POSITIONS, REANALYSIS_FIGURE_DIR, SUNNY_DAYS,
                      setup_figure_style)
from spray_runs import read_features, runs_from_features, select_ambient_and_plume_sensors, spray_intervals_0926
from statistics_tools import (leave_one_day_out_prediction, weighted_least_squares, weighted_r2_and_rmse,
                              wild_cluster_bootstrap_test)


def mist_phase_points(panel: pd.DataFrame, runs: pd.DataFrame, run_columns: list[str]) -> pd.DataFrame:
    """晴れの7日の噴霧中（開始2分後〜停止10秒前）の点に、回ごとの外気の値（run_columns）を付け、重みを付ける。"""
    points = panel[panel.date.isin(SUNNY_DAYS) & (panel.t_rel >= 120) & (panel.t_post <= -10)].dropna(
        subset=["q", "Ts", "Tin"]).copy()
    points = points.merge(runs[["date", "run"] + run_columns], on=["date", "run"]).reset_index(drop=True)
    points["w"] = 1 / points.groupby(["date", "run", "pos"]).q.transform("size")   # 系列ごとの重みの合計を1に
    return points


# ============================================================================
# 1. 土台のデータ
# ============================================================================
def build_panel() -> None:
    """噴霧回ごとに「噴霧開始4分前〜停止12分後」の10秒値をまとめる（03_wetbulb_heat_transfer.py の 2. や
    06_after_spray_persistence.py と同じ読み込みで、区間だけ広く切り出す）。

    回ごとの外気の値は、比べられるように3通り持つ。
      卒論の外気計 : 日ごとに自動で選んだ1台。噴霧開始5分前〜停止の中央値（features.csv の Ta・RH）
      気象庁       : 10分値の、噴霧開始5分前〜停止10分後の中央値。気温・湿度は堺、気圧は大阪
      ミスト内     : ミストを浴びた温湿度計（ある日だけ。噴霧開始2分後〜停止の中央値）
    """
    runs = runs_from_features(read_features(), Ta="Ta", RH="RH", Twb="Twb", amb="amb", plume="plume", dur="dur_min")
    # 9/26 はメモがないので、検出した区間で噴霧回を作る。ミスト内の計は、湿度の振れ方から選ぶ
    sensors_0926 = read_thermohygrometers(DAY_0926)
    intervals = spray_intervals_0926()
    _, plume_0926, _ = select_ambient_and_plume_sensors(DAY_0926, intervals)
    runs_0926 = []
    for run_number, (spray_on, spray_off) in enumerate(intervals, 1):
        ambient = sensors_0926["C"][spray_on - pd.Timedelta("5min"): spray_off]   # 05_weather_and_0926.py と同じく C を外気とする
        air_temperature, humidity = ambient.air.median(), ambient.rh.median()
        runs_0926.append(dict(date=DAY_0926, run=run_number, t_on=spray_on, t_off=spray_off, Ta=air_temperature,
                              RH=humidity, Twb=float(wet_bulb_temperature(air_temperature, humidity)), amb="C",
                              plume=plume_0926 if plume_0926 != "C" else np.nan,
                              dur=5 * round((spray_off - spray_on).total_seconds() / 300)))
    runs = pd.concat([runs, pd.DataFrame(runs_0926)], ignore_index=True).sort_values(["date", "t_on"]).reset_index(drop=True)
    runs["k"] = runs.groupby("date").cumcount() + 1   # その日の何回目の噴霧か

    # 気象庁の10分値：気温・湿度は堺、気圧は大阪（堺では気圧を観測していない）
    jma_10min = pd.read_csv(CSV_DIR / "jma_sakai_10min.csv").merge(
        pd.read_csv(CSV_DIR / "jma_osaka_10min.csv")[["date", "時分", "気圧(hPa)_現地"]], on=["date", "時分"], how="left",
        validate="1:1")
    jma_10min["time"] = pd.to_datetime(jma_10min.date + " " + jma_10min["時分"].replace("24:00", "00:00"), errors="coerce")
    jma_10min.loc[jma_10min["時分"] == "24:00", "time"] += pd.Timedelta("1D")
    jma_10min = jma_10min.set_index("time")
    for source, name in [("気温 (℃)", "Ta"), ("相対湿度 (％)", "RH"), ("気圧(hPa)_現地", "P")]:
        jma_10min[name] = pd.to_numeric(jma_10min[source], errors="coerce")
    # 日射 G・風速 V・前の噴霧からの間隔（05_weather_and_0926.py の 3. の結果）
    baseline_runs = pd.read_csv(CSV_DIR / "baseline_runs.csv").groupby(["date", "run"])[["G", "V", "gap_min"]].first()

    point_tables, run_rows = [], []
    for date, day_runs in runs.groupby("date"):
        logger_10s = read_gl840(date).resample("10s").median()
        inner_logger_10s = read_gl820(date).resample("10s").median() if date in GL820_FILES else None
        sensors = read_thermohygrometers(date)
        spray_starts = sorted(day_runs.t_on)
        for _, run in day_runs.iterrows():
            # 切り出す区間：噴霧開始の4分前〜（停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻）
            next_start = min([s for s in spray_starts if s > run.t_on], default=logger_10s.index[-1] + pd.Timedelta("10s"))
            window_end = min(run.t_off + pd.Timedelta("12min"), next_start - pd.Timedelta("30s"), logger_10s.index[-1])
            window = logger_10s[run.t_on - pd.Timedelta("240s"): window_end]
            inner_window = (inner_logger_10s.reindex(window.index, method="nearest")
                            if inner_logger_10s is not None else None)
            for position in range(1, 9):
                point_tables.append(pd.DataFrame({
                    "time": window.index, "date": date, "run": run.run, "pos": position,
                    "t_rel": (window.index - run.t_on).total_seconds(), "t_post": (window.index - run.t_off).total_seconds(),
                    "q": window[f"q{position}"].values, "Ts": window[f"T{position}"].values,
                    "Tin": inner_window[f"CH{position}"].values if inner_window is not None else np.nan}))
            # 回ごとの外気の値
            jma_window = jma_10min[(jma_10min.index >= run.t_on - pd.Timedelta("5min"))
                                   & (jma_10min.index <= run.t_off + pd.Timedelta("10min"))]
            row = dict(date=date, run=run.run, k=run.k, t_on=run.t_on, t_off=run.t_off, dur=run.dur,
                       post_end_s=(window_end - run.t_off).total_seconds(), Ta=run.Ta, RH=run.RH, Twb=run.Twb,
                       amb=run.amb, plume=run.plume, Ta_jma=jma_window.Ta.median(), RH_jma=jma_window.RH.median(),
                       P_jma=jma_window.P.median())
            if isinstance(run.plume, str) and run.plume in sensors:
                plume = sensors[run.plume][run.t_on + pd.Timedelta("2min"): run.t_off]
                row.update(Ta_plume=plume.air.median(), RH_plume=plume.rh.median())
            if (date, run.run) in baseline_runs.index:
                row.update(baseline_runs.loc[(date, run.run)].to_dict())
            run_rows.append(row)
        print(date, len(day_runs), "回")

    run_table = pd.DataFrame(run_rows)
    # 湿球温度：Stull の式（卒論）と、気圧を入れた厳密な計算（気圧は hPa → kPa に直す）
    run_table["Twb_exact"] = [wet_bulb_temperature_exact(t, rh, p / 10)
                              for t, rh, p in zip(run_table.Ta, run_table.RH, run_table.P_jma)]
    run_table["Twb_jma"] = wet_bulb_temperature(run_table.Ta_jma, run_table.RH_jma)
    run_table["Twb_jma_exact"] = [wet_bulb_temperature_exact(t, rh, p / 10)
                                  for t, rh, p in zip(run_table.Ta_jma, run_table.RH_jma, run_table.P_jma)]
    run_table["Twb_plume"] = wet_bulb_temperature(run_table.Ta_plume, run_table.RH_plume)
    run_table.to_csv(CSV_DIR / "re_runs.csv", index=False)
    panel = pd.concat(point_tables, ignore_index=True)
    panel.to_csv(CSV_DIR / "re_panel.csv", index=False)
    print("回:", len(run_table), " 点:", len(panel))

    # 確認：噴霧中の点（開始2分後〜停止10秒前）が mist_phase_points.csv と一致するか
    reference = pd.read_csv(CSV_DIR / "mist_phase_points.csv", parse_dates=["time"])
    panel["time"] = pd.to_datetime(panel.time)
    panel = panel.join(run_table.set_index(["date", "run"])[["t_on", "t_off"]], on=["date", "run"])
    during = panel[(panel.time >= panel.t_on + pd.Timedelta("2min")) & (panel.time <= panel.t_off - pd.Timedelta("10s"))
                   & panel.date.isin(SUNNY_DAYS)].dropna(subset=["q", "Ts", "Tin"])
    matched = during.merge(reference, on=["time", "date", "run", "pos"], suffixes=("", "_0"))
    print("噴霧中の点:", len(during), "／ mist_phase_points:", len(reference), " 一致した点:", len(matched),
          " q の最大差:", float(np.abs(matched.q - matched.q_0).max()))
    print("外気の湿球温度（卒論 − 厳密）:", (run_table.Twb - run_table.Twb_exact).describe().round(2).to_dict())
    print("外気の湿球温度（卒論 − 気象庁）:", (run_table.Twb - run_table.Twb_jma).describe().round(2).to_dict())


# ============================================================================
# 2. 入れ子の式との比較
# ============================================================================
def compare_nested_models() -> None:
    """卒論 6-3節の比較は「気温を原点に通す式」が相手だった。気温と湿球温度の差 Ta − Twb は1日の中でほぼ変わらないので、
    公平な相手は次の入れ子の式になる：
        two : q = a (Ts − Ta) + b (Ta − Twb)    … a = b なら湿球温度の式、b = 0 なら気温の式
    ほかに、湿度の効き方を変えた式（飽差、エンタルピー差）と、ミストを浴びた空気の気温を基準にした式も比べる。
    対象：晴れの7日・33回の噴霧中の点（mist_phase_points.csv と同じ 7,616点）。"""
    panel = pd.read_csv(CSV_DIR / "re_panel.csv", parse_dates=["time"])
    runs = pd.read_csv(CSV_DIR / "re_runs.csv", parse_dates=["t_on", "t_off"])
    points = mist_phase_points(panel, runs, ["Ta", "RH", "Twb", "Twb_exact", "Ta_plume", "RH_plume", "P_jma"])
    # 説明変数（列名）：xd＝Ts − Ta、xw＝Ts − Twb、dep＝Ta − Twb（湿球温度差）、vpd＝飽差 [kPa]、
    # dh＝エンタルピー差を空気の比熱で割って温度の単位にしたもの、xp＝Ts − ミスト内の気温、xwe＝Ts − 厳密な湿球温度
    points["xd"] = points.Ts - points.Ta
    points["xw"] = points.Ts - points.Twb
    points["dep"] = points.Ta - points.Twb
    points["vpd"] = saturation_vapor_pressure_kpa(points.Ta) * (1 - points.RH / 100)
    pressure_kpa = points.P_jma / 10
    points["dh"] = (saturated_air_enthalpy(points.Ts, pressure_kpa)
                    - moist_air_enthalpy(points.Ta, humidity_ratio(points.Ta, points.RH, pressure_kpa))) / 1.006
    points["xp"] = points.Ts - points.Ta_plume
    points["xwe"] = points.Ts - points.Twb_exact
    print("点:", len(points), " 回:", points.groupby(["date", "run"]).ngroups, " 日:", points.date.nunique())

    def ones(table):
        return np.ones(len(table))

    # 比べる式：キー → (表示名, 説明変数の並びを作る関数)。None を返すのは位置ごとの平均だけ
    models = {
        "mean": ("位置ごとの平均値", lambda d: None),
        "db": ("h(Ts−Ta)  気温", lambda d: np.c_[d.xd]),
        "wb": ("h(Ts−Twb)  湿球温度（卒論）", lambda d: np.c_[d.xw]),
        "db_i": ("c + h(Ts−Ta)  気温・切片", lambda d: np.c_[ones(d), d.xd]),
        "wb_i": ("c + h(Ts−Twb)  湿球温度・切片", lambda d: np.c_[ones(d), d.xw]),
        "two": ("a(Ts−Ta) + b(Ta−Twb)  2項", lambda d: np.c_[d.xd, d.dep]),
        "two_i": ("c + a(Ts−Ta) + b(Ta−Twb)  2項・切片", lambda d: np.c_[ones(d), d.xd, d.dep]),
        "vpd": ("a(Ts−Ta) + b·飽差", lambda d: np.c_[d.xd, d.vpd]),
        "enth": ("k(i_s(Ts) − i_a)/cp  エンタルピー差", lambda d: np.c_[d.dh]),
        "wbx": ("h(Ts−Twb)  湿球温度（気圧を入れた厳密な計算）", lambda d: np.c_[d.xwe]),
    }

    # ---------------- 1日抜きの交差検証と、抜いた日ごとの RMSE ----------------
    cross_validation, by_day = [], []
    for key, (name, make_design) in models.items():
        prediction = leave_one_day_out_prediction(points, make_design)
        for side, selected in [("前側", points.pos.isin(FRONT_POSITIONS)), ("後側", points.pos.isin(BACK_POSITIONS))]:
            r2, rmse = weighted_r2_and_rmse(points.q[selected], prediction[selected], points.w[selected])
            cross_validation.append(dict(model=key, name=name, side=side, R2=r2, RMSE=rmse))
            for day in SUNNY_DAYS:
                on_day = selected & (points.date == day)
                by_day.append(dict(model=key, side=side, date=day,
                                   RMSE=np.sqrt(np.average((points.q[on_day] - prediction[on_day]) ** 2,
                                                           weights=points.w[on_day])),
                                   bias=np.average(points.q[on_day] - prediction[on_day], weights=points.w[on_day])))
    cross_validation = pd.DataFrame(cross_validation)
    by_day = pd.DataFrame(by_day)
    cross_validation.to_csv(CSV_DIR / "re_nested_cv.csv", index=False)
    by_day.to_csv(CSV_DIR / "re_daywise.csv", index=False)
    pd.set_option("display.width", 220)
    print(cross_validation.pivot_table(index="name", columns="side", values=["R2", "RMSE"], sort=False).round(2))

    # ミスト内の気温を基準にした式は、ミストを浴びた温湿度計がある日だけで比べる（日を絞ったので重みを付け直す）
    plume_days = sorted(points.dropna(subset=["Ta_plume"]).date.unique())
    plume_points = points[points.date.isin(plume_days)].copy()
    plume_points["w"] = 1 / plume_points.groupby(["date", "run", "pos"]).q.transform("size")
    plume_rows = []
    for key, make_design in [("wb", models["wb"][1]), ("plume", lambda d: np.c_[d.xp]), ("db", models["db"][1]),
                             ("two", models["two"][1])]:
        prediction = leave_one_day_out_prediction(plume_points, make_design)
        for side, selected in [("前側", plume_points.pos.isin(FRONT_POSITIONS)),
                               ("後側", plume_points.pos.isin(BACK_POSITIONS))]:
            r2, rmse = weighted_r2_and_rmse(plume_points.q[selected], prediction[selected], plume_points.w[selected])
            plume_rows.append(dict(model=key, side=side, R2=r2, RMSE=rmse, days=len(plume_days)))
    plume_results = pd.DataFrame(plume_rows)
    plume_results.to_csv(CSV_DIR / "re_plume_cv.csv", index=False)
    print("ミストを浴びた温湿度計がある日:", plume_days)
    print(plume_results.pivot_table(index="model", columns="side", values="R2", sort=False).round(2))

    # 勝敗：湿球温度の式（wb）と各式の、抜いた日ごとの RMSE の比較（両側の符号検定）
    print("\n== 抜いた日ごとの勝敗（湿球温度の式の RMSE が小さい日の数 / 7日、両側の符号検定）")
    wins = []
    for side in ["前側", "後側"]:
        table = by_day[by_day.side == side].pivot(index="date", columns="model", values="RMSE")
        for rival in ["db", "db_i", "wb_i", "two", "two_i", "vpd", "enth", "mean"]:
            # 湿球温度の式の RMSE が相手より小さかった日の数を、五分五分の二項分布で検定する
            n_wins = int((table.wb < table[rival]).sum())
            p_value = stats.binomtest(n_wins, 7, 0.5).pvalue
            wins.append(dict(side=side, rival=rival, wins=n_wins, p=p_value,
                             med_diff=float((table[rival] - table.wb).median())))
    wins = pd.DataFrame(wins)
    wins.to_csv(CSV_DIR / "re_daywise_wins.csv", index=False)
    print(wins.round(3).to_string(index=False))
    print(by_day[(by_day.side == "前側") & by_day.model.isin(["wb", "two", "db_i", "wb_i"])]
          .pivot(index="date", columns="model", values="RMSE").round(1))

    # ---------------- 係数 b/a と、日を単位にした検定（回 × 位置の中央値、132系列） ----------------
    series = points.groupby(["date", "run", "pos"]).agg(q=("q", "median"), Ts=("Ts", "median"), Ta=("Ta", "first"),
                                                       Twb=("Twb", "first")).reset_index()
    series["xd"], series["dep"], series["xw"] = series.Ts - series.Ta, series.Ta - series.Twb, series.Ts - series.Twb
    coefficient_rows = []
    for side, positions in [("前側", FRONT_POSITIONS), ("後側", BACK_POSITIONS)]:
        side_series = series[series.pos.isin(positions)].reset_index(drop=True)
        day_cluster = side_series.date.astype("category").cat.codes.values   # クラスター（日）の番号
        weights = np.ones(len(side_series))
        # (1) 位置で共通の係数
        design = np.c_[side_series.xd, side_series.dep]
        test_a_equals_b = wild_cluster_bootstrap_test(design, side_series.q.values, weights, day_cluster,
                                                      np.array([1.0, -1.0]))   # 帰無仮説 a = b（湿球温度の式で十分）
        test_b_zero = wild_cluster_bootstrap_test(design, side_series.q.values, weights, day_cluster,
                                                  np.array([0.0, 1.0]))        # 帰無仮説 b = 0（気温の式で十分）
        a, b = test_a_equals_b["b"]
        # 日を1つずつ抜いたときの b/a
        jackknife = []
        for cluster in np.unique(day_cluster):
            kept = day_cluster != cluster
            a_k, b_k = weighted_least_squares(design[kept], side_series.q.values[kept], weights[kept])
            jackknife.append(b_k / a_k)
        # (2) 位置ごとの係数で、b − a の位置平均を検定（前半の列が各位置の Ts − Ta、後半が Ta − Twb）
        column_of_position = {p: i for i, p in enumerate(positions)}
        design_by_position = np.zeros((len(side_series), 2 * len(positions)))
        for i, (position, xd, dep) in enumerate(zip(side_series.pos, side_series.xd, side_series.dep)):
            design_by_position[i, column_of_position[position]] = xd
            design_by_position[i, len(positions) + column_of_position[position]] = dep
        contrast = np.r_[-np.ones(len(positions)), np.ones(len(positions))] / len(positions)   # b の平均 − a の平均
        test_by_position = wild_cluster_bootstrap_test(design_by_position, side_series.q.values, weights, day_cluster,
                                                       contrast)
        fitted_by_position = test_by_position["b"]
        coefficient_rows.append(dict(
            side=side, a=a, b=b, ratio=b / a, ratio_jk_min=min(jackknife), ratio_jk_max=max(jackknife),
            t_a_eq_b=test_a_equals_b["t"], p_a_eq_b=test_a_equals_b["p"], t_b0=test_b_zero["t"], p_b0=test_b_zero["p"],
            ratio_pos=";".join(f"{fitted_by_position[len(positions) + i] / fitted_by_position[i]:.2f}"
                               for i in range(len(positions))),
            t_a_eq_b_pos=test_by_position["t"], p_a_eq_b_pos=test_by_position["p"], n_boot=test_a_equals_b["n"]))
    coefficients = pd.DataFrame(coefficient_rows)
    coefficients.to_csv(CSV_DIR / "re_nested_coef.csv", index=False)
    print("\n== 2項の式の係数と、日を単位にしたワイルド・クラスター・ブートストラップ（Webb の重み、6^7 通りすべて）")
    print(coefficients.round(3).T.to_string())

    # ---------------- 情報は日の中か、日の間か ----------------
    identification = []
    for column, label in [("xw", "Ts − Twb"), ("xd", "Ts − Ta"), ("dep", "Ta − Twb"), ("Twb", "Twb"), ("Ta", "Ta")]:
        front_series = series[series.pos.isin(FRONT_POSITIONS)]
        # 各量の全体の分散と、日の平均を引いた後の分散（日の中のばらつき）を比べる
        total = front_series[column].var(ddof=0)
        within = (front_series[column] - front_series.groupby("date")[column].transform("mean")).var(ddof=0)
        identification.append(dict(var=label, side="前側", sd_total=np.sqrt(total), sd_within_day=np.sqrt(within),
                                   share_within=within / total))
    identification = pd.DataFrame(identification)
    identification.to_csv(CSV_DIR / "re_identification.csv", index=False)
    print("\n== 各量のばらつきのうち、日の中の分（前側の132系列）")
    print(identification.round(3).to_string(index=False))

    # ---------------- 図：抜いた日ごとの RMSE ----------------
    setup_figure_style("plain")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=False)
    shown = [("db_i", "気温・切片", "#C2650E", "s"), ("two", "2項", "#2F6DB5", "D"),
             ("wb_i", "湿球温度・切片", "#888888", "^"), ("wb", "湿球温度（卒論）", "#00927F", "o")]
    day_labels = {d: f"{int(d[5:7])}/{int(d[8:10])}" for d in SUNNY_DAYS}
    for panel_ax, side in zip(axes, ["前側", "後側"]):
        # 抜いた日 × 式の RMSE の表から、4つの式を少しずつ上下にずらして並べる
        table = by_day[by_day.side == side].pivot(index="date", columns="model", values="RMSE").loc[SUNNY_DAYS]
        y = np.arange(len(SUNNY_DAYS))
        for k, (model, label, color, marker) in enumerate(shown):
            panel_ax.scatter(table[model], y + (k - 1.5) * 0.12, label=label, color=color, marker=marker, s=28, zorder=3)
        panel_ax.set_yticks(y, [day_labels[d] for d in SUNNY_DAYS])
        panel_ax.invert_yaxis()
        panel_ax.set_xlabel("抜いた日の RMSE [W/m²]")
        panel_ax.set_title(side, fontsize=11)
        panel_ax.grid(axis="x", color="#ddd", lw=0.6)
        panel_ax.set_xlim(left=0)
    axes[0].legend(fontsize=8, loc="lower right", frameon=False)
    fig.tight_layout()
    fig.savefig(REANALYSIS_FIGURE_DIR / "re_daywise.png", dpi=200)
    plt.close(fig)
    print("saved")


# ============================================================================
# 3. 物理の構造を入れた式と、日内・日間の傾き
# ============================================================================
def physics_and_within_between() -> None:
    """(1) 物理の構造を入れた式（卒論 式2.16 そのもの）
          q = (Ts − Twb) / (R_cl + 1 / (h_c (1 + Δ/γ)))
        Δ は飽和水蒸気圧曲線の傾き（(Ts + Twb)/2 で評価）、γ は乾湿計定数。R_cl と h_c を位置ごとの係数として、
        1日抜きの交差検証で湿球温度の式（h が一定）と比べる。この式は「蒸し暑い日ほど h が大きい」と予測する。
    (2) 日内・日間の傾き（Mundlak の分解）
        回 × 位置の中央値（前側132系列）で、Ts − Twb を「日の平均」と「日の平均からのずれ」に分け、
          q = α_位置 + β_日内 (x − x̄_日) + β_日間 x̄_日
        を当てはめる。物理の式どおりなら β_日内 = β_日間 = h。日を単位にしたワイルド・クラスター・ブートストラップで検定する。
    """
    panel = pd.read_csv(CSV_DIR / "re_panel.csv")
    runs = pd.read_csv(CSV_DIR / "re_runs.csv")
    points = mist_phase_points(panel, runs, ["Ta", "RH", "Twb", "P_jma"])
    points["xw"] = points.Ts - points.Twb
    # Δ/γ：Ts と Twb の中間の温度で、飽和水蒸気圧の傾き Δ（±0.5 K の差で近似）を乾湿計定数 γ で割った値
    middle_temperature = (points.Ts + points.Twb) / 2
    points["dg"] = ((saturation_vapor_pressure_kpa(middle_temperature + 0.5)
                     - saturation_vapor_pressure_kpa(middle_temperature - 0.5))
                    / (0.000665 * points.P_jma / 10))  # γ = 0.000665·p [kPa/K]
    print("Δ/γ の範囲:", points.dg.min().round(2), "〜", points.dg.max().round(2))

    def physical_heat_flux(parameters, table):
        """物理の式で q を計算する：q = (Ts − Twb) / (R_cl + 1 / (h_c (1 + Δ/γ)))"""
        clothing_resistance, convective_coefficient = parameters
        return table.xw.values / (clothing_resistance + 1 / (convective_coefficient * (1 + table.dg.values)))

    def fit_physical(table):
        """R_cl と h_c を、重み付きの非線形最小二乗で決める（範囲：R_cl 0〜0.3、h_c 0.5〜200）"""
        sqrt_weights = np.sqrt(table.w.values)
        result = least_squares(lambda p: (physical_heat_flux(p, table) - table.q.values) * sqrt_weights,
                               x0=[0.03, 5.0], bounds=([0, 0.5], [0.3, 200]))
        return result.x

    rows, coefficients = [], []
    prediction = pd.Series(np.nan, index=points.index)
    # 1日抜き：位置ごとに、残りの日で R_cl・h_c を決めて、抜いた日を予測する
    for held_out_day in SUNNY_DAYS:
        for position in range(1, 9):
            train = points[(points.date != held_out_day) & (points.pos == position)]
            test = points[(points.date == held_out_day) & (points.pos == position)]
            prediction[test.index] = physical_heat_flux(fit_physical(train), test)
    # 全日で位置ごとの係数を決め、湿球温度が低い時（17 ℃ 未満）と高い時（26.5 ℃ 超）の見かけの h を比べる
    for position in range(1, 9):
        clothing_resistance, convective_coefficient = fit_physical(points[points.pos == position])
        series = points[points.pos == position]
        apparent_h = 1 / (clothing_resistance + 1 / (convective_coefficient * (1 + series.dg)))
        cool, hot = series.Twb < 17, series.Twb > 26.5
        coefficients.append(dict(pos=position, R_cl=clothing_resistance, h_c=convective_coefficient,
                                 h_at_Twb16=float(np.average(apparent_h[cool], weights=series.w[cool])) if cool.any() else np.nan,
                                 h_at_Twb27=float(np.average(apparent_h[hot], weights=series.w[hot])) if hot.any() else np.nan))
    for side, selected in [("前側", points.pos.isin(FRONT_POSITIONS)), ("後側", points.pos.isin(BACK_POSITIONS))]:
        r2, rmse = weighted_r2_and_rmse(points.q[selected], prediction[selected], points.w[selected])
        rows.append(dict(model="phys", side=side, R2=r2, RMSE=rmse))
    cross_validation = pd.DataFrame(rows)
    cross_validation.to_csv(CSV_DIR / "re_physics_cv.csv", index=False)
    coefficients = pd.DataFrame(coefficients)
    coefficients.to_csv(CSV_DIR / "re_physics_coef.csv", index=False)
    print(cross_validation.round(3).to_string(index=False))
    print(coefficients.round(3).to_string(index=False))
    # 抜いた日ごとの RMSE（湿球温度の式との勝敗）
    by_day_nested = pd.read_csv(CSV_DIR / "re_daywise.csv")
    wetbulb_rmse = by_day_nested[(by_day_nested.model == "wb")].set_index(["side", "date"]).RMSE
    by_day = []
    for side, selected in [("前側", points.pos.isin(FRONT_POSITIONS)), ("後側", points.pos.isin(BACK_POSITIONS))]:
        for day in SUNNY_DAYS:
            on_day = selected & (points.date == day)
            by_day.append(dict(side=side, date=day,
                               RMSE_phys=np.sqrt(np.average((points.q[on_day] - prediction[on_day]) ** 2,
                                                            weights=points.w[on_day])),
                               RMSE_wb=wetbulb_rmse[(side, day)]))
    by_day = pd.DataFrame(by_day)
    print(by_day.assign(phys_better=by_day.RMSE_phys < by_day.RMSE_wb).groupby("side").phys_better.sum())
    by_day.to_csv(CSV_DIR / "re_physics_daywise.csv", index=False)

    # ---------------- 日内・日間の傾き ----------------
    series = points.groupby(["date", "run", "pos"]).agg(q=("q", "median"), xw=("xw", "median")).reset_index()
    rows = []
    for side, positions in [("前側", FRONT_POSITIONS), ("後側", BACK_POSITIONS)]:
        side_series = series[series.pos.isin(positions)].reset_index(drop=True)
        # xbar：その日・その位置の Ts − Twb の平均、xdev：平均からのずれ
        side_series["xbar"] = side_series.groupby(["date", "pos"]).xw.transform("mean")
        side_series["xdev"] = side_series.xw - side_series.xbar
        day_cluster = side_series.date.astype("category").cat.codes.values
        position_dummies = pd.get_dummies(side_series.pos).values.astype(float)   # 位置ごとの切片
        # 切片なし（物理の式と同じ形）と、位置ごとの切片つきの2通り
        for label, design in [("切片なし", np.c_[side_series.xdev, side_series.xbar]),
                              ("位置ごとの切片", np.c_[side_series.xdev, side_series.xbar, position_dummies])]:
            contrast = np.zeros(design.shape[1])
            contrast[0], contrast[1] = 1, -1   # β_日内 − β_日間 = 0 を検定する
            test = wild_cluster_bootstrap_test(design, side_series.q.values, np.ones(len(side_series)), day_cluster,
                                               contrast)
            rows.append(dict(side=side, form=label, beta_within=test["b"][0], beta_between=test["b"][1],
                             t_eq=test["t"], p_eq=test["p"]))
    within_between = pd.DataFrame(rows)
    within_between.to_csv(CSV_DIR / "re_within_between.csv", index=False)
    print("\n== 日内・日間の傾き（q と Ts − Twb、回×位置の中央値）")
    print(within_between.round(3).to_string(index=False))


# ============================================================================
# 4. マルチバース分析
# ============================================================================
# 分かれ道（3×3×3×2×2×2×2 = 432通り）
#   days   : 晴れの7日（卒論） / 8/1 を除く6日（メモなしの日を除く） / 9/26 を含む8日
#   bfront : 容器Bの前後＝今の決め方（P7・P8 が前） / 旧凡例（P5・P6 が前。8/1 は今と同じ） / 容器Aだけ
#   start  : 噴霧開始 1分後 / 2分後（卒論） / 3分後 から
#   amb    : 外気＝卒論の外気計（自動選択） / 気象庁 堺の10分値
#   wbf    : 湿球温度＝Stull の式（卒論） / 気圧を入れた厳密な計算
#   zero   : 熱流束のゼロ点＝補正しない（卒論） / 室内2日のゼロ点（位置ごとの平均）で補正
#   weight : 系列ごとに等しい重み（卒論） / 点ごとに等しい重み
# 見る数値（前側）
#   h_front   : 前側まとめの h（原点を通る比例）
#   R2_wb, R2_db, R2_dbi, R2_two : 1日抜きの R²（湿球温度、気温、気温・切片、2項）
#   win_dbi, win_two : 抜いた日ごとに、湿球温度の式が勝った日の割合
#   ratio_ba  : 2項の式の b/a（位置ごとの値の中央値）
#   h_day_min, h_day_max : 日ごとの h（前側の位置平均）の範囲
MULTIVERSE_DAYS = {"7日": SUNNY_DAYS, "8/1除く6日": [d for d in SUNNY_DAYS if d != "2025-08-01"],
                   "9/26含む8日": SUNNY_DAYS + [DAY_0926]}
MULTIVERSE_FRONT = ["今の決め方", "旧凡例", "Aだけ"]
MULTIVERSE_STARTS = [60, 120, 180]
MULTIVERSE_AMBIENT = ["外気計", "気象庁"]
MULTIVERSE_WETBULB = ["Stull", "厳密"]
MULTIVERSE_ZERO = ["なし", "室内"]
MULTIVERSE_WEIGHT = ["系列", "点"]
# 8/1 は読み込み時に B の前後を入れ替え済み（data_loading.DAYS_WITH_CONTAINER_B_SWAPPED）。旧凡例の前は今と同じ
B_ALREADY_SWAPPED = {"2025-08-01"}


def multiverse() -> None:
    """解析の分かれ道をすべて組み合わせて、主な数値がどれだけ動くかを見る。"""
    panel = pd.read_csv(CSV_DIR / "re_panel.csv")
    runs = pd.read_csv(CSV_DIR / "re_runs.csv")
    zero_offset = pd.read_csv(CSV_DIR / "indoor_phases.csv").groupby("pos").zero.mean()   # 位置ごとのゼロ点 [W/m²]（負の値）
    # 開始1分後からの点を取っておき（分かれ道 start で絞る）、回ごとの外気の値を付ける
    base = panel[(panel.t_rel >= 60) & (panel.t_post <= -10)].dropna(subset=["q", "Ts"]).merge(
        runs[["date", "run", "Ta", "RH", "Twb", "Twb_exact", "Ta_jma", "RH_jma", "Twb_jma", "Twb_jma_exact"]],
        on=["date", "run"])

    def is_front(table, choice):
        """前側として使う点の印（分かれ道 bfront の選び方による）"""
        if choice == "今の決め方":
            return table.pos.isin([1, 2, 7, 8])
        if choice == "Aだけ":
            return table.pos.isin([1, 2])
        old_legend = np.where(table.date.isin(B_ALREADY_SWAPPED), table.pos.isin([1, 2, 7, 8]),
                              table.pos.isin([1, 2, 5, 6]))
        return pd.Series(old_legend, index=table.index)

    def leave_one_day_out(points, columns, days):
        """前側の位置ごとの係数で1日抜きの予測"""
        prediction = pd.Series(np.nan, index=points.index)
        for held_out_day in days:
            for position in points.pos.unique():
                train = points[(points.date != held_out_day) & (points.pos == position)]
                test = points[(points.date == held_out_day) & (points.pos == position)]
                if len(test) and len(train):
                    prediction[test.index] = test[columns].values @ weighted_least_squares(
                        train[columns].values, train.q.values, train.w.values)
        return prediction

    rows = []
    # 7つの分かれ道の選択肢をすべて組み合わせ（432通り）、1通りずつ解析をやり直す
    combinations = list(itertools.product(MULTIVERSE_DAYS, MULTIVERSE_FRONT, MULTIVERSE_STARTS, MULTIVERSE_AMBIENT,
                                          MULTIVERSE_WETBULB, MULTIVERSE_ZERO, MULTIVERSE_WEIGHT))
    for n, (day_key, front_choice, start, ambient_choice, wetbulb_choice, zero_choice, weight_choice) in enumerate(combinations):
        days = MULTIVERSE_DAYS[day_key]
        points = base[base.date.isin(days) & (base.t_rel >= start)].copy()
        if zero_choice == "室内":  # ゼロ点はセンサー（位置の番号）ごとなので、位置を付け替える前に補正する
            points["q"] = points.q - points.pos.map(zero_offset)
        points = points[is_front(points, front_choice).values].copy()
        if front_choice == "旧凡例":  # 8/1 以外の P5・P6 を「容器Bの前」として P7・P8 の番号に揃える（どの日も同じ ch5・6 のセンサー）
            moved = ~points.date.isin(B_ALREADY_SWAPPED) & points.pos.isin([5, 6])
            points.loc[moved, "pos"] = points.loc[moved, "pos"] + 2
        # 外気の値（外気計か気象庁か）と、湿球温度の計算方法（Stull か厳密か）を選ぶ
        if ambient_choice == "外気計":
            points["Ta_"] = points.Ta
            points["Twb_"] = points.Twb if wetbulb_choice == "Stull" else points.Twb_exact
        else:
            points["Ta_"] = points.Ta_jma
            points["Twb_"] = points.Twb_jma if wetbulb_choice == "Stull" else points.Twb_jma_exact
        # 重み：系列ごとに等しく（合計1）するか、点ごとに等しく（すべて1）するか
        points["w"] = (1 / points.groupby(["date", "run", "pos"]).q.transform("size") if weight_choice == "系列" else 1.0)
        # 説明変数：xw＝Ts − Twb、xd＝Ts − Ta、dep＝Ta − Twb、one＝切片
        points["xw"], points["xd"], points["dep"], points["one"] = (points.Ts - points.Twb_, points.Ts - points.Ta_,
                                                                    points.Ta_ - points.Twb_, 1.0)
        points = points.reset_index(drop=True)
        # 前側まとめの h（原点を通る重み付きの比例）
        h_front = np.sum(points.w * points.xw * points.q) / np.sum(points.w * points.xw ** 2)
        out = dict(days=day_key, bfront=front_choice, start=start, amb=ambient_choice, wbf=wetbulb_choice,
                   zero=zero_choice, weight=weight_choice, n_pts=len(points), h_front=h_front)
        # 湿球・気温・気温＋切片・2項の4つの式で1日抜きの予測をし、R² を求める
        predictions = {key: leave_one_day_out(points, columns, days)
                       for key, columns in [("wb", ["xw"]), ("db", ["xd"]), ("dbi", ["one", "xd"]), ("two", ["xd", "dep"])]}
        for key, prediction in predictions.items():
            out[f"R2_{key}"] = weighted_r2_and_rmse(points.q, prediction, points.w)[0]
        # 抜いた日ごとの RMSE を比べ、湿球温度の式が勝った日の割合を求める
        rmse_by_day = {key: [np.sqrt(np.average((points.q[points.date == d] - p[points.date == d]) ** 2,
                                                weights=points.w[points.date == d])) for d in days]
                       for key, p in predictions.items()}
        out["win_dbi"] = np.mean(np.array(rmse_by_day["wb"]) < np.array(rmse_by_day["dbi"]))
        out["win_two"] = np.mean(np.array(rmse_by_day["wb"]) < np.array(rmse_by_day["two"]))
        # 位置ごとに2項の式を当てはめ、b/a の中央値を求める
        ratios = []
        for position in points.pos.unique():
            series = points[points.pos == position]
            a, b = weighted_least_squares(series[["xd", "dep"]].values, series.q.values, series.w.values)
            ratios.append(b / a)
        out["ratio_ba"] = float(np.median(ratios))
        # 日 × 位置ごとの h を求め、日ごとに位置で平均する
        h_by_day = points.groupby(["date", "pos"]).apply(
            lambda s: np.sum(s.w * s.xw * s.q) / np.sum(s.w * s.xw ** 2), include_groups=False).groupby("date").mean()
        out["h_day_min"], out["h_day_max"] = h_by_day.min(), h_by_day.max()
        rows.append(out)
        if n % 50 == 0:
            print(n, "/", len(combinations))
    universe = pd.DataFrame(rows)
    universe["dR2_wb_db"] = universe.R2_wb - universe.R2_db
    universe["dR2_wb_dbi"] = universe.R2_wb - universe.R2_dbi
    universe["dR2_wb_two"] = universe.R2_wb - universe.R2_two
    universe.to_csv(CSV_DIR / "re_multiverse.csv", index=False)

    pd.set_option("display.width", 220)
    # 卒論と同じ組み合わせ（7日・今の決め方・2分後・外気計・Stull・補正なし・系列の重み）
    thesis_choice = ((universe.days == "7日") & (universe.bfront == "今の決め方") & (universe.start == 120)
                     & (universe.amb == "外気計") & (universe.wbf == "Stull") & (universe.zero == "なし")
                     & (universe.weight == "系列"))
    print("卒論の組み合わせ:\n", universe[thesis_choice].round(3).T.to_string())
    columns = ["h_front", "R2_wb", "R2_db", "R2_dbi", "R2_two", "dR2_wb_dbi", "dR2_wb_two", "win_dbi", "win_two",
               "ratio_ba", "h_day_min", "h_day_max"]
    print("\n全432通りの分布:")
    print(universe[columns].describe(percentiles=[0.025, 0.5, 0.975]).round(3).T.to_string())
    print("\n湿球温度の式が 気温・切片 より R² が高い割合:", (universe.dR2_wb_dbi > 0).mean().round(3),
          " 2項より高い割合:", (universe.dR2_wb_two > 0).mean().round(3),
          " 気温（原点）より高い割合:", (universe.dR2_wb_db > 0).mean().round(3))
    print("b/a > 1 の割合:", (universe.ratio_ba > 1).mean().round(3))
    # 分かれ道ごとの効き（各数値の、選択肢ごとの中央値）
    for column in ["h_front", "dR2_wb_dbi", "dR2_wb_two", "ratio_ba"]:
        print(f"\n== {column}: 分かれ道ごとの中央値")
        for choice in ["days", "bfront", "start", "amb", "wbf", "zero", "weight"]:
            print(" ", choice, universe.groupby(choice)[column].median().round(3).to_dict())

    # ---------------- 図：4つの数値の分布 ----------------
    setup_figure_style("plain", font_size=13)
    fig, axes = plt.subplots(2, 2, figsize=(11, 6.4))
    axes = axes.ravel()
    items = [("h_front", "前側の h [W/(m²K)]", None), ("dR2_wb_dbi", "R²(湿球) − R²(気温・切片)", 0),
             ("dR2_wb_two", "R²(湿球) − R²(2項)", 0), ("ratio_ba", "2項の式の b/a", 1)]
    for panel_ax, (column, label, reference) in zip(axes, items):
        # はみ出した値（両端0.5%）は端に寄せてからヒストグラムを描く。黒線は卒論の組み合わせ、赤い破線は比べる基準の値
        values = universe[column].clip(universe[column].quantile(0.005), universe[column].quantile(0.995))
        panel_ax.hist(values, bins=30, color="#8fb9b2", edgecolor="white")
        panel_ax.axvline(universe.loc[thesis_choice, column].iloc[0], color="#172B36", lw=1.6, label="卒論の組み合わせ")
        if reference is not None:
            panel_ax.axvline(reference, color="#B03A5B", lw=1.0, ls="--")
        panel_ax.set_xlabel(label, fontsize=13)
        panel_ax.set_yticks([])
        for spine in ("top", "right", "left"):
            panel_ax.spines[spine].set_visible(False)
    axes[0].legend(fontsize=11, frameon=False)
    fig.tight_layout()
    fig.savefig(REANALYSIS_FIGURE_DIR / "re_multiverse.png", dpi=200)
    plt.close(fig)
    print("saved")


# ============================================================================
# 5. 瞬時の見かけの熱伝達率 h(t)
# ============================================================================
def instantaneous_heat_transfer() -> None:
    """瞬時の見かけの熱伝達率で、装置の応答を含まない「濡れ始め」と「乾き」の速さを求める。

      h(t) = q(t) / (Ts(t) − Twb)      … 同じ時刻の熱流束とセンサー面温度だけで決まる「服の外側の状態」
    卒論の残存率 r(t) = (q − q0)/(q_end − q0) は熱流束だけを見るので、容器側の熱容量による Ts の遅れが混ざる。
    h(t) は外側の式なので、内側（容器・シリコン布）の熱容量の影響を受けない。

    各回 × 位置で
      h_pre  : 噴霧前（開始3分前〜31秒前）の h の中央値（乾いた状態。前の回の濡れ残りを含む）
      h_mist : 噴霧の終わり（停止90秒前〜10秒前）の h の中央値
      φ(t)   = (h(t) − h_pre) / (h_mist − h_pre)   … 1＝噴霧中の濡れ方、0＝噴霧前の状態
      濡れ始め：φ が 0.63 を超えるまでの時間 t63_on（開始後）
      乾き　　：φ が 0.5・0.37 を下回るまでの時間 t50_off・t37_off（停止後）と、指数関数 φ = exp(−t/τ) の τ_dry
    同じ区間の残存率 r(t) と、Ts の動き（温度の時定数）も並べて求める。
    対象：晴れの7日の前側（P1・P2＝容器A、P7・P8＝容器B）。h_mist − h_pre が 3 W/(m²K) 以上の系列。
    """
    panel = pd.read_csv(CSV_DIR / "re_panel.csv")
    runs = pd.read_csv(CSV_DIR / "re_runs.csv")
    panel = panel[panel.date.isin(SUNNY_DAYS)].merge(
        runs[["date", "run", "Twb", "Ta", "dur", "post_end_s", "G", "V", "k"]], on=["date", "run"])
    panel["h"] = panel.q / (panel.Ts - panel.Twb)   # 瞬時の見かけの熱伝達率

    def first_crossing(times, values, threshold, below):
        """values が threshold を（below なら下に、そうでなければ上に）越えた最初の時刻。30秒の移動中央値で判定"""
        smoothed = pd.Series(values).rolling(3, center=True, min_periods=1).median().values
        index = np.where(smoothed <= threshold)[0] if below else np.where(smoothed >= threshold)[0]
        return float(times[index[0]]) if len(index) else np.nan

    rows, curves = [], []
    # 前側の回 × 位置ごとに、噴霧前と噴霧の終わりの h・q・Ts を求め、そこからの戻り方を見る
    for (date, run_number, position), series in panel[panel.pos.isin(FRONT_POSITIONS)].groupby(["date", "run", "pos"]):
        series = series.sort_values("t_rel")
        before = series[(series.t_rel >= -180) & (series.t_rel <= -31)]
        at_end = series[(series.t_post >= -90) & (series.t_post <= -10)]
        h_before, h_end = before.h.median(), at_end.h.median()
        heat_flux_before, heat_flux_end = before.q.median(), at_end.q.median()
        temperature_before, temperature_end = before.Ts.median(), at_end.Ts.median()
        row = dict(date=date, run=run_number, pos=position, box="A（ポリエステル）" if position in (1, 2) else "B（綿）",
                   dur=series.dur.iloc[0], Twb=series.Twb.iloc[0], dep=series.Ta.iloc[0] - series.Twb.iloc[0],
                   G=series.G.iloc[0], V=series.V.iloc[0], k=series.k.iloc[0], post_end_s=series.post_end_s.iloc[0],
                   h_pre=h_before, h_mist=h_end, q0=heat_flux_before, q_end=heat_flux_end)
        # h の変化が 3 W/(m²K) 未満の系列は、割合がぶれるので時間を求めない
        usable = (h_end - h_before) >= 3
        row["ok"] = usable
        during = series[(series.t_rel >= 0) & (series.t_post <= -10)]   # 噴霧中（開始〜停止10秒前）
        after = series[series.t_post >= 0]                               # 停止後
        # φ：h の戻り方（1＝噴霧の終わり、0＝噴霧前）、r：熱流束の残存率（卒論の r(t)）、θ：温度の戻り（0＝噴霧終わり、1＝噴霧前）
        phi_during = (during.h - h_before) / (h_end - h_before)
        phi = (after.h - h_before) / (h_end - h_before)
        remaining = (after.q - heat_flux_before) / (heat_flux_end - heat_flux_before)
        temperature_recovery = (after.Ts - temperature_end) / (temperature_before - temperature_end)
        if usable:
            # 濡れ始め：φ・Ts・q がそれぞれ63%（φ は90%も）に達するまでの時間（開始からの秒）
            row["t63_on"] = first_crossing(during.t_rel.values, phi_during.values, 0.63, below=False)
            row["t90_on"] = first_crossing(during.t_rel.values, phi_during.values, 0.90, below=False)
            temperature_drop = (temperature_before - during.Ts) / (temperature_before - temperature_end)
            row["t63_on_Ts"] = first_crossing(during.t_rel.values, temperature_drop.values, 0.63, below=False)
            row["t63_on_q"] = first_crossing(during.t_rel.values,
                                             ((during.q - heat_flux_before) / (heat_flux_end - heat_flux_before)).values,
                                             0.63, below=False)
            # 乾き：φ が 0.5・0.37 を、r が 0.5 を下回るまでの時間と、Ts が63%戻るまでの時間（停止からの秒）
            row["t50_off"] = first_crossing(after.t_post.values, phi.values, 0.5, below=True)
            row["t37_off"] = first_crossing(after.t_post.values, phi.values, 0.37, below=True)
            row["t50_off_r"] = first_crossing(after.t_post.values, remaining.values, 0.5, below=True)
            row["t63_off_Ts"] = first_crossing(after.t_post.values, temperature_recovery.values, 0.63, below=False)
            # 停止後10分までの φ に φ = exp(−t/τ) を当てはめて τ_dry を求める（当てはめが収まらなければ NaN）
            first_10min = after.t_post <= 600
            try:
                tau, _ = curve_fit(lambda t, tau: np.exp(-t / tau), after.t_post[first_10min].values,
                                   phi[first_10min].values, p0=[120], bounds=(5, 5000))
                row["tau_dry"] = float(tau[0])
            except RuntimeError:
                row["tau_dry"] = np.nan
            # 停止の0.5・1・3・5・8分後（前後30秒）の φ と r の中央値
            for minute in (0.5, 1, 3, 5, 8):
                near = (after.t_post >= minute * 60 - 30) & (after.t_post < minute * 60 + 30)
                row[f"phi_{minute}min"] = float(phi[near].median()) if near.any() else np.nan
                row[f"r_{minute}min"] = float(remaining[near].median()) if near.any() else np.nan
            # 図のために、停止後と噴霧中の曲線を残す
            curves.append(pd.DataFrame({"date": date, "run": run_number, "pos": position, "box": row["box"],
                                        "t_post": after.t_post.values, "phi": phi.values, "r": remaining.values,
                                        "theta": temperature_recovery.values}))
            curves.append(pd.DataFrame({"date": date, "run": run_number, "pos": position, "box": row["box"],
                                        "t_rel": during.t_rel.values, "phi_on": phi_during.values}))
        rows.append(row)
    by_series = pd.DataFrame(rows)
    by_series.to_csv(CSV_DIR / "re_instant_h_runs.csv", index=False)
    curves = pd.concat(curves, ignore_index=True)
    # 停止（開始）時刻は10秒の刻みとずれているので、中央値をとるときは10秒の幅にまとめる
    curves["tb_post"] = (curves.t_post / 10).round() * 10
    curves["tb_rel"] = (curves.t_rel / 10).round() * 10
    curves.to_csv(CSV_DIR / "re_instant_h_curves.csv", index=False)
    usable_series = by_series[by_series.ok]
    pd.set_option("display.width", 220)
    print("系列:", len(by_series), " うち h の変化が十分な系列:", len(usable_series))
    print("\n== 中央値（前側、容器ごと）")
    columns = ["h_pre", "h_mist", "t63_on", "t90_on", "t63_on_q", "t63_on_Ts", "t50_off", "t37_off", "tau_dry",
               "t50_off_r", "t63_off_Ts", "phi_0.5min", "phi_1min", "phi_3min", "phi_5min", "r_0.5min", "r_1min",
               "r_3min", "r_5min"]
    print(usable_series.groupby("box")[columns].median().round(2).T.to_string())
    print("\n== 日ごとの中央値（τ_dry [秒]）")
    print(usable_series.groupby(["date", "box"]).tau_dry.median().unstack().round(0).to_string())
    print(usable_series.groupby(["date", "box"])[["t50_off", "t37_off"]].median().unstack().round(0).to_string())

    # 停止後の中央値の曲線に、速い成分と遅い成分の2つの指数関数を当てはめる
    after_curves = curves.dropna(subset=["t_post"])
    two_component = []
    for box in ["A（ポリエステル）", "B（綿）"]:
        for variable in ["phi", "r"]:
            # 容器ごとに停止後の φ・r の中央値の曲線を作り、f·exp(−t/τ1) + (1 − f)·exp(−t/τ2) を当てはめる
            median_curve = after_curves[after_curves.box == box].groupby("tb_post")[variable].median()
            median_curve = median_curve[(median_curve.index <= 600) & (median_curve.index >= 0)]

            def two_exponentials(t, fast_fraction, tau_fast, tau_slow):
                return fast_fraction * np.exp(-t / tau_fast) + (1 - fast_fraction) * np.exp(-t / tau_slow)

            (fast_fraction, tau_fast, tau_slow), _ = curve_fit(two_exponentials, median_curve.index.values,
                                                               median_curve.values, p0=[0.4, 15, 200],
                                                               bounds=([0, 1, 20], [1, 60, 5000]))
            two_component.append(dict(box=box, var=variable, fast_frac=fast_fraction, tau_fast=tau_fast,
                                      tau_slow=tau_slow))
    two_component = pd.DataFrame(two_component)
    two_component.to_csv(CSV_DIR / "re_instant_h_fit2.csv", index=False)
    print("\n== 停止後の中央値の曲線：速い成分の割合と時定数 [秒]")
    print(two_component.round(2).to_string(index=False))

    # 同じ回で A と B を比べる（位置平均）。回は日の中で似るので、日の中央値どうしでも比べる
    paired = usable_series.groupby(["date", "run", "box"]).tau_dry.mean().unstack().dropna()
    log_ratio = np.log(paired.iloc[:, 1] / paired.iloc[:, 0])   # log(B/A)
    print("\n同じ回で τ_dry(B) > τ_dry(A):", int((log_ratio > 0).sum()), "/", len(log_ratio),
          " 比 B/A の中央値:", round(float(np.exp(log_ratio.median())), 2))
    by_day_ratio = log_ratio.groupby("date").median()
    print("日ごと（中央値）で B > A:", int((by_day_ratio > 0).sum()), "/", len(by_day_ratio), " 符号検定 p =",
          round(stats.binomtest(int((by_day_ratio > 0).sum()), len(by_day_ratio)).pvalue, 3))
    print(by_day_ratio.round(2).to_dict())

    # 乾きの速さと外気：日ごとに τ_dry の中央値と外気の量をまとめ、順位相関を、すべての並べ方で検定する（7日なら5,040通り）
    by_day = usable_series.groupby("date").agg(tau=("tau_dry", "median"), dep=("dep", "first"), G=("G", "median"),
                                               V=("V", "median"), Twb=("Twb", "first"))
    print("\n== 日ごとの τ_dry と外気の量（日の中央値どうしの順位相関、正確な並べ替え検定）")
    for column in ["dep", "G", "V", "Twb"]:
        rho = stats.spearmanr(by_day.tau, by_day[column]).statistic
        permuted = [stats.spearmanr(by_day.tau.values, np.array(p)).statistic
                    for p in itertools.permutations(by_day[column].values)]
        p_value = np.mean(np.abs(permuted) >= abs(rho) - 1e-12)
        print(f"  {column}: rho = {rho:.2f}, p = {p_value:.3f}")
    print(by_day.round(2).to_string())

    # ---------------- 図 ----------------
    setup_figure_style("plain", font_size=13)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8))
    # (a) 例：9/19 第4回（10分噴霧）の P1
    example = panel[(panel.date == "2025-09-19") & (panel.run == 4) & (panel.pos == 1)].sort_values("t_rel")
    panel_ax = axes[0]
    panel_ax.plot(example.t_rel / 60, example.h, color="#00927F", lw=1.4, label="h(t) = q/(Ts − Twb)")
    panel_ax.set_ylabel("h(t) [W/(m²K)]")
    panel_ax.set_xlabel("噴霧開始からの時間 [分]")
    temperature_axis = panel_ax.twinx()
    temperature_axis.plot(example.t_rel / 60, example.Ts, color="#C2650E", lw=1.0, ls="--", label="Ts")
    temperature_axis.set_ylabel("Ts [℃]", color="#C2650E")
    stop_minute = example.t_rel[example.t_post >= 0].iloc[0] / 60   # 停止の時刻（分）。噴霧中を青く塗る
    panel_ax.axvspan(0, stop_minute, color="#2F6DB5", alpha=0.08)
    panel_ax.set_title("(a) 9/19 第4回 P1（A前）", fontsize=13)
    panel_ax.legend(loc="upper right", fontsize=11, frameon=False)
    # (b) 停止後：φ(t) と r(t) の中央値
    panel_ax = axes[1]
    for box, color in [("A（ポリエステル）", "#2F6DB5"), ("B（綿）", "#B03A5B")]:
        median_curves = after_curves[after_curves.box == box].groupby("tb_post")[["phi", "r"]].median()
        median_curves = median_curves[median_curves.index <= 600]
        panel_ax.plot(median_curves.index / 60, median_curves.phi, color=color, lw=1.6, label=f"φ(t)  h から  {box}")
        panel_ax.plot(median_curves.index / 60, median_curves.r, color=color, lw=1.0, ls=":", label=f"r(t)  熱流束から  {box}")
    panel_ax.axhline(0, color="#999", lw=0.6)
    panel_ax.set_xlabel("停止からの時間 [分]")
    panel_ax.set_ylabel("噴霧の終わり＝1、噴霧前＝0")
    panel_ax.set_title("(b) 停止後の戻り方（前側の中央値）", fontsize=13)
    panel_ax.legend(fontsize=10, frameon=False)
    # (c) τ_dry：横軸に容器A、縦軸に容器B（両対数）。破線より上なら、B の方が乾きが遅い
    panel_ax = axes[2]
    panel_ax.scatter(paired.iloc[:, 0], paired.iloc[:, 1], s=22, color="#172B36")
    limits = [10, max(paired.values.max(), 100) * 1.2]
    panel_ax.plot(limits, limits, color="#999", lw=0.8, ls="--")
    panel_ax.set_xscale("log"); panel_ax.set_yscale("log")
    panel_ax.set_xlim(limits); panel_ax.set_ylim(limits)
    panel_ax.set_xlabel("τ_dry 容器A（ポリエステル） [秒]")
    panel_ax.set_ylabel("τ_dry 容器B（綿） [秒]")
    panel_ax.set_title("(c) 乾きの時定数（同じ回の前側）", fontsize=13)
    fig.tight_layout()
    fig.savefig(REANALYSIS_FIGURE_DIR / "re_instant_h.png", dpi=200)
    plt.close(fig)
    print("saved")


PARTS = {"1": build_panel, "2": compare_nested_models, "3": physics_and_within_between, "4": multiverse,
         "5": instantaneous_heat_transfer}

if __name__ == "__main__":
    REANALYSIS_FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    # 引数で節の番号を選べる（何も付けなければ 1〜5 をすべて順に）
    for part in (sys.argv[1:] or list(PARTS)):
        PARTS[part]()
