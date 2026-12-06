"""再解析 A2・A3：湿球温度の式を、それを含む広い式と比べる。日ごとの勝敗と、日を単位にした検定（2026-12-05）

卒論 6-3節の比較は「気温を原点に通す式」が相手だった。気温と湿球温度の差 Ta − Twb は1日の中でほぼ変わらないので、
公平な相手は次の入れ子の式になる。
  two : q = a (Ts − Ta) + b (Ta − Twb)    … a = b なら湿球温度の式、b = 0 なら気温の式
ほかに、湿度の効き方を変えた式（飽差、エンタルピー差）と、ミストを浴びた空気の気温を基準にした式も比べる。

対象：晴れの7日・33回の噴霧中の点（開始2分後〜停止10秒前の10秒値、mist_phase_points.csv と同じ 7,616点）。
重みは卒論と同じく、各系列（回×位置）の重みの合計が1になるようにする。

出力: re_nested_cv.csv（1日抜きの R²・RMSE）, re_daywise.csv（抜いた日ごとの RMSE）,
      re_nested_coef.csv（係数と日を単位にした検定）, re_identification.csv（情報が日の中か日の間か）,
      figures/reanalysis/re_daywise.png
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from mistlib import psat_kpa
from reanalib import (BACK, FIG, FRONT, MAIN7, OUT, enthalpy, enthalpy_sat, humidity_ratio, lodo_predict, r2_rmse,
                      wild_cluster_test, wls)

plt.rcParams["font.family"] = "Hiragino Sans"
P = pd.read_csv(OUT / "re_panel.csv", parse_dates=["time"])
R = pd.read_csv(OUT / "re_runs.csv", parse_dates=["t_on", "t_off"])
# 晴れの7日の噴霧中（開始2分後〜停止10秒前）の点に、回ごとの外気の値を付ける
M = P[P.date.isin(MAIN7) & (P.t_rel >= 120) & (P.t_post <= -10)].dropna(subset=["q", "Ts", "Tin"]).copy()
M = M.merge(R[["date", "run", "Ta", "RH", "Twb", "Twb_exact", "Ta_plume", "RH_plume", "P_jma"]], on=["date", "run"])
M = M.reset_index(drop=True)
M["w"] = 1 / M.groupby(["date", "run", "pos"]).q.transform("size")
# 説明変数：xd＝Ts − Ta、xw＝Ts − Twb、dep＝Ta − Twb（湿球温度差）、vpd＝飽差 [kPa]、
# dh＝エンタルピー差を cp で割って温度の単位にしたもの、xp＝Ts − ミスト内の気温、xwe＝Ts − 厳密な湿球温度
M["xd"] = M.Ts - M.Ta
M["xw"] = M.Ts - M.Twb
M["dep"] = M.Ta - M.Twb
M["vpd"] = psat_kpa(M.Ta) * (1 - M.RH / 100)
M["dh"] = (enthalpy_sat(M.Ts, M.P_jma / 10) - enthalpy(M.Ta, humidity_ratio(M.Ta, M.RH, M.P_jma / 10))) / 1.006
M["xp"] = M.Ts - M.Ta_plume
M["xwe"] = M.Ts - M.Twb_exact
print("点:", len(M), " 回:", M.groupby(["date", "run"]).ngroups, " 日:", M.date.nunique())

one = lambda d: np.ones(len(d))
# 比べる式：キー -> (表示名, 説明変数の並びを作る関数)。None は位置ごとの平均だけ
MODELS = {
    "mean": ("位置ごとの平均値", lambda d: None),
    "db": ("h(Ts−Ta)  気温", lambda d: np.c_[d.xd]),
    "wb": ("h(Ts−Twb)  湿球温度（卒論）", lambda d: np.c_[d.xw]),
    "db_i": ("c + h(Ts−Ta)  気温・切片", lambda d: np.c_[one(d), d.xd]),
    "wb_i": ("c + h(Ts−Twb)  湿球温度・切片", lambda d: np.c_[one(d), d.xw]),
    "two": ("a(Ts−Ta) + b(Ta−Twb)  2項", lambda d: np.c_[d.xd, d.dep]),
    "two_i": ("c + a(Ts−Ta) + b(Ta−Twb)  2項・切片", lambda d: np.c_[one(d), d.xd, d.dep]),
    "vpd": ("a(Ts−Ta) + b·飽差", lambda d: np.c_[d.xd, d.vpd]),
    "enth": ("k(i_s(Ts) − i_a)/cp  エンタルピー差", lambda d: np.c_[d.dh]),
    "wbx": ("h(Ts−Twb)  湿球温度（気圧を入れた厳密な計算）", lambda d: np.c_[d.xwe]),
}

# ---------------- 1日抜きの交差検証と、抜いた日ごとの RMSE ----------------
cv, dw, PRED = [], [], {}
# 式ごとに1日抜きで予測し（reanalib.lodo_predict）、前側・後側の R²・RMSE と、抜いた日ごとの RMSE・偏りを求める
for key, (name, des) in MODELS.items():
    p = lodo_predict(M, des)
    PRED[key] = p
    for side, sel in [("前側", M.pos.isin(FRONT)), ("後側", M.pos.isin(BACK))]:
        r2, rm = r2_rmse(M.q[sel], p[sel], M.w[sel])
        cv.append(dict(model=key, name=name, side=side, R2=r2, RMSE=rm))
        for day in MAIN7:
            s = sel & (M.date == day)
            dw.append(dict(model=key, side=side, date=day,
                           RMSE=np.sqrt(np.average((M.q[s] - p[s]) ** 2, weights=M.w[s])),
                           bias=np.average(M.q[s] - p[s], weights=M.w[s])))
CV = pd.DataFrame(cv)
DW = pd.DataFrame(dw)
CV.to_csv(OUT / "re_nested_cv.csv", index=False)
DW.to_csv(OUT / "re_daywise.csv", index=False)
pd.set_option("display.width", 220)
print(CV.pivot_table(index="name", columns="side", values=["R2", "RMSE"], sort=False).round(2))

# ミスト内の気温を基準にした式は、ミストを浴びた温湿度計がある日だけで比べる
pd_days = sorted(M.dropna(subset=["Ta_plume"]).date.unique())
Mp = M[M.date.isin(pd_days)].copy()
# 日を絞ったので、重みを付け直す
Mp["w"] = 1 / Mp.groupby(["date", "run", "pos"]).q.transform("size")
plume_rows = []
for key, des in [("wb", MODELS["wb"][1]), ("plume", lambda d: np.c_[d.xp]), ("db", MODELS["db"][1]), ("two", MODELS["two"][1])]:
    p = lodo_predict(Mp, des)
    for side, sel in [("前側", Mp.pos.isin(FRONT)), ("後側", Mp.pos.isin(BACK))]:
        r2, rm = r2_rmse(Mp.q[sel], p[sel], Mp.w[sel])
        plume_rows.append(dict(model=key, side=side, R2=r2, RMSE=rm, days=len(pd_days)))
PL = pd.DataFrame(plume_rows)
PL.to_csv(OUT / "re_plume_cv.csv", index=False)
print("ミストを浴びた温湿度計がある日:", pd_days)
print(PL.pivot_table(index="model", columns="side", values="R2", sort=False).round(2))

# 勝敗：湿球温度の式（wb）と各式の、抜いた日ごとの RMSE の比較（符号検定）
print("\n== 抜いた日ごとの勝敗（湿球温度の式の RMSE が小さい日の数 / 7日、両側の符号検定）")
wins = []
for side in ["前側", "後側"]:
    t = DW[DW.side == side].pivot(index="date", columns="model", values="RMSE")
    for rival in ["db", "db_i", "wb_i", "two", "two_i", "vpd", "enth", "mean"]:
        # 湿球温度の式の RMSE が相手より小さかった日の数。7日中の勝ち数を、五分五分の二項分布で検定する
        nwin = int((t.wb < t[rival]).sum())
        p = stats.binomtest(nwin, 7, 0.5).pvalue
        wins.append(dict(side=side, rival=rival, wins=nwin, p=p, med_diff=float((t[rival] - t.wb).median())))
W = pd.DataFrame(wins)
W.to_csv(OUT / "re_daywise_wins.csv", index=False)
print(W.round(3).to_string(index=False))
print(DW[(DW.side == "前側") & DW.model.isin(["wb", "two", "db_i", "wb_i"])].pivot(index="date", columns="model", values="RMSE").round(1))

# ---------------- 係数 b/a と、日を単位にした検定（回×位置の中央値、132系列） ----------------
# 回 × 位置ごとの中央値にまとめる（1系列1点）
S = M.groupby(["date", "run", "pos"]).agg(q=("q", "median"), Ts=("Ts", "median"), Ta=("Ta", "first"), Twb=("Twb", "first")).reset_index()
S["xd"], S["dep"], S["xw"] = S.Ts - S.Ta, S.Ta - S.Twb, S.Ts - S.Twb
coef_rows = []
for side, poss in [("前側", FRONT), ("後側", BACK)]:
    s = S[S.pos.isin(poss)].reset_index(drop=True)
    # クラスター（日）の番号
    cl = s.date.astype("category").cat.codes.values
    w = np.ones(len(s))
    # (1) 位置で共通の係数
    X = np.c_[s.xd, s.dep]
    t_ab = wild_cluster_test(X, s.q.values, w, cl, np.array([1.0, -1.0]))          # H0: a = b（湿球温度の式で十分）
    t_b0 = wild_cluster_test(X, s.q.values, w, cl, np.array([0.0, 1.0]))           # H0: b = 0（気温の式で十分）
    a, b = t_ab["b"]
    # 日を1つずつ抜いたときの b/a
    jk = []
    for g in np.unique(cl):
        k = cl != g
        aa, bb = wls(X[k], s.q.values[k], w[k])
        jk.append(bb / aa)
    # (2) 位置ごとの係数で、b − a の位置平均を検定
    pos_idx = {p: i for i, p in enumerate(poss)}
    # 位置ごとに a・b を別に持つ説明変数の行列を作る（前半の列が各位置の Ts − Ta、後半が Ta − Twb）
    Xp = np.zeros((len(s), 2 * len(poss)))
    for i, (p, xd, dep) in enumerate(zip(s.pos, s.xd, s.dep)):
        Xp[i, pos_idx[p]] = xd
        Xp[i, len(poss) + pos_idx[p]] = dep
    # 検定する組み合わせ：b の位置平均 − a の位置平均 = 0
    Rm = np.r_[-np.ones(len(poss)), np.ones(len(poss))] / len(poss)
    t_abp = wild_cluster_test(Xp, s.q.values, w, cl, Rm)
    bp = t_abp["b"]
    coef_rows.append(dict(side=side, a=a, b=b, ratio=b / a, ratio_jk_min=min(jk), ratio_jk_max=max(jk),
                          t_a_eq_b=t_ab["t"], p_a_eq_b=t_ab["p"], t_b0=t_b0["t"], p_b0=t_b0["p"],
                          ratio_pos=";".join(f"{bp[len(poss)+i]/bp[i]:.2f}" for i in range(len(poss))),
                          t_a_eq_b_pos=t_abp["t"], p_a_eq_b_pos=t_abp["p"], n_boot=t_ab["n"]))
C = pd.DataFrame(coef_rows)
C.to_csv(OUT / "re_nested_coef.csv", index=False)
print("\n== 2項の式の係数と、日を単位にしたワイルド・クラスター・ブートストラップ（Webb の重み、6^7 通りすべて）")
print(C.round(3).T.to_string())

# ---------------- 情報は日の中か、日の間か ----------------
idf = []
for v, lab in [("xw", "Ts − Twb"), ("xd", "Ts − Ta"), ("dep", "Ta − Twb"), ("Twb", "Twb"), ("Ta", "Ta")]:
    for side, poss in [("前側", FRONT)]:
        s = S[S.pos.isin(poss)]
        # 各量の全体の分散と、日の平均を引いた後の分散（日の中のばらつき）を比べる
        tot = s[v].var(ddof=0)
        within = (s[v] - s.groupby("date")[v].transform("mean")).var(ddof=0)
        idf.append(dict(var=lab, side=side, sd_total=np.sqrt(tot), sd_within_day=np.sqrt(within), share_within=within / tot))
I = pd.DataFrame(idf)
I.to_csv(OUT / "re_identification.csv", index=False)
print("\n== 各量のばらつきのうち、日の中の分（前側の132系列）")
print(I.round(3).to_string(index=False))

# ---------------- 図：抜いた日ごとの RMSE ----------------
fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=False)
show = [("db_i", "気温・切片", "#C2650E", "s"), ("two", "2項", "#2F6DB5", "D"), ("wb_i", "湿球温度・切片", "#888888", "^"), ("wb", "湿球温度（卒論）", "#00927F", "o")]
lab_day = {d: f"{int(d[5:7])}/{int(d[8:10])}" for d in MAIN7}
for ax, side in zip(axes, ["前側", "後側"]):
    # 抜いた日 × 式の RMSE の表から、4つの式を少しずつ上下にずらして並べる
    t = DW[DW.side == side].pivot(index="date", columns="model", values="RMSE").loc[MAIN7]
    y = np.arange(len(MAIN7))
    for k, (m, lab, col, mk) in enumerate(show):
        ax.scatter(t[m], y + (k - 1.5) * 0.12, label=lab, color=col, marker=mk, s=28, zorder=3)
    ax.set_yticks(y, [lab_day[d] for d in MAIN7])
    ax.invert_yaxis()
    ax.set_xlabel("抜いた日の RMSE [W/m²]")
    ax.set_title(side, fontsize=11)
    ax.grid(axis="x", color="#ddd", lw=0.6)
    ax.set_xlim(left=0)
axes[0].legend(fontsize=8, loc="lower right", frameon=False)
fig.tight_layout()
fig.savefig(FIG / "re_daywise.png", dpi=200)
print("saved")
