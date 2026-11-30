"""停止後の冷却の持続（濡れ残り）を量る

各噴霧回 × 位置について、停止後の熱流束の超過分 (q − q0) が
噴霧終了直前の超過分の何割残っているかを、停止後の時間ごとに求める。
内側の時定数（約80秒）より長く残る部分は、服に残った水の蒸発と考えられる。
"""
import numpy as np
import pandas as pd
from mistlib import *

f = pd.read_csv(ROOT / "claude_work/out/features.csv", parse_dates=["t_on", "t_off"])
ev = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first"), Twb=("Twb", "first"),
                                     Ta=("Ta", "first"), RH=("RH", "first"), VPD=("VPD", "first"), dur=("dur_min", "first")).reset_index()
rows, curves = [], []
for date, g in ev.groupby("date"):
    d = read_gl840(date).resample("10s").median()
    ons = sorted(g.t_on)
    for _, e in g.iterrows():
        nxt = min([s for s in ons if s > e.t_on], default=d.index[-1] + pd.Timedelta("10s"))
        end = min(e.t_off + pd.Timedelta("12min"), nxt - pd.Timedelta("30s"), d.index[-1])
        obs_min = (end - e.t_off).total_seconds() / 60
        for j in range(1, 9):
            base = f[(f.date == date) & (f.run == e.run) & (f.pos == j)].iloc[0]
            q0 = base.q0
            late = d[e.t_off - pd.Timedelta("90s"): e.t_off - pd.Timedelta("10s")][f"q{j}"].median() - q0
            post = d[e.t_off: end][f"q{j}"] - q0
            tt = (post.index - e.t_off).total_seconds() / 60
            frac = post.values / late if late > 20 else np.full(len(post), np.nan)
            r = dict(date=date, run=e.run, pos=j, label=POS[j - 1], dur=e.dur, Twb=e.Twb, Ta=e.Ta, VPD=e.VPD,
                     excess_end=late, obs_min=obs_min)
            for m in (1, 3, 5, 8):
                sel = (tt >= m - 0.5) & (tt < m + 0.5)
                r[f"frac_{m}min"] = np.nanmedian(frac[sel]) if (sel.any() and np.isfinite(frac[sel]).any()) else np.nan
            # 停止後の超過熱量（10分まで、観測できた範囲）と噴霧中の超過熱量
            mist = d[e.t_on: e.t_off][f"q{j}"] - q0
            r["E_mist_kJ"] = mist.sum() * 10 / 1000
            pm = post[tt < 10]
            r["E_post10_kJ"] = pm.sum() * 10 / 1000 if obs_min >= 10 else np.nan
            rows.append(r)
            curves.append(pd.DataFrame({"date": date, "run": e.run, "pos": j, "t_min": tt, "frac": frac}))
R = pd.DataFrame(rows)
R.to_csv(ROOT / "claude_work/out/persistence.csv", index=False)
pd.concat(curves).to_csv(ROOT / "claude_work/out/persistence_curves.csv", index=False)
pd.set_option("display.width", 200)
ex = R[R.pos.isin([1, 2, 7, 8]) & (R.excess_end > 20)].copy()
ex["box"] = np.where(ex.pos.isin([1, 2]), "A前(P1,P2)", "B後(P7,P8)")
print("露出側: 終了直前の超過分に対する停止後の残存率（中央値）")
print(ex.groupby("box")[["frac_1min", "frac_3min", "frac_5min", "frac_8min"]].median().round(2))
print(ex.groupby(["date", "box"])[["frac_3min", "frac_5min"]].median().unstack().round(2))
print("停止後10分の超過熱量 / 噴霧中の超過熱量")
ex["ratio"] = ex.E_post10_kJ / ex.E_mist_kJ
print(ex.groupby("box")[["E_mist_kJ", "E_post10_kJ", "ratio"]].median().round(2))
# 同じ回の A と B の対比較（位置平均）
pv = ex.groupby(["date", "run", "box"]).frac_5min.mean().unstack().dropna()
print("同じ回で B後 > A前 だった回:", int((pv.iloc[:, 1] > pv.iloc[:, 0]).sum()), "/", len(pv),
      " 差の中央値:", round((pv.iloc[:, 1] - pv.iloc[:, 0]).median(), 2))
# 乾き方と外気の乾燥度
evl = ex.groupby(["date", "run"]).agg(f5=("frac_5min", "mean"), Twb=("Twb", "first"), Ta=("Ta", "first"), VPD=("VPD", "first")).dropna()
from scipy import stats
print("残存率(5分) vs 気温−湿球温度: rho=%.2f p=%.3f" % stats.spearmanr(evl.Ta - evl.Twb, evl.f5))
