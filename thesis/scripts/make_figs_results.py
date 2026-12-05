"""第5〜7章の追加の図（results/csv/ の CSV から作る）"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "Hiragino Sans", "font.size": 10, "axes.grid": True, "grid.alpha": 0.3})
TH = Path(__file__).resolve().parents[1]  # thesis/（このファイルは thesis/scripts/ にある）
OUT = TH.parent / "results" / "csv"
FIG = TH / "figs"
FRONT = [1, 2, 7, 8]
LAB = ["P1\nA前1", "P2\nA前2", "P3\nA後1", "P4\nA後2", "P5\nB後1", "P6\nB後2", "P7\nB前1", "P8\nB前2"]
f = pd.read_csv(OUT / "features.csv")

# 図5-x：位置ごとの応答
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
for a, col, yl in [(ax[0], "dq_mist", "噴霧中の熱流束の増加 Δq [W/m²]"), (ax[1], "theta_end", "噴霧終了時の温度低下 θ [K]")]:
    data = [f[f.pos == j][col].values for j in range(1, 9)]
    bp = a.boxplot(data, patch_artist=True, widths=0.6, showfliers=False)
    for j, b in enumerate(bp["boxes"], start=1):
        b.set_facecolor("tab:red" if j in FRONT else "lightgray"); b.set_alpha(0.6)
    a.set_xticks(range(1, 9), LAB, fontsize=8); a.set_ylabel(yl)
ax[0].set_title("(a) 熱流束の増加", fontsize=10); ax[1].set_title("(b) 温度の低下", fontsize=10)
fig.tight_layout(); fig.savefig(FIG / "fig5_position.png", dpi=150); plt.close(fig)

# 図6-x：日内と日間の関係（Δq と噴霧中の熱流束）
f["x0"] = f.T0 - f.Twb; f["q_late"] = f.q0 + f.dq_late
e = f[f.pos.isin(FRONT)].groupby(["date", "run"]).agg(x0=("x0", "mean"), dq=("dq_mist", "mean"), ql=("q_late", "mean")).reset_index()
cols = dict(zip(sorted(e.date.unique()), plt.cm.tab10.colors))
fig, ax = plt.subplots(1, 2, figsize=(11, 4.2), sharex=True)
for a, y, ttl in [(ax[0], "dq", "(a) 噴霧前からの増加 Δq"), (ax[1], "ql", "(b) 噴霧終了直前の熱流束（基準を引かない）")]:
    for d, g in e.groupby("date"):
        a.scatter(g.x0, g[y], color=cols[d], s=28, label=d[5:])
        if len(g) > 2:
            b = np.polyfit(g.x0, g[y], 1); xx = np.array([g.x0.min(), g.x0.max()])
            a.plot(xx, np.polyval(b, xx), color=cols[d], lw=1)
    a.set_title(ttl, fontsize=10); a.set_xlabel("噴霧前のセンサー温度 − 外気の湿球温度 [K]")
ax[0].set_ylabel("熱流束 [W/m²]"); ax[1].legend(fontsize=8, ncol=2)
fig.tight_layout(); fig.savefig(FIG / "fig6_within.png", dpi=150); plt.close(fig)

# 図6-y：日ごとの h
hd = pd.read_csv(OUT / "h_wet_by_day.csv", index_col=0)
fig, ax = plt.subplots(figsize=(8, 4))
for i, (lab, row) in enumerate(hd.iterrows()):
    j = i + 1
    ax.plot(range(len(row)), row.values, "-o", ms=4, lw=1.4 if j in FRONT else 0.8,
            color=plt.cm.tab10.colors[i], ls="-" if j in FRONT else "--", label=lab)
ax.set_xticks(range(len(hd.columns)), [c[5:] for c in hd.columns])
ax.set_ylabel("h [W/(m²K)]"); ax.set_xlabel("実験日"); ax.legend(fontsize=8, ncol=2)
fig.tight_layout(); fig.savefig(FIG / "fig6_hday.png", dpi=150); plt.close(fig)

# 図7-x：8月の A と B（回ごと）
P = pd.read_csv(OUT / "persistence.csv")
x = P[P.pos.isin(FRONT) & (P.excess_end > 20)].copy()
x["box"] = np.where(x.pos.isin([1, 2]), "A前（P1, P2）", "B前（P7, P8）")
fig, ax = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
for a, mon, ttl in [(ax[0], "2025-08", "(a) 8月（8/1・8/18・8/22）"), (ax[1], "2025-09", "(b) 9月（9/06〜9/27）")]:
    g = x[x.date.str[:7] == mon].groupby(["date", "run", "box"]).frac_3min.mean().unstack()
    for k, (_, r) in enumerate(g.iterrows()):
        a.plot([0, 1], [r.iloc[0], r.iloc[1]], color="gray", lw=0.8, alpha=0.7)
    a.scatter(np.zeros(len(g)), g.iloc[:, 0], color="tab:blue", s=30, zorder=3)
    a.scatter(np.ones(len(g)), g.iloc[:, 1], color="tab:red", s=30, zorder=3)
    a.set_xticks([0, 1], list(g.columns)); a.set_xlim(-0.4, 1.4); a.set_title(ttl, fontsize=10)
    a.axhline(0, color="k", lw=0.8)
ax[0].set_ylabel("停止3分後の残存率 r(3分)")
fig.tight_layout(); fig.savefig(FIG / "fig7_ab.png", dpi=150); plt.close(fig)
print("ok")

# 図9-x：q = h(Ts − Twb) から見積もった噴霧中の熱流束（Ts = 34 ℃、h = 12.9）
def wet_bulb(T, rh):
    return (T * np.arctan(0.151977 * np.sqrt(rh + 8.313659)) + np.arctan(T + rh) - np.arctan(rh - 1.676331)
            + 0.00391838 * rh ** 1.5 * np.arctan(0.023101 * rh) - 4.686035)
Ta, RH = np.meshgrid(np.linspace(25, 38, 120), np.linspace(20, 90, 120))
q = 12.9 * (34 - wet_bulb(Ta, RH))
fig, ax = plt.subplots(figsize=(7.5, 5))
cs = ax.contourf(Ta, RH, q, levels=np.arange(0, 241, 20), cmap="Blues")
cl = ax.contour(Ta, RH, wet_bulb(Ta, RH), levels=[16, 20, 24, 28, 32], colors="k", linewidths=0.6, linestyles="--")
ax.clabel(cl, fmt="湿球 %d℃", fontsize=7)
fig.colorbar(cs, label="噴霧中の熱流束の見積もり [W/m²]")
ev = f.groupby(["date", "run"]).first().reset_index()
ax.scatter(ev.Ta, ev.RH, c="tab:red", s=18, edgecolor="w", lw=0.5, label="実験（各回の外気）")
ax.set_xlabel("気温 [℃]"); ax.set_ylabel("相対湿度 [%]"); ax.legend(fontsize=8, loc="upper right")
ax.set_title("q = 12.9 × (34 − 湿球温度)。よく当たる位置、服の内側 34 ℃ の場合", fontsize=9)
fig.tight_layout(); fig.savefig(FIG / "fig9_map.png", dpi=150); plt.close(fig)
print("map ok")

# 図6-z：回ごとの h と気象庁の風速・日射
W = pd.read_csv(OUT / "weather_h_by_run.csv")
cols = dict(zip(sorted(W.date.unique()), plt.cm.tab10.colors))
fig, ax = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
for a, c, xl in [(ax[0], "wind", "噴霧中の平均風速（気象庁 大阪）[m/s]"), (ax[1], "rad_MJ", "全天日射量（気象庁 大阪）[MJ/(m²·h)]")]:
    for d, g in W.groupby("date"):
        a.scatter(g[c], g.h_front, color=cols[d], s=30, label=d[5:])
    a.set_xlabel(xl)
ax[0].set_ylabel("回ごとの h（前側4位置）[W/(m²K)]"); ax[1].legend(fontsize=8, ncol=2)
fig.tight_layout(); fig.savefig(FIG / "fig6_weather.png", dpi=150); plt.close(fig)
print("weather ok")
