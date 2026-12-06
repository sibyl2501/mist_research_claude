"""再解析 A5：瞬時の見かけの熱伝達率 h(t) で、装置の応答を含まない「濡れ始め」と「乾き」の速さを求める（2026-12-05）

  h(t) = q(t) / (Ts(t) − Twb)      … 同じ時刻の熱流束とセンサー面温度だけで決まる「服の外側の状態」
卒論の残存率 r(t) = (q − q0)/(q_end − q0) は熱流束だけを見るので、容器側の熱容量による Ts の遅れが混ざる。
h(t) は外側の式なので、内側（容器・シリコン布）の熱容量の影響を受けない。

各回×位置で
  h_pre  : 噴霧前（開始3分前〜31秒前）の h の中央値（乾いた状態。前の回の濡れ残りを含む）
  h_mist : 噴霧の終わり（停止90秒前〜10秒前）の h の中央値
  φ(t)   = (h(t) − h_pre) / (h_mist − h_pre)   … 1＝噴霧中の濡れ方、0＝噴霧前の状態
  濡れ始め：φ が 0.63 を超えるまでの時間 t63_on（開始後）
  乾き    ：φ が 0.5・0.37 を下回るまでの時間 t50_off・t37_off（停止後）と、指数関数 φ = exp(−t/τ) の τ_dry
同じ区間の残存率 r(t) と、Ts の動き（温度の時定数）も並べて求める。
対象：晴れの7日の前側（P1・P2＝容器A、P7・P8＝容器B）。h_mist − h_pre が 3 W/(m²K) 以上の系列。

出力: re_instant_h_runs.csv, re_instant_h_curves.csv, figures/reanalysis/re_instant_h.png
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import curve_fit

from reanalib import FIG, MAIN7, OUT

plt.rcParams["font.family"] = "Hiragino Sans"
plt.rcParams["font.size"] = 13
P = pd.read_csv(OUT / "re_panel.csv")
R = pd.read_csv(OUT / "re_runs.csv")
P = P[P.date.isin(MAIN7)].merge(R[["date", "run", "Twb", "Ta", "dur", "post_end_s", "G", "V", "k"]], on=["date", "run"])
# 瞬時の見かけの熱伝達率 h(t) = q / (Ts − Twb)
P["h"] = P.q / (P.Ts - P.Twb)


def first_cross(t, y, thr, below):
    """y が thr を（below なら下に、そうでなければ上に）越えた最初の時刻。30秒の移動中央値で判定"""
    ys = pd.Series(y).rolling(3, center=True, min_periods=1).median().values
    idx = np.where(ys <= thr)[0] if below else np.where(ys >= thr)[0]
    return float(t[idx[0]]) if len(idx) else np.nan


rows, curves = [], []
# 前側の回 × 位置ごとに、噴霧前と噴霧の終わりの h・q・Ts を求め、そこからの戻り方を見る
for (date, run, pos), s in P[P.pos.isin([1, 2, 7, 8])].groupby(["date", "run", "pos"]):
    s = s.sort_values("t_rel")
    pre = s[(s.t_rel >= -180) & (s.t_rel <= -31)]
    late = s[(s.t_post >= -90) & (s.t_post <= -10)]
    h_pre, h_mist = pre.h.median(), late.h.median()
    q0, q_end = pre.q.median(), late.q.median()
    T0, T_end = pre.Ts.median(), late.Ts.median()
    r = dict(date=date, run=run, pos=pos, box="A（ポリエステル）" if pos in (1, 2) else "B（綿）", dur=s.dur.iloc[0],
             Twb=s.Twb.iloc[0], dep=s.Ta.iloc[0] - s.Twb.iloc[0], G=s.G.iloc[0], V=s.V.iloc[0], k=s.k.iloc[0],
             post_end_s=s.post_end_s.iloc[0], h_pre=h_pre, h_mist=h_mist, q0=q0, q_end=q_end)
    # h の変化が 3 W/(m²K) 未満の系列は、割合がぶれるので時間を求めない
    ok = (h_mist - h_pre) >= 3
    r["ok"] = ok
    # on：噴霧中（開始〜停止10秒前）、off：停止後
    on = s[(s.t_rel >= 0) & (s.t_post <= -10)]
    off = s[s.t_post >= 0]
    # φ：h の戻り方（1＝噴霧の終わり、0＝噴霧前）、rr：熱流束の残存率（卒論の r(t)）
    phi_on = (on.h - h_pre) / (h_mist - h_pre)
    phi = (off.h - h_pre) / (h_mist - h_pre)
    rr = (off.q - q0) / (q_end - q0)
    th = (off.Ts - T_end) / (T0 - T_end)          # 温度の戻り（0＝噴霧終わり、1＝噴霧前）
    if ok:
        # 濡れ始め：φ・Ts・q がそれぞれ63%（φ は90%も）に達するまでの時間（開始からの秒）
        r["t63_on"] = first_cross(on.t_rel.values, phi_on.values, 0.63, below=False)
        r["t90_on"] = first_cross(on.t_rel.values, phi_on.values, 0.90, below=False)
        thon = (T0 - on.Ts) / (T0 - T_end)
        r["t63_on_Ts"] = first_cross(on.t_rel.values, thon.values, 0.63, below=False)
        r["t63_on_q"] = first_cross(on.t_rel.values, ((on.q - q0) / (q_end - q0)).values, 0.63, below=False)
        # 乾き：φ が 0.5・0.37 を、r が 0.5 を下回るまでの時間と、Ts が63%戻るまでの時間（停止からの秒）
        r["t50_off"] = first_cross(off.t_post.values, phi.values, 0.5, below=True)
        r["t37_off"] = first_cross(off.t_post.values, phi.values, 0.37, below=True)
        r["t50_off_r"] = first_cross(off.t_post.values, rr.values, 0.5, below=True)
        r["t63_off_Ts"] = first_cross(off.t_post.values, th.values, 0.63, below=False)
        # 停止後10分までの φ に φ = exp(−t/τ) を当てはめて τ_dry を求める（当てはめが収まらなければ NaN）
        sel = off.t_post <= 600
        try:
            tau, _ = curve_fit(lambda t, tau: np.exp(-t / tau), off.t_post[sel].values, phi[sel].values, p0=[120], bounds=(5, 5000))
            r["tau_dry"] = float(tau[0])
        except RuntimeError:
            r["tau_dry"] = np.nan
        # 停止の0.5・1・3・5・8分後（前後30秒）の φ と r の中央値
        for m in (0.5, 1, 3, 5, 8):
            selm = (off.t_post >= m * 60 - 30) & (off.t_post < m * 60 + 30)
            r[f"phi_{m}min"] = float(phi[selm].median()) if selm.any() else np.nan
            r[f"r_{m}min"] = float(rr[selm].median()) if selm.any() else np.nan
        # 図のために、停止後と噴霧中の曲線を残す
        curves.append(pd.DataFrame({"date": date, "run": run, "pos": pos, "box": r["box"], "t_post": off.t_post.values,
                                    "phi": phi.values, "r": rr.values, "theta": th.values}))
        curves.append(pd.DataFrame({"date": date, "run": run, "pos": pos, "box": r["box"], "t_rel": on.t_rel.values,
                                    "phi_on": phi_on.values}))
    rows.append(r)
H = pd.DataFrame(rows)
H.to_csv(OUT / "re_instant_h_runs.csv", index=False)
C = pd.concat(curves, ignore_index=True)
# 停止（開始）時刻は10秒の刻みとずれているので、中央値をとるときは10秒の幅にまとめる
C["tb_post"] = (C.t_post / 10).round() * 10
C["tb_rel"] = (C.t_rel / 10).round() * 10
C.to_csv(OUT / "re_instant_h_curves.csv", index=False)
G = H[H.ok]
pd.set_option("display.width", 220)
print("系列:", len(H), " うち h の変化が十分な系列:", len(G))
print("\n== 中央値（前側、容器ごと）")
cols = ["h_pre", "h_mist", "t63_on", "t90_on", "t63_on_q", "t63_on_Ts", "t50_off", "t37_off", "tau_dry", "t50_off_r", "t63_off_Ts",
        "phi_0.5min", "phi_1min", "phi_3min", "phi_5min", "r_0.5min", "r_1min", "r_3min", "r_5min"]
print(G.groupby("box")[cols].median().round(2).T.to_string())
print("\n== 日ごとの中央値（τ_dry [秒]）")
print(G.groupby(["date", "box"]).tau_dry.median().unstack().round(0).to_string())

print(G.groupby(["date", "box"])[["t50_off", "t37_off"]].median().unstack().round(0).to_string())

# 停止後の中央値の曲線に、速い成分と遅い成分の2つの指数関数を当てはめる
cc0 = C.dropna(subset=["t_post"])
fit2 = []
for box in ["A（ポリエステル）", "B（綿）"]:
    for var in ["phi", "r"]:
        # 容器ごとに停止後の φ・r の中央値の曲線を作り、φ = f·exp(−t/τ1) + (1 − f)·exp(−t/τ2) を当てはめる
        m = cc0[cc0.box == box].groupby("tb_post")[var].median()
        m = m[(m.index <= 600) & (m.index >= 0)]
        f2 = lambda t, f, t1, t2: f * np.exp(-t / t1) + (1 - f) * np.exp(-t / t2)
        (ff, t1, t2), _ = curve_fit(f2, m.index.values, m.values, p0=[0.4, 15, 200], bounds=([0, 1, 20], [1, 60, 5000]))
        fit2.append(dict(box=box, var=var, fast_frac=ff, tau_fast=t1, tau_slow=t2))
F2 = pd.DataFrame(fit2)
F2.to_csv(OUT / "re_instant_h_fit2.csv", index=False)
print("\n== 停止後の中央値の曲線：速い成分の割合と時定数 [秒]")
print(F2.round(2).to_string(index=False))

# 同じ回で A と B を比べる（位置平均）。回は日の中で似るので、日の中央値どうしでも比べる
pv = G.groupby(["date", "run", "box"]).tau_dry.mean().unstack().dropna()
d = np.log(pv.iloc[:, 1] / pv.iloc[:, 0])   # log(B/A)
print("\n同じ回で τ_dry(B) > τ_dry(A):", int((d > 0).sum()), "/", len(d), " 比 B/A の中央値:", round(float(np.exp(d.median())), 2))
dd = d.groupby("date").median()
print("日ごと（中央値）で B > A:", int((dd > 0).sum()), "/", len(dd), " 符号検定 p =", round(stats.binomtest(int((dd > 0).sum()), len(dd)).pvalue, 3))
print(dd.round(2).to_dict())

# 乾きの速さと外気（日の平均どうしの順位相関。7日なので正確な並べ替え検定）
from itertools import permutations
# 日ごとに τ_dry の中央値と外気の量をまとめ、順位相関を、すべての並べ方で検定する（7日なら5,040通り）
day = G.groupby("date").agg(tau=("tau_dry", "median"), dep=("dep", "first"), G=("G", "median"), V=("V", "median"), Twb=("Twb", "first"))
print("\n== 日ごとの τ_dry と外気の量（日の中央値どうしの順位相関、正確な並べ替え検定）")
for c in ["dep", "G", "V", "Twb"]:
    rho = stats.spearmanr(day.tau, day[c]).statistic
    perm = [stats.spearmanr(day.tau.values, np.array(p)).statistic for p in permutations(day[c].values)]
    pval = np.mean(np.abs(perm) >= abs(rho) - 1e-12)
    print(f"  {c}: rho = {rho:.2f}, p = {pval:.3f}")
print(day.round(2).to_string())

# ---------------- 図 ----------------
fig, axes = plt.subplots(1, 3, figsize=(15, 4.8))
# (a) 例：9/19 第4回（10分噴霧）の P1
ex = P[(P.date == "2025-09-19") & (P.run == 4) & (P.pos == 1)].sort_values("t_rel")
ax = axes[0]
ax.plot(ex.t_rel / 60, ex.h, color="#00927F", lw=1.4, label="h(t) = q/(Ts − Twb)")
ax.set_ylabel("h(t) [W/(m²K)]")
ax.set_xlabel("噴霧開始からの時間 [分]")
ax2 = ax.twinx()
ax2.plot(ex.t_rel / 60, ex.Ts, color="#C2650E", lw=1.0, ls="--", label="Ts")
ax2.set_ylabel("Ts [℃]", color="#C2650E")
# 停止の時刻（分）。噴霧中を青く塗る
t_off = ex.t_rel[ex.t_post >= 0].iloc[0] / 60
ax.axvspan(0, t_off, color="#2F6DB5", alpha=0.08)
ax.set_title("(a) 9/19 第4回 P1（A前）", fontsize=13)
ax.legend(loc="upper right", fontsize=11, frameon=False)
# (b) 停止後：φ(t) と r(t) の中央値
ax = axes[1]
cc = C.dropna(subset=["t_post"])
for box, col in [("A（ポリエステル）", "#2F6DB5"), ("B（綿）", "#B03A5B")]:
    m = cc[cc.box == box].groupby("tb_post")[["phi", "r"]].median()
    m = m[m.index <= 600]
    ax.plot(m.index / 60, m.phi, color=col, lw=1.6, label=f"φ(t)  h から  {box}")
    ax.plot(m.index / 60, m.r, color=col, lw=1.0, ls=":", label=f"r(t)  熱流束から  {box}")
ax.axhline(0, color="#999", lw=0.6)
ax.set_xlabel("停止からの時間 [分]")
ax.set_ylabel("噴霧の終わり＝1、噴霧前＝0")
ax.set_title("(b) 停止後の戻り方（前側の中央値）", fontsize=13)
ax.legend(fontsize=10, frameon=False)
# (c) τ_dry：同じ回の A と B
ax = axes[2]
# 横軸に容器A、縦軸に容器Bの τ_dry（両対数）。破線より上なら、B の方が乾きが遅い
ax.scatter(pv.iloc[:, 0], pv.iloc[:, 1], s=22, color="#172B36")
lim = [10, max(pv.values.max(), 100) * 1.2]
ax.plot(lim, lim, color="#999", lw=0.8, ls="--")
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlim(lim); ax.set_ylim(lim)
ax.set_xlabel("τ_dry 容器A（ポリエステル） [秒]")
ax.set_ylabel("τ_dry 容器B（綿） [秒]")
ax.set_title("(c) 乾きの時定数（同じ回の前側）", fontsize=13)
fig.tight_layout()
fig.savefig(FIG / "re_instant_h.png", dpi=200)
print("saved")
