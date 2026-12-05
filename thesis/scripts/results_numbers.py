"""第5〜8章で本文に書く数値を、results/csv/ の CSV から計算して表示する（本文との照合用）"""
import json
import numpy as np
import pandas as pd
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "results" / "csv"
f = pd.read_csv(OUT / "features.csv")
FRONT = [1, 2, 7, 8]
f["front"] = f.pos.isin(FRONT)
R = {}
ev = f.groupby(["date", "run"]).first().reset_index()
R["n_events"] = len(ev); R["n_series"] = len(f)
R["Ta_range"] = [ev.Ta.min(), ev.Ta.max()]; R["RH_range"] = [ev.RH.min(), ev.RH.max()]; R["Twb_range"] = [round(ev.Twb.min(), 1), round(ev.Twb.max(), 1)]
R["dq_mist_median_front_back"] = f.groupby("front").dq_mist.median().round(1).to_dict()
R["theta_end_median_front_back"] = f.groupby("front").theta_end.median().round(2).to_dict()
R["dq_jump_median_front_back"] = f.groupby("front").dq_jump.median().round(1).to_dict()
R["dq_by_pos"] = f.groupby("pos").dq_mist.median().round(0).to_dict()
R["theta_by_pos"] = f.groupby("pos").theta_end.median().round(2).to_dict()
g = f.groupby(["date", "run", "front"]).dq_mist.mean().unstack()
R["front_gt_back_runs"] = int((g[True] > g[False]).sum())
R["dur_front"] = f[f.front].groupby("dur_min")[["dq_mist", "theta_end"]].median().round(2).to_dict()
R["n_5min"] = int((ev.dur_min == 5).sum()); R["n_10min"] = int((ev.dur_min == 10).sum())
d = ev.plume_Twb_mist - ev.Twb
R["plume_minus_amb_Twb"] = dict(mean=round(d.mean(), 2), sd=round(d.std(), 2), maxabs=round(d.abs().max(), 2))
R["plume_air_drop"] = round((ev.Ta - ev.plume_air_min).median(), 1)
R["plume_rh_max_median"] = ev.plume_rh_max.median()
s = ev[ev.date.isin(["2025-09-19", "2025-09-22", "2025-09-27"])]
c9 = s.CH9_min_mist - s.Twb
R["CH9_minus_Twb_late_sep"] = dict(median=round(c9.median(), 2), q1=round(c9.quantile(.25), 2), q3=round(c9.quantile(.75), 2), within3=int((c9 < 3).sum()), n=len(c9))
o = ev[~ev.date.isin(["2025-09-19", "2025-09-22", "2025-09-27"])]
R["CH9_minus_Twb_other_median"] = round((o.CH9_min_mist - o.Twb).median(), 2)
fan = pd.read_csv(OUT / "fan_only_check.csv")
R["fan_only"] = dict(n=len(fan), pre=round(fan.pre_jump.median(), 1), mist=round(fan.mist_jump.median(), 1))
tc = pd.read_csv(OUT / "timing_check.csv")
# 湿球温度差モデル（Δq）
cv = pd.read_csv(OUT / "wetbulb_cv.csv")
R["dq_cv"] = cv.round(2).to_dict("records")
# h
hp = pd.read_csv(OUT / "h_wet_by_pos.csv"); R["h_by_pos"] = hp.round(3).to_dict("records")
hd = pd.read_csv(OUT / "h_wet_by_day.csv", index_col=0); R["h_by_day"] = hd.round(1).to_dict()
hc = pd.read_csv(OUT / "h_wet_cv.csv"); R["h_cv"] = hc.round(2).to_dict("records")
M = pd.read_csv(OUT / "mist_phase_points.csv")
ser = M.groupby(["date", "run", "pos"]).agg(q=("q", "median"), Ts=("Ts", "median"), Ta=("Ta", "first"), Twb=("Twb", "first")).reset_index()
fr = ser[ser.pos.isin(FRONT)]
R["front_Ts_below_Ta"] = dict(n=int((fr.Ts < fr.Ta).sum()), of=len(fr), q_mean=round(fr[fr.Ts < fr.Ta].q.mean(), 1))
M["x"] = M.Ts - M.Twb
mf = M[M.pos.isin(FRONT)]
R["h_front_pooled"] = round(np.sum(mf.w * mf.x * mf.q) / np.sum(mf.w * mf.x ** 2), 2)
R["h_front_by_day"] = mf.groupby("date").apply(lambda s: round(np.sum(s.w * s.x * s.q) / np.sum(s.w * s.x ** 2), 1), include_groups=False).to_dict()
R["q_mist_front_by_day"] = fr.groupby("date").q.mean().round(0).to_dict()
# 日内の傾き
def within(e, x, y):
    xc = e[x] - e.groupby("date")[x].transform("mean"); yc = e[y] - e.groupby("date")[y].transform("mean")
    return float((xc * yc).sum() / (xc ** 2).sum())
