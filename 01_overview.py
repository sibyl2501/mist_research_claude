"""各日の全体像を1枚に描く（探索用）"""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
from mistlib import *

plt.rcParams["font.family"] = "Hiragino Sans"
OUT = ROOT / "claude_work/fig/overview"

for date in GL840:
    d = read_gl840(date).resample("10s").median()
    fig, ax = plt.subplots(4, 1, figsize=(13, 13), sharex=True)
    for j in range(8):
        ax[0].plot(d.index, d[f"T{j+1}"], lw=0.8, label=f"P{j+1} {POS[j]}")
        ax[1].plot(d.index, d[f"q{j+1}"], lw=0.8, label=f"P{j+1}")
    ax[0].set_ylabel("GL840 温度 [°C]"); ax[0].legend(ncol=4, fontsize=8)
    ax[1].set_ylabel("熱流束 [W/m²]")
    if date in GL820:
        g = read_gl820(date).resample("10s").median()
        for c in g.columns:
            if g[c].notna().mean() > 0.5 and g[c].abs().max() < 200:
                ax[2].plot(g.index, g[c], lw=0.8, label=c)
        ax[2].legend(ncol=8, fontsize=7)
    ax[2].set_ylabel("GL820 [°C / mV]")
    if date in ENV_DIR:
        env = read_env(date)
        for k, e in env.items():
            ax[3].plot(e.index, e["air"], lw=1, label=f"{k} 気温")
        a2 = ax[3].twinx()
        for k, e in env.items():
            a2.plot(e.index, e["rh"], lw=0.8, ls="--", label=f"{k} RH")
        a2.set_ylabel("RH [%]"); ax[3].legend(loc="upper left"); a2.legend(loc="upper right")
    ax[3].set_ylabel("気温 [°C]")
    ax[3].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax[3].set_xlim(d.index[0], d.index[-1])
    for a in ax:
        a.grid(alpha=0.3)
    fig.suptitle(date)
    fig.tight_layout()
    fig.savefig(OUT / f"{date}.png", dpi=80)
    plt.close(fig)
    print(date, len(d), d.index[0], d.index[-1])
