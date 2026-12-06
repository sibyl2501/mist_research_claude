"""再解析 A6・A3：物理の構造を入れた式と、日内・日間の傾きの分解（2026-12-05）

(1) 物理の構造を入れた式（卒論 式2.16 そのもの）
      q = (Ts − Twb) / (R_cl + 1 / (h_c (1 + Δ/γ)))
    Δ は飽和水蒸気圧曲線の傾き（(Ts + Twb)/2 で評価）、γ は乾湿計定数。R_cl と h_c を位置ごとの係数として、
    1日抜きの交差検証で湿球温度の式（h が一定）と比べる。この式は「蒸し暑い日ほど h が大きい」と予測する。
(2) 日内・日間の傾き（Mundlak の分解）
    回×位置の中央値（前側132系列）で、Ts − Twb を「日の平均」と「日の平均からのずれ」に分け、
      q = α_位置 + β_日内 (x − x̄_日) + β_日間 x̄_日
    を当てはめる。物理の式どおりなら β_日内 = β_日間 = h。日を単位にしたワイルド・クラスター・ブートストラップで検定する。
出力: re_physics_cv.csv, re_physics_coef.csv, re_within_between.csv
"""
import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from mistlib import psat_kpa
from reanalib import BACK, FRONT, MAIN7, OUT, r2_rmse, wild_cluster_test

P = pd.read_csv(OUT / "re_panel.csv")
R = pd.read_csv(OUT / "re_runs.csv")
# 晴れの7日の噴霧中の点（25_re_nested.py と同じ）
M = P[P.date.isin(MAIN7) & (P.t_rel >= 120) & (P.t_post <= -10)].dropna(subset=["q", "Ts", "Tin"]).copy()
M = M.merge(R[["date", "run", "Ta", "RH", "Twb", "P_jma"]], on=["date", "run"]).reset_index(drop=True)
M["w"] = 1 / M.groupby(["date", "run", "pos"]).q.transform("size")
M["xw"] = M.Ts - M.Twb
# Δ/γ：Ts と Twb の中間の温度で、飽和水蒸気圧の傾き Δ（±0.5 K の差で近似）を乾湿計定数 γ で割った値
Tm = (M.Ts + M.Twb) / 2
M["dg"] = (psat_kpa(Tm + 0.5) - psat_kpa(Tm - 0.5)) / (0.000665 * M.P_jma / 10)  # Δ/γ（γ = 0.000665·p [kPa/K]）
print("Δ/γ の範囲:", M.dg.min().round(2), "〜", M.dg.max().round(2))


# 物理の式で q を計算する：q = (Ts − Twb) / (R_cl + 1 / (h_c (1 + Δ/γ)))
def phys_q(par, d):
    Rcl, hc = par
    return d.xw.values / (Rcl + 1 / (hc * (1 + d.dg.values)))


# R_cl と h_c を、重み付きの非線形最小二乗で決める（範囲：R_cl 0〜0.3、h_c 0.5〜200）
def phys_fit(d):
    sw = np.sqrt(d.w.values)
    r = least_squares(lambda p: (phys_q(p, d) - d.q.values) * sw, x0=[0.03, 5.0], bounds=([0, 0.5], [0.3, 200]))
    return r.x


rows, coef = [], []
pred = pd.Series(np.nan, index=M.index)
# 1日抜き：位置ごとに、残りの日で R_cl・h_c を決めて、抜いた日を予測する
for day in MAIN7:
    for j in range(1, 9):
        tr = M[(M.date != day) & (M.pos == j)]
        te = M[(M.date == day) & (M.pos == j)]
        pred[te.index] = phys_q(phys_fit(tr), te)
# 全日で位置ごとの係数を決め、湿球温度が低い時（17 ℃ 未満）と高い時（26.5 ℃ 超）の見かけの h を比べる
for j in range(1, 9):
    Rcl, hc = phys_fit(M[M.pos == j])
    s = M[M.pos == j]
    hh = 1 / (Rcl + 1 / (hc * (1 + s.dg)))
    coef.append(dict(pos=j, R_cl=Rcl, h_c=hc, h_at_Twb16=float(np.average(hh[s.Twb < 17], weights=s.w[s.Twb < 17])) if (s.Twb < 17).any() else np.nan,
                     h_at_Twb27=float(np.average(hh[s.Twb > 26.5], weights=s.w[s.Twb > 26.5])) if (s.Twb > 26.5).any() else np.nan))
for side, sel in [("前側", M.pos.isin(FRONT)), ("後側", M.pos.isin(BACK))]:
    r2, rm = r2_rmse(M.q[sel], pred[sel], M.w[sel])
    rows.append(dict(model="phys", side=side, R2=r2, RMSE=rm))
PC = pd.DataFrame(rows)
PC.to_csv(OUT / "re_physics_cv.csv", index=False)
CF = pd.DataFrame(coef)
CF.to_csv(OUT / "re_physics_coef.csv", index=False)
print(PC.round(3).to_string(index=False))
print(CF.round(3).to_string(index=False))
# 抜いた日ごとの RMSE（湿球温度の式との勝敗）
DW = pd.read_csv(OUT / "re_daywise.csv")
wb = DW[(DW.model == "wb")].set_index(["side", "date"]).RMSE
ph = []
for side, sel in [("前側", M.pos.isin(FRONT)), ("後側", M.pos.isin(BACK))]:
    for day in MAIN7:
        s = sel & (M.date == day)
        ph.append(dict(side=side, date=day, RMSE_phys=np.sqrt(np.average((M.q[s] - pred[s]) ** 2, weights=M.w[s])), RMSE_wb=wb[(side, day)]))
PH = pd.DataFrame(ph)
print(PH.assign(phys_better=PH.RMSE_phys < PH.RMSE_wb).groupby("side").phys_better.sum())
PH.to_csv(OUT / "re_physics_daywise.csv", index=False)

# ---------------- 日内・日間の傾き ----------------
# 回 × 位置ごとの中央値にまとめる
S = M.groupby(["date", "run", "pos"]).agg(q=("q", "median"), xw=("xw", "median")).reset_index()
wb_rows = []
for side, poss in [("前側", FRONT), ("後側", BACK)]:
    s = S[S.pos.isin(poss)].reset_index(drop=True)
    # xbar：その日・その位置の Ts − Twb の平均、xdev：平均からのずれ
    s["xbar"] = s.groupby(["date", "pos"]).xw.transform("mean")
    s["xdev"] = s.xw - s.xbar
    cl = s.date.astype("category").cat.codes.values
    # 位置ごとの切片を入れるためのダミー変数
    D = pd.get_dummies(s.pos).values.astype(float)
    # 切片なし（物理の式と同じ形）と、位置ごとの切片つきの2通り
    for lab, X in [("切片なし", np.c_[s.xdev, s.xbar]), ("位置ごとの切片", np.c_[s.xdev, s.xbar, D])]:
        k = X.shape[1]
        # 検定する組み合わせ：β_日内 − β_日間 = 0
        Rv = np.zeros(k); Rv[0], Rv[1] = 1, -1
        t = wild_cluster_test(X, s.q.values, np.ones(len(s)), cl, Rv)
        wb_rows.append(dict(side=side, form=lab, beta_within=t["b"][0], beta_between=t["b"][1], t_eq=t["t"], p_eq=t["p"]))
WB = pd.DataFrame(wb_rows)
WB.to_csv(OUT / "re_within_between.csv", index=False)
print("\n== 日内・日間の傾き（q と Ts − Twb、回×位置の中央値）")
print(WB.round(3).to_string(index=False))
