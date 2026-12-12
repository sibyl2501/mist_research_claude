"""装置とセンサーの確認：室内の基準測定、装置の熱の伝わり方、熱流束センサーの対応

目的
  ミストの効果を読む前に、測る道具そのものの性質を確かめる。
  1. 室内の基準測定（10/24・10/28、ミストなし）：熱流束のゼロ点と、構成を変えたときの段差
  2. 装置の熱の伝わり方：容器側の温度 Tin とセンサー面の温度 Ts から熱流束を説明する「内側の熱収支モデル」と、
     予備解析（preliminary/、ChatGPT）の経験式 M1・M2 を、1日抜きの交差検証で比べる
  3. 熱流束センサーの感度定数と位置の対応：感度定数の並び（どのセンサーがどの組か）が正しいかを、
     室内の一様な状態の電圧の比で確かめ、並びを変えたときに h がどれだけ変わるかを見る

入力   元データ（GL840・GL820）、results/csv/features.csv、results/csv/mist_phase_points.csv
       （mist_phase_points.csv は 03_wetbulb_heat_transfer.py が作る。3. で使う）
出力   1. indoor_phases.csv（ゼロ点と段ごとの値。08_clothing_water_model.py などが使う）, figures/indoor.png
       2. timeseries_windows.csv, timeseries_cv.csv, timeseries_coef.csv
       3. sensor_order_indoor.csv, sensor_order_check.csv, sensor_order_summary.csv
卒論   第8章（室内の基準測定、センサーのばらつき、装置の熱特性）、第4章（センサーの対応）
実行   .venv/bin/python analysis/code/04_device_and_sensor_checks.py
"""
from __future__ import annotations

import itertools

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from data_loading import HEAT_FLUX_SENSITIVITY, read_gl820, read_gl840
from settings import CSV_DIR, FIGURE_DIR, FRONT_POSITIONS, INDOOR_DAYS, POSITION_LABELS, setup_figure_style
from spray_runs import read_features, runs_from_features
from statistics_tools import summarize_wetbulb_fit


# ============================================================================
# 1. 室内の基準測定
# ============================================================================
def analyse_indoor_measurements() -> None:
    """室内（ミストなし）の2日について、熱流束のゼロ点と、段差（構成を変えた時刻）ごとの準定常の値を求める。

    ゼロ点：記録の最初の4分（装置全体がほぼ室温で、熱が流れていないはずの時）の熱流束の中央値。
    段差　：8か所の平均熱流束が大きく跳んだ時刻。段ごとに、終わりの10分（準定常）の値を求める。
    """
    rows = []
    fig, axes = plt.subplots(2, 2, figsize=(14, 8), sharey="row")
    # 室内測定の2日それぞれについて、段差を探し、段ごとの値を求めて、図の1列に描く
    for column, date in enumerate(INDOOR_DAYS):
        logger_1s = read_gl840(date)
        # 30秒の移動中央値でならし、8か所の熱流束の平均を作る
        smooth = logger_1s.rolling(30, center=True).median()
        mean_heat_flux = smooth[[f"q{p}" for p in range(1, 9)]].mean(axis=1)
        # 段差の候補：30秒差分の平均熱流束が 12 W/m² を超えて跳んだ点。5分以内に続く候補は最初の1つにまとめる
        jump = mean_heat_flux.diff(30).abs()
        candidates = jump[jump > 12]
        steps = []
        for time in candidates.index:
            if not steps or (time - steps[-1]) > pd.Timedelta("5min"):
                steps.append(time)
        # 立ち上げ直後（最初の40分）の変化は段差とみなさない
        steps = [s for s in steps if s > logger_1s.index[0] + pd.Timedelta("40min")]
        print(date, "段差:", [s.strftime("%H:%M:%S") for s in steps])
        # ゼロ点：最初の4分（240点）の中央値
        first_4min = logger_1s.iloc[:240]
        zero_offset = {p: first_4min[f"q{p}"].median() for p in range(1, 9)}
        # 各段の終わりの10分（段の終わりの10分前〜1分前）を準定常とみなす
        edges = [logger_1s.index[0]] + steps + [logger_1s.index[-1]]
        for phase in range(len(edges) - 1):
            phase_start, phase_end = edges[phase], edges[phase + 1]
            steady = logger_1s[phase_end - pd.Timedelta("10min"): phase_end - pd.Timedelta("1min")]
            for position in range(1, 9):
                minutes = (steady.index - steady.index[0]).total_seconds() / 60
                # 位置ごとに、温度・熱流束の中央値、熱流束のばらつき、温度の傾き dTdt [°C/分]、ゼロ点を1行にする
                rows.append(dict(date=date, phase=phase + 1, start=phase_start.strftime("%H:%M"),
                                 end=phase_end.strftime("%H:%M"), pos=position,
                                 T=steady[f"T{position}"].median(), q=steady[f"q{position}"].median(),
                                 q_sd=steady[f"q{position}"].std(),
                                 dTdt=np.polyfit(minutes, steady[f"T{position}"], 1)[0], zero=zero_offset[position]))
        # 上の段に温度、下の段に熱流束を描き、見つけた段差を点線で示す
        for position in range(1, 9):
            axes[0, column].plot(smooth.index, smooth[f"T{position}"], lw=0.8,
                                 label=f"P{position} {POSITION_LABELS[position - 1]}")
            axes[1, column].plot(smooth.index, smooth[f"q{position}"], lw=0.8)
        for panel in axes[:, column]:
            for step in steps:
                panel.axvline(step, c="k", ls=":")
            panel.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M")); panel.grid(alpha=0.3)
        axes[0, column].set_title(f"{date}（室内・ミストなし）")
    axes[0, 0].set_ylabel("センサー温度 [°C]"); axes[1, 0].set_ylabel("熱流束 [W/m²]")
    axes[0, 1].legend(fontsize=8, ncol=2)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "indoor.png", dpi=110); plt.close(fig)
    phases = pd.DataFrame(rows)
    phases.to_csv(CSV_DIR / "indoor_phases.csv", index=False)
    pd.set_option("display.width", 200)
    # 段 × 位置の表にして、熱流束・温度・温度の傾き・ゼロ点を表示する
    print(phases.pivot_table(index=["date", "phase", "start", "end"], columns="pos", values="q").round(1))
    print(phases.pivot_table(index=["date", "phase", "start", "end"], columns="pos", values="T").round(2))
    print(phases.pivot_table(index=["date", "phase"], columns="pos", values="dTdt").round(3))
    print("zero offsets"); print(phases.groupby(["date", "pos"]).zero.first().unstack().round(1))


