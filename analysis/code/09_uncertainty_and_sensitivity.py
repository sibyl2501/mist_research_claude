"""不確かさと感度：測定の誤差や解析の決めごとで、主な結果がどれだけ動くか

  1. 不確かさのモンテカルロ計算（2026-12-03）
     卒論 4.7節では不確かさを文章で見積もっていた。ここでは誤差の源を乱数で振って解析をやり直し、
     主な結果（h の値、日ごとの h の範囲、気温より湿球温度で説明できるという判断）がどれだけぶれるかを分布で示す。
  2. 日ごとのまとまりを考えた検定
     同じ日の回は似るので、回を独立とみなした p 値は小さく出すぎる。日単位のブートストラップと、
     日の平均どうしの順位相関の正確な並べ替え検定で確かめる。
  3. 基準区間（噴霧前の値をとる区間）の感度（2026-12-07、卒論 v.4 の表 A.3）
     今は噴霧開始の180〜31秒前。これを変えたときに、主要な数値がどれだけ変わるか。

入力   results/csv/mist_phase_points.csv, features.csv, indoor_phases.csv, drying_by_run.csv, weather_h_by_run.csv、
       元データ（GL840・GL820）
出力   1. mc_draws.csv（「すべて同時」の2通りの各回の結果）, mc_summary.csv（全シナリオの中央値と95%範囲）,
          figures/K_uncertainty.png
       2. cluster_tests.csv
       3. baseline_window_sensitivity.csv
卒論   第4章（不確かさ）、付録（表 A.3）
実行   .venv/bin/python analysis/code/09_uncertainty_and_sensitivity.py
"""
from __future__ import annotations

import itertools

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from data_loading import HEAT_FLUX_SENSITIVITY, read_gl820, read_gl840
from psychrometrics import wet_bulb_temperature
from settings import (BLUE, CSV_DIR, DARK_GRAY, DAY_0926, FIGURE_DIR, FRONT_POSITIONS, GRAY, ORANGE,
                      setup_figure_style)
from spray_runs import read_features, runs_from_features
from statistics_tools import summarize_wetbulb_fit

# ============================================================================
# 1. 不確かさのモンテカルロ計算
# ============================================================================
# 振る誤差（仮定。センサーの仕様が不明なものは、ありそうな大きさを置いた）
#   S1  感度定数と個体の対応：8個の値（0.00971〜0.01145 mV/(W/m²)）を位置にでたらめに割り当て直す
#   S2  感度定数の校正誤差：センサーごとに ±5%（一様分布）
#   S3  熱流束のゼロ点：位置ごとに、室内の2日で測ったゼロ点の範囲（−2.0〜−11.1 W/m²）から一様に選んで補正する
#   S4  湿球温度：日ごとに、気温 ±0.3 ℃・相対湿度 ±3%（標準偏差）の温湿度計の誤差と、Stull の式の誤差（標準偏差 0.35 K）
#   S4b 湿球温度（悲観的）：気温 ±0.5 ℃・相対湿度 ±5%
#   S5  時刻：日ごとに ±20秒（一様分布）。噴霧の開始と停止を同じだけずらし、元データから区間（開始2分後〜停止10秒前）を切り直す
#   S5b 時刻（回ごと）：開始と停止を、回ごとに別々に ±20秒ずらして切り直す（悲観的。メモと熱流束の変化のずれは、
#       日ごとの中央値からほとんど数秒以内なので、これは大きめの見積もり）
#   ALL   S1〜S5 を同時に
#   ALL+U ALL に、熱流束センサー自身の熱抵抗による過小評価（Ducharme ら 1990）を加える：
#         測った熱流束は真の値の (1 − u) 倍、u は 0〜35% の一様分布（全センサー共通）
# 対象：03_wetbulb_heat_transfer.py の 2. と同じ噴霧中の点（mist_phase_points.csv、開始2分後〜停止10秒前の10秒値）。
# 時刻をずらせるよう、同じ方法で、区間の前後に20秒の余白をつけて元データから切り出し直す
# （2026-12-03 修正：以前の S5 は、切り出し済みの点から停止側の点を落とすだけで、開始側のずれと、遅れる向きのずれを扱っていなかった）。
SCENARIOS = {"S1": "感度定数の対応", "S2": "感度定数の校正 ±5%", "S3": "ゼロ点", "S4": "湿球温度", "S4b": "湿球温度（悲観的）",
             "S5": "時刻 ±20秒", "S5b": "時刻（回ごと・開始と停止を別々）", "ALL": "すべて同時",
             "ALL+U": "すべて＋センサーの過小評価"}
