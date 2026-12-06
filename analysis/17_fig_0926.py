"""図H：9/26 の外れの内訳（15_baseline_models.py と 16_drying_0926.py の結果から）

(a) 9/26 の回ごとの噴霧中の熱流束：実測と、6日で決めた日射つきの式（卒論の @eq-solar）の予測
(b) 停止5分後の残存率（前側）と日射（全7日の回）
(c) 1日抜きの交差検証（7日）の R²：卒論の式、日射つき、噴霧前の実測 q0 を使う式
出力: results/figures/H_0926_explained.png, results/csv/fig_H_runs.csv
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from mistlib import REPO

OUT, FIG = REPO / "results/csv", REPO / "results/figures"
FRONT, D26 = [1, 2, 7, 8], "2025-09-26"
BLUE, ORANGE, GRAY, INK2 = "#2a78d6", "#eb6834", "#b9b7ae", "#52514e"
plt.rcParams.update({"font.family": "Hiragino Sans", "font.size": 10, "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})

# (a) 6日で決めた q = h(Ts−Twb) − cG（位置ごと）で 9/26 を予測
P = pd.read_csv(OUT / "baseline_points.csv")
rows = []
for j in range(1, 9):
    tr = P[(P.date != D26) & (P.pos == j)]
    # 日射つきの式 q = h(Ts − Twb) − cG を、重み付き最小二乗で当てはめる（predB）
    A = np.c_[tr.Ts - tr.Twb, -tr.G]; W = np.sqrt(tr.w.values)
    b = np.linalg.lstsq(A * W[:, None], tr.q.values * W, rcond=None)[0]
    te = P[(P.date == D26) & (P.pos == j)].copy()
    te["predB"] = np.c_[te.Ts - te.Twb, -te.G] @ b
    # 卒論の式 q = h(Ts − Twb)（原点を通る比例）でも予測する（predA）
    te["predA"] = (te.Ts - te.Twb) * (np.sum(tr.w * (tr.Ts - tr.Twb) * tr.q) / np.sum(tr.w * (tr.Ts - tr.Twb) ** 2))
    rows.append(te)
T = pd.concat(rows)
T["side"] = np.where(T.pos.isin(FRONT), "前側", "後側")
# 9/26 の回 × 前後ごとに、実測と予測を重み付きで平均する
run = T.groupby(["run", "side"]).apply(lambda g: pd.Series({"obs": np.average(g.q, weights=g.w), "predB": np.average(g.predB, weights=g.w),
                                                            "predA": np.average(g.predA, weights=g.w)}), include_groups=False).reset_index()
run.to_csv(OUT / "fig_H_runs.csv", index=False)

fig, ax = plt.subplots(1, 3, figsize=(14, 4.4), gridspec_kw={"width_ratios": [1.15, 1, 0.9]})
a = ax[0]
# 前側（青）と後側（橙）について、実測を実線、日射つきの式の予測を破線で描く
for sd, col in (("前側", BLUE), ("後側", ORANGE)):
    s = run[run.side == sd]
    a.plot(s.run, s.obs, "-o", color=col, lw=2, ms=7, mec="white", mew=1.5, label=f"{sd} 実測")
    a.plot(s.run, s.predB, "--", color=col, lw=1.5, marker="o", ms=6, mfc="white", label=f"{sd} 日射つきの式")
    a.annotate(f"{sd}", (6.15, s.obs.iloc[-1]), color=col, va="center", fontsize=9)
a.set_xticks(range(1, 7)); a.set_xlim(0.7, 6.6); a.set_ylim(0, None)
a.set_xlabel("9/26 の噴霧（何回目）"); a.set_ylabel("噴霧中の熱流束 [W/m²]")
a.set_title("(a) 9/26：1回目は式と合い、2回目から離れる", fontsize=10, loc="left")
a.legend(fontsize=8, ncol=2, loc="lower right", frameon=False)

# (b) 残存率と日射
B = pd.read_csv(OUT / "drying_by_run.csv").dropna(subset=["frac_5min"])
a = ax[1]
# o：ほかの日、n：9/26
o, n = B[B.date != D26], B[B.date == D26]
a.scatter(o.G, o.frac_5min, s=40, color=GRAY, edgecolor="white", lw=1, label="ほかの7日")
a.scatter(n.G, n.frac_5min, s=60, color=BLUE, edgecolor="white", lw=1.5, label="9/26", zorder=3)
# 停止5分後の残存率と日射のスピアマン順位相関（9/26 を含む場合と、除く場合）
rho, p = stats.spearmanr(B.G, B.frac_5min); rho6, p6 = stats.spearmanr(o.G, o.frac_5min)
a.text(0.0, 1.0, f"順位相関 {rho:.2f}（p={p:.3f}）／9/26 を除くと {rho6:.2f}（p={p6:.3f}）", transform=a.transAxes,
       ha="left", va="bottom", fontsize=7.5, color=INK2)
a.set_xlabel("全天日射量（気象庁 大阪、1時間平均） [W/m²]"); a.set_ylabel("停止5分後の残存率（前側）")
a.set_title("(b) 日射が弱いほど、止めた後も冷却が残る\n", fontsize=10, loc="left")
a.legend(fontsize=8, loc="lower left", frameon=False)

# (c) 交差検証の R²
cv = pd.read_csv(OUT / "baseline_model_cv.csv")
# 1日抜きの交差検証（7日）の結果から、式 A・B・E の行を取り出す（15_baseline_models.py の結果）
cv = cv[(cv.days == "7日") & cv.model.isin(["A", "B", "E"])]
lab = {"A": "卒論の式\nh(Ts−Twb)", "B": "日射つき\n− cG を追加", "E": "噴霧前の実測\n+ βq0 を追加"}
a = ax[2]
xs = np.arange(3)
# 式ごとに、前側・後側の R² を棒で並べ、値を書き添える
for k, (sd, col) in enumerate((("前側", BLUE), ("後側", ORANGE))):
    v = [cv[(cv.model == m) & (cv.side == sd)].R2.iloc[0] for m in ["A", "B", "E"]]
    bars = a.bar(xs + (k - 0.5) * 0.36, v, width=0.34, color=col, edgecolor="white", lw=2, label=sd)
    for x, y in zip(xs + (k - 0.5) * 0.36, v):
        a.text(x, y + (0.02 if y >= 0 else -0.02), f"{y:.2f}", ha="center", va="bottom" if y >= 0 else "top", fontsize=8, color=INK2)
a.axhline(0, color="#c3c2b7", lw=1)
a.set_xticks(xs, [lab[m] for m in ["A", "B", "E"]], fontsize=8); a.set_ylim(-0.15, 1)
a.set_ylabel("1日抜きの交差検証の R²（9/26 を含む8日）")
a.set_title("(c) 噴霧前の値を入れると後側はよく合う", fontsize=10, loc="left")
a.legend(fontsize=8, frameon=False, loc="upper left")
fig.tight_layout(); fig.savefig(FIG / "H_0926_explained.png", dpi=150); plt.close(fig)
print(run.round(1).to_string(index=False))