# ============================================================================
# 2. 装置の熱の伝わり方（内側の熱収支モデル）
# ============================================================================
def compare_inner_heat_balance_models() -> None:
    """熱流束の時系列を説明する式を、1日抜きの交差検証で比べる。

      内側の熱収支モデル（位置ごと）： q = a + (Tin − Ts)/R + C·(−dTs/dt)
        Tin：GL820 の CH（容器側の温度と推定）、R：容器〜センサーの熱抵抗 [m²K/W]、C：その熱容量 [J/(m²K)]
      予備解析の経験式（噴霧前を基準にした差分）：
        M1：dq = a + b·theta、M2：M1 に冷える速さ v を足す（theta：噴霧前からの温度の下がり、dq：熱流束の増え）
    """
    features = read_features()
    # 噴霧回の一覧（日付・回・補正後の開始と停止の時刻）
    runs = runs_from_features(features)
    series_tables = []
    for date, day_runs in runs.groupby("date"):
        # GL840 と GL820（CH1〜8）を10秒ごとの中央値にして、時刻で横に並べる
        logger_10s = read_gl840(date).resample("10s").median()
        inner_logger_10s = read_gl820(date).resample("10s").median()
        logger_10s = logger_10s.join(inner_logger_10s[[f"CH{k}" for k in range(1, 9)]], how="left")
        spray_starts = list(day_runs.t_on)
        for _, run in day_runs.iterrows():
            # 解析区間の終わり：噴霧停止の10分後、次の噴霧の60秒前、データの終わりのうち、いちばん早い時刻
            next_start = min([s for s in spray_starts if s > run.t_on], default=logger_10s.index[-1])
            window_end = min(run.t_off + pd.Timedelta("10min"), next_start - pd.Timedelta("60s"), logger_10s.index[-1])
            # 噴霧前（3分前〜31秒前）。q0・T0 はここの中央値
            before = logger_10s[run.t_on - pd.Timedelta("180s"): run.t_on - pd.Timedelta("31s")]
            window = logger_10s[run.t_on - pd.Timedelta("10s"): window_end + pd.Timedelta("10s")]
            for position in range(1, 9):
                temperature = window[f"T{position}"]
                # 冷える速さ v [K/分]：前後の点の差（中心差分、20秒の幅）から求める
                cooling_rate = -(temperature.shift(-1) - temperature.shift(1)) / 20 * 60
                # 位置ごとの時系列の表：q 熱流束、T センサー面の温度、v 冷える速さ、Tin 容器側の温度、mist 噴霧中なら1
                series = pd.DataFrame({"q": window[f"q{position}"], "T": temperature, "v": cooling_rate,
                                       "Tin": window[f"CH{position}"],
                                       "q0": before[f"q{position}"].median(), "T0": before[f"T{position}"].median(),
                                       "mist": ((window.index >= run.t_on) & (window.index < run.t_off)).astype(int)})
                series = series[(series.index >= run.t_on) & (series.index <= window_end)].dropna()
                # theta：噴霧前からの温度の下がり、dq：噴霧前からの熱流束の増え
                series["theta"] = series.T0 - series["T"]
                series["dq"] = series.q - series.q0
                series["date"], series["run"], series["pos"] = date, run.run, position
                # 1つの系列（噴霧回 × 位置）の重みの合計が1になるようにする（長い系列が結果を左右しないように）
                series["w"] = 1 / len(series)
                series_tables.append(series)
    points = pd.concat(series_tables).reset_index()
    points.to_csv(CSV_DIR / "timeseries_windows.csv", index=False)

    def design(table, model):
        """モデルごとに、説明変数の並びと、目的変数（dq：噴霧前からの差、q：熱流束そのもの）の列名を返す。
        PHYS0：q = a − b·T + c·v（Tin を日をまたいで共通の定数とみなす）、PHYS：q = a + b·(Tin − T) + c·v"""
        ones = np.ones(len(table))
        if model == "M1":
            return np.c_[ones, table.theta], "dq"
        if model == "M2":
            return np.c_[ones, table.theta, table.v], "dq"
        if model == "PHYS0":
            return np.c_[ones, -table["T"], table.v], "q"
        if model == "PHYS":
            return np.c_[ones, table.Tin - table["T"], table.v], "q"

    def weighted_fit(train, model):
        """重み付き最小二乗：各行に √重み をかけて、普通の最小二乗で解く"""
        design_matrix, target = design(train, model)
        sqrt_weights = np.sqrt(train.w.values)
        return np.linalg.lstsq(design_matrix * sqrt_weights[:, None], train[target].values * sqrt_weights, rcond=None)[0]

    results, coefficients = [], []
    # 各モデルを、全位置で共通の係数（per_position=False）と位置ごとの係数（True）の2通りで、1日抜きの交差検証にかける
    for model in ["M1", "M2", "PHYS0", "PHYS"]:
        for per_position in [False, True]:
            prediction = pd.Series(index=points.index, dtype=float)
            for held_out_day in points.date.unique():
                groups = ([(p, points.pos == p) for p in range(1, 9)] if per_position else [(0, points.pos > 0)])
                for _, selected in groups:
                    train = points[selected & (points.date != held_out_day)]
                    test = points[selected & (points.date == held_out_day)]
                    _, target = design(train, model)
                    test_design, _ = design(test, model)
                    predicted = test_design @ weighted_fit(train, model)
                    # dq のモデルは予測に噴霧前の値 q0 を足して熱流束そのものに戻し、どのモデルも q で比べる
                    prediction[test.index] = predicted + (test.q0.values if target == "dq" else 0)
            # 重み付きの RMSE・MAE・R²（熱流束そのものに対する当てはまり）
            error = points.q - prediction
            rmse = np.sqrt(np.average(error ** 2, weights=points.w))
            mae = np.average(error.abs(), weights=points.w)
            r2 = 1 - np.average(error ** 2, weights=points.w) / np.average(
                (points.q - np.average(points.q, weights=points.w)) ** 2, weights=points.w)
            results.append(dict(model=model, per_pos=per_position, RMSE=rmse, MAE=mae, R2_abs=r2))
        # 全データでの位置ごとの係数（b0 切片、b1・b2 は式の順の係数）
        for position in range(1, 9):
            fitted = weighted_fit(points[points.pos == position], model)
            coefficients.append(dict(model=model, pos=position, **{f"b{i}": v for i, v in enumerate(fitted)}))
    results = pd.DataFrame(results)
    results.to_csv(CSV_DIR / "timeseries_cv.csv", index=False)
    coefficients = pd.DataFrame(coefficients)
    coefficients.to_csv(CSV_DIR / "timeseries_coef.csv", index=False)
    pd.set_option("display.width", 200)
    print(results.round(3).to_string())
    print(coefficients.round(2).to_string())
    print("points:", len(points), "series:", points.groupby(["date", "run", "pos"]).ngroups)