DRAWS_ALL = 5000          # 「すべて同時」のくり返しの回数（ほかのシナリオは2000回）
DRAWS_SINGLE = 2000
TIME_SHIFT_SECONDS = 20   # 時刻をずらす最大の幅 [秒]
SUMMARY_METRICS = ["h_前側", "h_後側", "h_前側_日_最小", "h_前側_日_最大", "h_前側_日_変動係数",
                   "R2_wb_前側", "R2_db_前側", "dR2_前側", "R2_wb_後側", "R2_db_後側", "dR2_後側"]


def load_points_with_margin() -> pd.DataFrame:
    """噴霧中の点を、区間の前後に TIME_SHIFT_SECONDS 秒の余白をつけて元データから切り出し直す。
    rel_on・rel_off は、補正後の噴霧開始・停止からの時間 [秒]。"""
    reference = pd.read_csv(CSV_DIR / "mist_phase_points.csv")
    runs = runs_from_features(read_features(), Twb="Twb", Ta="Ta", RH="RH")
    runs = runs[runs.date.isin(reference.date.unique())]
    tables = []
    for date, day_runs in runs.groupby("date"):
        logger_10s = read_gl840(date).resample("10s").median()
        inner_logger_10s = read_gl820(date).resample("10s").median()
        for _, run in day_runs.iterrows():
            window = logger_10s[run.t_on + pd.Timedelta(seconds=120 - TIME_SHIFT_SECONDS):
                                run.t_off + pd.Timedelta(seconds=-10 + TIME_SHIFT_SECONDS)]
            inner_window = inner_logger_10s.reindex(window.index, method="nearest")
            for position in range(1, 9):
                tables.append(pd.DataFrame({
                    "time": window.index, "date": date, "run": run.run, "pos": position,
                    "q": window[f"q{position}"].values, "Ts": window[f"T{position}"].values,
                    "Tin": inner_window[f"CH{position}"].values, "Twb": run.Twb, "Ta": run.Ta, "RH": run.RH,
                    "rel_on": (window.index - run.t_on).total_seconds(),
                    "rel_off": (window.index - run.t_off).total_seconds()}))
    points = pd.concat(tables).dropna().sort_values(["date", "run", "pos", "time"]).reset_index(drop=True)
    # 余白を除いた点が mist_phase_points.csv と一致することを確かめる
    without_margin = points[(points.rel_on >= 120) & (points.rel_off <= -10)]
    assert len(without_margin) == len(reference) and np.allclose(without_margin.q.sum(), reference.q.sum()), \
        (len(without_margin), len(reference))
    return points


