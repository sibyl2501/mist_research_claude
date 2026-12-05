"""噴霧回 × 記録位置ごとの特徴量を作る

ベースライン: 噴霧開始の 3分前〜30秒前の中央値
"""
import numpy as np
import pandas as pd
from mistlib import *

ev = pd.read_csv(ROOT / "claude_work/events_notes.csv", dtype=str)
# 時刻補正: メモ時刻に対する熱流束の立ち上がり/立ち下がりの日別中央値（04_timing_check.py）
tc = pd.read_csv(ROOT / "claude_work/out/timing_check.csv")
LAG = {d: float(np.median(np.r_[g.lag_on_s, g.lag_off_s])) for d, g in tc.groupby("date")}
print("日別の時刻補正 [s]:", LAG)
rows = []
for date, g in ev.groupby("date"):
    d = read_gl840(date)
    env = read_env(date)
    lag0 = pd.Timedelta(seconds=LAG.get(date, 0.0))
    wins = [(pd.Timestamp(f"{date} {a}") + lag0, pd.Timestamp(f"{date} {b}") + lag0) for a, b in zip(g.mist_start, g.mist_end)]
    amb_key, plume_key, sc = ambient_sensor(date, wins)
    print(date, "外気:", amb_key, "ミスト内:", plume_key, sc.round(0).to_dict())
    gi = read_gl820(date) if date in GL820 else None
    lag = pd.Timedelta(seconds=LAG.get(date, 0.0))
    starts = [pd.Timestamp(f"{date} {s}") + lag for s in g.mist_start]
    for k, (_, e) in enumerate(g.iterrows()):
        t0 = pd.Timestamp(f"{date} {e.mist_start}") + lag
        t1 = pd.Timestamp(f"{date} {e.mist_end}") + lag
        nxt = min([s for s in starts if s > t0], default=d.index[-1])
        rec_end = min(t1 + pd.Timedelta("10min"), nxt - pd.Timedelta("60s"), d.index[-1])
        base = d[t0 - pd.Timedelta("180s"): t0 - pd.Timedelta("31s")]
        mist = d[t0: t1 - pd.Timedelta("1s")]
        late = d[t1 - pd.Timedelta("120s"): t1 - pd.Timedelta("1s")]
        jump = d[t0 + pd.Timedelta("10s"): t0 + pd.Timedelta("60s")]
        rec = d[t1: rec_end]
        # 環境（遠い側の温湿度計）: ベースライン区間 + 噴霧区間
        envrow = {}
        if amb_key:
            a = env[amb_key]
            ab = a[t0 - pd.Timedelta("5min"): t1]
            envrow = dict(amb=amb_key, Ta=ab.air.median(), RH=ab.rh.median())
            envrow["Twb"] = float(wet_bulb(envrow["Ta"], envrow["RH"]))
            envrow["VPD"] = float(psat_kpa(envrow["Ta"]) * (1 - envrow["RH"] / 100))
        if plume_key:
            c = env[plume_key]
            cm = c[t0: t1]
            envrow["plume"] = plume_key
            envrow["plume_rh_max"] = cm.rh.max()
            envrow["plume_air_min"] = cm.air.min()
            envrow["plume_Twb_mist"] = float(np.nanmedian(wet_bulb(cm.air, cm.rh)))
        if gi is not None:
            envrow["CH9_min_mist"] = gi[t0: t1]["CH9"].rolling(10).median().min()
            envrow["CH9_base"] = gi[t0 - pd.Timedelta("180s"): t0 - pd.Timedelta("31s")]["CH9"].median()
        for j in range(1, 9):
            T, q = f"T{j}", f"q{j}"
            tb = (base.index - t0).total_seconds() / 60
            drift = np.polyfit(tb, base[T].values, 1)[0] if base[T].notna().sum() > 60 else np.nan
            tm = (mist.index - t0).total_seconds() / 60
            rate = np.polyfit(tm, mist[T].values, 1)[0]
            r = dict(date=date, run=int(e.run), pos=j, label=POS[j - 1], t_on=t0, t_off=t1,
                     dur_min=5 * round((t1 - t0).total_seconds() / 300), dur_actual_min=(t1 - t0).total_seconds() / 60, dist=e.distance_m,  # dur_min は呼び（5分・10分）
                     T0=base[T].median(), q0=base[q].median(), drift0=drift,
                     dq_mist=mist[q].mean() - base[q].median(),
                     dq_late=late[q].median() - base[q].median(),
                     dq_jump=jump[q].median() - base[q].median(),
                     theta_end=base[T].median() - late[T].tail(60).median(),
                     cool_rate=-rate,
                     rec_len_min=(rec_end - t1).total_seconds() / 60,
                     **envrow)
            if gi is not None:
                r["Tin0"] = gi[t0 - pd.Timedelta("180s"): t0 - pd.Timedelta("31s")][f"CH{j}"].median()
                r["dTin_end"] = r["Tin0"] - gi[t1 - pd.Timedelta("60s"): t1][f"CH{j}"].median()
            rows.append(r)

f = pd.DataFrame(rows)
f["dT_wb"] = f["Ta"] - f["Twb"]          # 湿球温度差（空気側の蒸発ポテンシャル）
f["Ts_minus_wb"] = f["T0"] - f["Twb"]    # センサー温度と湿球温度の差
f.to_csv(ROOT / "claude_work/out/features.csv", index=False)
print("saved", len(f), "rows")
