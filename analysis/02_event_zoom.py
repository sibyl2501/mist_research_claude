"""各噴霧回の拡大図（探索用）: 熱流束・温度・C系列、メモの2区間を重ねる"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
from mistlib import *

plt.rcParams["font.family"] = "Hiragino Sans"
# 噴霧回の一覧（日付・回・噴霧の開始と終了・メモにある広い区間）
ev = pd.read_csv(REPO / "data/events_notes.csv", dtype=str)
OUT = REPO / "results/figures/events"
cache = {}
# 実験日ごとに1枚の図を作る。列＝その日の噴霧回、行＝熱流束・GL840 の温度・GL820 の温度・C の気温と湿度
for date, g in ev.groupby("date"):
    # 10点（10秒）の移動中央値でならしてから描く
    d = read_gl840(date).rolling(10, center=True).median()
    env = read_env(date)
    gi = read_gl820(date).rolling(10, center=True).median() if date in GL820 else None
    n = len(g)
    fig, ax = plt.subplots(4, n, figsize=(4.2 * n, 11), sharey="row", squeeze=False)
    for k, (_, e) in enumerate(g.iterrows()):
        t0 = pd.Timestamp(f"{date} {e.mist_start}")
        t1 = pd.Timestamp(f"{date} {e.mist_end}")
        # 噴霧開始の8分前から、噴霧終了の20分後までを切り出す
        w = d[t0 - pd.Timedelta("8min"): t1 + pd.Timedelta("20min")]
        for j in range(8):
            ax[0, k].plot(w.index, w[f"q{j+1}"], lw=0.8, label=f"P{j+1}")
            ax[1, k].plot(w.index, w[f"T{j+1}"], lw=0.8)
        if gi is not None:
            wi = gi[t0 - pd.Timedelta("8min"): t1 + pd.Timedelta("20min")]
            for c in [f"CH{i}" for i in range(1, 11)]:
                if c in wi:
                    ax[2, k].plot(wi.index, wi[c], lw=0.8, label=c)
        if "C" in env:
            c = env["C"][t0 - pd.Timedelta("8min"): t1 + pd.Timedelta("20min")]
            ax[3, k].plot(c.index, c["air"], label="C 気温")
            a2 = ax[3, k].twinx(); a2.plot(c.index, c["rh"], "--", c="tab:cyan"); a2.set_ylim(20, 100)
        # 噴霧区間を青く塗り、メモにある広い区間（wide_start〜wide_end）を点線で示す
        for a in ax[:, k]:
            a.axvspan(t0, t1, color="tab:blue", alpha=0.12)
            if isinstance(e.wide_start, str):
                a.axvline(pd.Timestamp(f"{date} {e.wide_start}"), c="k", ls=":")
            if isinstance(e.wide_end, str):
                a.axvline(pd.Timestamp(f"{date} {e.wide_end}"), c="k", ls=":")
            a.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M")); a.grid(alpha=0.3)
        ax[0, k].set_title(f"{date} 第{e.run}回 {e.mist_start}-{e.mist_end}")
    ax[0, 0].set_ylabel("熱流束 W/m²"); ax[1, 0].set_ylabel("GL840 温度"); ax[2, 0].set_ylabel("GL820 温度"); ax[3, 0].set_ylabel("C 気温")
    ax[0, 0].legend(fontsize=7, ncol=2); ax[2, 0].legend(fontsize=6, ncol=2)
    fig.tight_layout(); fig.savefig(OUT / f"{date}.png", dpi=70); plt.close(fig)
    print(date)