def run_monte_carlo():
    """シナリオごとに誤差を乱数で振って解析をくり返し、結果の分布をまとめる。図K に使う値を返す。"""
    rng = np.random.default_rng(20261203)
    points = load_points_with_margin()
    # 毎回の計算を速くするため、点ごとの値を numpy の配列にしておく
    days = sorted(points.date.unique())
    n_days = len(days)
    day_index = points.date.map({d: i for i, d in enumerate(days)}).values
    position_index = points.pos.values - 1
    is_front = np.isin(points.pos.values, FRONT_POSITIONS)
    heat_flux_measured, sensor_temp = points.q.values, points.Ts.values
    air_temp_measured = points.Ta.values
    seconds_from_on, seconds_from_off = points.rel_on.values, points.rel_off.values
    series_index = points.groupby(["date", "run", "pos"]).ngroup().values   # 回 × 位置の番号
    # 回ごとの一覧（湿球温度を回ごとに計算し直すのに使う）と、各点がどの回に当たるか
    runs = points[["date", "run", "Ta", "RH"]].drop_duplicates(["date", "run"]).reset_index(drop=True)
    run_of_point = pd.MultiIndex.from_frame(runs[["date", "run"]]).get_indexer(
        pd.MultiIndex.from_frame(points[["date", "run"]]))
    day_of_run = runs.date.map({d: i for i, d in enumerate(days)}).values
    in_current_window = (seconds_from_on >= 120) & (seconds_from_off <= -10)   # 今の解析の区間

    def series_weights(keep):
        """回 × 位置ごとの点の数の逆数で重みをつける（系列ごとの重みの合計が1）"""
        counts = np.bincount(series_index[keep], minlength=series_index.max() + 1)
        weights = np.zeros(len(keep))
        weights[keep] = 1.0 / counts[series_index[keep]]
        return weights

    current_weights = series_weights(in_current_window)
    # ゼロ点の範囲：室内の2日で測ったゼロ点の、位置ごとの最小と最大（S3 で使う）
    indoor = pd.read_csv(CSV_DIR / "indoor_phases.csv").drop_duplicates(["date", "pos"])
    zero_low = indoor.groupby("pos").zero.min().reindex(range(1, 9)).values
    zero_high = indoor.groupby("pos").zero.max().reindex(range(1, 9)).values

    def analyse(heat_flux, wet_bulb, air_temp, keep, weights=current_weights):
        """1回分の解析（重み付きの原点を通る比例と、1日抜きの交差検証）"""
        return summarize_wetbulb_fit(heat_flux, sensor_temp, air_temp, wet_bulb, weights, keep, position_index,
                                     day_index, is_front, days, FRONT_POSITIONS, with_daily_values=True)

    def draw(scenario):
        """シナリオの誤差を乱数で1回分振り、解析をやり直した結果を返す"""
        def varies(source):
            """このシナリオで誤差の源 source を振るか（ALL・ALL+U ではすべて。S4b は S4 の、S5b は S5 の悲観版）"""
            return (scenario in (source, "ALL", "ALL+U") or (source == "S4" and scenario == "S4b")
                    or (source == "S5" and scenario == "S5b"))

        scale = np.ones(8)
        if varies("S1"):
            scale *= HEAT_FLUX_SENSITIVITY / HEAT_FLUX_SENSITIVITY[rng.permutation(8)]  # q = V/S → 別の S で割り直す
        if varies("S2"):
            scale *= 1 / (1 + rng.uniform(-0.05, 0.05, 8))
        # S3：ゼロ点の補正。位置ごとに、範囲の中から一様に選んで引く
        zero = rng.uniform(zero_low, zero_high) if varies("S3") else np.zeros(8)
        heat_flux = (heat_flux_measured - zero[position_index]) * scale[position_index]
        # ALL+U：センサー自身による過小評価。測った値を (1 − u) で割って、真の値に戻す
        underestimate = rng.uniform(0, 0.35) if scenario == "ALL+U" else 0.0
        heat_flux = heat_flux / (1 - underestimate)
        air_temp, wet_bulb = air_temp_measured.copy(), points.Twb.values.copy()
        # S4：日ごとに気温・湿度・湿球温度の式に誤差を足し、回ごとの湿球温度を計算し直す
        if varies("S4"):
            sd_temp, sd_humidity = (0.5, 5.0) if scenario == "S4b" else (0.3, 3.0)
            temp_error = rng.normal(0, sd_temp, n_days)
            humidity_error = rng.normal(0, sd_humidity, n_days)
            formula_error = rng.normal(0, 0.35, n_days)
            run_air_temp = runs.Ta.values + temp_error[day_of_run]
            run_humidity = np.clip(runs.RH.values + humidity_error[day_of_run], 5, 99)
            run_wet_bulb = wet_bulb_temperature(run_air_temp, run_humidity) + formula_error[day_of_run]
            air_temp, wet_bulb = run_air_temp[run_of_point], run_wet_bulb[run_of_point]
        keep, weights = in_current_window, current_weights
        if varies("S5"):
            # 本当の開始・停止が t + d だったとして、区間 [開始 + d + 120 s, 停止 + d − 10 s] を切り直す
            if scenario == "S5b":
                shift_on = rng.uniform(-TIME_SHIFT_SECONDS, TIME_SHIFT_SECONDS, len(runs))[run_of_point]
                shift_off = rng.uniform(-TIME_SHIFT_SECONDS, TIME_SHIFT_SECONDS, len(runs))[run_of_point]
            else:
                shift_on = shift_off = rng.uniform(-TIME_SHIFT_SECONDS, TIME_SHIFT_SECONDS, n_days)[day_index]
            keep = (seconds_from_on >= 120 + shift_on) & (seconds_from_off <= -10 + shift_off)
            weights = series_weights(keep)
        result = analyse(heat_flux, wet_bulb, air_temp, keep, weights)
        result["u"] = underestimate
        return result

    # 誤差を振らない、今の解析の結果（基準）
    base = analyse(heat_flux_measured, points.Twb.values, air_temp_measured, in_current_window)
    print("基準（今の解析）：h 前側 %.2f、後側 %.2f、R² 湿球 前 %.2f 後 %.2f、気温 前 %.2f 後 %.2f" % (
        base["h_前側"], base["h_後側"], base["R2_wb_前側"], base["R2_wb_後側"], base["R2_db_前側"], base["R2_db_後側"]))
    print("日ごとの h（前側）:", [round(base[f"h_前側_{d}"], 1) for d in days])

    rows = []
    # シナリオごとに、乱数で振って解析をくり返す（すべて同時は5000回、ほかは2000回）
    for scenario in SCENARIOS:
        n_draws = DRAWS_ALL if scenario.startswith("ALL") else DRAWS_SINGLE
        for _ in range(n_draws):
            result = draw(scenario)
            result["scenario"] = scenario
            rows.append(result)
    draws = pd.DataFrame(rows)
    # 個別の誤差の源は mc_summary.csv に要約だけ残す
    draws[draws.scenario.str.startswith("ALL")].to_csv(CSV_DIR / "mc_draws.csv", index=False, float_format="%.4g")

    summary = []
    # シナリオ × 指標ごとに、基準の値・中央値・95%範囲（2.5〜97.5%）をまとめる
    for scenario, scenario_draws in draws.groupby("scenario", sort=False):
        for metric in SUMMARY_METRICS:
            values = scenario_draws[metric].values
            summary.append(dict(scenario=scenario, name=SCENARIOS[scenario], metric=metric, base=base[metric],
                                median=np.median(values), p2_5=np.percentile(values, 2.5),
                                p97_5=np.percentile(values, 97.5)))
        # 湿球の式の方が良かった（dR2 > 0）回の割合
        for side in ("前側", "後側"):
            summary.append(dict(scenario=scenario, name=SCENARIOS[scenario], metric=f"湿球の方が良い割合_{side}",
                                base=float(base[f"dR2_{side}"] > 0), median=(scenario_draws[f"dR2_{side}"] > 0).mean(),
                                p2_5=np.nan, p97_5=np.nan))
    summary = pd.DataFrame(summary)
    summary.to_csv(CSV_DIR / "mc_summary.csv", index=False)
    pd.set_option("display.width", 220)
    print(summary.pivot_table(index=["scenario"], columns="metric", values="median", sort=False)[
        ["h_前側", "h_後側", "R2_wb_前側", "R2_db_前側", "湿球の方が良い割合_前側", "湿球の方が良い割合_後側"]
    ].round(2).to_string())
    for scenario in ("ALL", "ALL+U"):
        scenario_summary = summary[summary.scenario == scenario].set_index("metric")
        print(f"\n{SCENARIOS[scenario]}（{DRAWS_ALL}回）の 95% 範囲")
        print(scenario_summary.loc[SUMMARY_METRICS, ["base", "median", "p2_5", "p97_5"]].round(3).to_string())
    return draws, base, days


