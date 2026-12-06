"""報告書用の図"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from mistlib import *

plt.rcParams.update({"font.family": "Hiragino Sans", "font.size": 10, "axes.grid": True, "grid.alpha": 0.3})
FIG = REPO / "results/figures"
f = pd.read_csv(REPO / "results/csv/features.csv", parse_dates=["t_on", "t_off"])
# 前側（ファン側）の4位置。図では実線で描く（後側は破線）
EXPO = [1, 2, 7, 8]
C8 = plt.cm.tab10.colors

# ---- 図A: 代表例 9/19 第4回 ----
date, run = "2025-09-19", 4
e = f[(f.date == date) & (f.run == run)].iloc[0]
d = read_gl840(date).rolling(10, center=True).median()
gi = read_gl820(date).rolling(10, center=True).median()
env = read_env(date)
# 噴霧開始の6分前〜終了の17分後を切り出す
a0, a1 = e.t_on - pd.Timedelta("6min"), e.t_off + pd.Timedelta("17min")
w, wi = d[a0:a1], gi[a0:a1]
fig, ax = plt.subplots(3, 1, figsize=(8, 8.5), sharex=True)
for j in range(1, 9):
    ls = "-" if j in EXPO else "--"
    ax[0].plot(w.index, w[f"q{j}"], ls, lw=1, color=C8[j - 1], label=f"P{j} {POS[j-1]}")
    ax[1].plot(w.index, w[f"T{j}"], ls, lw=1, color=C8[j - 1])
# 温度の段に、GL820 の CH1〜8 の平均（容器側の温度と見ている）を太い黒線で重ねる
ax[1].plot(wi.index, wi[[f"CH{k}" for k in range(1, 9)]].mean(axis=1), color="k", lw=1.5, label="GL820 CH1–8 平均（容器側？）")
ax[2].plot(wi.index, wi["CH9"], color="tab:olive", lw=1.2, label="GL820 CH9（濡れる熱電対）")
# 下の段：ミスト内と外気の温湿度計の気温、濡れる熱電対 CH9、外気の湿球温度を並べる
pl = env[e.plume][a0:a1]; am = env[e.amb][a0:a1]
ax[2].plot(pl.index, pl.air, color="tab:blue", lw=1.2, label=f"{e.plume} 気温（ミスト内）")
ax[2].plot(am.index, am.air, color="tab:red", lw=1.2, label=f"{e.amb} 気温（外気）")
ax[2].axhline(e.Twb, color="tab:purple", ls=":", lw=1.5, label=f"外気の湿球温度 {e.Twb:.1f}°C")
for a in ax:
    a.axvspan(e.t_on, e.t_off, color="tab:blue", alpha=0.1)
ax[0].set_ylabel("熱流束 [W/m²]"); ax[1].set_ylabel("温度 [°C]"); ax[2].set_ylabel("温度 [°C]")
ax[0].legend(ncol=4, fontsize=7.5, loc="upper right"); ax[1].legend(fontsize=8, loc="lower right"); ax[2].legend(fontsize=8, ncol=2, loc="lower right")
ax[0].set_title("9月19日 第4回（10分噴霧、青帯＝噴霧中）。実線＝前側（ファン側）、破線＝後側")
ax[2].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
fig.tight_layout(); fig.savefig(FIG / "A_example_event.png", dpi=150); plt.close(fig)

# ---- 図B: 時刻の検証 ----
tc = pd.read_csv(REPO / "results/csv/timing_check.csv")
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.1, 1]})
dates = sorted(tc.date.unique())
# 左：日ごとに、開始（青）と停止（橙）のずれを点で並べる
for i, dd in enumerate(dates):
    g = tc[tc.date == dd]
    ax[0].scatter(np.full(len(g), i) - 0.1, g.lag_on_s, color="tab:blue", s=25, label="開始" if i == 0 else None)
    ax[0].scatter(np.full(len(g), i) + 0.1, g.lag_off_s, color="tab:orange", s=25, label="停止" if i == 0 else None)
ax[0].axhline(0, color="k", lw=0.8)
ax[0].set_xticks(range(len(dates)), [x[5:] for x in dates])
ax[0].set_ylabel("熱流束の変化時刻 − メモの時刻 [秒]")
ax[0].set_title("メモの噴霧時刻と、熱流束が跳ねた時刻のずれ"); ax[0].legend()
# 右：8/18 第1回の熱流束に、メモの時刻・補正後の噴霧区間・ChatGPT 版の基準区間を帯で重ねる
date = "2025-08-18"
d = read_gl840(date).rolling(10, center=True).median()
w = d["2025-08-18 12:28":"2025-08-18 12:45"]
for j in EXPO:
    ax[1].plot(w.index, w[f"q{j}"], lw=1, color=C8[j - 1], label=f"P{j}")
T = lambda x: pd.Timestamp("2025-08-18 " + x)
dl = pd.Timedelta("100s")
for y, (a_, b_), col, lab in [(-30, (T("12:34"), T("12:39")), "tab:gray", "メモの噴霧時刻"),
                              (-42, (T("12:34") - dl, T("12:39") - dl), "tab:blue", "補正後の噴霧区間（−100秒）"),
                              (-54, (T("12:34") - pd.Timedelta("180s"), T("12:34") - pd.Timedelta("31s")), "tab:red", "ChatGPT版の「噴霧前」基準区間")]:
    ax[1].plot([a_, b_], [y, y], color=col, lw=6, solid_capstyle="butt", label=lab)
ax[1].set_ylim(-62, None)
ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
ax[1].set_title("8月18日 第1回：ロガー時計がメモより約100秒遅れ"); ax[1].set_ylabel("熱流束 [W/m²]"); ax[1].legend(fontsize=7.5)
fig.tight_layout(); fig.savefig(FIG / "B_timing.png", dpi=150); plt.close(fig)

# ---- 図C: 湿球温度のチェック ----
# 噴霧回ごとに1行（位置ごとの行の最初の1つ）にする
ev = f.groupby(["date", "run"]).first().reset_index()
fig, ax = plt.subplots(1, 2, figsize=(11, 4.6))
cols = dict(zip(sorted(ev.date.unique()), C8))
# 左：外気の湿球温度 と ミスト内の湿球温度、右：外気の湿球温度 と CH9 の最低値。点線は 1:1 の線
for dd, g in ev.groupby("date"):
    ax[0].scatter(g.Twb, g.plume_Twb_mist, color=cols[dd], label=dd[5:])
    ax[1].scatter(g.Twb, g.CH9_min_mist, color=cols[dd], label=dd[5:])
for a in ax:
    a.plot([14, 30], [14, 30], "k--", lw=0.8); a.set_xlabel("外気の湿球温度 Twb [°C]（ミストを浴びていない温湿度計）")
ax[0].set_ylabel("ミスト内の温湿度計から求めた湿球温度 [°C]")
ax[0].set_title("ミスト内の空気は外気と同じ湿球温度の線上にある")
ax[1].set_ylabel("GL820 CH9 の噴霧中最低値 [°C]")
ax[1].set_title("濡れた熱電対（CH9）は9月の各日で湿球温度近くまで下がる")
ax[0].legend(fontsize=8); ax[1].legend(fontsize=8)
fig.tight_layout(); fig.savefig(FIG / "C_wetbulb_check.png", dpi=150); plt.close(fig)

# ---- 図D: 室内 ----
fig, ax = plt.subplots(2, 2, figsize=(12, 6.5), sharey="row")
# 室内測定で見えた段差の時刻（点線で示す）
marks = {"2025-10-24": ["15:14", "15:53"], "2025-10-28": ["13:38", "14:11"]}
for c, date in enumerate(["2025-10-24", "2025-10-28"]):
    d = read_gl840(date).rolling(30, center=True).median()
    for j in range(1, 9):
        ax[0, c].plot(d.index, d[f"T{j}"], lw=0.9, color=C8[j - 1], label=f"P{j} {POS[j-1]}")
        ax[1, c].plot(d.index, d[f"q{j}"], lw=0.9, color=C8[j - 1])
    for a in ax[:, c]:
        for m in marks[date]:
            a.axvline(pd.Timestamp(f"{date} {m}"), color="k", ls=":")
        a.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax[0, c].set_title(f"{date}（推定。ロガー表示は+8日）室内・ミストなし")
ax[0, 0].set_ylabel("センサー温度 [°C]"); ax[1, 0].set_ylabel("熱流束 [W/m²]")
ax[0, 1].legend(fontsize=7, ncol=2)
fig.tight_layout(); fig.savefig(FIG / "D_indoor.png", dpi=150); plt.close(fig)

# ---- 図E: 内側熱収支モデル（1日抜き予測の例）と係数の比較 ----
D = pd.read_csv(REPO / "results/csv/timeseries_windows.csv", parse_dates=["time"])
coef = pd.read_csv(REPO / "results/csv/timeseries_coef.csv")
fig = plt.figure(figsize=(12, 4.6))
gs = fig.add_gridspec(1, 2, width_ratios=[1.4, 1])
a = fig.add_subplot(gs[0])
# 9/22 第2回を例に、9/22 を除いた5日で PHYS モデル q = a + b(Tin − T) + c·v の係数を決めて予測する（07_inner_model.py と同じ式）
s = D[(D.date == "2025-09-22") & (D.run == 2)]
tr = D[(D.date != "2025-09-22")]
# 前側の P2・P7 と、後側の P4 の3か所を描く
for j, col in [(2, C8[1]), (7, C8[6]), (4, C8[3])]:
    t = tr[tr.pos == j]
    A = np.c_[np.ones(len(t)), t.Tin - t["T"], t.v]
    W = np.sqrt(t.w.values)
    b = np.linalg.lstsq(A * W[:, None], t.q.values * W, rcond=None)[0]
    ss = s[s.pos == j]
    p = np.c_[np.ones(len(ss)), ss.Tin - ss["T"], ss.v] @ b
    a.plot(ss.time, ss.q, color=col, lw=1.2, label=f"P{j} 実測")
    a.plot(ss.time, p, color=col, lw=1.2, ls="--", label=f"P{j} モデル")
a.axvspan(s.time.min(), s[s.mist == 1].time.max(), color="tab:blue", alpha=0.1)
a.set_title("9/22 第2回：9/22を除いた5日で係数を決めて予測（基準値は使わない）", fontsize=9.5)
a.set_ylabel("熱流束 [W/m²]"); a.legend(fontsize=7.5, ncol=3); a.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
b2 = fig.add_subplot(gs[1])
# 右：位置ごとの 1/R（PHYS の係数 b1）と、M2 の温度係数を棒で比べる（07_inner_model.py の結果）
ph = coef[coef.model == "PHYS"].set_index("pos")
m2 = coef[coef.model == "M2"].set_index("pos")
x = np.arange(1, 9)
b2.bar(x - 0.2, ph.b1, width=0.4, label="内側モデルの 1/R（GL820使用）")
b2.bar(x + 0.2, m2.b1, width=0.4, label="ChatGPT式 M2 の温度係数 bT")
b2.axhspan(21, 42, color="tab:green", alpha=0.15, label="室内の段差から求めた 1/R の範囲")
b2.set_xticks(x, [f"P{j}" for j in x]); b2.set_ylabel("W/(m²·K)")
b2.set_title("容器〜センサー間の熱コンダクタンス", fontsize=9.5); b2.legend(fontsize=7.5)
fig.tight_layout(); fig.savefig(FIG / "E_inner_model.png", dpi=150); plt.close(fig)
print("done")

# ---- 図F: 噴霧中の熱流束と、湿球温度差・気温差 ----
M = pd.read_csv(REPO / "results/csv/mist_phase_points.csv")
# 回 × 位置ごとに、噴霧中の熱流束とセンサー温度の中央値をとる（09_h_wet.py が作った点）
s = M.groupby(["date", "run", "pos"]).agg(q=("q", "median"), Ts=("Ts", "median"), Twb=("Twb", "first"), Ta=("Ta", "first")).reset_index()
hp = pd.read_csv(REPO / "results/csv/h_wet_by_pos.csv")
fig, ax = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
cols = dict(zip(sorted(s.date.unique()), C8))
ex = s[s.pos.isin(EXPO)]
for dd, g in ex.groupby("date"):
    ax[0].scatter(g.Ts - g.Twb, g.q, color=cols[dd], s=18, label=dd[5:])
    ax[1].scatter(g.Ts - g.Ta, g.q, color=cols[dd], s=18, label=dd[5:])
# 原点を通る直線の傾き h = Σxq / Σx²（x = Ts − Twb）
hh = np.sum((ex.Ts - ex.Twb) * ex.q) / np.sum((ex.Ts - ex.Twb) ** 2)
xx = np.linspace(0, 16, 10)
ax[0].plot(xx, hh * xx, "k--", lw=1, label=f"q = {hh:.1f}·(Ts − Twb)")
ax[0].set_xlabel("センサー温度 − 外気の湿球温度  [K]"); ax[0].set_xlim(0, 16)
ax[1].axvline(0, color="k", lw=0.8)
ax[1].set_xlabel("センサー温度 − 外気の気温  [K]")
ax[1].text(-2.9, 15, "← 服の内側が気温より冷たいのに\n　 熱が外へ流れている", fontsize=9)
ax[0].set_ylabel("噴霧中の熱流束 [W/m²]（基準を引かない値）")
ax[0].set_title("湿球温度との差：右上がり（ただし回ごとのばらつきは大きい）", fontsize=10)
ax[1].set_title("気温との差：関係が見えない。左半分は服の内側が気温より冷たい", fontsize=10)
for a in ax:
    a.set_ylim(0, None); a.legend(fontsize=8)
fig.suptitle("前側4位置 × 33回（噴霧開始2分後〜停止の中央値）", fontsize=10)
fig.tight_layout(); fig.savefig(FIG / "F_hwet.png", dpi=150); plt.close(fig)

# ---- 図G: 停止後の持続 ----
cv = pd.read_csv(REPO / "results/csv/persistence_curves.csv")
P = pd.read_csv(REPO / "results/csv/persistence.csv")
# 停止直前の超過分が 20 W/m² を超える回だけを使う（小さいと割合がぶれる。10_persistence.py と同じ条件）
ok = P[(P.excess_end > 20)][["date", "run", "pos"]]
cv = cv.merge(ok, on=["date", "run", "pos"])
# 停止からの時間を30秒ごとにまとめる
cv["tb"] = (cv.t_min * 2).round() / 2
fig, ax = plt.subplots(1, 2, figsize=(12, 4.3), sharey=True)
for a, months, ttl in [(ax[0], ("2025-08",), "8月（8/18・8/22）"), (ax[1], ("2025-09",), "9月（9/06〜9/27）")]:
    c = cv[cv.date.str[:7].isin(months)]
    for pos_set, col, lab in [([1, 2], "tab:blue", "A前（P1, P2）"), ([7, 8], "tab:red", "B前（P7, P8）"), ([3, 4, 5, 6], "tab:gray", "後側（P3〜P6）")]:
        # 位置の群ごとに、残存率の中央値と四分位の範囲（25〜75%）を描く（停止から10分まで）
        cc = c[c.pos.isin(pos_set)].groupby("tb").frac
        m = cc.median(); lo = cc.quantile(0.25); hi = cc.quantile(0.75)
        m = m[m.index <= 10]; lo = lo[m.index]; hi = hi[m.index]
        a.plot(m.index, m.values, color=col, lw=1.8, label=lab)
        a.fill_between(m.index, lo.values, hi.values, color=col, alpha=0.12)
    a.axhline(0, color="k", lw=0.8); a.set_xlabel("噴霧停止からの時間 [分]"); a.set_title(ttl, fontsize=10)
    a.set_xlim(0, 10); a.legend(fontsize=8)
ax[0].set_ylabel("熱流束の超過分の残存率\n（停止直前 = 1、噴霧前 = 0）")
fig.tight_layout(); fig.savefig(FIG / "G_persistence.png", dpi=150); plt.close(fig)
print("F, G done")
