"""噴霧を止めた後の冷却の持続（濡れ残り）

考え方
  噴霧を止めても、服に残った水が蒸発するあいだは、熱流束が噴霧前より高いまま残る。
  その残り方を「残存率」で量る：
      残存率 r(t) = 停止 t 分後の (q − q0) ÷ 停止直前（停止の90〜10秒前）の (q − q0)
  q0 は噴霧前の熱流束。停止直前の超過分 (q − q0) が 20 W/m² 以下の系列は、割合がぶれるので求めない。
  装置の内側の時定数（約80秒）より長く残る部分は、服に残った水の蒸発と考えられる。

手順
  1. 晴れの日の残存率と、停止後の追加の放熱（噴霧中の超過熱量との比）
  2. 9/26（曇り）の残存率を同じ定義で足し、日射・乾燥度との関係を見る
  3. 噴霧の開始・停止の時刻がずれていても、1. と 2. の数値が変わらないか（頑健性）

入力   results/csv/features.csv、baseline_runs.csv（05_weather_and_0926.py が作る）、元データ（GL840）
出力   1. persistence.csv, persistence_curves.csv
       2. drying_0926.csv, drying_by_run.csv
       3. persistence_timing.csv
卒論   第7章（停止後の冷却の持続、A と B（素材）の違い、時刻のずれへの頑健性）
実行   .venv/bin/python analysis/code/06_after_spray_persistence.py

主な列
  frac_1min〜frac_8min : 停止の1・3・5・8分後（前後30秒）の残存率の中央値
  excess_end           : 停止直前の超過分 [W/m²]
  E_mist_kJ, E_post10_kJ : 噴霧中の超過熱量、停止後10分の超過熱量 [kJ/m²]（超過分 × 10秒 の合計 ÷ 1000）
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from scipy import stats

from data_loading import read_gl840
from settings import BACK_POSITIONS, CSV_DIR, DAY_0926, FRONT_POSITIONS, POSITION_LABELS
from spray_runs import after_spray_window_end, next_spray_start, read_features, runs_from_features, spray_intervals_0926

STOP_MINUTES = (1, 3, 5, 8)        # 残存率を求める、停止からの時間 [分]
MIN_EXCESS_AT_STOP = 20            # 停止直前の超過分がこれ [W/m²] 以下の系列は、残存率を求めない


# ============================================================================
# 1. 晴れの日の残存率
# ============================================================================
def measure_persistence() -> None:
    """噴霧回 × 位置ごとに、停止後の残存率と超過熱量を求める。"""
    features = read_features()
    runs = runs_from_features(features, Twb="Twb", Ta="Ta", RH="RH", VPD="VPD", dur="dur_min")
    rows, curves = [], []
    for date, day_runs in runs.groupby("date"):
        logger_10s = read_gl840(date).resample("10s").median()
        spray_starts = sorted(day_runs.t_on)
        for _, run in day_runs.iterrows():
            # 観測区間の終わり：停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻
            next_start = next_spray_start(spray_starts, run.t_on, default=logger_10s.index[-1] + pd.Timedelta("10s"))
            window_end = after_spray_window_end(run.t_off, next_start, logger_10s.index[-1], 12, pd.Timedelta("30s"))
            observed_minutes = (window_end - run.t_off).total_seconds() / 60   # 停止後に見られた長さ [分]
            for position in range(1, 9):
                # 噴霧前の熱流束 q0 は、01_prepare_features.py で求めた値（開始の3分前〜31秒前の中央値）を使う
                feature_row = features[(features.date == date) & (features.run == run.run)
                                       & (features.pos == position)].iloc[0]
                heat_flux_before = feature_row.q0
                heat_flux = logger_10s[f"q{position}"]
                # 停止直前（90秒前〜10秒前）の超過分と、停止後の超過分の時系列
                excess_at_stop = heat_flux[run.t_off - pd.Timedelta("90s"): run.t_off - pd.Timedelta("10s")].median() - heat_flux_before
                excess_after = heat_flux[run.t_off: window_end] - heat_flux_before
                minutes_after = (excess_after.index - run.t_off).total_seconds() / 60
                # 残存率 = 停止後の超過分 ÷ 停止直前の超過分
                remaining = (excess_after.values / excess_at_stop if excess_at_stop > MIN_EXCESS_AT_STOP
                             else np.full(len(excess_after), np.nan))
                row = dict(date=date, run=run.run, pos=position, label=POSITION_LABELS[position - 1], dur=run.dur,
                           Twb=run.Twb, Ta=run.Ta, VPD=run.VPD, excess_end=excess_at_stop, obs_min=observed_minutes)
                # 停止の1・3・5・8分後（前後30秒）の残存率の中央値
                for minute in STOP_MINUTES:
                    near = (minutes_after >= minute - 0.5) & (minutes_after < minute + 0.5)
                    row[f"frac_{minute}min"] = (np.nanmedian(remaining[near])
                                                if (near.any() and np.isfinite(remaining[near]).any()) else np.nan)
                # 超過熱量 [kJ/m²] = 超過分 [W/m²] × 10秒 の合計 ÷ 1000（停止後は10分まで。10分見られた回だけ）
                excess_during = heat_flux[run.t_on: run.t_off] - heat_flux_before
                row["E_mist_kJ"] = excess_during.sum() * 10 / 1000
                first_10min = excess_after[minutes_after < 10]
                row["E_post10_kJ"] = first_10min.sum() * 10 / 1000 if observed_minutes >= 10 else np.nan
                rows.append(row)
                curves.append(pd.DataFrame({"date": date, "run": run.run, "pos": position, "t_min": minutes_after,
                                            "frac": remaining}))
    persistence = pd.DataFrame(rows)
    persistence.to_csv(CSV_DIR / "persistence.csv", index=False)
    pd.concat(curves).to_csv(CSV_DIR / "persistence_curves.csv", index=False)

    # ---- 集計して表示する（前側で、停止直前の超過分が 20 W/m² を超える系列だけ） ----
    pd.set_option("display.width", 200)
    front = persistence[persistence.pos.isin(FRONT_POSITIONS) & (persistence.excess_end > MIN_EXCESS_AT_STOP)].copy()
    front["box"] = np.where(front.pos.isin([1, 2]), "A前(P1,P2)", "B前(P7,P8)")
    print("前側: 終了直前の超過分に対する停止後の残存率（中央値）")
    print(front.groupby("box")[["frac_1min", "frac_3min", "frac_5min", "frac_8min"]].median().round(2))
    print(front.groupby(["date", "box"])[["frac_3min", "frac_5min"]].median().unstack().round(2))
    print("停止後10分の超過熱量 / 噴霧中の超過熱量")
    front["ratio"] = front.E_post10_kJ / front.E_mist_kJ
    print(front.groupby("box")[["E_mist_kJ", "E_post10_kJ", "ratio"]].median().round(2))
    # 同じ回の A と B の対比較（位置平均）
    paired = front.groupby(["date", "run", "box"]).frac_5min.mean().unstack().dropna()
    print("同じ回で B前 > A前 だった回:", int((paired.iloc[:, 1] > paired.iloc[:, 0]).sum()), "/", len(paired),
          " 差の中央値:", round((paired.iloc[:, 1] - paired.iloc[:, 0]).median(), 2))
    # 乾き方と外気の乾燥度：スピアマンの順位相関（外気が乾いているほど早く乾くか）
    by_run = front.groupby(["date", "run"]).agg(f5=("frac_5min", "mean"), Twb=("Twb", "first"), Ta=("Ta", "first"),
                                                VPD=("VPD", "first")).dropna()
    print("残存率(5分) vs 気温−湿球温度: rho=%.2f p=%.3f" % stats.spearmanr(by_run.Ta - by_run.Twb, by_run.f5))


# ============================================================================
# 2. 9/26 の残存率と、日射・乾燥度
# ============================================================================
def measure_drying_0926() -> None:
    """9/26 は噴霧を止めた後の濡れ残りが乾きにくかったか（1. と同じ定義で 9/26 を足す）。

    9/26 の q0 は 05_weather_and_0926.py の 3. と同じ（開始90秒前〜10秒前の中央値）。前側だけを見る。
    """
    baseline_runs = pd.read_csv(CSV_DIR / "baseline_runs.csv")
    intervals = spray_intervals_0926()
    logger_10s = read_gl840(DAY_0926).resample("10s").median()
    rows = []
    for index, (spray_on, spray_off) in enumerate(intervals):
        run_number = index + 1
        # 観測区間の終わり：停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻
        next_start = intervals[index + 1][0] if index + 1 < len(intervals) else logger_10s.index[-1] + pd.Timedelta("10s")
        window_end = after_spray_window_end(spray_off, next_start, logger_10s.index[-1], 12, pd.Timedelta("30s"))
        for position in FRONT_POSITIONS:
            heat_flux_before = baseline_runs[(baseline_runs.date == DAY_0926) & (baseline_runs.run == run_number)
                                             & (baseline_runs.pos == position)].q0.iloc[0]
            heat_flux = logger_10s[f"q{position}"]
            excess_at_stop = heat_flux[spray_off - pd.Timedelta("90s"): spray_off - pd.Timedelta("10s")].median() - heat_flux_before
            excess_after = heat_flux[spray_off:window_end] - heat_flux_before
            minutes_after = (excess_after.index - spray_off).total_seconds() / 60
            row = dict(date=DAY_0926, run=run_number, pos=position, excess_end=excess_at_stop,
                       obs_min=(window_end - spray_off).total_seconds() / 60)
            # 停止の1・3・5・8分後（前後30秒）の残存率の中央値。停止直前の超過分が 20 W/m² 以下なら求めない
            for minute in STOP_MINUTES:
                near = (minutes_after >= minute - 0.5) & (minutes_after < minute + 0.5)
                row[f"frac_{minute}min"] = (np.nanmedian(excess_after.values[near] / excess_at_stop)
                                            if (excess_at_stop > MIN_EXCESS_AT_STOP and near.any()) else np.nan)
            rows.append(row)
    drying_0926 = pd.DataFrame(rows)
    drying_0926.to_csv(CSV_DIR / "drying_0926.csv", index=False)

    # 晴れの日の結果（1.）と合わせ、回ごとに前側の平均をとって、その回の条件（気温・湿球温度・日射・風速）と並べる
    persistence = pd.read_csv(CSV_DIR / "persistence.csv")
    persistence = persistence[persistence.pos.isin(FRONT_POSITIONS) & (persistence.excess_end > MIN_EXCESS_AT_STOP)]
    columns = ["date", "run", "pos", "frac_3min", "frac_5min", "obs_min"]
    all_runs = pd.concat([persistence[columns], drying_0926[columns]])
    conditions = baseline_runs.groupby(["date", "run"]).agg(Ta=("Ta", "first"), Twb=("Twb", "first"), G=("G", "first"),
                                                            V=("V", "first")).reset_index()
    by_run = (all_runs.groupby(["date", "run"])[["frac_3min", "frac_5min"]].mean().reset_index()
              .merge(conditions, on=["date", "run"]))
    by_run["wbd"] = by_run.Ta - by_run.Twb   # 湿球温度差（乾燥度の目安）
    by_run.to_csv(CSV_DIR / "drying_by_run.csv", index=False)
    pd.set_option("display.width", 200)
    print("9/26 前側の残存率（回×位置、観測できた分）")
    print(drying_0926.round(2).to_string(index=False))
    print("\n日ごとの残存率（前側、回の平均の中央値）と条件")
    print(by_run.groupby("date").agg(f3=("frac_3min", "median"), f5=("frac_5min", "median"), n=("frac_5min", "count"),
                                     wbd=("wbd", "mean"), G=("G", "mean"), V=("V", "mean")).round(2).to_string())
    # 残存率(5分) と各条件のスピアマン順位相関を、7日と（9/26 を除いた）6日で求める
    for column in ["wbd", "G", "V"]:
        with_rate = by_run.dropna(subset=["frac_5min"])
        without_0926 = with_rate[with_rate.date != DAY_0926]
        print("残存率(5分) と %s：7日 rho=%.2f (p=%.3f, n=%d)／6日 rho=%.2f (p=%.3f)"
              % (column, *stats.spearmanr(with_rate[column], with_rate.frac_5min), len(with_rate),
                 *stats.spearmanr(without_0926[column], without_0926.frac_5min)))


# ============================================================================
# 3. 時刻のずれに対する頑健性
# ============================================================================
# 外部レビュー（ChatGPT）の指摘4への対応。1. と 2. と同じ定義の停止後の量を、噴霧の開始・停止をずらして元データから
# 計算し直す。
#   q0：晴れの日は開始の180〜31秒前、9/26 は開始の90〜10秒前の中央値（1秒値）
#   追加の放熱の比 = 停止後10分の超過熱量 / 噴霧中の超過熱量
# ずらし方
#   一律　：すべての回の開始と停止を同じだけ（−20, −10, +10, +20 秒）ずらす
#   日ごと：日ごとに ±20秒（一様分布）。開始と停止を同じだけ（09_uncertainty_and_sensitivity.py の S5 と同じ）。1,000回
#   回ごと：回ごとに、開始と停止を別々に ±20秒（S5b と同じ、悲観的）。1,000回
# 見る量（卒論 第7章の数値）
#   前側の残存率の中央値（1・3・5・8分後）、後側（1・3・5分後）、追加の放熱の比の中央値、
#   8月に A前の3分後の残存率が0.1未満だった回の数、5分後の残存率と日射・乾燥度（気温 − 湿球温度）の順位相関、
#   9/26 の5分後の残存率と、それが7日の中で最大か
TIMING_SHIFT_SECONDS = 20
TIMING_DRAWS = 1000


def _nanmedian_quiet(values, axis=0):
    """NaN を除いた中央値（全部が NaN のときの警告は出さない）"""
    with np.errstate(all="ignore"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            return np.nanmedian(values, axis=axis)


def check_timing_robustness() -> None:
    """噴霧の開始・停止の時刻をずらして、残存率などの数値がどれだけ動くかを調べる。"""
    rng = np.random.default_rng(20261205)
    features = read_features()
    runs = runs_from_features(features)
    # 9/26 はメモがないので、熱流束から検出した区間を使う
    intervals = spray_intervals_0926()
    runs_0926 = pd.DataFrame({"date": DAY_0926, "run": range(1, 7),
                              "t_on": [on for on, _ in intervals], "t_off": [off for _, off in intervals]})
    all_runs = pd.concat([runs, runs_0926], ignore_index=True).sort_values(["date", "t_on"]).reset_index(drop=True)
    all_runs["is26"] = all_runs.date == DAY_0926

    def to_seconds(times):
        """時刻の並びを、ある基準（2025-01-01）からの秒数にする（ずらす計算を数値で速く行うため）"""
        return ((pd.DatetimeIndex(times) - pd.Timestamp("2025-01-01")) / pd.Timedelta("1s")).values

    all_runs["on"], all_runs["off"] = to_seconds(all_runs.t_on), to_seconds(all_runs.t_off)

    # 日ごとに、1秒値と10秒中央値の時刻（秒）と8位置の熱流束を配列にしておく（くり返しの計算を速くするため）
    arrays_by_day = {}
    for date in all_runs.date.unique():
        logger_1s = read_gl840(date)
        logger_10s = logger_1s.resample("10s").median()
        columns = [f"q{p}" for p in range(1, 9)]
        arrays_by_day[date] = (to_seconds(logger_1s.index), logger_1s[columns].values,
                               to_seconds(logger_10s.index), logger_10s[columns].values)

    # 回ごとの条件（気温・湿球温度・日射）と、乾燥度 wbd（気温 − 湿球温度）を付ける
    conditions = pd.read_csv(CSV_DIR / "baseline_runs.csv").groupby(["date", "run"]).agg(
        Ta=("Ta", "first"), Twb=("Twb", "first"), G=("G", "first")).reset_index()
    conditions["wbd"] = conditions.Ta - conditions.Twb
    all_runs = all_runs.merge(conditions, on=["date", "run"], how="left")

    def persistence_with_shift(shift_on, shift_off):
        """shift_on, shift_off：回ごとのずれ [秒]（all_runs の行の順）。回 × 位置の表を返す"""
        spray_on, spray_off = all_runs.on.values + shift_on, all_runs.off.values + shift_off
        rows = []
        for date, run_rows in all_runs.groupby("date").indices.items():
            seconds_1s, heat_flux_1s, seconds_10s, heat_flux_10s = arrays_by_day[date]
            starts = np.sort(spray_on[run_rows])
            for i in run_rows:
                start, stop = spray_on[i], spray_off[i]
                # 観測区間の終わり：停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻
                later = starts[starts > start]
                next_start = later[0] if len(later) else seconds_10s[-1] + 10
                window_end = min(stop + 720, next_start - 30, seconds_10s[-1])
                # 噴霧前の熱流束 q0（1秒値）：9/26 は開始の90〜10秒前、晴れの日は180〜31秒前の中央値
                if all_runs.is26[i]:
                    before = _nanmedian_quiet(heat_flux_1s[(seconds_1s >= start - 90) & (seconds_1s <= start - 10)])
                else:
                    before = _nanmedian_quiet(heat_flux_1s[(seconds_1s >= start - 180) & (seconds_1s <= start - 31)])
                # 停止の90〜10秒前の超過分、停止後の超過分、噴霧中の超過分（10秒値、8位置まとめて）
                excess_at_stop = _nanmedian_quiet(heat_flux_10s[(seconds_10s >= stop - 90) & (seconds_10s <= stop - 10)]) - before
                after_mask = (seconds_10s >= stop) & (seconds_10s <= window_end)
                excess_after = heat_flux_10s[after_mask] - before
                minutes_after = (seconds_10s[after_mask] - stop) / 60
                excess_during = heat_flux_10s[(seconds_10s >= start) & (seconds_10s <= stop)] - before
                observed_minutes = (window_end - stop) / 60
                for group in range(8):
                    usable = excess_at_stop[group] > MIN_EXCESS_AT_STOP
                    row = dict(i=i, date=date, run=all_runs.run[i], pos=group + 1, excess_end=excess_at_stop[group])
                    remaining = (excess_after[:, group] / excess_at_stop[group] if usable
                                 else np.full(len(excess_after), np.nan))
                    for minute in STOP_MINUTES:
                        near = (minutes_after >= minute - 0.5) & (minutes_after < minute + 0.5)
                        row[f"frac_{minute}min"] = (_nanmedian_quiet(remaining[near])
                                                    if (near.any() and np.isfinite(remaining[near]).any()) else np.nan)
                    # 超過熱量 [kJ/m²]（停止後の分は、10分まで見られた回だけ）
                    row["E_mist"] = np.nansum(excess_during[:, group]) * 10 / 1000
                    row["E_post10"] = (np.nansum(excess_after[minutes_after < 10, group]) * 10 / 1000
                                       if observed_minutes >= 10 else np.nan)
                    rows.append(row)
        return pd.DataFrame(rows)

    def summary_numbers(table):
        """回 × 位置の表から、卒論 第7章で使う数値をまとめる"""
        out = {}
        sunny = table[table.date != DAY_0926]
        # 晴れの日の前側で、停止直前の超過分が 20 W/m² を超える系列
        front = sunny[sunny.pos.isin(FRONT_POSITIONS) & (sunny.excess_end > MIN_EXCESS_AT_STOP)].copy()
        for minute in STOP_MINUTES:
            out[f"前側_r{minute}"] = front[f"frac_{minute}min"].median()
        back = sunny[sunny.pos.isin(BACK_POSITIONS) & (sunny.excess_end > MIN_EXCESS_AT_STOP)]
        for minute in (1, 3, 5):
            out[f"後側_r{minute}"] = back[f"frac_{minute}min"].median()
        ratio = (front.E_post10 / front.E_mist).dropna()
        out["放熱の比"], out["放熱の比_q1"], out["放熱の比_q3"] = ratio.median(), ratio.quantile(.25), ratio.quantile(.75)
        front["box"] = np.where(front.pos.isin([1, 2]), "A", "B")
        # 8月の回ごとに、A前（P1・P2）と B前（P7・P8）の3分後の残存率を平均し、条件に当てはまる回を数える
        august = front[front.date.str.startswith("2025-08")].groupby(["date", "run", "box"]).frac_3min.mean().unstack()
        out["8月_A前r3<0.1_回"] = int((august.A < 0.1).sum())
        out["8月_比べた回"] = int(august.A.notna().sum())
        out["8月_B前r3>=0.3_回"] = int((august.B >= 0.3).sum())
        out["8月_B比べた回"] = int(august.B.notna().sum())
        # 回ごと（前側の平均、9/26 を含む7日）
        front_all = table[table.pos.isin(FRONT_POSITIONS) & (table.excess_end > MIN_EXCESS_AT_STOP)]
        by_run = (front_all.groupby("i")[["frac_5min"]].mean().join(all_runs[["date", "G", "wbd"]])
                  .dropna(subset=["frac_5min"]))
        by_run_sunny = by_run[by_run.date != DAY_0926]
        out["rho_r5_日射_7日"], out["p_r5_日射_7日"] = stats.spearmanr(by_run.G, by_run.frac_5min)
        out["rho_r5_日射_6日"], out["p_r5_日射_6日"] = stats.spearmanr(by_run_sunny.G, by_run_sunny.frac_5min)
        out["rho_r5_乾燥度_7日"], out["p_r5_乾燥度_7日"] = stats.spearmanr(by_run.wbd, by_run.frac_5min)
        out["rho_r5_乾燥度_6日"], out["p_r5_乾燥度_6日"] = stats.spearmanr(by_run_sunny.wbd, by_run_sunny.frac_5min)
        # 日ごとの5分後の残存率（回の中央値）と、9/26 が7日の中で最大か
        by_day = by_run.groupby("date").frac_5min.median()
        out["9/26_r5"] = by_day[DAY_0926]
        out["9/26_r5_ほかの日の最大"] = by_day.drop(DAY_0926).max()
        out["9/26_が最大"] = float(by_day.idxmax() == DAY_0926)
        return out

    # ---- ずらさない場合が 1.・2. の結果と一致することを確かめる ----
    n_runs = len(all_runs)
    unshifted = persistence_with_shift(np.zeros(n_runs), np.zeros(n_runs))
    reference = pd.read_csv(CSV_DIR / "persistence.csv")
    check = unshifted[unshifted.date != DAY_0926].merge(reference, on=["date", "run", "pos"], suffixes=("", "_ref"))
    assert (len(check) == len(reference) and np.allclose(check.frac_5min, check.frac_5min_ref, equal_nan=True)
            and np.allclose(check.E_post10, check.E_post10_kJ, equal_nan=True)
            and np.allclose(check.E_mist, check.E_mist_kJ))
    reference_0926 = pd.read_csv(CSV_DIR / "drying_0926.csv")
    check_0926 = unshifted[unshifted.date == DAY_0926].merge(reference_0926, on=["date", "run", "pos"],
                                                             suffixes=("", "_ref"))
    assert np.allclose(check_0926.frac_5min, check_0926.frac_5min_ref, equal_nan=True)
    base = summary_numbers(unshifted)

    rows = [dict(scenario="ずらさない", n=1, stat="値", **base)]
    # 一律のずらし：すべての回を同じだけずらす
    for shift in (-20, -10, 10, 20):
        rows.append(dict(scenario=f"一律 {shift:+d}秒", n=1, stat="値",
                         **summary_numbers(persistence_with_shift(np.full(n_runs, shift), np.full(n_runs, shift)))))
    day_index = all_runs.date.map({d: k for k, d in enumerate(all_runs.date.unique())}).values
    # 乱数のずらし（日ごと・回ごと）を1000回くり返し、各数値の中央値と95%範囲、条件に当てはまった割合をまとめる
    for name in ("日ごと ±20秒", "回ごと・開始と停止を別々 ±20秒"):
        draws = []
        for _ in range(TIMING_DRAWS):
            if name.startswith("日ごと"):
                shift_by_day = rng.uniform(-TIMING_SHIFT_SECONDS, TIMING_SHIFT_SECONDS, day_index.max() + 1)[day_index]
                draws.append(summary_numbers(persistence_with_shift(shift_by_day, shift_by_day)))
            else:
                draws.append(summary_numbers(persistence_with_shift(
                    rng.uniform(-TIMING_SHIFT_SECONDS, TIMING_SHIFT_SECONDS, n_runs),
                    rng.uniform(-TIMING_SHIFT_SECONDS, TIMING_SHIFT_SECONDS, n_runs))))
        draws = pd.DataFrame(draws)
        for stat, function in (("中央値", lambda c: c.median()), ("2.5%", lambda c: c.quantile(.025)),
                               ("97.5%", lambda c: c.quantile(.975))):
            rows.append(dict(scenario=name, n=TIMING_DRAWS, stat=stat, **{k: function(draws[k]) for k in draws.columns}))
        rows.append(dict(scenario=name, n=TIMING_DRAWS, stat="割合：9/26 が最大", **{"9/26_が最大": draws["9/26_が最大"].mean()}))
        rows.append(dict(scenario=name, n=TIMING_DRAWS, stat="割合：日射の相関 p<0.05（6日）",
                         **{"p_r5_日射_6日": (draws["p_r5_日射_6日"] < 0.05).mean()}))
        rows.append(dict(scenario=name, n=TIMING_DRAWS, stat="割合：日射の相関 p<0.05（7日）",
                         **{"p_r5_日射_7日": (draws["p_r5_日射_7日"] < 0.05).mean()}))
    timing = pd.DataFrame(rows)
    timing.to_csv(CSV_DIR / "persistence_timing.csv", index=False, float_format="%.4g")
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    shown = ["前側_r1", "前側_r3", "前側_r5", "前側_r8", "後側_r1", "後側_r3", "後側_r5", "放熱の比", "8月_A前r3<0.1_回",
             "8月_比べた回", "8月_B前r3>=0.3_回", "8月_B比べた回", "rho_r5_日射_6日", "p_r5_日射_6日", "rho_r5_日射_7日",
             "p_r5_日射_7日", "rho_r5_乾燥度_6日", "p_r5_乾燥度_6日", "rho_r5_乾燥度_7日", "9/26_r5", "9/26_r5_ほかの日の最大",
             "9/26_が最大"]
    print(timing.set_index(["scenario", "stat"])[shown].round(3).T.to_string())


if __name__ == "__main__":
    measure_persistence()
    measure_drying_0926()        # baseline_runs.csv（05_weather_and_0926.py）と persistence.csv を使う
    check_timing_robustness()    # persistence.csv と drying_0926.csv で、ずらさない場合の一致を確かめる