def plot_uncertainty(draws: pd.DataFrame, base: dict, days: list[str]) -> None:
    """図K：(a) 誤差の源ごとの h のぶれ、(b) 湿球温度で説明できるという判断、(c) 日ごとの h の範囲"""
    setup_figure_style("clean")
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.6), gridspec_kw={"width_ratios": [1.25, 1, 1]})
    # (a)：シナリオごとの、前側の h の中央値と95%範囲
    panel = ax[0]
    order = list(SCENARIOS)
    for i, scenario in enumerate(order):
        values = draws[draws.scenario == scenario]["h_前側"].values
        low, high, median = np.percentile(values, [2.5, 97.5]).tolist() + [np.median(values)]
        color = BLUE if scenario.startswith("ALL") else DARK_GRAY
        panel.plot([low, high], [i, i], color=color, lw=3 if scenario.startswith("ALL") else 2, solid_capstyle="round")
        panel.plot(median, i, "o", color=color, ms=7, mec="white", mew=1.5)
    panel.axvline(base["h_前側"], color=GRAY, ls="--", lw=1)
    panel.set_yticks(range(len(order)), [SCENARIOS[s] for s in order]); panel.invert_yaxis()
    panel.set_xlabel("前側の h [W/(m²K)]（点は中央値、線は95%の範囲）")
    panel.set_title("(a) 誤差の源ごとの h のぶれ（破線は今の値）", fontsize=10, loc="left")
    # (b)：すべて同時のときの dR2 の分布（0 より右なら、湿球温度の方が良い）
    panel = ax[1]
    all_draws = draws[draws.scenario == "ALL"]
    for color, side in ((BLUE, "前側"), (ORANGE, "後側")):
        panel.hist(all_draws[f"dR2_{side}"], bins=60, color=color, alpha=0.6,
                   label=f"{side}（湿球の方が良い割合 {(all_draws[f'dR2_{side}'] > 0).mean():.0%}）")
    panel.axvline(0, color=DARK_GRAY, lw=1)
    panel.set_xlabel("R²（湿球温度の式） − R²（気温の式）"); panel.set_ylabel("回数")
    panel.set_title("(b) 湿球温度で説明できるという判断（すべて同時）", fontsize=10, loc="left")
    panel.legend(fontsize=8, frameon=False)
    # (c)：日ごとの h（前側）の95%範囲と今の値
    panel = ax[2]
    for i, date in enumerate(days):
        low, high = np.percentile(all_draws[f"h_前側_{date}"].values, [2.5, 97.5])
        panel.plot([i, i], [low, high], color=BLUE, lw=3, solid_capstyle="round")
        panel.plot(i, base[f"h_前側_{date}"], "o", color=DARK_GRAY, ms=6, mec="white", mew=1.2)
    panel.set_xticks(range(len(days)), [d[5:].replace("-", "/").lstrip("0").replace("/0", "/") for d in days])
    panel.set_ylabel("日ごとの h（前側） [W/(m²K)]")
    panel.set_title("(c) 日ごとの h（点は今の値、線は95%の範囲）", fontsize=10, loc="left")
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "K_uncertainty.png", dpi=150); plt.close(fig)
    print("図: results/figures/K_uncertainty.png")


