"""噴霧前の熱流束（乾いた状態の熱の逃げ方と濡れ残り）を考えると、噴霧中の式は良くなるか

背景（2026-12-02、viz_0926 で分かったこと）
- 9/26 は噴霧で増えた分（q − q0）はほかの日と同程度で、外れの主因は噴霧前の q0 が大きいこと。
- q0 は日射が弱い回ほど大きい（回ごとの相関 −0.73）。回を重ねると q0 が上がるのは全日共通。

ここでは 9/26 も含めた7日で、次の候補を位置ごとに当てはめ、1日抜きの交差検証で比べる。
  A  q = h (Ts − Twb)                                 … 卒論の式
  B  q = h (Ts − Twb) − c G                           … 卒論の日射つきの式
  C  q = a (Ts − Ta) + b (Ta − Twb)                   … 顕熱と蒸発の推進力を分ける（a = b なら A）
  D  q = a (Ts − Ta) + b (Ta − Twb) − c G
  E  q = h (Ts − Twb) + β q0                          … 噴霧前の実測を使う（診断用。予測式ではない）
  F  q = h (Ts − Twb) (1 + γ W)                       … 濡れの履歴 W（直前までの噴霧の量、時定数 τ で減衰）
  G  q = h (Ts − Twb) (1 + γ W) − c G
G は気象庁大阪の全天日射量（その時刻を含む1時間）[W/m²]、W は分単位の「減衰つき累積噴霧時間」。
対象は噴霧開始2分後〜停止10秒前の10秒中央値（09_h_wet.py と同じ）。9/26 は 11_checks.py の検出区間。

出力: results/csv/baseline_points.csv, results/csv/baseline_runs.csv, results/csv/baseline_model_cv.csv, results/csv/baseline_model_coef.csv
"""
import numpy as np
import pandas as pd
from mistlib import REPO, read_gl840, read_env, wet_bulb

OUT = REPO / "results/csv"
FRONT, BACK = [1, 2, 7, 8], [3, 4, 5, 6]
D26 = "2025-09-26"
ON26 = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
        ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]
TAUS = [10, 20, 30, 60]  # 濡れの履歴の時定数 [分]

# ---------------- 噴霧区間（全7日） ----------------
f = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"])
runs = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first"), Twb=("Twb", "first"),
                                       Ta=("Ta", "first"), RH=("RH", "first")).reset_index()
env26 = read_env(D26)["C"]
r26 = []
for k, (a, b) in enumerate(ON26, 1):
    t0, t1 = pd.Timestamp(f"{D26} {a}"), pd.Timestamp(f"{D26} {b}")
    amb = env26[t0 - pd.Timedelta("5min"): t1]
    Ta, RH = amb.air.median(), amb.rh.median()
    r26.append(dict(date=D26, run=k, t_on=t0, t_off=t1, Ta=Ta, RH=RH, Twb=float(wet_bulb(Ta, RH))))
runs = pd.concat([runs, pd.DataFrame(r26)], ignore_index=True).sort_values(["date", "t_on"]).reset_index(drop=True)
runs["k"] = runs.groupby("date").cumcount() + 1
runs["gap_min"] = (runs.t_on - runs.groupby("date").t_off.shift()).dt.total_seconds() / 60
for tau in TAUS:  # その回の開始時点での、前の噴霧の減衰つき累積時間 [分]
    W = []
    for _, e in runs.iterrows():
        prev = runs[(runs.date == e.date) & (runs.t_off <= e.t_on)]
        s = 0.0
        for _, p in prev.iterrows():
            a = (e.t_on - p.t_on).total_seconds() / 60; b = (e.t_on - p.t_off).total_seconds() / 60
            s += tau * (np.exp(-b / tau) - np.exp(-a / tau))
        W.append(s)
    runs[f"W{tau}"] = W