# ============================================================================
# 3. 熱流束センサーの感度定数と位置の対応
# ============================================================================
# 経緯
#   data_loading.HEAT_FLUX_SENSITIVITY の8個の値は、2025年に撮ったセンサーのラベル写真を見て、ユーザーが写真の順に
#   打ち込んだもの（本人の回答、2026-12-03）。値はラベルと一致する。並び（どの組がどのセンサーか）は写真の順なので、
#   それが GL840 の組の順と同じかは記録からは分からない。
#   同じく2025年の写真で、ケーブルに巻いたテープに GL840 のチャンネル番号らしき数字が書かれていたものが3本ある。
#   GL840 は CH(2j−1) が温度、CH(2j) が熱流束の電圧なので、「3,4」は第2組、「9,10」は第5組、「11,12」は第6組にあたる。
#
# 確かめ方
#   (a) 室内の一様な状態（8位置の熱流束がほぼ同じ：10/24 第2段・10/28 第1段）では、出力電圧 V_j は
#       位置 j のセンサーの感度に比例するはず。8個の感度のあらゆる並び（8! = 40,320通り）について、V_j / S_j の
#       ばらつき（変動係数、2つの段の平均）を求め、今の並びが何番目に均一かを調べる。
#       結果：今の並び（0.030）より均一な並びは0.18%しかなく、それらはすべて 931 を第3組、544・546 を第6・7組に置く。
#       残り5本（0.00971〜0.00985）は値が1.5%しか違わず、データでは並びを決められない。
#       テープ「3,4」（559 を第2組）と「9,10」（561 を第5組）はこれと矛盾しないが、「11,12」（545 を第6組）は矛盾する
#       （545 の写真は、ラベルとテープが同じケーブルか断言できなかった）。
#   (b) 並びを変えたときの h：熱流束は q = V/S なので、別の並びでは q に S_今 / S_新 をかけ直せばよい。
#       室内データに合う並び（240通り）、それにテープ2本を加えた並び（12通り）、テープ3本の並び（参考、120通り）で
#       03_wetbulb_heat_transfer.py の 2. と同じ解析をやり直す。