# ============================================================================
# 2. 日ごとのまとまりを考えた検定
# ============================================================================
def cluster_tests() -> None:
    """停止5分後の残存率と日射、回ごとの h と日射・風速について、日のまとまりを考えた検定をする。"""
    rng = np.random.default_rng(20261204)  # モンテカルロとは別の乱数（その回数を変えても検定の結果が変わらないように）

    def test(table, x, y, label, n_boot=5000):
        """x と y の順位相関を3通りで確かめる：
        (1) 日単位のブートストラップの95%区間、(2) 日の平均どうしの順位相関と、その正確な並べ替え検定、
        (3) 日の平均を引いた値どうしの順位相関（同じ日の中での関係）"""
        table = table.dropna(subset=[x, y])
        days = sorted(table.date.unique())
        rho, p_naive = stats.spearmanr(table[x], table[y])
        bootstrap = []
        for _ in range(n_boot):
            # 日を、重複を許して選び直して順位相関を計算する（x の値が2種類以下になったときは飛ばす）
            picked = rng.choice(days, len(days))
            resampled = pd.concat([table[table.date == d] for d in picked])
            if resampled[x].nunique() > 2:
                bootstrap.append(stats.spearmanr(resampled[x], resampled[y])[0])
        day_means = table.groupby("date")[[x, y]].mean()
        rho_days = stats.spearmanr(day_means[x], day_means[y])[0]
        # y の日平均の並べ方をすべて試し（6日なら720通り）、今の相関と同じかそれより強くなる割合を p 値とする
        permuted = [stats.spearmanr(day_means[x].values, np.array(p))[0]
                    for p in itertools.permutations(day_means[y].values)]
        p_permutation = np.mean(np.abs(permuted) >= abs(rho_days) - 1e-12)
        # 日の平均を引いた値どうしの順位相関
        within = table.assign(xd=table[x] - table.groupby("date")[x].transform("mean"),
                              yd=table[y] - table.groupby("date")[y].transform("mean"))
        rho_within, p_within = stats.spearmanr(within.xd, within.yd)
        return dict(test=label, n_runs=len(table), n_days=len(days), rho_runs=rho, p_naive=p_naive,
                    boot_lo=np.nanpercentile(bootstrap, 2.5), boot_hi=np.nanpercentile(bootstrap, 97.5),
                    rho_days=rho_days, p_perm_days=p_permutation, rho_within_day=rho_within, p_within_day=p_within)

    drying = pd.read_csv(CSV_DIR / "drying_by_run.csv")
    weather_h = pd.read_csv(CSV_DIR / "weather_h_by_run.csv")
    results = pd.DataFrame([
        test(drying, "G", "frac_5min", "停止5分後の残存率 と 日射（7日）"),
        test(drying[drying.date != DAY_0926], "G", "frac_5min", "停止5分後の残存率 と 日射（9/26 を除く6日）"),
        test(weather_h, "rad_MJ", "h_front", "回ごとの h（前側） と 日射（6日）"),
        test(weather_h, "wind", "h_front", "回ごとの h（前側） と 風速（6日）"),
    ])
    results.to_csv(CSV_DIR / "cluster_tests.csv", index=False)
    print("\n== 日ごとのまとまりを考えた検定")
    print(results.round(3).to_string(index=False))


