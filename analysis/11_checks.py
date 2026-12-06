"""補助的な確認（v0.2）
1. メモの2つ目の時間帯（噴霧の3〜5分前から）に送風だけの効果が見えるか
2. 9/26（メモなし・未使用日）に、6日分で決めた h をそのまま当てはめる
"""
import numpy as np
import pandas as pd
from mistlib import *

# ---- 1. 送風だけの区間 ----
ev = pd.read_csv(REPO / "data/events_notes.csv", dtype=str)
tc = pd.read_csv(REPO / "results/csv/timing_check.csv")
# 日ごとの時刻補正（03_features.py と同じ）
LAG = {d: float(np.median(np.r_[g.lag_on_s, g.lag_off_s])) for d, g in tc.groupby("date")}
rows = []
# メモに広い区間（wide_start）がある回だけを見る
for date, g in ev[ev.wide_start.notna()].groupby("date"):
    d = read_gl840(date); lag = pd.Timedelta(seconds=LAG.get(date, 0.0))
    # 前側4位置の熱流束の平均を、10秒の移動中央値でならす
    q = d[[f"q{j}" for j in (1, 2, 7, 8)]].mean(axis=1).rolling(10, center=True).median()
    for _, e in g.iterrows():
        ws = pd.Timestamp(f"{date} {e.wide_start}") + lag
        ms = pd.Timestamp(f"{date} {e.mist_start}") + lag
        # 送風の開始から噴霧開始までが2分より短い回は除く
        if ms - ws < pd.Timedelta("2min"):
            continue
        # 送風だけの区間と噴霧開始の直後のそれぞれで、熱流束の20秒差分の最大値（跳ね）を比べる
        rows.append(dict(date=date, run=e.run,
                         pre_jump=q.diff(20)[ws - pd.Timedelta("60s"): ms - pd.Timedelta("10s")].max(),
                         mist_jump=q.diff(20)[ms - pd.Timedelta("10s"): ms + pd.Timedelta("60s")].max()))
fan = pd.DataFrame(rows)
fan.to_csv(REPO / "results/csv/fan_only_check.csv", index=False)
print("送風だけの区間の跳ね（中央値）:", round(fan.pre_jump.median(), 1), " 噴霧開始時:", round(fan.mist_jump.median(), 1), " n=", len(fan))

# ---- 2. 9/26 ----
date = "2025-09-26"
d = read_gl840(date).resample("10s").median()
env = read_env(date)
hp = pd.read_csv(REPO / "results/csv/h_wet_by_pos.csv").set_index("pos")
# 熱流束の立ち上がり・立ち下がりから検出した噴霧区間（20秒差分 > 30 / < −25 W/m2 のピーク対）
ON = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
      ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]
rows = []
for a, b in ON:
    t0, t1 = pd.Timestamp(f"{date} {a}"), pd.Timestamp(f"{date} {b}")
    # 外気は C の温湿度計の、噴霧開始5分前〜終了の中央値。T2_soaked はミストを浴びた T2 の気温（参考）
    amb = env["C"][t0 - pd.Timedelta("5min"): t1]
    Ta, RH = amb.air.median(), amb.rh.median()
    Twb = float(wet_bulb(Ta, RH))
    # 噴霧開始の90秒後〜停止の10秒前の中央値を使い、09_h_wet.py で求めた位置ごとの h で q = h(Ts − Twb) を予測する
    w = d[t0 + pd.Timedelta("90s"): t1 - pd.Timedelta("10s")]
    for j in range(1, 9):
        Ts = w[f"T{j}"].median()
        rows.append(dict(on=a, off=b, pos=j, Ta=Ta, RH=RH, Twb=Twb, T2_soaked=env["T2"][t0:t1].air.median(),
                         q=w[f"q{j}"].median(), Ts=Ts, pred=hp.loc[j, "h_wet"] * (Ts - Twb)))
r = pd.DataFrame(rows)
r.to_csv(REPO / "results/csv/holdout_0926.csv", index=False)
for grp, sel in [("前側", r.pos.isin([1, 2, 7, 8])), ("後側", r.pos.isin([3, 4, 5, 6]))]:
    e = r[sel]
    print(f"9/26 {grp}: 実測 {e.q.mean():.0f} / 予測 {e.pred.mean():.0f} W/m2, RMSE {np.sqrt(((e.q-e.pred)**2).mean()):.0f}")
