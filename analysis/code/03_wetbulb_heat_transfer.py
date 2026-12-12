"""噴霧中の熱流束と湿球温度：q = h (Ts − Twb) で表せるか

考え方
  ミストで濡れた服の外側は、蒸発で冷えて外気の湿球温度 Twb に近づく。すると、センサー面（服の内側）から
  外へ流れる熱は、センサー面の温度 Ts と Twb の差に比例するはず：
      q = h · (Ts − Twb)     h：見かけの熱伝達率 [W/(m²K)]
  気温 Ta との差（Ts − Ta）や、ほかの外気の量と比べて、どれがいちばんよく説明できるかを調べる。

手順
  1. 噴霧前からの増加 Δq と外気条件（v0.1 の見方。features.csv を使う）
  2. 噴霧中の熱流束そのものと湿球温度差（卒論の主な結果）：h を求め、1日抜きの交差検証で式を比べる
  3. 補助の確認：送風だけの区間に効果が見えるか／9/26（使っていない日）に h をそのまま当てはめる

入力   results/csv/features.csv、results/csv/timing_check.csv、元データ（GL840・GL820・温湿度計）
出力   1. wetbulb_cv.csv, wetbulb_k.csv, figures/wetbulb_scatter.png
       2. mist_phase_points.csv（噴霧中の点。ほかの多くの解析が使う）, h_wet_by_day.csv, h_wet_cv.csv, h_wet_by_pos.csv
       3. fan_only_check.csv, holdout_0926.csv
卒論   第6章（噴霧中の熱流束と湿球温度差、9/26 での確認）
実行   .venv/bin/python analysis/code/03_wetbulb_heat_transfer.py

記号（表の列名もこの記号のまま）
  q   熱流束 [W/m²]          Ts  センサー面の温度 [°C]    Tin 容器側の温度（GL820）[°C]
  Ta  外気の気温 [°C]        RH  相対湿度 [%]             Twb 外気の湿球温度 [°C]
  w   重み（1つの系列＝噴霧回 × 位置の重みの合計が1）
"""
from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from data_loading import read_gl820, read_gl840, read_thermohygrometers
from psychrometrics import wet_bulb_temperature
from settings import (BACK_POSITIONS, CSV_DIR, DAY_0926, FIGURE_DIR, FRONT_POSITIONS, POSITION_LABELS,
                      SPRAY_INTERVALS_0926, setup_figure_style)
from spray_runs import read_clock_offsets, read_features, read_spray_notes, runs_from_features, spray_intervals_0926
from statistics_tools import slope_through_origin