# ============================================================================
# 3. 基準区間の感度
# ============================================================================
# 比べる基準区間：名前 → (噴霧開始の何秒前から, 何秒前まで)
BASELINE_WINDOWS = {"180-31(現行)": (180, 31), "120-31": (120, 31), "180-16": (180, 16), "120-16": (120, 16),
                    "90-16": (90, 16)}


def baseline_window_sensitivity() -> None:
    """噴霧前の値 q0 をとる区間を変えたときの、主要な数値（Δq、q0、残存率、放熱の比、8月の回の数）の変わり方。"""
    runs = runs_from_features(read_features())
    rows_by_window = {name: [] for name in BASELINE_WINDOWS}
    for date, day_runs in runs.groupby("date"):
        logger_1s = read_gl840(date)
        logger_10s = logger_1s.resample("10s").median()
        spray_starts = sorted(day_runs.t_on)
        for _, run in day_runs.iterrows():
            # 観測区間の終わり：停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻
            next_start = min([s for s in spray_starts if s > run.t_on], default=logger_10s.index[-1] + pd.Timedelta("10s"))
            window_end = min(run.t_off + pd.Timedelta("12min"), next_start - pd.Timedelta("30s"), logger_10s.index[-1])
            observed_minutes = (window_end - run.t_off).total_seconds() / 60
            for name, (from_seconds, to_seconds) in BASELINE_WINDOWS.items():
                before = logger_1s[run.t_on - pd.Timedelta(f"{from_seconds}s"): run.t_on - pd.Timedelta(f"{to_seconds}s")]
                during_1s = logger_1s[run.t_on: run.t_off - pd.Timedelta("1s")]
                for position in range(1, 9):
                    heat_flux_before = before[f"q{position}"].median()
                    increase = during_1s[f"q{position}"].mean() - heat_flux_before
                    excess_at_stop = logger_10s[run.t_off - pd.Timedelta("90s"): run.t_off - pd.Timedelta("10s")][
                        f"q{position}"].median() - heat_flux_before
                    excess_after = logger_10s[run.t_off:window_end][f"q{position}"] - heat_flux_before
                    minutes_after = (excess_after.index - run.t_off).total_seconds() / 60
                    row = dict(date=date, run=run.run, pos=position, q0=heat_flux_before, dq=increase, late=excess_at_stop)
                    remaining = (excess_after.values / excess_at_stop if excess_at_stop > 20
                                 else np.full(len(excess_after), np.nan))
                    for minute in (1, 3, 5, 8):
                        near = (minutes_after >= minute - 0.5) & (minutes_after < minute + 0.5)
                        row[f"f{minute}"] = (np.nanmedian(remaining[near])
                                             if (near.any() and np.isfinite(remaining[near]).any()) else np.nan)
                    excess_during = logger_10s[run.t_on:run.t_off][f"q{position}"] - heat_flux_before
                    row["Em"] = excess_during.sum() * 10 / 1000                                 # 噴霧中の超過熱量 [kJ/m²]
                    row["Ep"] = (excess_after[minutes_after < 10].sum() * 10 / 1000              # 停止後10分の超過熱量
                                 if observed_minutes >= 10 else np.nan)
                    rows_by_window[name].append(row)
    rows = []
    for name, window_rows in rows_by_window.items():
        table = pd.DataFrame(window_rows)
        front, back = table[table.pos.isin(FRONT_POSITIONS)], table[~table.pos.isin(FRONT_POSITIONS)]
        usable = front[front.late > 20].copy()
        usable["ratio"] = usable.Ep / usable.Em
        august = usable[usable.date.isin(["2025-08-18", "2025-08-22"])]
        # 注：8月の回の数は、run（何回目か）だけでまとめている（8/18 と 8/22 の同じ番号の回は1つに平均される）。
        # 卒論 v.4 の表 A.3 の値を変えないため、そのままにしている。
        august_a_by_run = august[august.pos.isin([1, 2])].groupby("run").f3.mean()
        rows.append(dict(window=name, dq_front=front.dq.median(), dq_back=back.dq.median(), q0_front=front.q0.median(),
                         f1=usable.f1.median(), f3=usable.f3.median(), f5=usable.f5.median(), f8=usable.f8.median(),
                         ratio=usable.ratio.median(), n_ratio=usable.ratio.notna().sum(),
                         aug_Af3=august_a_by_run.lt(0.1).sum(), aug_Af3_n=august_a_by_run.notna().sum()))
    sensitivity = pd.DataFrame(rows).set_index("window")
    sensitivity.to_csv(CSV_DIR / "baseline_window_sensitivity.csv")
    pd.set_option("display.width", 200)
    print(sensitivity.round(4).to_string())


if __name__ == "__main__":
    mc_draws, mc_base, mc_days = run_monte_carlo()
    cluster_tests()
    plot_uncertainty(mc_draws, mc_base, mc_days)
    baseline_window_sensitivity()
