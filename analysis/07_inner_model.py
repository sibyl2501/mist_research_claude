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

f = pd.read_csv(REPO / "results/csv/features.csv", parse_dates=["t_on", "t_off"])
# 噴霧回の一覧（日付・回・補正後の開始と終了の時刻）。features.csv の位置ごとの行を、1回1行にまとめる
ev = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first")).reset_index()
rows = []
for date, g in ev.groupby("date"):
    # GL840 と GL820（CH1〜8）を10秒ごとの中央値にして、時刻で横に並べる
    d = read_gl840(date).resample("10s").median()
    gi = read_gl820(date).resample("10s").median()
    d = d.join(gi[[f"CH{k}" for k in range(1, 9)]], how="left")
    ons = list(g.t_on)
    for _, e in g.iterrows():
        # 解析区間の終わり：噴霧終了の10分後、次の噴霧の60秒前、データの終わりのうち、いちばん早い時刻
        nxt = min([s for s in ons if s > e.t_on], default=d.index[-1])
        end = min(e.t_off + pd.Timedelta("10min"), nxt - pd.Timedelta("60s"), d.index[-1])
        # base：噴霧前（3分前〜31秒前）。q0・T0 はここの中央値
        base = d[e.t_on - pd.Timedelta("180s"): e.t_on - pd.Timedelta("31s")]
        w = d[e.t_on - pd.Timedelta("10s"): end + pd.Timedelta("10s")]
        for j in range(1, 9):
            T = w[f"T{j}"]
            v = -(T.shift(-1) - T.shift(1)) / 20 * 60   # K/min（中心差分）
            # 位置ごとに時系列の表を作る：q（熱流束）、T（センサー温度）、v（冷える速さ）、Tin（容器側の温度）、mist（噴霧中なら1）
            s = pd.DataFrame({"q": w[f"q{j}"], "T": T, "v": v, "Tin": w[f"CH{j}"],
                              "q0": base[f"q{j}"].median(), "T0": base[f"T{j}"].median(),
                              "mist": ((w.index >= e.t_on) & (w.index < e.t_off)).astype(int)})
            s = s[(s.index >= e.t_on) & (s.index <= end)].dropna()
            # theta：噴霧前からの温度の下がり、dq：噴霧前からの熱流束の増え
            s["theta"] = s.T0 - s["T"]
            s["dq"] = s.q - s.q0
            s["date"], s["run"], s["pos"] = date, e.run, j
            # 1つの系列（回 × 位置）の重みの合計が1になるようにする（長い系列が結果を左右しないように）
            s["w"] = 1 / len(s)
            rows.append(s)
D = pd.concat(rows).reset_index()
D.to_csv(REPO / "results/csv/timeseries_windows.csv", index=False)


# モデルごとの説明変数の並びと、目的変数（dq：噴霧前からの差、q：熱流束そのもの）を返す
# M1：dq = a + b·theta、M2：M1 に冷える速さ v を足す
# PHYS0：q = a − b·T + c·v（T_in を定数とみなす）、PHYS：q = a + b·(Tin − T) + c·v
def design(X, name):
    one = np.ones(len(X))
    if name == "M1":   return np.c_[one, X.theta], "dq"
    if name == "M2":   return np.c_[one, X.theta, X.v], "dq"
    if name == "PHYS0": return np.c_[one, -X["T"], X.v], "q"           # T_in一定（日をまたいで共通）
    if name == "PHYS":  return np.c_[one, X.Tin - X["T"], X.v], "q"    # GL820で T_in を与える


res, coef = [], []
# 各モデルを、全位置で共通の係数（per_pos=False）と位置ごとの係数（True）の2通りで、1日抜きの交差検証にかける
for name in ["M1", "M2", "PHYS0", "PHYS"]:
    for per_pos in [False, True]:
        pred = pd.Series(index=D.index, dtype=float)
        for day in D.date.unique():
            groups = [(j, D.pos == j) for j in range(1, 9)] if per_pos else [(0, D.pos > 0)]
            for j, sel in groups:
                tr = D[sel & (D.date != day)]; te = D[sel & (D.date == day)]
                A, y = design(tr, name)
                # 重み付き最小二乗：各行に √重み をかけて、普通の最小二乗で解く
                W = np.sqrt(tr.w.values)
                b = np.linalg.lstsq(A * W[:, None], tr[y].values * W, rcond=None)[0]
                B, _ = design(te, name)
                p = B @ b
                # dq のモデルは予測に噴霧前の値 q0 を足して熱流束そのものに戻し、どのモデルも q で比べる
                pred[te.index] = p + (te.q0.values if y == "dq" else 0)
        # 重み付きの RMSE・MAE・R²（熱流束そのものに対する当てはまり）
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
r.to_csv(REPO / "results/csv/timeseries_cv.csv", index=False)
c = pd.DataFrame(coef)
c.to_csv(REPO / "results/csv/timeseries_coef.csv", index=False)
pd.set_option("display.width", 200)
print(r.round(3).to_string())
print(c.round(2).to_string())
print("points:", len(D), "series:", D.groupby(["date", "run", "pos"]).ngroups)