# ============================================================================
# 1. 噴霧前からの増加 Δq と外気条件
# ============================================================================
def compare_increase_with_weather() -> None:
    """噴霧中の熱流束の増加 Δq（features.csv の dq_mist）を、どの外気の量がいちばんよく説明するかを比べる。

    仮説：Δq ≈ k_j (T0 − Twb)。T0 は噴霧前のセンサー面の温度（服の内側＝皮膚に相当）。
    比べる量：気温、湿度、飽差、湿球温度差（Ta − Twb）、定数だけ。検証は1日を丸ごと抜く交差検証。
    （後で分かったこと：噴霧前の値が前の回の濡れ残りで汚れるので、卒論では 2. の「熱流束そのもの」を主に使う）
    """
    features = pd.read_csv(CSV_DIR / "features.csv")
    # 説明変数の候補：x_Tswb＝噴霧前のセンサー面の温度 − 外気の湿球温度、x_dTwb＝気温 − 湿球温度（湿球温度差）、
    # x_VPD＝飽差、x_Ta＝気温、x_RHdef＝100 − 相対湿度
    features["x_Tswb"] = features["T0"] - features["Twb"]
    features["x_dTwb"] = features["Ta"] - features["Twb"]
    features["x_VPD"] = features["VPD"]
    features["x_Ta"] = features["Ta"]
    features["x_RHdef"] = 100 - features["RH"]
    target = "dq_mist"  # 目的変数：噴霧中の熱流束の増加 Δq
    # 比べるモデル：名前 → (説明変数, 切片を入れるか)。None は位置ごとの平均だけ（説明変数なし）
    models = {
        "定数（位置別平均）": None,
        "k(Ts0−Twb) 原点通過": ("x_Tswb", False),
        "a+k(Ts0−Twb)": ("x_Tswb", True),
        "k(Ta−Twb) 原点通過": ("x_dTwb", False),
        "a+k(Ta−Twb)": ("x_dTwb", True),
        "a+k·飽差": ("x_VPD", True),
        "a+k·気温": ("x_Ta", True),
        "a+k(100−RH)": ("x_RHdef", True),
    }

    def fit_and_predict(train, test, spec):
        """学習データで位置（P1〜P8）ごとに係数を決め、テストデータの Δq を予測する。"""
        prediction = pd.Series(index=test.index, dtype=float)
        for position in range(1, 9):
            train_pos, test_pos = train[train.pos == position], test[test.pos == position]
            if spec is None:
                prediction[test_pos.index] = train_pos[target].mean()
                continue
            variable, with_intercept = spec
            # 切片ありなら [1, x]、原点通過なら [x] を並べて、最小二乗で係数を求める
            design_train = (np.c_[np.ones(len(train_pos)), train_pos[variable]] if with_intercept
                            else train_pos[[variable]].values)
            coefficients = np.linalg.lstsq(design_train, train_pos[target].values, rcond=None)[0]
            design_test = (np.c_[np.ones(len(test_pos)), test_pos[variable]] if with_intercept
                           else test_pos[[variable]].values)
            prediction[test_pos.index] = design_test @ coefficients
        return prediction

    rows = []
    # モデルごとに、1日ずつ抜いて残りの日で係数を決め、抜いた日を予測する（日をまたいだ予測の力を見る）
    for name, spec in models.items():
        prediction = pd.Series(index=features.index, dtype=float)
        for held_out_day in features.date.unique():
            train, test = features[features.date != held_out_day], features[features.date == held_out_day]
            prediction[test.index] = fit_and_predict(train, test, spec)
        error = features[target] - prediction
        # 全位置・前側・後側に分けて、予測誤差の RMSE・MAE・R² を求める
        for group, selected in [("全位置", features.pos > 0), ("前側 P1,2,7,8", features.pos.isin(FRONT_POSITIONS)),
                                ("後側 P3-6", features.pos.isin(BACK_POSITIONS))]:
            group_error = error[selected]
            observed = features[target][selected]
            rows.append(dict(model=name, group=group, RMSE=np.sqrt((group_error ** 2).mean()), MAE=group_error.abs().mean(),
                             R2=1 - (group_error ** 2).sum() / ((observed - observed.mean()) ** 2).sum()))
    cross_validation = pd.DataFrame(rows)
    cross_validation.to_csv(CSV_DIR / "wetbulb_cv.csv", index=False)
    pd.set_option("display.width", 200)
    print(cross_validation.pivot_table(index="model", columns="group", values="RMSE").round(1).sort_values("全位置"))
    print(cross_validation.pivot_table(index="model", columns="group", values="R2").round(2)
          .sort_values("全位置", ascending=False))

    # 全データでの k（位置ごと、原点を通る）と、日を単位にしたブートストラップの95%区間
    slopes = []
    rng = np.random.default_rng(0)
    days = features.date.unique()
    for position in range(1, 9):
        series = features[features.pos == position]
        # 原点を通る直線 Δq = k·x の最小二乗解：k = Σxy / Σx²
        k = (series.x_Tswb * series[target]).sum() / (series.x_Tswb ** 2).sum()
        bootstrap = []
        # 日を単位に、重複を許して日を選び直す（ブートストラップ）のを2000回くり返し、k の95%区間を求める
        for _ in range(2000):
            picked_days = rng.choice(days, len(days), replace=True)
            resampled = pd.concat([series[series.date == day] for day in picked_days])
            bootstrap.append((resampled.x_Tswb * resampled[target]).sum() / (resampled.x_Tswb ** 2).sum())
        slopes.append(dict(pos=position, label=POSITION_LABELS[position - 1], k=k,
                           lo=np.percentile(bootstrap, 2.5), hi=np.percentile(bootstrap, 97.5), n=len(series)))
    slopes = pd.DataFrame(slopes)
    slopes.to_csv(CSV_DIR / "wetbulb_k.csv", index=False)
    print(slopes.round(2))

    # 図：横軸 T0 − Twb、縦軸 Δq。噴霧回ごとに、前側（左）・後側（右）の位置で平均した点を1つ描く
    fig, ax = plt.subplots(1, 2, figsize=(13, 5.2))
    day_colors = dict(zip(sorted(features.date.unique()), plt.cm.tab10.colors))
    for group, selected, panel in [("前側 P1,P2,P7,P8", features.pos.isin(FRONT_POSITIONS), ax[0]),
                                   ("後側 P3–P6", features.pos.isin(BACK_POSITIONS), ax[1])]:
        by_run = features[selected].groupby(["date", "run"]).agg(x=("x_Tswb", "mean"), y=(target, "mean")).reset_index()
        for date, day_runs in by_run.groupby("date"):
            panel.scatter(day_runs.x, day_runs.y, color=day_colors[date], label=date[5:], s=40)
        # 原点を通る直線を重ねる
        k = (by_run.x * by_run.y).sum() / (by_run.x ** 2).sum()
        x_line = np.linspace(0, by_run.x.max() * 1.05, 10)
        panel.plot(x_line, k * x_line, "k--", lw=1, label=f"Δq = {k:.1f}·(Ts0−Twb)")
        panel.set_xlabel("噴霧前センサー温度 − 外気湿球温度  Ts0−Twb [K]")
        panel.set_ylabel("噴霧中の熱流束増加 Δq [W/m²]")
        panel.set_title(group + "（各点は1回の噴霧、位置平均）")
        panel.grid(alpha=0.3); panel.set_xlim(0, None); panel.set_ylim(0, None)
        panel.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "wetbulb_scatter.png", dpi=120)
    plt.close(fig)