# センサーのラベルの番号・感度定数・ケーブルのテープの数字（写真の順）
SENSOR_LABELS = pd.DataFrame([
    ("6410-557", 0.00978, ""), ("6410-561", 0.00985, "9,10"), ("6410-931", 0.01145, ""), ("6410-558", 0.00985, ""),
    ("5802-545", 0.00971, "11,12"), ("5802-544", 0.01073, ""), ("5802-546", 0.01056, ""), ("6410-559", 0.00975, "3,4"),
], columns=["sensor", "S", "tape"])
# 感度が 0.00971〜0.00985 の5本（値がほとんど同じで、データでは並びを決められない）
LOW_SENSITIVITY_FIVE = ["6410-557", "6410-561", "6410-558", "5802-545", "6410-559"]
# 確かめる並びのケース：[(組のリスト, そこに並べるセンサーのリスト), ...]
SENSOR_ORDER_CASES = {
    "室内データに合う": [([3], ["6410-931"]), ([6, 7], ["5802-544", "5802-546"]), ([1, 2, 4, 5, 8], LOW_SENSITIVITY_FIVE)],
    "室内データ＋テープ2本": [([3], ["6410-931"]), ([6, 7], ["5802-544", "5802-546"]), ([2], ["6410-559"]),
                      ([5], ["6410-561"]), ([1, 4, 8], ["6410-557", "6410-558", "5802-545"])],
    "テープ3本（参考）": [([2], ["6410-559"]), ([5], ["6410-561"]), ([6], ["5802-545"]),
                   ([1, 3, 4, 7, 8], ["6410-557", "6410-931", "6410-558", "5802-544", "5802-546"])],
}
# 8位置の熱流束がほぼ同じになる、室内測定の段（日付, 段の番号）
UNIFORM_INDOOR_PHASES = [("2025-10-24", 2), ("2025-10-28", 1)]


