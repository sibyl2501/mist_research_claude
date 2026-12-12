"""服に残った水の量を状態にもつ、外側の熱と水の時間変化モデル（2026-12-02）

目的
  晴れた6日で決めた物理モデルで、曇りの 9/26 の「乾ききらない水の積み上がり」を予測できるか。
  晴れの日の日射が「乾かす力」として効くことは、式の形（熱収支）から出てくる。
  曇りの日に水が乾ききらずに積み上がるかどうかは、当てはめでは教えていない。

モデル（位置ごと、10秒きざみ）
  入力：センサー面の温度 Ts(t)（実測）、外気の気温 Ta と絶対湿度 xa（外気計）、
        全天日射量 G（気象庁 大阪、時別値を補間）、風速 V（気象庁 堺、10分値）、噴霧の有無 s(t)
  状態：服に残った水の量 m [kg/m²]
  服の外表面の温度 Tf は、熱容量が小さい（時定数 約10秒）ので、毎時刻の熱収支のつり合いから求める：
      (Ts − Tf)/R + (hc + hr)(Ta − Tf) + α G − w (hc/cp) L (xs(Tf) − xa) = 0
        hc = a V^0.6 + hf s(t)    … 対流（風の分＋噴霧中のファンの分。de Dear ら 1997 の形）
        hr = 5.5 W/(m²K)           … 放射（固定）
        w  = 1 − exp(−m/mw)        … 濡れている面積の割合
        蒸発はルイスの関係（物質移動係数 = hc/cp）で表す
  水の収支： dm/dt = D s(t) − E,   E = w (hc/cp)(xs(Tf) − xa)（E ≥ 0）、0 ≤ m ≤ mmax（それ以上は流れ落ちる）
  センサーを通る熱流束： q = (Ts − Tf)/R + q_off
  位置ごとの未知数（6個）：R, a, hf, α, D, mw
  q_off は室内の基準測定で求めたゼロ点（10/24 と 10/28 の平均、indoor_phases.csv）に固定する。
  mmax は 1000 g/m² に固定する（試しの当てはめで、水の量はこれよりずっと少なく、決まらなかったため）。

評価（evaluate）
  1. 6日の1日抜き：抜いた日の時系列の当てはまり。噴霧中の点で、卒論の式（A：h(Ts−Twb)、B：日射つき）と比べる
  2. 晴れの6日で決めた値で、曇りの 9/26 を予測する（噴霧の回ごと、噴霧前の値、停止後の残り方）
  3. もしもの計算：9/26 に日射や風があったら、水の積み上がりはどうなったか

入力   results/csv/features.csv, indoor_phases.csv, jma_osaka_hourly.csv, jma_sakai_10min.csv,
       baseline_points.csv, fig_H_runs.csv（評価だけ）、元データ（GL840・温湿度計）
出力   当てはめ：water_params_6d.csv, water_params_loo.csv, water_params_sep.csv, water_params_sep_loo.csv
       評価　　：water_eval_cv[_sep].csv, water_eval_0926_runs[_sep].csv, water_whatif_0926[_sep].csv,
                 figures/I_water_model[_sep].png
卒論   卒論 v.3 には載せていない（9/26 の外れを「服に残った水の可能性」とだけ書いた）。図I は成果まとめ資料（2026-12-02）で使った
実行   .venv/bin/python analysis/code/08_clothing_water_model.py fit        # 晴れの6日で当てはめ（多点スタート、数分）
       .venv/bin/python analysis/code/08_clothing_water_model.py loo        # 6日の1日抜き（並列。時間がかかる）
       .venv/bin/python analysis/code/08_clothing_water_model.py fit_sep    # 9月の晴れの4日だけで当てはめ
       .venv/bin/python analysis/code/08_clothing_water_model.py loo_sep    # 同、1日抜き
       .venv/bin/python analysis/code/08_clothing_water_model.py evaluate       # 6日版の評価と図I
       .venv/bin/python analysis/code/08_clothing_water_model.py evaluate sep   # 9月4日版の評価
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix

from data_loading import read_gl840, read_thermohygrometers
from psychrometrics import saturation_vapor_pressure_kpa
from settings import (AQUA, BACK_POSITIONS, BLUE, CSV_DIR, DARK_GRAY, DAY_0926, FIGURE_DIR, FRONT_POSITIONS, ORANGE,
                      setup_figure_style)
from spray_runs import spray_intervals_0926

# 8/1 は噴霧が1回だけで、一日の中での水の量の変化を追えないので、このモデルには使わない（卒論 v.2 の 6-4節）
DAYS_NOT_USED = {"2025-08-01"}
# 物理の定数：水の蒸発潜熱 [J/kg]、空気の比熱 [J/(kg·K)]、大気圧 [kPa]、放射の熱伝達率 [W/(m²K)]、時間きざみ [s]
LATENT_HEAT, AIR_SPECIFIC_HEAT, PRESSURE_KPA, RADIATIVE_COEFFICIENT, TIME_STEP = 2.45e6, 1006.0, 101.325, 5.5, 10.0
# 位置ごとの未知数の名前（記号は上の式と同じ）
PARAMETER_NAMES = ["R", "a", "hf", "alpha", "D", "mw"]
# 探す範囲（R：m²K/W、a：W/(m²K)/(m/s)^0.6、hf：W/(m²K)、α：−、D：g/(m²·分)、mw：g/m²）
LOWER_BOUNDS = np.array([0.005, 0.3, 0.0, 0.0, 0.0, 1.0])
UPPER_BOUNDS = np.array([0.30, 20.0, 150.0, 0.5, 60.0, 400.0])
# 当てはめの最初の値（物理的にありそうな値：R 0.05、風 a 6、ファン hf 30、α 0.05、D 5 g/m²/分、mw 30 g/m²）
INITIAL_GUESS = np.array([0.05, 6.0, 30.0, 0.05, 5.0, 30.0])
MAX_WATER = 1.0  # 服が持てる水の量の上限 mmax [kg/m²]
# 位置 P1〜P8 を配列の行の番号（0〜7）にしたもの
FRONT_ROWS = [p - 1 for p in FRONT_POSITIONS]   # [0, 1, 6, 7]
BACK_ROWS = [p - 1 for p in BACK_POSITIONS]     # [2, 3, 4, 5]


@lru_cache(maxsize=1)
def zero_offsets() -> np.ndarray:
    """q_off：室内測定で求めた位置ごとのゼロ点 [W/m²]（10/24 と 10/28 の平均）。位置1〜8の順。"""
    indoor = pd.read_csv(CSV_DIR / "indoor_phases.csv").drop_duplicates(["date", "pos"])
    return indoor.groupby("pos").zero.mean().reindex(range(1, 9)).values


def saturated_humidity(temperature_c):
    """温度 temperature_c [°C] で飽和した空気の絶対湿度 [kg/kg]"""
    vapor = saturation_vapor_pressure_kpa(temperature_c)
    return 0.622 * vapor / (PRESSURE_KPA - vapor)


def saturated_humidity_slope(temperature_c):
    """飽和絶対湿度の、温度による微分（ニュートン法で Tf を解くときに使う）"""
    vapor = saturation_vapor_pressure_kpa(temperature_c)
    vapor_slope = vapor * 17.625 * 243.04 / (temperature_c + 243.04) ** 2
    return 0.622 * PRESSURE_KPA * vapor_slope / (PRESSURE_KPA - vapor) ** 2


# ============================================================================
# 入力データ
# ============================================================================
def spray_windows_by_day():
    """噴霧区間の一覧 {日: [(回, 開始, 停止), ...]} と、日ごとに外気計として使う温湿度計 {日: 名前} を返す。
    9/26 は検出した区間と、温湿度計 C を使う。"""
    features = pd.read_csv(CSV_DIR / "features.csv", parse_dates=["t_on", "t_off"]).drop_duplicates(["date", "run"])
    windows = {date: list(zip(day.run, day.t_on, day.t_off)) for date, day in features.groupby("date")}
    windows[DAY_0926] = [(k, on, off) for k, (on, off) in enumerate(spray_intervals_0926(), 1)]
    ambient_sensor = {date: day.amb.iloc[0] for date, day in features.groupby("date")}
    ambient_sensor[DAY_0926] = "C"
    return windows, ambient_sensor


def load_day(date: str, windows, ambient_name: str) -> dict:
    """1日分の入力を10秒きざみでそろえる：Ts・q（8位置）、外気の Ta・xa、日射 G、風速 V、噴霧の有無 s。"""
    logger_10s = read_gl840(date).resample("10s").median()
    ambient = read_thermohygrometers(date)[ambient_name].sort_index()
    first_on = min(on for _, on, _ in windows)
    last_off = max(off for _, _, off in windows)
    # 計算する区間：最初の噴霧の25分前（データがあれば）〜最後の噴霧の15分後
    start = max(logger_10s.index[0], ambient.index[0] - pd.Timedelta("2min"), first_on - pd.Timedelta("25min"))
    end = min(logger_10s.index[-1], last_off + pd.Timedelta("15min"))
    logger_10s = logger_10s[start:end].interpolate(limit=3).dropna()
    times = logger_10s.index
    # 外気計の値を10秒の時刻に合わせて補間し、相対湿度から絶対湿度 xa [kg/kg] を求める
    ambient_10s = (ambient[~ambient.index.duplicated()].reindex(ambient.index.union(times))
                   .interpolate("time").ffill().bfill().reindex(times))
    air_temperature = ambient_10s.air.values
    humidity = np.clip(ambient_10s.rh.values, 1, 100)
    vapor = humidity / 100 * saturation_vapor_pressure_kpa(air_temperature)
    air_humidity_ratio = 0.622 * vapor / (PRESSURE_KPA - vapor)
    # 日射（大阪）：1時間平均を区間の中央に置いてから補間する
    jma_hourly = pd.read_csv(CSV_DIR / "jma_osaka_hourly.csv")
    jma_hourly["end"] = pd.to_datetime(jma_hourly.date) + pd.to_timedelta(
        pd.to_numeric(jma_hourly["時"], errors="coerce"), unit="h")
    jma_hourly["G"] = pd.to_numeric(jma_hourly["全天 日射量 (MJ/㎡)"], errors="coerce") * 1e6 / 3600
    solar = jma_hourly.set_index("end").G
    solar = solar.set_axis(solar.index - pd.Timedelta("30min"))
    radiation = solar.reindex(solar.index.union(times)).interpolate("time").reindex(times).values
    # 風（堺）：10分値は区間の終わりの時刻なので、5分戻して区間の中央に置いてから補間する
    jma_10min = pd.read_csv(CSV_DIR / "jma_sakai_10min.csv")
    jma_10min = jma_10min[jma_10min["時分"] != "24:00"]
    jma_10min["end"] = pd.to_datetime(jma_10min.date + " " + jma_10min["時分"])
    wind = pd.to_numeric(jma_10min.set_index("end")["風向・風速(m/s)_平均"], errors="coerce")
    wind = wind[~wind.index.duplicated()].set_axis(wind[~wind.index.duplicated()].index - pd.Timedelta("5min"))
    wind_speed = wind.reindex(wind.index.union(times)).interpolate("time").reindex(times).values
    # 噴霧中は s = 1、それ以外は 0
    spraying = np.zeros(len(times))
    for _, on, off in windows:
        spraying[(times >= on) & (times < off)] = 1.0
    sensor_temperature = np.vstack([logger_10s[f"T{p}"].values for p in range(1, 9)])
    heat_flux = np.vstack([logger_10s[f"q{p}"].values for p in range(1, 9)])
    # 風速は 0.2 m/s を下限にする（0 だと対流がなくなるため）
    return dict(date=date, t=times, Ts=sensor_temperature, q=heat_flux, Ta=air_temperature, xa=air_humidity_ratio,
                G=np.nan_to_num(radiation), V=np.maximum(wind_speed, 0.2), s=spraying, windows=windows)


def load_days(dates=None) -> dict:
    """指定した日（なければ、使わない日を除く全日）の入力をまとめて読む。"""
    windows, ambient_sensor = spray_windows_by_day()
    dates = dates or [d for d in sorted(windows) if d not in DAYS_NOT_USED]
    return {d: load_day(d, windows[d], ambient_sensor[d]) for d in dates}


def six_sunny_days() -> list[str]:
    """当てはめに使う晴れの6日（9/26 と使わない日を除く）"""
    return [d for d in sorted(spray_windows_by_day()[0]) if d != DAY_0926 and d not in DAYS_NOT_USED]


# ============================================================================
# シミュレーション
# ============================================================================
def unpack_parameters(theta: np.ndarray) -> dict:
    """theta：形が (8 位置, 6 未知数) の配列。D・mw は単位を kg 系に直す（g/m²/分 → kg/m²/s、g/m² → kg/m²）。"""
    parameters = {name: theta[:, i].astype(float) for i, name in enumerate(PARAMETER_NAMES)}
    parameters["D"] = parameters["D"] / 1000 / 60
    parameters["mw"] = parameters["mw"] / 1000
    return parameters


def simulate(day: dict, theta: np.ndarray, return_state=False):
    """モデルを10秒ずつ進めて、8位置の熱流束 q を計算する。
    return_state なら、水の量 m と服の表面温度 Tf の時系列も返す。"""
    parameters = unpack_parameters(theta)
    R, a, hf, alpha, D, mw = (parameters[name] for name in PARAMETER_NAMES)
    offsets = zero_offsets()
    Ts, Ta, xa, G, V, s = day["Ts"], day["Ta"], day["xa"], day["G"], day["V"], day["s"]
    n_steps = Ts.shape[1]
    # 最初は服が乾いている（m = 0）とし、Tf の最初の値は Ts − 2 °C とする
    water = np.zeros(8)
    Tf = Ts[:, 0] - 2.0
    heat_flux = np.empty((8, n_steps)); water_history = np.empty((8, n_steps)); Tf_history = np.empty((8, n_steps))
    wind_term = V ** 0.6
    for k in range(n_steps):
        # この時刻の対流の熱伝達率（風の分＋噴霧中のファンの分）と、濡れている面積の割合
        hc = a * wind_term[k] + hf * s[k]
        wet_fraction = 1.0 - np.exp(-water / mw)
        # 蒸発の係数（ルイスの関係で hc から求める）
        evaporation_coefficient = wet_fraction * hc * LATENT_HEAT / AIR_SPECIFIC_HEAT
        for _ in range(3):  # ニュートン法で、熱収支のつり合う Tf を解く
            balance = ((Ts[:, k] - Tf) / R + (hc + RADIATIVE_COEFFICIENT) * (Ta[k] - Tf) + alpha * G[k]
                       - evaporation_coefficient * (saturated_humidity(Tf) - xa[k]))
            balance_slope = (-1.0 / R - (hc + RADIATIVE_COEFFICIENT)
                             - evaporation_coefficient * saturated_humidity_slope(Tf))
            Tf = Tf - balance / balance_slope
        # 蒸発の速さ E [kg/(m²s)]（結露はさせないので 0 以上）
        evaporation = np.maximum(wet_fraction * hc / AIR_SPECIFIC_HEAT * (saturated_humidity(Tf) - xa[k]), 0.0)
        # センサーを通る熱流束 = 内側から服の表面への伝導 + ゼロ点
        heat_flux[:, k] = (Ts[:, k] - Tf) / R + offsets
        if return_state:
            water_history[:, k] = water; Tf_history[:, k] = Tf
        # 水の量を進める：噴霧で D だけ増え、蒸発で E だけ減る（0〜mmax の範囲におさめる）
        water = np.clip(water + TIME_STEP * (D * s[k] - evaporation), 0.0, MAX_WATER)
    return (heat_flux, water_history, Tf_history) if return_state else heat_flux


# ============================================================================
# 当てはめ
# ============================================================================
def to_unit_range(theta):
    """未知数を、探す範囲 [下限, 上限] → [0, 1] に正規化して1列に並べる（当てはめはこの空間で行う）"""
    return ((theta - LOWER_BOUNDS) / (UPPER_BOUNDS - LOWER_BOUNDS)).ravel()


def from_unit_range(z):
    """to_unit_range の逆。(8, 6) の配列に戻す"""
    return LOWER_BOUNDS + z.reshape(8, len(PARAMETER_NAMES)) * (UPPER_BOUNDS - LOWER_BOUNDS)


def jacobian_sparsity(days):
    """ヤコビ行列のどこが0でないかを作る：位置 j の残差は、位置 j の未知数（6個）だけで決まる。
    これを教えると、least_squares の数値微分がずっと速くなる。"""
    n_points = sum(d["q"].shape[1] for d in days.values())
    sparsity = lil_matrix((8 * n_points * 1, 8 * len(PARAMETER_NAMES)), dtype=int)
    # residuals は (8, 全点) を1列にしたもの：位置 j の行 = j*N 〜 (j+1)*N−1
    for row in range(8):
        sparsity[row * n_points:(row + 1) * n_points, row * len(PARAMETER_NAMES):(row + 1) * len(PARAMETER_NAMES)] = 1
    return sparsity


def residuals(z, days):
    """全日の（計算 − 実測）を1列に並べて返す（least_squares が小さくする量）。
    (8, 全点) を1列にするので、位置ごとに残差が続けて並ぶ。"""
    theta = from_unit_range(z)
    blocks = [simulate(d, theta) - d["q"] for d in days.values()]  # 各 (8, その日の点の数)
    return np.concatenate(blocks, axis=1).ravel()


def fit(days: dict, starts: int = 4, seed: int = 0, verbose=True):
    """多点スタートの当てはめ：最初の値を変えて starts 回当てはめ、残差の2乗和（cost）がいちばん小さい結果を返す。"""
    rng = np.random.default_rng(seed)
    sparsity = jacobian_sparsity(days)
    best = None
    initial = np.tile(INITIAL_GUESS, (8, 1))
    for k in range(starts):
        # 1回目は INITIAL_GUESS から、2回目以降はそれを 0.4〜2.5 倍の範囲でランダムに変えた値から始める
        theta0 = (initial if k == 0
                  else np.clip(initial * rng.uniform(0.4, 2.5, initial.shape), LOWER_BOUNDS + 1e-6, UPPER_BOUNDS - 1e-6))
        started = time.time()
        # 範囲つきの非線形最小二乗（least_squares）で当てはめる
        result = least_squares(residuals, to_unit_range(theta0), bounds=(0, 1), jac_sparsity=sparsity, args=(days,),
                               x_scale="jac", max_nfev=150, verbose=0)
        if verbose:
            print(f"  start {k}: cost {result.cost:.4g}  nfev {result.nfev}  {time.time() - started:.0f}s", flush=True)
        if best is None or result.cost < best.cost:
            best = result
    return from_unit_range(best.x), best


def parameters_table(theta, tag):
    """位置 × 未知数の表にする（fit 列に、どのデータで当てはめたかを書く）"""
    table = pd.DataFrame(theta, columns=PARAMETER_NAMES)
    table.insert(0, "pos", range(1, 9)); table.insert(0, "fit", tag)
    return table


def _leave_one_day_out_job(arguments):
    """1日抜きの1回分：held_out の日を除いた日で当てはめる（並列で動かすための関数）"""
    held_out, train_dates = arguments
    theta, result = fit(load_days(train_dates), starts=3, verbose=False)
    return held_out, theta, result.cost


def run_fit(mode: str, starts: int | None = None) -> None:
    """当てはめを実行して CSV に保存する。mode：fit・loo・fit_sep・loo_sep・speed"""
    six = six_sunny_days()
    if mode == "fit":
        days = load_days(six)
        print("データ点:", {d: v["q"].shape[1] for d, v in days.items()}, flush=True)
        started = time.time()
        theta, result = fit(days, starts=starts or 4)
        print(f"完了 {time.time() - started:.0f}s cost {result.cost:.4g}")
        table = parameters_table(theta, "6日")
        table.to_csv(CSV_DIR / "water_params_6d.csv", index=False)
        print(table.round(4).to_string(index=False))
    elif mode == "loo":
        # 6日のうち1日ずつ抜いて当てはめる。6つを並列に計算する
        jobs = [(held_out, [d for d in six if d != held_out]) for held_out in six]
        tables = []
        with ProcessPoolExecutor(max_workers=6) as executor:
            for held_out, theta, cost in executor.map(_leave_one_day_out_job, jobs):
                print("抜いた日", held_out, "cost", round(cost, 1), flush=True)
                tables.append(parameters_table(theta, f"抜き {held_out}"))
        pd.concat(tables).to_csv(CSV_DIR / "water_params_loo.csv", index=False)
    elif mode in ("fit_sep", "loo_sep"):
        # 8月と9月で素材の対応が変わった可能性があるので、9月の晴れの4日だけで決める版
        september = [d for d in six if d.startswith("2025-09")]
        if mode == "fit_sep":
            started = time.time()
            theta, result = fit(load_days(september), starts=3)
            print(f"完了 {time.time() - started:.0f}s cost {result.cost:.4g}")
            table = parameters_table(theta, "9月4日")
            table.to_csv(CSV_DIR / "water_params_sep.csv", index=False)
            print(table.round(4).to_string(index=False))
        else:
            jobs = [(held_out, [d for d in september if d != held_out]) for held_out in september]
            tables = []
            with ProcessPoolExecutor(max_workers=4) as executor:
                for held_out, theta, cost in executor.map(_leave_one_day_out_job, jobs):
                    print("抜いた日", held_out, "cost", round(cost, 1), flush=True)
                    tables.append(parameters_table(theta, f"抜き {held_out}"))
            pd.concat(tables).to_csv(CSV_DIR / "water_params_sep_loo.csv", index=False)
    elif mode == "speed":  # 1日分の計算にかかる時間を測る（確認用）
        days = load_days(six[:1])
        started = time.time()
        heat_flux = simulate(days[six[0]], np.tile(INITIAL_GUESS, (8, 1)))
        print("1日の計算", round(time.time() - started, 3), "s", heat_flux.shape)


# ============================================================================
# 評価
# ============================================================================
def theta_from_table(table, tag):
    """当てはめの結果の表から、指定した当てはめ（tag）の 8位置 × 6未知数 の値を取り出す"""
    return table[table.fit == tag].sort_values("pos")[PARAMETER_NAMES].values


def r_squared(observed, predicted, weights=None):
    """決定係数 R²（weights を渡せば重み付き）"""
    weights = np.ones_like(observed) if weights is None else weights
    return 1 - np.average((observed - predicted) ** 2, weights=weights) / np.average(
        (observed - np.average(observed, weights=weights)) ** 2, weights=weights)


def run_table(day, heat_flux, water=None):
    """噴霧回 × 前後ごとに、噴霧中（開始2分後〜停止10秒前）と噴霧前（90秒前〜10秒前）の熱流束の中央値を、
    実測とモデルで並べる。water（水の量）を渡せば、噴霧直前の水の量 [g/m²] も加える。"""
    times = day["t"]
    rows = []
    for run_number, on, off in day["windows"]:
        during = (times >= on + pd.Timedelta("2min")) & (times <= off - pd.Timedelta("10s"))
        before = (times >= on - pd.Timedelta("90s")) & (times <= on - pd.Timedelta("10s"))
        for side, side_rows in (("前側", FRONT_ROWS), ("後側", BACK_ROWS)):
            row = dict(run=run_number, side=side,
                       obs=np.median(day["q"][side_rows][:, during], axis=1).mean(),
                       dyn=np.median(heat_flux[side_rows][:, during], axis=1).mean(),
                       obs_q0=np.median(day["q"][side_rows][:, before], axis=1).mean() if before.any() else np.nan,
                       dyn_q0=np.median(heat_flux[side_rows][:, before], axis=1).mean() if before.any() else np.nan)
            if water is not None:
                row["m_start_g"] = water[side_rows][:, before].mean() * 1000 if before.any() else np.nan
            rows.append(row)
    return pd.DataFrame(rows)


def persistence_at_5min(day, heat_flux):
    """停止5分後の残存率（前側）を、実測とモデルのそれぞれで求める（06_after_spray_persistence.py と同じ定義。
    停止後5.5分まで見られない回は除く）。"""
    times = day["t"]
    starts = sorted(on for _, on, _ in day["windows"])
    rows = []
    for run_number, on, off in day["windows"]:
        next_start = min([s for s in starts if s > on], default=times[-1] + pd.Timedelta("10s"))
        window_end = min(off + pd.Timedelta("12min"), next_start - pd.Timedelta("30s"), times[-1])
        if (window_end - off) < pd.Timedelta("5.5min"):
            continue
        before = (times >= on - pd.Timedelta("90s")) & (times <= on - pd.Timedelta("10s"))
        at_stop = (times >= off - pd.Timedelta("90s")) & (times <= off - pd.Timedelta("10s"))
        at_5min = (times >= off + pd.Timedelta("4.5min")) & (times < off + pd.Timedelta("5.5min"))
        for source, values in (("obs", day["q"]), ("dyn", heat_flux)):
            fractions = []
            for row_index in FRONT_ROWS:
                heat_flux_before = np.median(values[row_index][before])
                excess_at_stop = np.median(values[row_index][at_stop]) - heat_flux_before
                if excess_at_stop > 20:
                    fractions.append(np.median(values[row_index][at_5min] - heat_flux_before) / excess_at_stop)
            rows.append(dict(date=day["date"], run=run_number, src=source,
                             f5=np.mean(fractions) if fractions else np.nan, G=day["G"][at_stop].mean()))
    return pd.DataFrame(rows)


def evaluate(mode: str = "6d") -> None:
    """当てはめた結果を評価する。mode：6d（晴れの6日で決めた値）か sep（9月の晴れの4日で決めた値）"""
    suffix = "" if mode == "6d" else "_sep"
    days = load_days()
    six = [d for d in sorted(days) if d != DAY_0926]
    if mode == "6d":
        whole_fit = pd.read_csv(CSV_DIR / "water_params_6d.csv")
        leave_one_out_fits = pd.read_csv(CSV_DIR / "water_params_loo.csv")
        theta_all = theta_from_table(whole_fit, "6日")
        train_days = six
    else:
        whole_fit = pd.read_csv(CSV_DIR / "water_params_sep.csv")
        leave_one_out_fits = pd.read_csv(CSV_DIR / "water_params_sep_loo.csv")
        theta_all = theta_from_table(whole_fit, "9月4日")
        train_days = [d for d in six if d.startswith("2025-09")]

    # ---------------- 1. 1日抜き ----------------
    simulated = {}
    for date in six:  # 当てはめに使った日は1日抜きの値、使っていない日（sep のときの8月）は全体の値で予測
        simulated[date] = simulate(days[date], theta_from_table(leave_one_out_fits, f"抜き {date}")
                                   if date in train_days else theta_all)
    # 9/26 は晴れの日で決めた値で予測し、水の量と服の表面温度も残す
    simulated[DAY_0926], water_0926, _ = simulate(days[DAY_0926], theta_all, return_state=True)

    rows = []
    # 日 × 前後ごとに、時系列全体（10秒ごとの全点）の R² と RMSE を求める
    for date in sorted(days):
        observed, predicted = days[date]["q"], simulated[date]
        for side, side_rows in (("前側", FRONT_ROWS), ("後側", BACK_ROWS)):
            rows.append(dict(date=date, side=side, R2_series=r_squared(observed[side_rows].ravel(), predicted[side_rows].ravel()),
                             RMSE_series=np.sqrt(((observed[side_rows] - predicted[side_rows]) ** 2).mean())))
    series_fit = pd.DataFrame(rows)

    # 噴霧中の点（卒論の式と同じ点、baseline_points.csv）で比べる
    points = pd.read_csv(CSV_DIR / "baseline_points.csv", parse_dates=["time"])
    dynamic_prediction = np.full(len(points), np.nan)
    # モデルの時系列から、baseline_points.csv の各点と同じ時刻・位置の値を取り出す
    for date in sorted(days):
        times = days[date]["t"]
        index_of_time = pd.Series(range(len(times)), index=times)
        on_day = points.date == date
        step = index_of_time.reindex(points.time[on_day]).values
        found = ~np.isnan(step)
        row_index = points.pos[on_day].values - 1
        values = np.full(on_day.sum(), np.nan)
        values[found] = simulated[date][row_index[found], step[found].astype(int)]
        dynamic_prediction[np.where(on_day)[0]] = values
    points["pred_dyn"] = dynamic_prediction

    def static_prediction(model):
        """卒論の式（A：h(Ts−Twb)、B：日射つき）も、同じ当てはめの日の組で1日抜きにし、それ以外の日は全体の値で予測する"""
        prediction = pd.Series(np.nan, index=points.index)

        def design(table):
            return np.c_[table.Ts - table.Twb] if model == "A" else np.c_[table.Ts - table.Twb, -table.G]

        for date in sorted(days):
            for position in range(1, 9):
                train = points[points.date.isin([d for d in train_days if d != date]) & (points.pos == position)]
                test = points[(points.date == date) & (points.pos == position)]
                sqrt_weights = np.sqrt(train.w.values)
                fitted = np.linalg.lstsq(design(train) * sqrt_weights[:, None], train.q.values * sqrt_weights,
                                         rcond=None)[0]
                prediction[test.index] = design(test) @ fitted
        return prediction

    for model in ("A", "B"):
        points[f"pred_{model}"] = static_prediction(model)
    results = []
    train_label = "6日" if mode == "6d" else "9月4日"
    # 当てはめに使った日・9/26・（8月 または 7日全体）の組ごとに、前側・後側の R²・RMSE・平均を、
    # 動的モデルと式 A・B で比べる
    groups = ((train_label, points[points.date.isin(train_days)]), ("9/26", points[points.date == DAY_0926]),
              ("8月（当てはめに不使用）", points[points.date.str.startswith("2025-08")]) if mode != "6d" else ("7日", points))
    for group_label, subset in groups:
        subset = subset.dropna(subset=["pred_dyn"])
        for side, positions in (("前側", FRONT_POSITIONS), ("後側", BACK_POSITIONS)):
            side_points = subset[subset.pos.isin(positions)]
            row = dict(days=group_label, side=side)
            for model in ("dyn", "A", "B"):
                row[f"R2_{model}"] = r_squared(side_points.q.values, side_points[f"pred_{model}"].values,
                                               side_points.w.values)
                row[f"RMSE_{model}"] = np.sqrt(np.average((side_points.q - side_points[f"pred_{model}"]) ** 2,
                                                          weights=side_points.w))
            row["obs"] = np.average(side_points.q, weights=side_points.w)
            for model in ("dyn", "A", "B"):
                row[f"mean_{model}"] = np.average(side_points[f"pred_{model}"], weights=side_points.w)
            results.append(row)
    cross_validation = pd.DataFrame(results)
    cross_validation.to_csv(CSV_DIR / f"water_eval_cv{suffix}.csv", index=False)
    pd.set_option("display.width", 220)
    print("== 時系列全体の当てはまり（6日は1日抜き、9/26 は6日で決めた値で予測）")
    print(series_fit.pivot(index="date", columns="side", values="R2_series").round(2).to_string())
    print("\n== 噴霧中の点（開始2分後〜停止10秒前）の R²：動的モデル（1日抜き／9/26 は6日で予測）と、卒論の式の1日抜き")
    print(cross_validation.round(2).to_string(index=False))

    # ---------------- 2. 9/26 の回ごとの比較 ----------------
    runs_0926 = run_table(days[DAY_0926], simulated[DAY_0926], water_0926)
    figure_h_runs = pd.read_csv(CSV_DIR / "fig_H_runs.csv")  # 日射つきの式（晴れの日で決めた値）の予測
    runs_0926 = runs_0926.merge(figure_h_runs[["run", "side", "predB"]], on=["run", "side"], how="left")
    runs_0926.to_csv(CSV_DIR / f"water_eval_0926_runs{suffix}.csv", index=False)
    print("\n== 9/26 の回ごと（W/m²、水の量は噴霧直前 g/m²）")
    print(runs_0926.round(1).to_string(index=False))
    for side in ("前側", "後側"):
        side_runs = runs_0926[runs_0926.side == side]
        print(f"{side} 6回平均：実測 {side_runs.obs.mean():.0f}、動的モデル {side_runs.dyn.mean():.0f}、"
              f"日射つきの式 {side_runs.predB.mean():.0f}")

    # 停止5分後の残存率（前側）：日ごとの中央値
    persistence = pd.concat([persistence_at_5min(days[d], simulated[d]) for d in sorted(days)])
    pivot = persistence.pivot_table(index=["date", "run", "G"], columns="src", values="f5").reset_index()
    print("\n== 停止5分後の残存率（前側）：日ごとの中央値")
    print(pivot.groupby("date")[["obs", "dyn", "G"]].median().round(2).to_string())

    # ---------------- 3. もしもの計算 ----------------
    def what_if(modify):
        """9/26 の入力の一部を modify で書き換えて、晴れの日で決めた値のモデルを動かす"""
        day = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in days[DAY_0926].items()}
        modify(day)
        heat_flux, water, _ = simulate(day, theta_all, return_state=True)
        return day, heat_flux, water

    # もしもの条件：晴れの日の日射・風速の中央値、9/22 の外気の絶対湿度
    sunny_radiation = np.median(np.concatenate([days[d]["G"] for d in train_days]))
    windy_speed = np.median(np.concatenate([days[d]["V"] for d in train_days]))
    dry_humidity = days["2025-09-22"]["xa"].mean()
    cases = {"実際の 9/26": lambda d: None,
             f"日射あり（{sunny_radiation:.0f} W/m²）": lambda d: d.__setitem__("G", np.full_like(d["G"], sunny_radiation)),
             f"風あり（{windy_speed:.1f} m/s）": lambda d: d.__setitem__("V", np.full_like(d["V"], windy_speed)),
             "乾いた空気（9/22 の湿度）": lambda d: d.__setitem__("xa", np.full_like(d["xa"], dry_humidity))}
    what_if_rows, curves = [], {}
    # 条件ごとに計算し、回ごとの値と、前側の熱流束・水の量の時系列を残す
    for name, modify in cases.items():
        day, heat_flux, water = what_if(modify)
        table = run_table(day, heat_flux, water)
        curves[name] = (day["t"], heat_flux[FRONT_ROWS].mean(axis=0), water[FRONT_ROWS].mean(axis=0) * 1000,
                        water[BACK_ROWS].mean(axis=0) * 1000)
        for _, row in table.iterrows():
            what_if_rows.append(dict(case=name, run=row.run, side=row.side, dyn=row.dyn, dyn_q0=row.dyn_q0,
                                     m_start_g=row.m_start_g))
    what_if_table = pd.DataFrame(what_if_rows)
    what_if_table.to_csv(CSV_DIR / f"water_whatif_0926{suffix}.csv", index=False)
    print("\n== もしもの計算（前側、噴霧直前の水の量 g/m² と噴霧前の熱流束 W/m²）")
    front_cases = what_if_table[what_if_table.side == "前側"]
    print(front_cases.pivot(index="run", columns="case", values="m_start_g").round(1).to_string())
    print(front_cases.pivot(index="run", columns="case", values="dyn_q0").round(0).to_string())
    print("条件：日射", round(sunny_radiation), "W/m²、風", round(windy_speed, 2), "m/s、9/26 の実際の日射",
          round(days[DAY_0926]["G"].mean()), "風", round(days[DAY_0926]["V"].mean(), 2))

    # ---------------- 図I ----------------
    setup_figure_style("clean")
    day = days[DAY_0926]
    times = day["t"]
    minutes = (times - times[0]).total_seconds() / 60

    def minutes_from_start(timestamp):
        return ((timestamp - times[0]).total_seconds()) / 60

    fig, ax = plt.subplots(2, 2, figsize=(13, 7.6))
    # (a)(b)：9/26 の熱流束の実測とモデル（前側・後側）
    for panel, side_rows, title in ((ax[0, 0], FRONT_ROWS, "(a) 9/26 前側（4か所の平均）"),
                                    (ax[0, 1], BACK_ROWS, "(b) 9/26 後側（4か所の平均）")):
        for _, on, off in day["windows"]:
            panel.axvspan(minutes_from_start(on), minutes_from_start(off), color=BLUE, alpha=0.08, lw=0)
        panel.plot(minutes, day["q"][side_rows].mean(axis=0), color=DARK_GRAY, lw=1.2, label="実測")
        panel.plot(minutes, simulated[DAY_0926][side_rows].mean(axis=0), color=BLUE if side_rows == FRONT_ROWS else ORANGE,
                   lw=2, label="モデル（晴れの6日で決めた値）" if mode == "6d" else "モデル（9月の晴れの4日で決めた値）")
        panel.set_ylabel("熱流束 [W/m²]"); panel.set_xlabel(f"記録開始（{times[0]:%H:%M}）からの時間 [分]")
        panel.set_title(title, fontsize=10, loc="left"); panel.legend(fontsize=8, frameon=False, loc="upper left")
    # (c)：もしもの条件ごとの、前側の水の量の時系列
    panel = ax[1, 0]
    for (name, (case_times, _, front_water, _)), color, line_style in zip(curves.items(), [DARK_GRAY, ORANGE, AQUA, BLUE],
                                                                          ["-", "--", "-.", ":"]):
        panel.plot((case_times - case_times[0]).total_seconds() / 60, front_water, color=color, ls=line_style,
                   lw=2 if name.startswith("実際") else 1.6, label=name)
    for _, on, off in day["windows"]:
        panel.axvspan(minutes_from_start(on), minutes_from_start(off), color=BLUE, alpha=0.08, lw=0)
    panel.set_ylabel("服に残った水（前側の平均） [g/m²]"); panel.set_xlabel(f"記録開始（{times[0]:%H:%M}）からの時間 [分]")
    panel.set_title("(c) モデルの中の水の量と、もしもの計算", fontsize=10, loc="left")
    panel.legend(fontsize=8, frameon=False, loc="upper left")
    # (d)：回ごとの噴霧中の熱流束（実測・動的モデル・日射つきの式）
    panel = ax[1, 1]
    for side, color, offset in (("前側", BLUE, -0.2), ("後側", ORANGE, 0.2)):
        side_runs = runs_0926[runs_0926.side == side]
        panel.plot(side_runs.run + offset, side_runs.obs, "o", color=color, ms=8, mec="white", mew=1.5, label=f"{side} 実測")
        panel.plot(side_runs.run + offset, side_runs.dyn, "s", color=color, ms=7, mfc="white", mew=1.6,
                   label=f"{side} 動的モデル")
        panel.plot(side_runs.run + offset, side_runs.predB, "x", color=color, ms=7, mew=1.6, label=f"{side} 日射つきの式")
    panel.set_xticks(range(1, 7)); panel.set_xlabel("9/26 の噴霧（何回目）"); panel.set_ylabel("噴霧中の熱流束 [W/m²]")
    panel.set_title("(d) 噴霧の回ごとの比較", fontsize=10, loc="left")
    panel.legend(fontsize=7.5, ncol=3, frameon=False, loc="upper left")
    panel.set_ylim(0, max(runs_0926.obs.max(), runs_0926.dyn.max()) * 1.35)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / f"I_water_model{suffix}.png", dpi=150); plt.close(fig)
    print(f"図: results/figures/I_water_model{suffix}.png")


if __name__ == "__main__":
    # コマンドラインの最初の引数で動作を選ぶ（何も付けなければ fit）
    command = sys.argv[1] if len(sys.argv) > 1 else "fit"
    if command == "evaluate":
        evaluate(sys.argv[2] if len(sys.argv) > 2 else "6d")
    else:
        run_fit(command, starts=int(sys.argv[2]) if (command == "fit" and len(sys.argv) > 2) else None)
