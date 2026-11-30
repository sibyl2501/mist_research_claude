"""熱流束の時系列モデルの比較（1日抜きの交差検証）

ChatGPT の M1/M2（噴霧前を基準にした差分の経験式）を時刻補正後のデータで再現し、
装置内側の熱収支に基づく「絶対値」モデルと比べる。

  内側熱収支モデル（位置 j ごと）:
    q = a + (T_in - T_s)/R + C * (-dT_s/dt)
    T_in: GL820 CHj（容器側の温度と推定。要確認）
    R: 容器〜センサー間の熱抵抗 [m2K/W], C: その熱容量 [J/m2K]
"""
import numpy as np
import pandas as pd
from mistlib import *

f = pd.read_csv(ROOT / "claude_work/out/features.csv", parse_dates=["t_on", "t_off"])
ev = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first")).reset_index()
rows = []
for date, g in ev.groupby("date"):
    d = read_gl840(date).resample("10s").median()
    gi = read_gl820(date).resample("10s").median()
    d = d.join(gi[[f"CH{k}" for k in range(1, 9)]], how="left")
    ons = list(g.t_on)
    for _, e in g.iterrows():
        nxt = min([s for s in ons if s > e.t_on], default=d.index[-1])
        end = min(e.t_off + pd.Timedelta("10min"), nxt - pd.Timedelta("60s"), d.index[-1])
        base = d[e.t_on - pd.Timedelta("180s"): e.t_on - pd.Timedelta("31s")]
        w = d[e.t_on - pd.Timedelta("10s"): end + pd.Timedelta("10s")]
        for j in range(1, 9):
            T = w[f"T{j}"]
            v = -(T.shift(-1) - T.shift(1)) / 20 * 60   # K/min（中心差分）
            s = pd.DataFrame({"q": w[f"q{j}"], "T": T, "v": v, "Tin": w[f"CH{j}"],
                              "q0": base[f"q{j}"].median(), "T0": base[f"T{j}"].median(),
                              "mist": ((w.index >= e.t_on) & (w.index < e.t_off)).astype(int)})
            s = s[(s.index >= e.t_on) & (s.index <= end)].dropna()
            s["theta"] = s.T0 - s["T"]
            s["dq"] = s.q - s.q0
            s["date"], s["run"], s["pos"] = date, e.run, j
            s["w"] = 1 / len(s)
            rows.append(s)
D = pd.concat(rows).reset_index()
D.to_csv(ROOT / "claude_work/out/timeseries_windows.csv", index=False)


def design(X, name):
    one = np.ones(len(X))
    if name == "M1":   return np.c_[one, X.theta], "dq"
    if name == "M2":   return np.c_[one, X.theta, X.v], "dq"
    if name == "PHYS0": return np.c_[one, -X["T"], X.v], "q"           # T_in一定（日をまたいで共通）
    if name == "PHYS":  return np.c_[one, X.Tin - X["T"], X.v], "q"    # GL820で T_in を与える


res, coef = [], []
for name in ["M1", "M2", "PHYS0", "PHYS"]:
    for per_pos in [False, True]:
        pred = pd.Series(index=D.index, dtype=float)
        for day in D.date.unique():
            groups = [(j, D.pos == j) for j in range(1, 9)] if per_pos else [(0, D.pos > 0)]
            for j, sel in groups:
                tr = D[sel & (D.date != day)]; te = D[sel & (D.date == day)]
                A, y = design(tr, name)
                W = np.sqrt(tr.w.values)
                b = np.linalg.lstsq(A * W[:, None], tr[y].values * W, rcond=None)[0]
                B, _ = design(te, name)
                p = B @ b
                pred[te.index] = p + (te.q0.values if y == "dq" else 0)
        e = D.q - pred
        rmse = np.sqrt(np.average(e ** 2, weights=D.w))
        mae = np.average(e.abs(), weights=D.w)
        r2 = 1 - np.average(e ** 2, weights=D.w) / np.average((D.q - np.average(D.q, weights=D.w)) ** 2, weights=D.w)
        res.append(dict(model=name, per_pos=per_pos, RMSE=rmse, MAE=mae, R2_abs=r2))
    # 全データでの位置別係数
    for j in range(1, 9):
        tr = D[D.pos == j]
        A, y = design(tr, name)
        W = np.sqrt(tr.w.values)
        b = np.linalg.lstsq(A * W[:, None], tr[y].values * W, rcond=None)[0]
        coef.append(dict(model=name, pos=j, **{f"b{i}": v for i, v in enumerate(b)}))
r = pd.DataFrame(res)
r.to_csv(ROOT / "claude_work/out/timeseries_cv.csv", index=False)
c = pd.DataFrame(coef)
c.to_csv(ROOT / "claude_work/out/timeseries_coef.csv", index=False)
pd.set_option("display.width", 200)
print(r.round(3).to_string())
print(c.round(2).to_string())
print("points:", len(D), "series:", D.groupby(["date", "run", "pos"]).ngroups)