# ============================================================================
# 2. 噴霧中の熱流束そのものと湿球温度差（h）
# ============================================================================
def fit_heat_transfer_coefficient() -> None:
    """噴霧中の熱流束（基準を引かない値）を q = h (Ts − Twb) で表し、h を求めて、ほかの式と比べる。

    1. の Δq は、基準（噴霧前の値）が前の回の濡れ残りで汚れるため、日の中では Δq の傾きが装置の 1/R_in（約30）に
    引っ張られた。ここでは噴霧中の熱流束そのものを使う。
      q(t) = h_j · (Ts(t) − Twb)          … 外側（濡れた服 → 外気）
      q    = (Tin − Twb) / (R_in + 1/h)   … 内側と直列にした予測式（噴霧中の Ts を使わない）
    対象：噴霧開始の2分後〜停止の10秒前（10秒中央値）。立ち上がりの途中を除くため。
    """
    features = read_features()
    # 噴霧回の一覧：補正後の時刻、外気の湿球温度・気温・湿度、噴霧時間（呼び）
    runs = runs_from_features(features, Twb="Twb", Ta="Ta", RH="RH", dur="dur_min")
    point_tables = []
    for date, day_runs in runs.groupby("date"):
        logger_10s = read_gl840(date).resample("10s").median()
        inner_logger_10s = read_gl820(date).resample("10s").median()
        for _, run in day_runs.iterrows():
            # 噴霧開始の2分後〜停止の10秒前を切り出す
            window = logger_10s[run.t_on + pd.Timedelta("2min"): run.t_off - pd.Timedelta("10s")]
            # GL820 の値を、GL840 の時刻にいちばん近いもので合わせる
            inner_window = inner_logger_10s.reindex(window.index, method="nearest")
            for position in range(1, 9):
                point_tables.append(pd.DataFrame({
                    "time": window.index, "date": date, "run": run.run, "pos": position,
                    "q": window[f"q{position}"].values, "Ts": window[f"T{position}"].values,
                    "Tin": inner_window[f"CH{position}"].values, "Twb": run.Twb, "Ta": run.Ta, "RH": run.RH}))
    points = pd.concat(point_tables).dropna().reset_index(drop=True)
    # 1つの系列（噴霧回 × 位置）の重みの合計を1にする
    points["w"] = 1 / points.groupby(["date", "run", "pos"]).q.transform("size")
    points.to_csv(CSV_DIR / "mist_phase_points.csv", index=False)

    def slope(series, x_column):
        """位置ごと・日ごとの h（重み付き、原点を通る比例）"""
        return slope_through_origin(series[x_column], series.q, series.w)

    # 説明変数：x_wb＝Ts − Twb（湿球）、x_db＝Ts − Ta（気温）、
    # x_in_wb・x_in_db＝噴霧中の Ts の代わりに容器側の Tin を使ったもの
    points["x_wb"] = points.Ts - points.Twb
    points["x_db"] = points.Ts - points.Ta
    points["x_in_wb"] = points.Tin - points.Twb
    points["x_in_db"] = points.Tin - points.Ta
    # 位置 × 日の表にして、h が日によってどれだけ変わるかを見る
    h_by_day = points.groupby(["pos", "date"]).apply(lambda s: slope(s, "x_wb"), include_groups=False).unstack()
    h_by_day.index = [f"P{p} {POSITION_LABELS[p - 1]}" for p in h_by_day.index]
    pd.set_option("display.width", 200)
    print("h_wet [W/m2K] = q / (Ts − Twb)  位置 × 日")
    print(h_by_day.round(1))
    # 日の間の変動係数＝標準偏差 ÷ 平均（位置ごと）
    variation = h_by_day.std(axis=1) / h_by_day.mean(axis=1)
    print("日間の変動係数:", variation.round(2).to_dict())
    h_by_day.to_csv(CSV_DIR / "h_wet_by_day.csv")

    def intercept_and_slope(series, x_column):
        """切片つきの重み付き最小二乗 q = a + b x の [a, b]"""
        sqrt_weights = np.sqrt(series.w.values)
        design = np.c_[np.ones(len(series)), series[x_column].values] * sqrt_weights[:, None]
        return np.linalg.lstsq(design, series.q.values * sqrt_weights, rcond=None)[0]

    # 1日抜きの交差検証で比べる式：名前 → (説明変数, 切片を入れるか)。None は位置ごとの平均値
    # 切片つきの2行は、原点を通るという仮定に結果が左右されないかの確認（2026-12-03 追加）
    models = {
        "位置ごとの平均値": (None, False),
        "h(Ts − Twb)  湿球": ("x_wb", False),
        "h(Ts − Ta)  気温": ("x_db", False),
        "(Tin − Twb)/R  噴霧中Ts不要": ("x_in_wb", False),
        "(Tin − Ta)/R  噴霧中Ts不要": ("x_in_db", False),
        "a + h(Ts − Twb)  湿球・切片つき": ("x_wb", True),
        "a + h(Ts − Ta)  気温・切片つき": ("x_db", True),
    }
    rows = []
    for name, (x_column, with_intercept) in models.items():
        prediction = pd.Series(index=points.index, dtype=float)
        # 1日ずつ抜き、位置ごとに残りの日で係数を決めて、抜いた日の熱流束を予測する
        for held_out_day in points.date.unique():
            for position in range(1, 9):
                train = points[(points.date != held_out_day) & (points.pos == position)]
                test = points[(points.date == held_out_day) & (points.pos == position)]
                if x_column is None:
                    prediction[test.index] = np.average(train.q, weights=train.w)
                elif with_intercept:
                    a, b = intercept_and_slope(train, x_column)
                    prediction[test.index] = a + b * test[x_column]
                else:
                    prediction[test.index] = slope(train, x_column) * test[x_column]
        # 前側・後側・全体に分けて、重み付きの RMSE と R² を求める
        for group, selected in [("前側", points.pos.isin(FRONT_POSITIONS)), ("後側", points.pos.isin(BACK_POSITIONS)),
                                ("全体", points.pos > 0)]:
            error = (points.q - prediction)[selected]
            weights = points.w[selected]
            observed = points.q[selected]
            rows.append(dict(model=name, group=group, RMSE=np.sqrt(np.average(error ** 2, weights=weights)),
                             R2=1 - np.average(error ** 2, weights=weights)
                             / np.average((observed - np.average(observed, weights=weights)) ** 2, weights=weights)))
    cross_validation = pd.DataFrame(rows)
    cross_validation.to_csv(CSV_DIR / "h_wet_cv.csv", index=False)
    print(cross_validation.pivot_table(index="model", columns="group", values="RMSE").round(1))
    print(cross_validation.pivot_table(index="model", columns="group", values="R2").round(2))

    # 位置ごとの h（全日）と、日を単位にしたブートストラップの95%区間
    rng = np.random.default_rng(0)
    days = points.date.unique()
    rows = []
    for position in range(1, 9):
        series = points[points.pos == position]
        h = slope(series, "x_wb")
        conductance_from_container = slope(series, "x_in_wb")
        bootstrap = []
        # 日を単位に選び直すブートストラップを1000回くり返す
        for _ in range(1000):
            picked_days = rng.choice(days, len(days))
            resampled = pd.concat([series[series.date == day] for day in picked_days])
            bootstrap.append(slope(resampled, "x_wb"))
        # R_total＝1/(Tin を使った式の係数)：容器〜外気の全体の熱抵抗、R_out＝1/h：服の外側の熱抵抗、
        # R_in_implied＝その差：容器〜センサーの熱抵抗（推定）
        rows.append(dict(pos=position, label=POSITION_LABELS[position - 1], h_wet=h,
                         lo=np.percentile(bootstrap, 2.5), hi=np.percentile(bootstrap, 97.5),
                         R_total=1 / conductance_from_container, R_out=1 / h,
                         R_in_implied=1 / conductance_from_container - 1 / h))
    h_by_position = pd.DataFrame(rows)
    h_by_position.to_csv(CSV_DIR / "h_wet_by_pos.csv", index=False)
    print(h_by_position.round(3).to_string())
    # 前側4位置をまとめた h
    front = points[points.pos.isin(FRONT_POSITIONS)]
    print("前側まとめ h =", round(slope(front, "x_wb"), 2))


