"""日射を加えると、噴霧中の熱流束の式は良くなるか（9/26 の外れを説明できるか）

モデル（位置ごと）:
  M_wb : q = h (Ts − Twb)
  M_sol: q = h (Ts − Twb) − c G     G = 気象庁大阪の全天日射量 [W/m²]（その時刻を含む1時間の平均）
1日抜きの交差検証（6日）のあと、6日で決めた係数で 9/26 を予測する。
"""
import numpy as np
import pandas as pd
from mistlib import REPO, read_gl840, read_env, wet_bulb

OUT = REPO / "results/csv"
FRONT = [1, 2, 7, 8]
th = pd.read_csv(OUT / "jma_osaka_hourly.csv")  # 全天日射量は大阪（堺では観測していない）
th["end"] = pd.to_datetime(th.date) + pd.to_timedelta(pd.to_numeric(th["時"], errors="coerce"), unit="h")
# 日射量の単位を、1時間の積算 MJ/m² から平均の W/m² に直す（× 10⁶ ÷ 3600）
th["G"] = pd.to_numeric(th["全天 日射量 (MJ/㎡)"].astype(str).str.replace(r"[\)\]\s]", "", regex=True), errors="coerce") * 1e6 / 3600
G = th.set_index("end").G


# 時刻の並びに、その時刻を含む1時間の日射量 G を付けて返す
def attach_G(times):
    # その時刻を含む1時間（終わりの時刻で表される）の値
    ends = pd.DatetimeIndex(times).ceil("h")
    return G.reindex(ends).values


# 6日分の噴霧中の点（09_h_wet.py が作ったもの）に、日射量 G を付ける
M = pd.read_csv(OUT / "mist_phase_points.csv", parse_dates=["time"])
M["x"] = M.Ts - M.Twb
M["G"] = attach_G(M.time)

# 9/26 の噴霧中の点（11_checks.py と同じ検出区間、開始90秒後〜停止）
date = "2025-09-26"
d = read_gl840(date).resample("10s").median()
C = read_env(date)["C"]
ON = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
      ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]
rows = []
for k, (a, b) in enumerate(ON, start=1):
    t0, t1 = pd.Timestamp(f"{date} {a}"), pd.Timestamp(f"{date} {b}")
    # 外気の湿球温度は、C の温湿度計の噴霧開始5分前〜停止の中央値から求める
    amb = C[t0 - pd.Timedelta("5min"): t1]
    Twb = float(wet_bulb(amb.air.median(), amb.rh.median()))
    w = d[t0 + pd.Timedelta("90s"): t1 - pd.Timedelta("10s")]
    for j in range(1, 9):
        rows.append(pd.DataFrame({"time": w.index, "date": date, "run": k, "pos": j, "q": w[f"q{j}"].values,
                                  "Ts": w[f"T{j}"].values, "Twb": Twb}))
H = pd.concat(rows).dropna().reset_index(drop=True)
H["x"] = H.Ts - H.Twb
H["G"] = attach_G(H.time)
# 1つの系列（回 × 位置）の重みの合計を1にする
H["w"] = 1 / H.groupby(["run", "pos"]).q.transform("size")


# 重み付き最小二乗で係数を求める。日射ありなら q = h·x − c·G の [h, c]、なしなら q = h·x の [h]
def fit(tr, sol):
    A = np.c_[tr.x, -tr.G] if sol else tr[["x"]].values
    W = np.sqrt(tr.w.values)
    return np.linalg.lstsq(A * W[:, None], tr.q.values * W, rcond=None)[0]


# 求めた係数で q を予測する
def pred(te, b, sol):
    return (np.c_[te.x, -te.G] if sol else te[["x"]].values) @ b


res, coefs = [], []
# 日射なし・ありのそれぞれで、1日抜きの交差検証（6日）をする
for sol in [False, True]:
    p = pd.Series(index=M.index, dtype=float)
    for day in M.date.unique():
        for j in range(1, 9):
            tr = M[(M.date != day) & (M.pos == j)]; te = M[(M.date == day) & (M.pos == j)]
            p[te.index] = pred(te, fit(tr, sol), sol)
    # 9/26
    p26 = pd.Series(index=H.index, dtype=float)
    for j in range(1, 9):
        # 6日すべてで位置ごとの係数を決め、9/26 を予測する
        b = fit(M[M.pos == j], sol)
        coefs.append(dict(model="日射あり" if sol else "日射なし", pos=j, h=b[0], c=b[1] if sol else np.nan))
        te = H[H.pos == j]; p26[te.index] = pred(te, b, sol)
    # 前側・後側ごとに、交差検証の RMSE・R² と、9/26 の実測・予測の平均と RMSE をまとめる
    for grp, sel, sel26 in [("前側", M.pos.isin(FRONT), H.pos.isin(FRONT)), ("後側", ~M.pos.isin(FRONT), ~H.pos.isin(FRONT))]:
        e = (M.q - p)[sel]; ww = M.w[sel]; y = M.q[sel]
        e26 = (H.q - p26)[sel26]
        res.append(dict(model="日射あり" if sol else "日射なし", group=grp,
                        RMSE_cv=np.sqrt(np.average(e ** 2, weights=ww)),
                        R2_cv=1 - np.average(e ** 2, weights=ww) / np.average((y - np.average(y, weights=ww)) ** 2, weights=ww),
                        obs_0926=H.q[sel26].mean(), pred_0926=p26[sel26].mean(), RMSE_0926=np.sqrt((e26 ** 2).mean())))
R = pd.DataFrame(res); Cf = pd.DataFrame(coefs)
R.to_csv(OUT / "solar_model_cv.csv", index=False); Cf.to_csv(OUT / "solar_model_coef.csv", index=False)
pd.set_option("display.width", 200)
print(R.round(2).to_string()); print(Cf.round(3).to_string())
print("G の範囲：6日 %.0f〜%.0f W/m²、9/26 %.0f〜%.0f W/m²" % (M.G.min(), M.G.max(), H.G.min(), H.G.max()))
