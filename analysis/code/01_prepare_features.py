"""前処理：噴霧時刻の補正と、噴霧回 × 位置ごとの特徴量

目的
  手書きのメモの噴霧時刻を、熱流束が跳ねた時刻に合わせて補正し、噴霧回 × 位置（P1〜P8）ごとに
  「噴霧前の値」「噴霧中にどれだけ増えたか」「外気の条件」などを1行にまとめる。ほとんどの解析がこの表から始まる。

手順
  1. 時刻の照合：メモの開始・停止の時刻と、熱流束が急に増えた・減った時刻のずれを、噴霧回ごとに求める
  2. 特徴量：ずれの日ごとの中央値で時刻を補正し、噴霧回 × 位置ごとの特徴量を計算する

入力   analysis/data/events_notes.csv、元データ（GL840・GL820・温湿度計）
出力   results/csv/timing_check.csv（1. の結果）、results/csv/features.csv（2. の結果）
卒論   第4章（ロガーの時計の照合、噴霧区間、外気計の選び方）、第5章
実行   .venv/bin/python analysis/code/01_prepare_features.py

features.csv の主な列（1行 = 1回の噴霧 × 1つの位置）
  date, run, pos, label        : 実験日、何回目、位置の番号（1〜8）、位置の名前（A前1 など）
  t_on, t_off                  : 補正後の噴霧の開始・停止の時刻
  dur_min, dur_actual_min      : 噴霧時間（呼び：5分か10分）と、実際の長さ [分]
  T0, q0                       : 噴霧前（開始の3分前〜31秒前）のセンサー面の温度 [°C] と熱流束 [W/m²] の中央値
  dq_mist, dq_late, dq_jump    : 熱流束が噴霧前からどれだけ増えたか（噴霧中の平均・最後の2分・開始直後）[W/m²]
  theta_end, cool_rate         : 噴霧でセンサー面がどれだけ冷えたか [K]、噴霧中の冷える速さ [K/分]
  amb, Ta, RH, Twb, VPD        : 外気に使った温湿度計、その気温・相対湿度・湿球温度・飽差（噴霧開始5分前〜停止の中央値）
  plume, plume_*               : ミストを浴びた温湿度計と、その噴霧中の値（ある日だけ）
  Tin0, dTin_end, CH9_*        : 容器側の温度（GL820 がある日だけ）
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from data_loading import GL820_FILES, read_gl820, read_gl840, read_thermohygrometers
from psychrometrics import saturation_vapor_pressure_kpa, wet_bulb_temperature
from settings import CSV_DIR, POSITION_LABELS
from spray_runs import read_clock_offsets, read_spray_notes, select_ambient_and_plume_sensors


# ============================================================================
# 1. 時刻の照合
# ============================================================================
def check_spray_timing() -> pd.DataFrame:
    """メモの噴霧時刻と、熱流束の立ち上がり・立ち下がりの時刻のずれを、噴霧回ごとに求める。"""
    notes = read_spray_notes()
    notes = notes[notes.status != "detected"]  # メモが無く熱流束から検出した回は照合しない（補正 0）
    rows = []
    for date, day_notes in notes.groupby("date"):
        logger_1s = read_gl840(date)
        # 前側4か所（P1・P2・P7・P8）の熱流束を平均し、15秒の移動中央値でならしてから、20秒差分をとる
        front_heat_flux = logger_1s[["q1", "q2", "q7", "q8"]].mean(axis=1).rolling(15, center=True).median()
        change_20s = front_heat_flux.diff(20)
        for _, note in day_notes.iterrows():
            noted_on = pd.Timestamp(f"{date} {note.mist_start}")
            noted_off = pd.Timestamp(f"{date} {note.mist_end}")
            # 噴霧開始のメモ時刻の6分前〜3分後で、熱流束がいちばん急に増えた時刻を立ち上がりとする
            # （20秒差分は20秒の幅の終わりの時刻に付くので、真ん中に合わせて10秒戻す）
            around_on = change_20s[noted_on - pd.Timedelta("6min"): noted_on + pd.Timedelta("3min")]
            detected_on = around_on.idxmax() - pd.Timedelta("10s")
            # 噴霧停止のメモ時刻の前後4分で、熱流束がいちばん急に減った時刻を立ち下がりとする
            around_off = change_20s[noted_off - pd.Timedelta("4min"):
                                    min(noted_off + pd.Timedelta("4min"), change_20s.index[-1])]
            detected_off = around_off.idxmin() - pd.Timedelta("10s")
            # ずれ（秒）= 検出した時刻 − メモの時刻。正なら、熱流束の変化がメモより遅れている
            rows.append(dict(date=date, run=note.run, note_on=note.mist_start, det_on=detected_on.strftime("%H:%M:%S"),
                             lag_on_s=(detected_on - noted_on).total_seconds(), jump=around_on.max(),
                             note_off=note.mist_end, det_off=detected_off.strftime("%H:%M:%S"),
                             lag_off_s=(detected_off - noted_off).total_seconds(), drop=around_off.min()))
    timing = pd.DataFrame(rows)
    timing.to_csv(CSV_DIR / "timing_check.csv", index=False)
    print(timing.round(0).to_string())
    # 日ごとのずれの中央値（2. で時刻の補正に使う）
    print(timing.groupby("date")[["lag_on_s", "lag_off_s"]].median())
    return timing


# ============================================================================
# 2. 特徴量
# ============================================================================
def build_features() -> pd.DataFrame:
    """補正した噴霧区間ごとに、位置ごとの特徴量を計算して features.csv に保存する。"""
    notes = read_spray_notes()
    clock_offsets = read_clock_offsets()
    print("日別の時刻補正 [s]:", clock_offsets)
    rows = []
    # 実験日ごとに、データを読み、どの温湿度計を外気・ミスト内として使うかを決める
    for date, day_notes in notes.groupby("date"):
        logger_1s = read_gl840(date)
        sensors = read_thermohygrometers(date)
        offset = pd.Timedelta(seconds=clock_offsets.get(date, 0.0))
        # 補正した噴霧区間の一覧。噴霧中の湿度の振れ方から、外気計とミスト内の計を選ぶのに使う
        spray_windows = [(pd.Timestamp(f"{date} {start}") + offset, pd.Timestamp(f"{date} {stop}") + offset)
                         for start, stop in zip(day_notes.mist_start, day_notes.mist_end)]
        ambient_name, plume_name, scores = select_ambient_and_plume_sensors(date, spray_windows)
        print(date, "外気:", ambient_name, "ミスト内:", plume_name, scores.round(0).to_dict())
        inner_logger_1s = read_gl820(date) if date in GL820_FILES else None
        spray_starts = [pd.Timestamp(f"{date} {start}") + offset for start in day_notes.mist_start]
        # 噴霧回ごとに、比べるための区間を切り出す
        for _, note in day_notes.iterrows():
            spray_on = pd.Timestamp(f"{date} {note.mist_start}") + offset
            spray_off = pd.Timestamp(f"{date} {note.mist_end}") + offset
            # 回復区間（停止後）の終わり。features.csv には回復区間の長さ rec_len_min だけを残す。
            # 終わり＝噴霧停止の10分後、次の噴霧の60秒前、データの終わりのうち、いちばん早い時刻
            next_start = min([s for s in spray_starts if s > spray_on], default=logger_1s.index[-1])
            recovery_end = min(spray_off + pd.Timedelta("10min"), next_start - pd.Timedelta("60s"), logger_1s.index[-1])
            # 比べる区間（1秒値）
            before = logger_1s[spray_on - pd.Timedelta("180s"): spray_on - pd.Timedelta("31s")]   # 噴霧前：3分前〜31秒前
            during = logger_1s[spray_on: spray_off - pd.Timedelta("1s")]                         # 噴霧中
            last_2min = logger_1s[spray_off - pd.Timedelta("120s"): spray_off - pd.Timedelta("1s")]  # 噴霧の最後の2分
            first_minute = logger_1s[spray_on + pd.Timedelta("10s"): spray_on + pd.Timedelta("60s")]  # 開始の10〜60秒後

            # 外気とミスト内の温湿度計の値（噴霧回で1つ。全位置で同じ）
            conditions = {}
            if ambient_name:
                ambient = sensors[ambient_name][spray_on - pd.Timedelta("5min"): spray_off]  # 噴霧開始5分前〜停止
                conditions = dict(amb=ambient_name, Ta=ambient.air.median(), RH=ambient.rh.median())
                conditions["Twb"] = float(wet_bulb_temperature(conditions["Ta"], conditions["RH"]))
                # 飽差 [kPa] = 飽和水蒸気圧 × (1 − 相対湿度)
                conditions["VPD"] = float(saturation_vapor_pressure_kpa(conditions["Ta"]) * (1 - conditions["RH"] / 100))
            if plume_name:
                plume = sensors[plume_name][spray_on: spray_off]
                conditions["plume"] = plume_name
                conditions["plume_rh_max"] = plume.rh.max()
                conditions["plume_air_min"] = plume.air.min()
                conditions["plume_Twb_mist"] = float(np.nanmedian(wet_bulb_temperature(plume.air, plume.rh)))
            # GL820 がある日は、濡れる熱電対 CH9 の噴霧中の最低値と、噴霧前の値も残す
            if inner_logger_1s is not None:
                conditions["CH9_min_mist"] = inner_logger_1s[spray_on: spray_off]["CH9"].rolling(10).median().min()
                conditions["CH9_base"] = inner_logger_1s[spray_on - pd.Timedelta("180s"):
                                                         spray_on - pd.Timedelta("31s")]["CH9"].median()

            # 位置（P1〜P8）ごとに、特徴量を1行にまとめる
            for position in range(1, 9):
                temperature, heat_flux = f"T{position}", f"q{position}"
                # 噴霧前の温度の傾き [°C/分]（もともとの温度の流れ＝ドリフト）。データが60点以下なら求めない
                minutes_before = (before.index - spray_on).total_seconds() / 60
                drift = (np.polyfit(minutes_before, before[temperature].values, 1)[0]
                         if before[temperature].notna().sum() > 60 else np.nan)
                # 噴霧中の温度の傾き [°C/分]。符号を変えたものが冷える速さ cool_rate
                minutes_during = (during.index - spray_on).total_seconds() / 60
                slope_during = np.polyfit(minutes_during, during[temperature].values, 1)[0]
                heat_flux_before = before[heat_flux].median()
                row = dict(date=date, run=int(note.run), pos=position, label=POSITION_LABELS[position - 1],
                           t_on=spray_on, t_off=spray_off,
                           # dur_min は呼びの噴霧時間（5分単位に丸める：5分か10分）
                           dur_min=5 * round((spray_off - spray_on).total_seconds() / 300),
                           dur_actual_min=(spray_off - spray_on).total_seconds() / 60, dist=note.distance_m,
                           T0=before[temperature].median(), q0=heat_flux_before, drift0=drift,
                           dq_mist=during[heat_flux].mean() - heat_flux_before,
                           dq_late=last_2min[heat_flux].median() - heat_flux_before,
                           dq_jump=first_minute[heat_flux].median() - heat_flux_before,
                           # 噴霧前の温度 − 噴霧の最後1分の温度（噴霧でどれだけ冷えたか）
                           theta_end=before[temperature].median() - last_2min[temperature].tail(60).median(),
                           cool_rate=-slope_during,
                           rec_len_min=(recovery_end - spray_off).total_seconds() / 60,
                           **conditions)
                # GL820 がある日は、容器側の温度の噴霧前の値と、噴霧の最後の1分までに下がった量も加える
                if inner_logger_1s is not None:
                    row["Tin0"] = inner_logger_1s[spray_on - pd.Timedelta("180s"):
                                                  spray_on - pd.Timedelta("31s")][f"CH{position}"].median()
                    row["dTin_end"] = row["Tin0"] - inner_logger_1s[spray_off - pd.Timedelta("60s"):
                                                                    spray_off][f"CH{position}"].median()
                rows.append(row)

    features = pd.DataFrame(rows)
    features["dT_wb"] = features["Ta"] - features["Twb"]          # 湿球温度差（空気が水を蒸発させる力の目安）
    features["Ts_minus_wb"] = features["T0"] - features["Twb"]    # 噴霧前のセンサー面の温度と湿球温度の差
    features.to_csv(CSV_DIR / "features.csv", index=False)
    print("saved", len(features), "rows")
    return features


if __name__ == "__main__":
    check_spray_timing()   # 先に時刻のずれを求める（build_features がその結果を使う）
    build_features()
