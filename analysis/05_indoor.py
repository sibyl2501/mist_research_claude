"""室内（ミストなし）測定 10/24・10/28 の解析
- 立ち上げ前（全体がほぼ室温）の熱流束 = ゼロ点オフセット
- 段差（構成変更？）の検出と、各段の準定常値
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from mistlib import *

plt.rcParams["font.family"] = "Hiragino Sans"
res = []
fig, axes = plt.subplots(2, 2, figsize=(14, 8), sharey="row")
# 室内測定の2日それぞれについて、段差を探し、段ごとの値を求めて、図の1列に描く
for col, date in enumerate(["2025-10-24", "2025-10-28"]):
    d = read_gl840(date)
    # 30秒の移動中央値でならし、8か所の熱流束の平均 qm を作る
    m = d.rolling(30, center=True).median()
    qm = m[[f"q{j}" for j in range(1, 9)]].mean(axis=1)
    # 段差: 30秒差分の平均熱流束が大きく跳ぶ点
    jump = qm.diff(30).abs()
    # 跳びが 12 W/m² を超えた点を候補にし、5分以内に続く候補は最初の1つにまとめる
    cand = jump[jump > 12]
    steps = []
    for t in cand.index:
        if not steps or (t - steps[-1]) > pd.Timedelta("5min"):
            steps.append(t)
    # 立ち上げ直後（最初の40分）の変化は段差とみなさない
    steps = [s for s in steps if s > d.index[0] + pd.Timedelta("40min")]
    print(date, "段差:", [s.strftime("%H:%M:%S") for s in steps])
    # ゼロ点: 最初の4分
    z = d.iloc[:240]
    zero = {j: z[f"q{j}"].median() for j in range(1, 9)}
    # 各段の末尾10分（準定常）
    edges = [d.index[0]] + steps + [d.index[-1]]
    for k in range(len(edges) - 1):
        a, b = edges[k], edges[k + 1]
        w = d[b - pd.Timedelta("10min"): b - pd.Timedelta("1min")]
        for j in range(1, 9):
            tt = (w.index - w.index[0]).total_seconds() / 60
            # 位置ごとに、温度・熱流束の中央値、熱流束のばらつき、温度の傾き dTdt（°C/分）、ゼロ点を1行にする
            res.append(dict(date=date, phase=k + 1, start=a.strftime("%H:%M"), end=b.strftime("%H:%M"), pos=j,
                            T=w[f"T{j}"].median(), q=w[f"q{j}"].median(), q_sd=w[f"q{j}"].std(),
                            dTdt=np.polyfit(tt, w[f"T{j}"], 1)[0], zero=zero[j]))
    # 上の段に温度、下の段に熱流束を描き、見つけた段差を点線で示す
    for j in range(1, 9):
        axes[0, col].plot(m.index, m[f"T{j}"], lw=0.8, label=f"P{j} {POS[j-1]}")
        axes[1, col].plot(m.index, m[f"q{j}"], lw=0.8)
    for a in axes[:, col]:
        for s in steps:
            a.axvline(s, c="k", ls=":")
        a.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M")); a.grid(alpha=0.3)
    axes[0, col].set_title(f"{date}（室内・ミストなし）")
axes[0, 0].set_ylabel("センサー温度 [°C]"); axes[1, 0].set_ylabel("熱流束 [W/m²]")
axes[0, 1].legend(fontsize=8, ncol=2)
fig.tight_layout(); fig.savefig(REPO / "results/figures/indoor.png", dpi=110)
r = pd.DataFrame(res)
r.to_csv(REPO / "results/csv/indoor_phases.csv", index=False)
pd.set_option("display.width", 200)
# 段 × 位置の表にして、熱流束・温度・温度の傾き・ゼロ点を表示する
print(r.pivot_table(index=["date", "phase", "start", "end"], columns="pos", values="q").round(1))
print(r.pivot_table(index=["date", "phase", "start", "end"], columns="pos", values="T").round(2))
print(r.pivot_table(index=["date", "phase"], columns="pos", values="dTdt").round(3))
print("zero offsets"); print(r.groupby(["date", "pos"]).zero.first().unstack().round(1))