def check_sensor_order() -> None:
    """感度定数の並びが正しいかを、室内の一様な状態で確かめ、並びを変えたときの h の変わり方を調べる。"""
    sensitivity_now = HEAT_FLUX_SENSITIVITY
    sensor_names = SENSOR_LABELS.sensor.tolist()
    sensitivity_by_sensor = SENSOR_LABELS.set_index("sensor").S
    # 写真の順に打ち込んだので、コードの並びは写真の順と同じはず
    assert np.allclose(SENSOR_LABELS.S.values, sensitivity_now), "感度定数がラベルの写真の順と一致しない"

    # ---------- (a) 室内の一様な状態 ----------
    indoor = pd.read_csv(CSV_DIR / "indoor_phases.csv")
    # 一様な2つの段の、位置ごとの出力電圧 V = q × S [mV]（今の並びの感度で熱流束に直す前の値に戻す）
    voltages = [indoor[(indoor.date == date) & (indoor.phase == phase)].sort_values("pos").q.values * sensitivity_now
                for date, phase in UNIFORM_INDOOR_PHASES]

    def spread(sensitivities):
        """感度の並びで V/S に直したときの、8位置のばらつき（変動係数）を2つの段で平均して返す。小さいほど均一"""
        sensitivities = np.asarray(sensitivities)
        return float(np.mean([np.std(v / sensitivities) / np.mean(v / sensitivities) for v in voltages]))

    # 8個の感度のすべての並び（8! = 40,320通り）について、ばらつきを計算する
    permutations = list(itertools.permutations(range(8)))
    scores = np.array([spread(sensitivity_now[list(order)]) for order in permutations])
    spread_now = spread(sensitivity_now)
    # 今の並びより均一な並びの割合
    share_better = float(np.mean(scores < spread_now - 1e-12))
    # 今の並びと同じか、それより均一な並び（重複込み）で、各組に来るセンサーの割合
    at_least_as_good = [permutations[i] for i in np.where(scores <= spread_now + 1e-12)[0]]
    sensor_share_by_group = {g + 1: pd.Series([sensor_names[order[g]] for order in at_least_as_good])
                             .value_counts(normalize=True) for g in range(8)}
    # 931 が第3組でない並びのうち、いちばん均一なものの変動係数
    best_without_931_third = float(scores[[sensor_names[order[2]] != "6410-931" for order in permutations]].min())

    # 位置ごとに、電圧の比・今の感度の比・より均一な並びで最も多く来るセンサーを表にする
    ratio_table = pd.DataFrame({
        "pos": range(1, 9),
        **{f"V比_{date[5:]}_{phase}段": v / v.mean() for (date, phase), v in zip(UNIFORM_INDOOR_PHASES, voltages)},
        "V比_平均": np.mean([v / v.mean() for v in voltages], axis=0),
        "S比_今の並び": sensitivity_now / sensitivity_now.mean(), "今の並びのセンサー": sensor_names,
        "より均一な並びで最も多いセンサー": [sensor_share_by_group[g].index[0] for g in range(1, 9)],
        "その割合": [sensor_share_by_group[g].iloc[0] for g in range(1, 9)]})
    ratio_table.to_csv(CSV_DIR / "sensor_order_indoor.csv", index=False, float_format="%.4g")

    print("1. 室内の一様な状態（10/24 第2段、10/28 第1段）")
    print("   今の並びの V/S の変動係数 %.3f。これより均一な並びは全体の %.2f%%" % (spread_now, 100 * share_better))
    print("   今の並びと同じか、より均一な並び %d 通り（重複込み）のすべてで、931 は第3組、544・546 は第6・7組：%s" % (
        len(at_least_as_good),
        all(sensor_names[o[2]] == "6410-931" and {sensor_names[o[5]], sensor_names[o[6]]} == {"5802-544", "5802-546"}
            for o in at_least_as_good)))
    print("   931 を第3組以外に置いた並びの最良の変動係数 %.3f" % best_without_931_third)
    print(ratio_table.round(3).to_string(index=False))

    # ---------- (b) 並びを変えたときの h（09_uncertainty_and_sensitivity.py と同じ解析、乱数なし） ----------
    points = pd.read_csv(CSV_DIR / "mist_phase_points.csv", parse_dates=["time"])
    points = points.sort_values(["date", "run", "pos", "time"]).reset_index(drop=True)
    days = sorted(points.date.unique())
    day_index = points.date.map({d: i for i, d in enumerate(days)}).values
    position_index = points.pos.values - 1
    is_front = np.isin(points.pos.values, FRONT_POSITIONS)
    heat_flux_now = points.q.values
    use_all = np.ones(len(points), dtype=bool)

    def analyse_with(sensitivities):
        """感度の並びを変えたときの解析結果。q = V/S なので、q に S_今 / S_新 をかけ直す"""
        heat_flux = heat_flux_now * (sensitivity_now / np.asarray(sensitivities))[position_index]
        return summarize_wetbulb_fit(heat_flux, points.Ts.values, points.Ta.values, points.Twb.values, points.w.values,
                                     use_all, position_index, day_index, is_front, days, FRONT_POSITIONS,
                                     with_daily_values=False)

    def candidate_orders(groups):
        """groups: [(組のリスト, センサーのリスト), ...]。各グループの中でセンサーを組に並べる組み合わせを、重複なしですべて返す"""
        choices = [list(itertools.permutations(sensors)) for _, sensors in groups]
        seen = set()
        for combination in itertools.product(*choices):
            names = [""] * 8
            for (group_numbers, _), arrangement in zip(groups, combination):
                for group_number, sensor in zip(group_numbers, arrangement):
                    names[group_number - 1] = sensor
            key = tuple(names)
            if key not in seen:
                seen.add(key)
                yield np.array([sensitivity_by_sensor[s] for s in names]), names

    # 今の並びと、各ケースのすべての並びで、解析をやり直す
    result_now = analyse_with(sensitivity_now)
    rows = [dict(case="今の並び", 室内の変動係数=spread_now, **{f"P{g + 1}": sensor_names[g] for g in range(8)}, **result_now)]
    for case, groups in SENSOR_ORDER_CASES.items():
        for sensitivities, names in candidate_orders(groups):
            rows.append(dict(case=case, 室内の変動係数=spread(sensitivities), **{f"P{g + 1}": names[g] for g in range(8)},
                             **analyse_with(sensitivities)))
    by_order = pd.DataFrame(rows)
    by_order.to_csv(CSV_DIR / "sensor_order_check.csv", index=False, float_format="%.5g")

    metrics = (["室内の変動係数", "h_前側", "h_後側", "h_前側_日_最小", "h_前側_日_最大", "R2_wb_前側", "R2_db_前側",
                "dR2_前側", "R2_wb_後側", "R2_db_後側", "dR2_後側"] + [f"h_P{p}" for p in range(1, 9)])
    summary = []
    # ケース × 指標ごとに、今の値と、並びを変えたときの最小・中央値・最大をまとめる
    for case, case_rows in by_order[by_order.case != "今の並び"].groupby("case", sort=False):
        for metric in metrics:
            value_now = spread_now if metric == "室内の変動係数" else result_now[metric]
            summary.append(dict(case=case, n=len(case_rows), metric=metric, now=value_now, min=case_rows[metric].min(),
                                median=case_rows[metric].median(), max=case_rows[metric].max()))
        for side in ("前側", "後側"):
            summary.append(dict(case=case, n=len(case_rows), metric=f"湿球の方が良い割合_{side}",
                                now=float(result_now[f"dR2_{side}"] > 0), min=np.nan,
                                median=(case_rows[f"dR2_{side}"] > 0).mean(), max=np.nan))
    summary = pd.DataFrame(summary)
    summary.to_csv(CSV_DIR / "sensor_order_summary.csv", index=False, float_format="%.4g")

    print("\n2. 並びを変えたときの h（今の並び：前側 %.2f、後側 %.2f）" % (result_now["h_前側"], result_now["h_後側"]))
    shown = summary[summary.metric.isin(["室内の変動係数", "h_前側", "h_後側", "h_前側_日_最小", "h_前側_日_最大",
                                         "dR2_前側", "dR2_後側", "湿球の方が良い割合_前側", "湿球の方が良い割合_後側"])]
    print(shown.round(3).to_string(index=False))


if __name__ == "__main__":
    setup_figure_style("plain")
    analyse_indoor_measurements()
    compare_inner_heat_balance_models()
    check_sensor_order()   # mist_phase_points.csv（03_wetbulb_heat_transfer.py）と indoor_phases.csv を使う