f["x0"] = f.T0 - f.Twb; f["q_late"] = f.q0 + f.dq_late
for name, sel in [("front", f.front), ("back", ~f.front)]:
    e = f[sel].groupby(["date", "run"]).agg(x0=("x0", "mean"), dq=("dq_mist", "mean"), ql=("q_late", "mean")).reset_index()
    m = e.groupby("date")[["x0", "dq"]].mean()
    R[f"within_{name}"] = dict(dq=round(within(e, "x0", "dq"), 1), qlate=round(within(e, "x0", "ql"), 1), between=round(float(np.polyfit(m.x0, m.dq, 1)[0]), 2))
ho = pd.read_csv(OUT / "holdout_0926.csv")
R["holdout_0926"] = dict(Twb=[round(ho.Twb.min(), 1), round(ho.Twb.max(), 1)], T2=[round(ho.T2_soaked.min(), 1), round(ho.T2_soaked.max(), 1)],
                          front_obs=round(ho[ho.pos.isin(FRONT)].q.mean()), front_pred=round(ho[ho.pos.isin(FRONT)].pred.mean()),
                          back_obs=round(ho[~ho.pos.isin(FRONT)].q.mean()), back_pred=round(ho[~ho.pos.isin(FRONT)].pred.mean()))
# 持続
P = pd.read_csv(OUT / "persistence.csv")
x = P[P.pos.isin(FRONT) & (P.excess_end > 20)].copy(); x["ratio"] = x.E_post10_kJ / x.E_mist_kJ
x["box"] = np.where(x.pos.isin([1, 2]), "A", "B"); x["month"] = x.date.str[:7]
R["persist_front"] = x[["frac_1min", "frac_3min", "frac_5min", "frac_8min"]].median().round(2).to_dict()
R["persist_ratio"] = dict(median=round(x.ratio.median(), 2), q1=round(x.ratio.quantile(.25), 2), q3=round(x.ratio.quantile(.75), 2), n=int(x.ratio.notna().sum()))
R["persist_by_month_box"] = x.groupby(["month", "box"])[["frac_1min", "frac_3min", "frac_5min", "ratio"]].median().round(2).reset_index().to_dict("records")
R["E_mist_front_box"] = x.groupby("box").E_mist_kJ.median().round(1).to_dict()
aug = x[x.month == "2025-08"].groupby(["date", "run", "box"]).frac_3min.mean().unstack()
R["aug_A_lt01"] = int((aug.A < 0.1).sum()); R["aug_B_ge03"] = int((aug.B >= 0.3).sum()); R["aug_runs"] = len(aug)
pb = P[P.pos.isin([3, 4, 5, 6]) & (P.excess_end > 20)]
R["persist_back"] = pb[["frac_1min", "frac_3min", "frac_5min"]].median().round(2).to_dict()
# 室内と装置
ip = pd.read_csv(OUT / "indoor_phases.csv")
R["indoor_zero"] = ip.groupby("date").zero.agg(["min", "max"]).round(1).to_dict("index")
tcv = pd.read_csv(OUT / "timeseries_cv.csv"); R["inner_cv"] = tcv.round(2).to_dict("records")
co = pd.read_csv(OUT / "timeseries_coef.csv"); ph = co[co.model == "PHYS"].copy()
ph["R"] = 1 / ph.b1; ph["C"] = ph.b2 * 60; ph["tau"] = ph.R * ph.C
R["inner_coef"] = ph[["pos", "b0", "b1", "R", "C", "tau"]].round(3).to_dict("records")
p0 = co[co.model == "PHYS0"].copy(); R["Tw_implied"] = [round(float((p0.b0 / p0.b1).min()), 2), round(float((p0.b0 / p0.b1).max()), 2)]
m2 = co[co.model == "M2"]; R["M2_coef"] = m2[["pos", "b0", "b1", "b2"]].round(2).to_dict("records")
print(json.dumps(R, ensure_ascii=False, indent=1, default=str))
