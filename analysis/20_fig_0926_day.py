"""図J：9/26 の一日の流れ（成果まとめ資料用）

(a) 熱流束（前側・後側の4か所平均、細線は各位置）、(b) センサー面の温度（同）、(c) 温湿度計 C・T2 の相対湿度
青い帯は熱流束の跳ねから検出した噴霧区間。出力: results/figures/J_0926_day.png
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from mistlib import REPO, read_env, read_gl840

D = "2025-09-26"
ON = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
      ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]
BLUE, ORANGE, INK2, MAG, VIO = "#2a78d6", "#eb6834", "#52514e", "#e87ba4", "#6250d6"
plt.rcParams.update({"font.family": "Hiragino Sans", "font.size": 10, "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})
g = read_gl840(D).resample("10s").median()
env = read_env(D)
F, B = [1, 2, 7, 8], [3, 4, 5, 6]
fig, ax = plt.subplots(3, 1, figsize=(10, 7.2), sharex=True, gridspec_kw={"height_ratios": [1.3, 1, 0.8]})
# 3段すべてに噴霧区間を青い帯で塗り、1段目には何回目かの番号を書く
for a in ax:
    for k, (s, e) in enumerate(ON, 1):
        a.axvspan(pd.Timestamp(f"{D} {s}"), pd.Timestamp(f"{D} {e}"), color=BLUE, alpha=0.08, lw=0)
for k, (s, e) in enumerate(ON, 1):
    ax[0].text(pd.Timestamp(f"{D} {s}"), 1.0, f" {k}", transform=ax[0].get_xaxis_transform(), va="top", fontsize=8, color=BLUE)
# (a)(b)：各位置を細線、前側・後側の平均を太線で描く
for a, var, ttl, yl in ((ax[0], "q", "(a) 熱流束", "W/m²"), (ax[1], "T", "(b) センサー面の温度", "℃")):
    for J, col, lab in ((F, BLUE, "前側（ファン側）"), (B, ORANGE, "後側")):
        for j in J:
            a.plot(g.index, g[f"{var}{j}"], color=col, lw=0.6, alpha=0.35)
        a.plot(g.index, g[[f"{var}{j}" for j in J]].mean(axis=1), color=col, lw=2, label=f"{lab}の平均")
    a.set_ylabel(yl); a.set_title(ttl, fontsize=10, loc="left")
ax[0].legend(fontsize=8, frameon=False, loc="upper left")
# (c)：温湿度計 C と T2 の相対湿度
for k, col, lab in (("C", MAG, "温湿度計 C（外気に使用）"), ("T2", VIO, "温湿度計 T2（ミストの近く、水が直接かかった）")):
    e = env[k][g.index[0]: g.index[-1]]
    ax[2].plot(e.index, e.rh, color=col, lw=1.8, label=lab)
ax[2].set_ylabel("相対湿度 [％]"); ax[2].set_title("(c) 相対湿度", fontsize=10, loc="left")
ax[2].legend(fontsize=8, frameon=False, loc="center right")
ax[2].xaxis.set_major_formatter(plt.matplotlib.dates.DateFormatter("%H:%M"))
fig.tight_layout(); fig.savefig(REPO / "results/figures/J_0926_day.png", dpi=130); plt.close(fig)
print("results/figures/J_0926_day.png")