# ---------------- 気象庁（日射・風） ----------------
th = pd.read_csv(OUT / "jma_hourly.csv")
th["end"] = pd.to_datetime(th.date) + pd.to_timedelta(pd.to_numeric(th["時"], errors="coerce"), unit="h")
th["G"] = pd.to_numeric(th["全天 日射量 (MJ/㎡)"], errors="coerce") * 1e6 / 3600
Gs = th.set_index("end").G
t10 = pd.read_csv(OUT / "jma_10min.csv")
t10["end"] = pd.to_datetime(t10.date + " " + t10["時分"].replace("24:00", "00:00"), errors="coerce")
t10.loc[t10["時分"] == "24:00", "end"] += pd.Timedelta("1D")
Vs = t10.set_index("end")["風向・風速(m/s)_平均"].pipe(pd.to_numeric, errors="coerce")
Vs = Vs[~Vs.index.duplicated()]

# ---------------- 点（10秒）と回ごとの値 ----------------
pts, rr = [], []
for date, g in runs.groupby("date"):
    d1 = read_gl840(date)
    d = d1.resample("10s").median()
    for _, e in g.iterrows():
        w = d[e.t_on + pd.Timedelta("2min"): e.t_off - pd.Timedelta("10s")]
        pre = d1[e.t_on - pd.Timedelta("90s"): e.t_on - pd.Timedelta("10s")]
        G_on = Gs.reindex([e.t_on.ceil("h")]).iloc[0]
        V_on = Vs.reindex(pd.DatetimeIndex([e.t_on]).ceil("10min")).iloc[0]
        for j in range(1, 9):
            q0, Ts0 = pre[f"q{j}"].median(), pre[f"T{j}"].median()
            rr.append(dict(date=date, run=e.run, k=e.k, pos=j, q0=q0, Ts0=Ts0, Ta=e.Ta, Twb=e.Twb, G=G_on, V=V_on,
                           gap_min=e.gap_min, **{f"W{t}": e[f"W{t}"] for t in TAUS},
                           q=w[f"q{j}"].median(), Ts=w[f"T{j}"].median()))
            pts.append(pd.DataFrame({"time": w.index, "date": date, "run": e.run, "pos": j, "q": w[f"q{j}"].values,
                                     "Ts": w[f"T{j}"].values, "Ta": e.Ta, "Twb": e.Twb, "q0": q0,
                                     **{f"W{t}": e[f"W{t}"] for t in TAUS}}))
P = pd.concat(pts).dropna(subset=["q", "Ts"]).reset_index(drop=True)
P["G"] = Gs.reindex(pd.DatetimeIndex(P.time).ceil("h")).values
P["w"] = 1 / P.groupby(["date", "run", "pos"]).q.transform("size")
P["x"] = P.Ts - P.Twb
P["xd"] = P.Ts - P.Ta
P["wbd"] = P.Ta - P.Twb
R = pd.DataFrame(rr)
P.to_csv(OUT / "baseline_points.csv", index=False)
R.to_csv(OUT / "baseline_runs.csv", index=False)

# ---------------- 回ごとの見かけの h と、その説明候補 ----------------
R["x"] = R.Ts - R.Twb
side = np.where(R.pos.isin(FRONT), "前側", "後側")
H = R.assign(side=side).groupby(["date", "run", "side"]).apply(
    lambda s: pd.Series({"h_app": (s.q * s.x).sum() / (s.x ** 2).sum(), "q0": s.q0.mean(), "G": s.G.iloc[0], "V": s.V.iloc[0],
                         "k": s.k.iloc[0], "gap": s.gap_min.iloc[0], **{f"W{t}": s[f"W{t}"].iloc[0] for t in TAUS}}),
    include_groups=False).reset_index()
print("== 回ごとの見かけの h（= q/(Ts − Twb)）と各量の順位相関（7日、9/26 を除いた6日）")
for sd in ["前側", "後側"]:
    h = H[H.side == sd]
    row = {c: (round(h.h_app.corr(h[c], method="spearman"), 2), round(h[h.date != D26].h_app.corr(h[h.date != D26][c], method="spearman"), 2))
           for c in ["G", "V", "k", "gap", "q0"] + [f"W{t}" for t in TAUS]}
    print(sd, row)
