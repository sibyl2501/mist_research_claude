"""再解析の土台：噴霧回ごとに「噴霧開始4分前〜停止12分後」の10秒値をまとめる（2026-12-05）

09_h_wet.py・10_persistence.py と同じ読み込み（GL840 を10秒中央値にする、時刻補正済みの t_on・t_off）で、
区間だけ広く切り出す。噴霧中の点（開始2分後〜停止10秒前）は mist_phase_points.csv と一致するはず（最後に確かめる）。

回ごとの外気の値は、比べられるように3通り持つ。
  auto : 卒論の外気計（日ごとに自動で選んだ1台。噴霧開始5分前〜停止の中央値）＝ features.csv の Ta・RH
  jma  : 気象庁の10分値（同じ区間の中央値）。気温・湿度は堺、気圧は大阪
  plume: ミストを浴びた温湿度計（ある日だけ。噴霧開始2分後〜停止の中央値）
日射 G・風速 V は baseline_runs.csv（15_baseline_models.py）の値。

出力: results/csv/re_panel.csv（点）, results/csv/re_runs.csv（回）
"""
import numpy as np
import pandas as pd

from mistlib import ambient_sensor, read_env, read_gl820, read_gl840, wet_bulb, GL820
from reanalib import D26, MAIN7, ON26, OUT, wet_bulb_exact

f = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"])
runs = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first"), Ta=("Ta", "first"),
                                       RH=("RH", "first"), Twb=("Twb", "first"), amb=("amb", "first"),
                                       plume=("plume", "first"), dur=("dur_min", "first")).reset_index()
# 9/26 はメモがないので、検出した区間（ON26）で噴霧回を作る。ミスト内の計は、湿度の振れ方から選ぶ
env26 = read_env(D26)
r26 = []
wins26 = [(pd.Timestamp(f"{D26} {a}"), pd.Timestamp(f"{D26} {b}")) for a, b in ON26]
_, plume26, _ = ambient_sensor(D26, wins26)
for k, (t0, t1) in enumerate(wins26, 1):
    amb = env26["C"][t0 - pd.Timedelta("5min"): t1]   # 15_baseline_models.py と同じく C を外気とする
    Ta, RH = amb.air.median(), amb.rh.median()
    r26.append(dict(date=D26, run=k, t_on=t0, t_off=t1, Ta=Ta, RH=RH, Twb=float(wet_bulb(Ta, RH)), amb="C",
                    plume=plume26 if plume26 != "C" else np.nan, dur=5 * round((t1 - t0).total_seconds() / 300)))
runs = pd.concat([runs, pd.DataFrame(r26)], ignore_index=True).sort_values(["date", "t_on"]).reset_index(drop=True)
# k：その日の何回目の噴霧か
runs["k"] = runs.groupby("date").cumcount() + 1

# 気象庁の10分値：気温・湿度は堺、気圧は大阪（堺では気圧を観測していない）
t10 = pd.read_csv(OUT / "jma_sakai_10min.csv").merge(
    pd.read_csv(OUT / "jma_osaka_10min.csv")[["date", "時分", "気圧(hPa)_現地"]], on=["date", "時分"], how="left", validate="1:1")
t10["time"] = pd.to_datetime(t10.date + " " + t10["時分"].replace("24:00", "00:00"), errors="coerce")
t10.loc[t10["時分"] == "24:00", "time"] += pd.Timedelta("1D")
t10 = t10.set_index("time")
# 使う列（気温・湿度・気圧）を数値にする
for c, n in [("気温 (℃)", "Ta"), ("相対湿度 (％)", "RH"), ("気圧(hPa)_現地", "P")]:
    t10[n] = pd.to_numeric(t10[c], errors="coerce")
# 日射 G・風速 V・前の噴霧からの間隔（15_baseline_models.py の結果）
br = pd.read_csv(OUT / "baseline_runs.csv").groupby(["date", "run"])[["G", "V", "gap_min"]].first()