# ============================================================================
# 3. 補助の確認
# ============================================================================
def check_fan_only_and_0926() -> None:
    """(a) メモの広い時間帯（噴霧の3〜5分前から送風だけをしていた区間）に、熱流束の跳ねが見えるか。
    (b) 9/26（メモがなく、主な解析に使っていない日）に、2. で決めた位置ごとの h をそのまま当てはめる。"""
    # ---- (a) 送風だけの区間 ----
    notes = read_spray_notes()
    clock_offsets = read_clock_offsets()
    rows = []
    # メモに広い時間帯（wide_start）がある回だけを見る
    for date, day_notes in notes[notes.wide_start.notna()].groupby("date"):
        logger_1s = read_gl840(date)
        offset = pd.Timedelta(seconds=clock_offsets.get(date, 0.0))
        # 前側4位置の熱流束の平均を、10秒の移動中央値でならす
        front_heat_flux = logger_1s[[f"q{p}" for p in FRONT_POSITIONS]].mean(axis=1).rolling(10, center=True).median()
        for _, note in day_notes.iterrows():
            fan_start = pd.Timestamp(f"{date} {note.wide_start}") + offset
            spray_start = pd.Timestamp(f"{date} {note.mist_start}") + offset
            # 送風の開始から噴霧開始までが2分より短い回は除く
            if spray_start - fan_start < pd.Timedelta("2min"):
                continue
            # 送風だけの区間と噴霧開始の直後のそれぞれで、熱流束の20秒差分の最大値（跳ね）を比べる
            change_20s = front_heat_flux.diff(20)
            rows.append(dict(date=date, run=note.run,
                             pre_jump=change_20s[fan_start - pd.Timedelta("60s"): spray_start - pd.Timedelta("10s")].max(),
                             mist_jump=change_20s[spray_start - pd.Timedelta("10s"): spray_start + pd.Timedelta("60s")].max()))
    fan_only = pd.DataFrame(rows)
    fan_only.to_csv(CSV_DIR / "fan_only_check.csv", index=False)
    print("送風だけの区間の跳ね（中央値）:", round(fan_only.pre_jump.median(), 1), " 噴霧開始時:",
          round(fan_only.mist_jump.median(), 1), " n=", len(fan_only))

    # ---- (b) 9/26 ----
    logger_10s = read_gl840(DAY_0926).resample("10s").median()
    sensors = read_thermohygrometers(DAY_0926)
    h_by_position = pd.read_csv(CSV_DIR / "h_wet_by_pos.csv").set_index("pos")
    rows = []
    # start_text・stop_text は「時:分:秒」の文字列（holdout_0926.csv の on・off 列に書く）
    for (spray_on, spray_off), (start_text, stop_text) in zip(spray_intervals_0926(), SPRAY_INTERVALS_0926):
        # 外気は温湿度計 C の、噴霧開始5分前〜停止の中央値。T2_soaked はミストを浴びた T2 の気温（参考）
        ambient = sensors["C"][spray_on - pd.Timedelta("5min"): spray_off]
        air_temperature, humidity = ambient.air.median(), ambient.rh.median()
        wet_bulb = float(wet_bulb_temperature(air_temperature, humidity))
        # 噴霧開始の90秒後〜停止の10秒前の中央値を使い、2. で求めた位置ごとの h で q = h(Ts − Twb) を予測する
        window = logger_10s[spray_on + pd.Timedelta("90s"): spray_off - pd.Timedelta("10s")]
        for position in range(1, 9):
            sensor_temperature = window[f"T{position}"].median()
            rows.append(dict(on=start_text, off=stop_text, pos=position, Ta=air_temperature, RH=humidity, Twb=wet_bulb,
                             T2_soaked=sensors["T2"][spray_on:spray_off].air.median(),
                             q=window[f"q{position}"].median(), Ts=sensor_temperature,
                             pred=h_by_position.loc[position, "h_wet"] * (sensor_temperature - wet_bulb)))
    holdout = pd.DataFrame(rows)
    holdout.to_csv(CSV_DIR / "holdout_0926.csv", index=False)
    for group, selected in [("前側", holdout.pos.isin(FRONT_POSITIONS)), ("後側", holdout.pos.isin(BACK_POSITIONS))]:
        subset = holdout[selected]
        print(f"9/26 {group}: 実測 {subset.q.mean():.0f} / 予測 {subset.pred.mean():.0f} W/m2, "
              f"RMSE {np.sqrt(((subset.q - subset.pred) ** 2).mean()):.0f}")


if __name__ == "__main__":
    setup_figure_style("plain")
    compare_increase_with_weather()
    fit_heat_transfer_coefficient()   # mist_phase_points.csv と h_wet_by_pos.csv を作る（3. が使う）
    check_fan_only_and_0926()
