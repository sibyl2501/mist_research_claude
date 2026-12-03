"""噴霧中の熱流束（絶対値）を Q = h (T_s − T_wb) で表せるか

v0.1 では「噴霧前からの増加 Δq」を見たが、基準が前の回の濡れ残りで汚れるため、
日内では Δq の傾きが装置の 1/R_in（約30）に引っ張られた。
ここでは噴霧中の熱流束そのもの（基準を引かない）を使う。

  q_mist(t) = h_j · (T_s(t) − T_wb)       … 外側（濡れた服 → 外気）
  q_mist    = (T_in − T_wb) / (R_in + 1/h) … 内側と直列にした予測式（噴霧中の T_s を使わない）

対象: 噴霧開始2分後〜停止まで（10秒中央値）
"""
import numpy as np
import pandas as pd
from mistlib import *

f = pd.read_csv(ROOT / "claude_work/out/features.csv", parse_dates=["t_on", "t_off"])
ev = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first"), Twb=("Twb", "first"),
                                     Ta=("Ta", "first"), RH=("RH", "first"), dur=("dur_min", "first")).reset_index()
rows = []
for date, g in ev.groupby("date"):
    d = read_gl840(date).resample("10s").median()
    gi = read_gl820(date).resample("10s").median()
    for _, e in g.iterrows():
        w = d[e.t_on + pd.Timedelta("2min"): e.t_off - pd.Timedelta("10s")]
        wi = gi.reindex(w.index, method="nearest")
        for j in range(1, 9):
            rows.append(pd.DataFrame({"time": w.index, "date": date, "run": e.run, "pos": j,
                                      "q": w[f"q{j}"].values, "Ts": w[f"T{j}"].values, "Tin": wi[f"CH{j}"].values,
                                      "Twb": e.Twb, "Ta": e.Ta, "RH": e.RH}))
M = pd.concat(rows).dropna().reset_index(drop=True)
M["w"] = 1 / M.groupby(["date", "run", "pos"]).q.transform("size")
M.to_csv(ROOT / "claude_work/out/mist_phase_points.csv", index=False)

# 位置ごと・日ごとの h（重み付き、原点を通る比例）
def h_fit(s, x):
    return np.sum(s.w * s[x] * s.q) / np.sum(s.w * s[x] ** 2)

M["x_wb"] = M.Ts - M.Twb
M["x_db"] = M.Ts - M.Ta
M["x_in_wb"] = M.Tin - M.Twb
M["x_in_db"] = M.Tin - M.Ta
tab = M.groupby(["pos", "date"]).apply(lambda s: h_fit(s, "x_wb"), include_groups=False).unstack()
tab.index = [f"P{j} {POS[j-1]}" for j in tab.index]
pd.set_option("display.width", 200)
print("h_wet [W/m2K] = q / (Ts − Twb)  位置 × 日")
print(tab.round(1))
cvd = (tab.std(axis=1) / tab.mean(axis=1))
print("日間の変動係数:", cvd.round(2).to_dict())
tab.to_csv(ROOT / "claude_work/out/h_wet_by_day.csv")

def ab_fit(s, x):
    """切片つきの重み付き最小二乗 q = a + b x"""
    sw = np.sqrt(s.w.values)
    A = np.c_[np.ones(len(s)), s[x].values] * sw[:, None]
    return np.linalg.lstsq(A, s.q.values * sw, rcond=None)[0]


# 1日抜きの交差検証（噴霧中の絶対熱流束）
# 切片つきの2行は、原点を通るという仮定に結果が左右されないかの確認（2026-12-03 追加）
models = {
    "位置ごとの平均値": (None, False),
    "h(Ts − Twb)  湿球": ("x_wb", False),
    "h(Ts − Ta)  気温": ("x_db", False),
    "(Tin − Twb)/R  噴霧中Ts不要": ("x_in_wb", False),
    "(Tin − Ta)/R  噴霧中Ts不要": ("x_in_db", False),
    "a + h(Ts − Twb)  湿球・切片つき": ("x_wb", True),
    "a + h(Ts − Ta)  気温・切片つき": ("x_db", True),
}
res = []
for name, (x, icpt) in models.items():
    pred = pd.Series(index=M.index, dtype=float)
    for day in M.date.unique():
        for j in range(1, 9):
            tr = M[(M.date != day) & (M.pos == j)]
            te = M[(M.date == day) & (M.pos == j)]
            if x is None:
                pred[te.index] = np.average(tr.q, weights=tr.w)
            elif icpt:
                a, b = ab_fit(tr, x)
                pred[te.index] = a + b * te[x]
            else:
                pred[te.index] = h_fit(tr, x) * te[x]
    for grp, sel in [("前側", M.pos.isin([1, 2, 7, 8])), ("後側", M.pos.isin([3, 4, 5, 6])), ("全体", M.pos > 0)]:
        e = (M.q - pred)[sel]; ww = M.w[sel]; y = M.q[sel]
        res.append(dict(model=name, group=grp, RMSE=np.sqrt(np.average(e ** 2, weights=ww)),
                        R2=1 - np.average(e ** 2, weights=ww) / np.average((y - np.average(y, weights=ww)) ** 2, weights=ww)))
    if x == "x_wb":
        M["pred_wb"] = pred
r = pd.DataFrame(res)
r.to_csv(ROOT / "claude_work/out/h_wet_cv.csv", index=False)
print(r.pivot_table(index="model", columns="group", values="RMSE").round(1))
print(r.pivot_table(index="model", columns="group", values="R2").round(2))

# 位置ごとの h（全日）と日単位ブートストラップ
rng = np.random.default_rng(0)
days = M.date.unique()
out = []
for j in range(1, 9):
    s = M[M.pos == j]
    h = h_fit(s, "x_wb"); hin = h_fit(s, "x_in_wb")
    bs = []
    for _ in range(1000):
        dd = rng.choice(days, len(days))
        bb = pd.concat([s[s.date == x] for x in dd])
        bs.append(h_fit(bb, "x_wb"))
    out.append(dict(pos=j, label=POS[j - 1], h_wet=h, lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5),
                    R_total=1 / hin, R_out=1 / h, R_in_implied=1 / hin - 1 / h))
o = pd.DataFrame(out)
o.to_csv(ROOT / "claude_work/out/h_wet_by_pos.csv", index=False)
print(o.round(3).to_string())
# 前側4位置をまとめた h
s = M[M.pos.isin([1, 2, 7, 8])]
print("前側まとめ h =", round(h_fit(s, "x_wb"), 2))