pts, rr = [], []
for date, g in runs.groupby("date"):
    d = read_gl840(date).resample("10s").median()
    gi = read_gl820(date).resample("10s").median() if date in GL820 else None
    env = read_env(date)
    ons = sorted(g.t_on)
    for _, e in g.iterrows():
        # 切り出す区間：噴霧開始の4分前〜（停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻）
        nxt = min([s for s in ons if s > e.t_on], default=d.index[-1] + pd.Timedelta("10s"))
        end = min(e.t_off + pd.Timedelta("12min"), nxt - pd.Timedelta("30s"), d.index[-1])
        w = d[e.t_on - pd.Timedelta("240s"): end]
        wi = gi.reindex(w.index, method="nearest") if gi is not None else None
        for j in range(1, 9):
            # t_rel：噴霧開始からの秒数、t_post：停止からの秒数（後の解析で区間を選ぶのに使う）
            pts.append(pd.DataFrame({
                "time": w.index, "date": date, "run": e.run, "pos": j,
                "t_rel": (w.index - e.t_on).total_seconds(), "t_post": (w.index - e.t_off).total_seconds(),
                "q": w[f"q{j}"].values, "Ts": w[f"T{j}"].values,
                "Tin": wi[f"CH{j}"].values if wi is not None else np.nan}))
        # 回ごとの外気の値：卒論の外気計（auto）、気象庁（噴霧開始5分前〜停止10分後の中央値）、ミスト内の計（ある日だけ）
        jm = t10[(t10.index >= e.t_on - pd.Timedelta("5min")) & (t10.index <= e.t_off + pd.Timedelta("10min"))]
        row = dict(date=date, run=e.run, k=e.k, t_on=e.t_on, t_off=e.t_off, dur=e.dur, post_end_s=(end - e.t_off).total_seconds(),
                   Ta=e.Ta, RH=e.RH, Twb=e.Twb, amb=e.amb, plume=e.plume,
                   Ta_jma=jm.Ta.median(), RH_jma=jm.RH.median(), P_jma=jm.P.median())
        if isinstance(e.plume, str) and e.plume in env:
            pm = env[e.plume][e.t_on + pd.Timedelta("2min"): e.t_off]
            row.update(Ta_plume=pm.air.median(), RH_plume=pm.rh.median())
        if (date, e.run) in br.index:
            row.update(br.loc[(date, e.run)].to_dict())
        rr.append(row)
    print(date, len(g), "回")

R = pd.DataFrame(rr)
# 湿球温度：Stull の式（卒論）と、気圧を入れた厳密な計算
R["Twb_exact"] = [wet_bulb_exact(a, b, p / 10) for a, b, p in zip(R.Ta, R.RH, R.P_jma)]
R["Twb_jma"] = wet_bulb(R.Ta_jma, R.RH_jma)
R["Twb_jma_exact"] = [wet_bulb_exact(a, b, p / 10) for a, b, p in zip(R.Ta_jma, R.RH_jma, R.P_jma)]
R["Twb_plume"] = wet_bulb(R.Ta_plume, R.RH_plume)
R.to_csv(OUT / "re_runs.csv", index=False)
P = pd.concat(pts, ignore_index=True)
P.to_csv(OUT / "re_panel.csv", index=False)
print("回:", len(R), " 点:", len(P))

# 確認：噴霧中の点が mist_phase_points.csv と一致するか
M0 = pd.read_csv(OUT / "mist_phase_points.csv", parse_dates=["time"])
P["time"] = pd.to_datetime(P.time)
# 補正後の t_on・t_off を点に付け、噴霧中（開始2分後〜停止10秒前）の点だけを取り出して比べる
on = R.set_index(["date", "run"])
P = P.join(on[["t_on", "t_off"]], on=["date", "run"])
mp = P[(P.time >= P.t_on + pd.Timedelta("2min")) & (P.time <= P.t_off - pd.Timedelta("10s")) & P.date.isin(MAIN7)].dropna(subset=["q", "Ts", "Tin"])
chk = mp.merge(M0, on=["time", "date", "run", "pos"], suffixes=("", "_0"))
print("噴霧中の点:", len(mp), "／ mist_phase_points:", len(M0), " 一致した点:", len(chk),
      " q の最大差:", float(np.abs(chk.q - chk.q_0).max()))
print("外気の湿球温度（卒論 − 厳密）:", (R.Twb - R.Twb_exact).describe().round(2).to_dict())
print("外気の湿球温度（卒論 − 気象庁）:", (R.Twb - R.Twb_jma).describe().round(2).to_dict())