print(H.groupby(["date", "side"]).h_app.mean().unstack().round(1).to_string())


# ---------------- 候補の式 ----------------
def design(df, m, tau=20):
    W = df[f"W{tau}"].values
    if m == "A": return np.c_[df.x]
    if m == "B": return np.c_[df.x, -df.G]
    if m == "C": return np.c_[df.xd, df.wbd]
    if m == "D": return np.c_[df.xd, df.wbd, -df.G]
    if m == "E": return np.c_[df.x, df.q0]
    if m == "F": return np.c_[df.x, df.x * W]
    if m == "G": return np.c_[df.x, df.x * W, -df.G]


NAMES = {"A": "h(Ts−Twb)", "B": "h(Ts−Twb) − cG", "C": "a(Ts−Ta) + b(Ta−Twb)", "D": "a(Ts−Ta) + b(Ta−Twb) − cG",
         "E": "h(Ts−Twb) + βq0［診断］", "F": "h(Ts−Twb)(1+γW)", "G": "h(Ts−Twb)(1+γW) − cG"}


def fit(tr, m, tau):
    A = design(tr, m, tau); W = np.sqrt(tr.w.values)
    return np.linalg.lstsq(A * W[:, None], tr.q.values * W, rcond=None)[0]


def score(y, p, w):
    e = y - p
    return np.sqrt(np.average(e ** 2, weights=w)), 1 - np.average(e ** 2, weights=w) / np.average((y - np.average(y, weights=w)) ** 2, weights=w)


res, coef = [], []
for tau in TAUS:
    for m in NAMES:
        if tau != 20 and m not in ("F", "G"):
            continue
        for days_set, lab in [(sorted(P.date.unique()), "7日"), ([d for d in sorted(P.date.unique()) if d != D26], "6日")]:
            S = P[P.date.isin(days_set)]
            pred = pd.Series(index=S.index, dtype=float)
            for day in days_set:
                for j in range(1, 9):
                    tr = S[(S.date != day) & (S.pos == j)]; te = S[(S.date == day) & (S.pos == j)]
                    pred[te.index] = design(te, m, tau) @ fit(tr, m, tau)
            for sd, sel in [("前側", S.pos.isin(FRONT)), ("後側", S.pos.isin(BACK))]:
                rm, r2 = score(S.q[sel], pred[sel], S.w[sel])
                row = dict(model=m, name=NAMES[m], tau=tau if m in ("F", "G") else None, days=lab, side=sd, RMSE=rm, R2=r2)
                if lab == "7日":
                    s26 = sel & (S.date == D26)
                    row.update(obs_0926=np.average(S.q[s26], weights=S.w[s26]), pred_0926=np.average(pred[s26], weights=S.w[s26]),
                               RMSE_0926=score(S.q[s26], pred[s26], S.w[s26])[0])
                    # 9/26 以外の日の当てはまり（7日の交差検証のうち）
                    so = sel & (S.date != D26)
                    row.update(RMSE_others=score(S.q[so], pred[so], S.w[so])[0], R2_others=score(S.q[so], pred[so], S.w[so])[1])
                res.append(row)
        if tau == 20 or m in ("F", "G"):
            for j in range(1, 9):
                b = fit(P[P.pos == j], m, tau)
                coef.append(dict(model=m, tau=tau if m in ("F", "G") else None, pos=j, **{f"b{i}": v for i, v in enumerate(b)}))
res = pd.DataFrame(res); coef = pd.DataFrame(coef)
res.to_csv(OUT / "baseline_model_cv.csv", index=False); coef.to_csv(OUT / "baseline_model_coef.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print("\n== 1日抜きの交差検証（W/m²）")
print(res[res.days == "7日"].round(2).drop(columns=["days"]).to_string(index=False))
print(res[res.days == "6日"].round(2)[["model", "tau", "side", "RMSE", "R2"]].to_string(index=False))
print("\n== 係数（全7日、位置ごと）")
print(coef.round(3).to_string(index=False))
