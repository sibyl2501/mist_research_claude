"""卒論（第1〜4章）の図と表を作る

実行（リポジトリの直下で）:
    .venv/bin/python thesis/scripts/make_figs.py

- 図は thesis/figs/*.png、表は thesis/tables/*.md に書き出す（本文は {{< include >}} で読み込む）。
- 数値はすべて results/csv/ の CSV と analysis/data/events_notes.csv から計算する。生データは使わない。
- 湿り空気の式（飽和水蒸気圧・湿球温度）は analysis/code/psychrometrics.py と同じ関数を使う。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.lines import Line2D

REPO = Path(__file__).resolve().parents[2]  # リポジトリの直下（このファイルは thesis/scripts/ にある）
sys.path.insert(0, str(REPO / "analysis" / "code"))  # 解析の共通の部品を読めるようにする
from data_loading import HEAT_FLUX_SENSITIVITY as S  # noqa: E402  熱流束センサーの感度定数
from psychrometrics import saturation_vapor_pressure_kpa as psat_kpa  # noqa: E402
from psychrometrics import wet_bulb_temperature as wet_bulb  # noqa: E402
from settings import POSITION_LABELS as POS  # noqa: E402  位置 P1〜P8 の名前

OUT = REPO / "results" / "csv"
FIGS = REPO / "thesis" / "figs"
TABLES = REPO / "thesis" / "tables"
FIGS.mkdir(exist_ok=True)
TABLES.mkdir(exist_ok=True)

plt.rcParams.update({
    # Mac では Hiragino Sans、Linux では IPAGothic などを使う（無いものは飛ばされる）
    "font.family": ["Hiragino Sans", "IPAGothic", "IPAexGothic", "Noto Sans CJK JP", "WenQuanYi Zen Hei"],
    "font.size": 10, "axes.grid": True, "grid.alpha": 0.3, "savefig.dpi": 150,
})
import logging
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)

DATES = ["2025-08-01", "2025-08-18", "2025-08-22", "2025-09-06", "2025-09-19", "2025-09-22", "2025-09-27"]
DCOL = dict(zip(DATES, plt.cm.tab10.colors))
DLAB = {d: f"{int(d[5:7])}/{int(d[8:10])}" for d in DATES}

# 物性値（Monteith & Unsworth 2013 などの標準的な値）
P_ATM = 101.325      # kPa
CP = 1.006           # kJ/(kg K) 乾き空気の定圧比熱
LV = 2450.0          # kJ/kg 水の蒸発潜熱（約20 ℃）
GAMMA = CP * P_ATM / (0.622 * LV)   # kPa/K 乾湿計定数

f = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"])
ev = f.drop_duplicates(["date", "run"]).sort_values(["date", "t_on"]).reset_index(drop=True)


def save(fig, name):
    fig.savefig(FIGS / name, bbox_inches="tight")
    plt.close(fig)
    print("fig:", name)


def _width(s):
    """表示幅（全角は2）。数式は4とみなす"""
    import re
    import unicodedata
    s = re.sub(r"\$[^$]*\$", "xxxx", str(s))
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s.strip())


def write_table(name, df, align=None):
    """pipe table を書く。区切り行の「-」の数を列の中身の幅に比例させ、列幅の配分を決める"""
    cols = list(df.columns)
    align = align or ["---"] * len(cols)
    seps = []
    for c, a in zip(cols, align):
        w = max([_width(c)] + [_width(v) for v in df[c]])
        k = max(4, round(min(w, 40) / 2))
        d = "-" * k
        if a.startswith(":"):
            d = ":" + d[1:]
        if a.endswith(":"):
            d = d[:-1] + ":"
        seps.append(d)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(seps) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(str(v) for v in r.values) + " |")
    (TABLES / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("table:", name)


def dpdT(T):
    """飽和水蒸気圧の温度微分 [kPa/K]（Magnus 式を微分）"""
    return psat_kpa(T) * 17.625 * 243.04 / (T + 243.04) ** 2


def x_from(T, rh):
    """絶対湿度 [g/kg(DA)]"""
    pv = rh / 100 * psat_kpa(T)
    return 622 * pv / (P_ATM - pv)


def fmt_range(a, b, nd=1):
    a, b = round(a, nd), round(b, nd)
    s = f"{{:.{nd}f}}"
    return s.format(a) if a == b else f"{s.format(a)}〜{s.format(b)}"


# =====================================================================
# 第1章
# =====================================================================
def fig_concept():
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for ax, wet in zip(axes, [False, True]):
        ax.set_xlim(0, 10); ax.set_ylim(0, 6); ax.axis("off")
        ax.add_patch(mpatches.Rectangle((0.3, 0.5), 2.2, 5, color="#f4b183"))
        ax.text(1.4, 3.0, "体\n（容器）\n約37 ℃", ha="center", va="center", fontsize=10)
        ax.add_patch(mpatches.Rectangle((2.5, 0.5), 0.5, 5, color="#9dc3e6" if wet else "#d9d9d9"))
        ax.text(2.75, 5.75, "服", ha="center", fontsize=10)
        ax.annotate("", xy=(6.2, 3.0), xytext=(3.1, 3.0),
                    arrowprops=dict(arrowstyle="-|>", lw=3 if wet else 1.5, color="tab:red"))
        ax.text(4.6, 3.35, "熱流束 q", ha="center", color="tab:red")
        if wet:
            rng = np.random.default_rng(1)
            ax.plot(rng.uniform(6.6, 9.6, 30), rng.uniform(3.6, 5.0, 30), "o", ms=2.5, color="tab:blue")
            ax.text(8.1, 5.3, "ミスト＋送風", ha="center", color="tab:blue")
            ax.text(5.3, 1.3, "濡れた服の表面は\n湿球温度 $T_{wb}$ へ近づく", fontsize=9)
            ax.set_title("ミストで濡れた服：$q = h\\,(T_s - T_{wb})$ ？", fontsize=11)
        else:
            ax.text(7.6, 4.3, "外気 $T_a$", ha="center")
            ax.text(5.3, 1.3, "乾いた服では\n気温との差で熱が逃げる", fontsize=9)
            ax.set_title("乾いた服：$q = h\\,(T_s - T_a)$", fontsize=11)
        ax.text(2.75, 0.15, "$T_s$：服の内側", ha="center", fontsize=9)
    fig.suptitle("問い：$Q = h\\,(T_1 - T_2)$ の $T_2$ に何を使えばよいか", y=1.02)
    save(fig, "fig1_concept.png")


# =====================================================================
# 第2章
# =====================================================================
def fig_layers():
    layers = [("温水\n（37 ℃ 近傍）", 1.6, "#bdd7ee"), ("容器壁", 0.5, "#a6a6a6"), ("シリコン布", 0.7, "#ffe699"),
              ("熱流束・\n温度センサー\n(M55A)", 0.35, "#c00000"),
              ("作業服素材\n（綿／ポリエステル）", 1.1, "#c5e0b4"), ("外気\n（ミスト・送風）", 2.0, "#ffffff")]
    fig, ax = plt.subplots(figsize=(9, 3.3))
    x = 0
    for k, (name, w, c) in enumerate(layers):
        ax.add_patch(mpatches.Rectangle((x, 0), w, 3, facecolor=c, edgecolor="k", lw=0.8))
        yl = -0.2 if k % 2 == 0 else -1.15   # 隣どうしの文字が重ならないよう上下にずらす
        ax.plot([x + w / 2, x + w / 2], [0, yl + 0.05], color="0.5", lw=0.6)
        ax.text(x + w / 2, yl, name, ha="center", va="top", fontsize=8.5)
        x += w
    xs = 1.6 + 0.5 + 0.7 + 0.175
    # GL820 CH1〜8 は容器の内側の、温水に接する部分（2026-12-06 確認。データとの照合は卒論 4-7節(4)）
    ax.annotate("$T_{in}$（GL820 CH1〜8：温水に接する部分）", xy=(1.6, 3.0), xytext=(0.0, 3.6), fontsize=9,
                arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.annotate("$T_s$, $q$（GL840）", xy=(xs, 3.0), xytext=(xs - 0.4, 3.9), fontsize=9,
                arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.annotate("", xy=(x - 0.3, 1.5), xytext=(0.4, 1.5), arrowprops=dict(arrowstyle="-|>", lw=2, color="tab:red"))
    ax.text(x - 0.35, 1.7, "熱の流れ", color="tab:red", ha="right", fontsize=9)
    ax.annotate("", xy=(1.6, 0.4), xytext=(xs, 0.4), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text((1.6 + xs) / 2, 0.55, "$R_{in}$, $C$", ha="center", fontsize=9)
    ax.annotate("", xy=(xs, 0.4), xytext=(x - 1.0, 0.4), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text((xs + x - 1.0) / 2, 0.55, "$R_{out}$（$=1/h$）", ha="center", fontsize=9)
    ax.set_xlim(-0.1, x + 0.1); ax.set_ylim(-2.3, 4.3); ax.axis("off")
    ax.set_title("容器から外気までの層構成（模式図、厚さは実寸ではない）", fontsize=10)
    save(fig, "fig2_layers.png")


def _resistor(ax, x0, x1, y, label, sub=None):
    n = 6
    xs = np.linspace(x0 + 0.15 * (x1 - x0), x1 - 0.15 * (x1 - x0), 2 * n + 1)
    ys = y + np.r_[0, np.tile([0.12, -0.12], n)][: len(xs)]
    ys[-1] = y
    ax.plot([x0, xs[0]], [y, y], "k", lw=1.2); ax.plot(xs, ys, "k", lw=1.2); ax.plot([xs[-1], x1], [y, y], "k", lw=1.2)
    ax.text((x0 + x1) / 2, y + 0.25, label, ha="center", fontsize=10)
    if sub:
        ax.text((x0 + x1) / 2, y - 0.38, sub, ha="center", fontsize=8, color="0.3")


def fig_circuit():
    fig, axes = plt.subplots(2, 1, figsize=(9, 4.4))
    for ax, wet in zip(axes, [False, True]):
        ax.set_xlim(-0.6, 10.6); ax.set_ylim(-1.2, 1.0); ax.axis("off"); ax.grid(False)
        nodes = [0, 3, 5.6, 10] if wet else [0, 3, 6.3, 10]
        _resistor(ax, nodes[0], nodes[1], 0, "$R_{in}$", "容器壁＋シリコン布")
        if wet:
            _resistor(ax, nodes[1], nodes[2], 0, "$R_{cl}$", "服（伝導）")
            _resistor(ax, nodes[2], nodes[3], 0, "$1/h_{wet}$", "濡れた表面→空気（顕熱＋蒸発）")
            names = ["$T_{in}$", "$T_s$", "$T_w$", "$T_{wb}$"]
        else:
            _resistor(ax, nodes[1], nodes[2], 0, "$R_{cl}$", "服（伝導）")
            _resistor(ax, nodes[2], nodes[3], 0, "$1/(h_c+h_r)$", "乾いた表面→空気（対流＋放射）")
            names = ["$T_{in}$", "$T_s$", "表面", "$T_a$"]
        for xn, nm in zip(nodes, names):
            ax.plot(xn, 0, "ko", ms=5); ax.text(xn, 0.42, nm, ha="center", fontsize=10)
        # センサー位置の熱容量
        ax.plot([nodes[1], nodes[1]], [0, -0.55], "k", lw=1)
        ax.plot([nodes[1] - 0.25, nodes[1] + 0.25], [-0.55, -0.55], "k", lw=2)
        ax.plot([nodes[1] - 0.25, nodes[1] + 0.25], [-0.68, -0.68], "k", lw=2)
        ax.text(nodes[1] + 0.35, -0.72, "$C$", fontsize=10)
        ax.annotate("", xy=(nodes[1] + 0.75, 0.62), xytext=(nodes[1] + 0.1, 0.62),
                    arrowprops=dict(arrowstyle="-|>", color="tab:red", lw=1.5))
        ax.text(nodes[1] + 0.85, 0.62, "$q$（測定）", color="tab:red", fontsize=9, va="center")
        ax.set_title("(b) ミストで濡れた場合（本研究の式）" if wet else "(a) 乾いた場合", loc="left", fontsize=10)
    fig.tight_layout()
    save(fig, "fig2_circuit.png")


def fig_psat():
    T = np.linspace(0, 45, 200)
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
    ax[0].plot(T, psat_kpa(T), "k")
    for T0 in (20, 30):
        s = dpdT(T0)
        tt = np.linspace(T0 - 7, T0 + 7, 10)
        ax[0].plot(tt, psat_kpa(T0) + s * (tt - T0), "--", color="tab:red", lw=1)
        ax[0].plot(T0, psat_kpa(T0), "o", color="tab:red")
        ax[0].text(T0 - 1, psat_kpa(T0) + 0.8, f"傾き {s:.2f} kPa/K", fontsize=8.5, color="tab:red", ha="right")
    ax[0].axvspan(ev.Twb.min(), ev.Twb.max(), color="tab:blue", alpha=0.12, label="実験日の湿球温度の範囲")
    ax[0].set_xlabel("温度 [℃]"); ax[0].set_ylabel("飽和水蒸気圧 $p_{sat}$ [kPa]")
    ax[0].set_title("(a) 飽和水蒸気圧（Magnus 式）"); ax[0].legend(fontsize=8.5, loc="upper left")
    ax[1].plot(T, dpdT(T) / GAMMA, "k", label="$\\Delta/\\gamma$")
    ax[1].plot(T, 1 + dpdT(T) / GAMMA, "tab:blue", label="$h_{wet}/h_c = 1+\\Delta/\\gamma$")
    ax[1].axvspan(ev.Twb.min(), ev.Twb.max(), color="tab:blue", alpha=0.12)
    ax[1].set_xlabel("濡れた面の温度（≒湿球温度）[℃]"); ax[1].set_ylabel("倍率 [-]")
    ax[1].set_title("(b) 蒸発による熱伝達の倍率"); ax[1].legend(fontsize=8.5)
    fig.tight_layout()
    save(fig, "fig2_psat.png")


def wb_line(Twb, T):
    """熱力学的湿球温度が Twb となる空気の絶対湿度 [g/kg]（断熱飽和の式）"""
    ps = psat_kpa(Twb)
    xs = 0.622 * ps / (P_ATM - ps)
    x = ((2501 - 2.326 * Twb) * xs - 1.006 * (T - Twb)) / (2501 + 1.86 * T - 4.186 * Twb)
    return 1000 * x


def fig_psychro():
    T = np.linspace(10, 40, 200)
    fig, ax = plt.subplots(figsize=(8.5, 5.6))
    for rh in range(10, 101, 10):
        ax.plot(T, x_from(T, rh), color="0.55" if rh < 100 else "k", lw=0.8 if rh < 100 else 1.5)
        Tl = 39.0 if x_from(39.0, rh) < 28.5 else T[np.argmin(np.abs(x_from(T, rh) - 28.5))]
        if rh < 100:
            ax.text(Tl, x_from(Tl, rh), f"{rh}%", fontsize=7.5, color="0.35", va="bottom", ha="right",
                    bbox=dict(fc="w", ec="none", pad=0.3))
    for twb in range(12, 31, 2):
        tt = np.linspace(twb, 40, 50)
        xx = wb_line(twb, tt)
        ok = xx > 0
        ax.plot(tt[ok], xx[ok], color="tab:green", lw=0.7, ls="--")
        ax.text(twb - 0.3, x_from(twb, 100) + 0.3, f"{twb}", color="tab:green", fontsize=7.5, ha="right")
    for d in DATES:
        g = ev[ev.date == d]
        ax.scatter(g.Ta, x_from(g.Ta, g.RH), s=28, color=DCOL[d], edgecolor="k", lw=0.4, label=DLAB[d], zorder=3)
    # ミストによる冷却の向き（説明用）：9/22 の中央の状態から湿球温度一定の線に沿って
    g = ev[ev.date == "2025-09-22"]
    Ta0, rh0 = g.Ta.median(), g.RH.median()
    twb0 = float(wet_bulb(Ta0, rh0))
    tt = np.linspace(Ta0, twb0 + 2.5, 2)
    ax.annotate("", xy=(tt[1], wb_line(twb0, tt[1])), xytext=(tt[0], x_from(Ta0, rh0)),
                arrowprops=dict(arrowstyle="-|>", color="tab:blue", lw=2))
    ax.text(tt[1] + 1.0, wb_line(twb0, tt[1]) - 4.2, "水が蒸発すると\nこの向きに動く\n（湿球温度は一定）", color="tab:blue",
            fontsize=8.5, ha="center")
    ax.set_xlim(10, 40); ax.set_ylim(0, 30)
    ax.set_xlabel("気温 [℃]"); ax.set_ylabel("絶対湿度 [g/kg(DA)]")
    ax.set_title("簡易湿り空気線図と実験日の外気（点＝噴霧1回）")
    h, l = ax.get_legend_handles_labels()
    h += [Line2D([], [], color="0.55", lw=0.8), Line2D([], [], color="tab:green", ls="--", lw=0.7)]
    l += ["相対湿度一定", "湿球温度一定（数字は℃）"]
    ax.legend(h, l, fontsize=8, loc="upper left", ncol=2)
    save(fig, "fig2_psychro.png")


def fig_response():
    c = pd.read_csv(OUT / "timeseries_coef.csv")
    p = c[c.model == "PHYS"].copy()
    p["tau"] = p.b2 * 60 / p.b1  # R C [s]
    taus = [p.tau.min(), p.tau.max()]
    t = np.linspace(0, 600, 601)
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    for tau, ls in zip(taus, ["-", "--"]):
        ax[0].plot(t, 1 - np.exp(-t / tau), "k", ls=ls, label=f"$\\tau$ = {tau:.0f} 秒")
        ax[0].plot(tau, 1 - np.exp(-1), "o", color="tab:red")
    ax[0].axhline(1 - np.exp(-1), color="tab:red", lw=0.8, ls=":")
    ax[0].text(420, 1 - np.exp(-1) - 0.08, "63%", color="tab:red", fontsize=9)
    ax[0].set_xlabel("ステップ変化からの時間 [秒]"); ax[0].set_ylabel("温度変化の割合 [-]")
    ax[0].set_title("(a) 一次遅れ系のステップ応答"); ax[0].legend(fontsize=9)
    # 噴霧の開始と停止に対する応答（説明用の計算。q は外側の式から即座に変わる）
    tau = float(p.tau.median())
    tt = np.linspace(-60, 900, 961)
    on = (tt >= 0) & (tt < 300)
    Ts = np.where(tt < 0, 0, np.where(on, 1 - np.exp(-tt / tau), (1 - np.exp(-300 / tau)) * np.exp(-(tt - 300) / tau)))
    ax[1].plot(tt, Ts, "tab:blue", label="センサー温度の低下（割合）")
    ax[1].step(tt, on.astype(float), "tab:red", where="post", lw=1, label="外側の条件（噴霧の有無）")
    ax[1].axvspan(0, 300, color="tab:blue", alpha=0.08)
    ax[1].set_xlabel("噴霧開始からの時間 [秒]"); ax[1].set_ylabel("割合 [-]")
    ax[1].set_title(f"(b) 5分噴霧に対する温度の遅れ（$\\tau$ = {tau:.0f} 秒）"); ax[1].legend(fontsize=8.5, loc="center right")
    fig.tight_layout()
    save(fig, "fig2_response.png")
    return p


def table_psychro_example():
    g = ev.groupby("date")[["Ta", "RH"]].median().reset_index()
    rows = []
    for _, r in g.iterrows():
        ps = float(psat_kpa(r.Ta)); pv = r.RH / 100 * ps
        twb = float(wet_bulb(r.Ta, r.RH))
        rows.append({"実験日": DLAB[r.date], "気温 $T_a$ [℃]": f"{r.Ta:.1f}", "相対湿度 [%]": f"{r.RH:.1f}",
                     "$p_{sat}(T_a)$ [kPa]": f"{ps:.2f}", "$p_v$ [kPa]": f"{pv:.2f}",
                     "絶対湿度 [g/kg]": f"{x_from(r.Ta, r.RH):.1f}", "湿球温度 $T_{wb}$ [℃]": f"{twb:.1f}",
                     "$T_a - T_{wb}$ [K]": f"{r.Ta - twb:.1f}", "$\\Delta/\\gamma$（$T_{wb}$）": f"{dpdT(twb) / GAMMA:.1f}"})
    write_table("tab2_psychro.md", pd.DataFrame(rows), ["---"] + ["--:"] * 8)


# =====================================================================
# 第3章
# =====================================================================
def fig_layout():
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    ax.set_xlim(0, 12); ax.set_ylim(0, 7); ax.axis("off"); ax.set_aspect("equal")
    # ファン
    ax.add_patch(mpatches.FancyBboxPatch((0.4, 2.9), 1.2, 1.2, boxstyle="round,pad=0.05", fc="#ddebf7", ec="k"))
    ax.text(1.0, 3.5, "ミスト\nファン", ha="center", va="center", fontsize=9)
    ax.annotate("", xy=(4.6, 3.5), xytext=(1.8, 3.5), arrowprops=dict(arrowstyle="-|>", lw=2, color="tab:blue"))
    ax.text(3.2, 3.75, "1.5〜2.5 m", ha="center", fontsize=9, color="tab:blue")
    for name, y0 in [("A", 4.0), ("B", 0.9)]:
        ax.add_patch(mpatches.Rectangle((5.6, y0), 3.0, 2.0, fc="#f8cbad", ec="k"))
        ax.text(7.1, y0 + 1.0, f"容器 {name}", ha="center", va="center", fontsize=11)
        front = [1, 2] if name == "A" else [7, 8]
        back = [3, 4] if name == "A" else [5, 6]
        for k, pnum in enumerate(front):
            yy = y0 + 0.55 + 0.9 * k
            ax.plot(5.6, yy, "s", ms=9, color="tab:red")
            ax.text(5.35, yy, f"P{pnum}", ha="right", va="center", fontsize=9, color="tab:red")
        for k, pnum in enumerate(back):
            yy = y0 + 0.55 + 0.9 * k
            ax.plot(8.6, yy, "s", ms=9, color="0.4")
            ax.text(8.85, yy, f"P{pnum}", ha="left", va="center", fontsize=9, color="0.3")
    ax.text(5.6, 6.5, "前（ファン側）", ha="center", fontsize=9, color="tab:red")
    ax.text(8.6, 6.5, "後", ha="center", fontsize=9, color="0.3")
    ax.text(10.0, 3.5, "上から見た図\n（模式図）\n\n・A・B の上下（左右）の\n　並びは模式的\n・P1/P2 などの「1・2」は\n　左右を区別していない",
            fontsize=8, va="center")
    save(fig, "fig3_layout.png")


def fig_schedule():
    en = pd.read_csv(REPO / "analysis" / "data" / "events_notes.csv", dtype=str)
    fig, ax = plt.subplots(figsize=(10, 3.9))
    for i, d in enumerate(DATES):
        g = en[en.date == d]
        for _, e in g.iterrows():
            t0 = pd.Timestamp(f"2000-01-01 {e.mist_start}"); t1 = pd.Timestamp(f"2000-01-01 {e.mist_end}")
            dur = (t1 - t0).total_seconds() / 60
            if isinstance(e.wide_start, str):
                w0 = pd.Timestamp(f"2000-01-01 {e.wide_start}")
                w1 = pd.Timestamp(f"2000-01-01 {e.wide_end}") if isinstance(e.wide_end, str) else t1 + pd.Timedelta("5min")
                ax.barh(i, (w1 - w0).total_seconds() / 86400, left=matplotlib.dates.date2num(w0), height=0.6,
                        color="0.85", edgecolor="0.6", lw=0.5)
            ax.barh(i, (t1 - t0).total_seconds() / 86400, left=matplotlib.dates.date2num(t0), height=0.6,
                    color="tab:blue" if 5 * round(dur / 5) == 5 else "tab:orange")
            lab = e.distance_m if isinstance(e.distance_m, str) else "?"
            ax.text(matplotlib.dates.date2num(t0 + (t1 - t0) / 2), i + 0.42, lab, ha="center", fontsize=7)
    ax.set_yticks(range(len(DATES)), [DLAB[d] for d in DATES]); ax.invert_yaxis()
    ax.xaxis_date(); ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
    ax.set_xlabel("時刻（実験メモ。8/1 は熱流束から検出）")
    ax.legend(handles=[mpatches.Patch(color="tab:blue", label="5分噴霧"), mpatches.Patch(color="tab:orange", label="10分噴霧"),
                       mpatches.Patch(fc="0.85", ec="0.6", label="解析用の時間帯（メモ、噴霧の前後を含む）")],
              fontsize=8, loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.17))
    ax.set_title("実験日ごとの噴霧スケジュール（棒の上の数字はファンからの距離 [m]、? は記録なし）", fontsize=10)
    save(fig, "fig3_schedule.png")


def fig_weather_and_table():
    g = ev.groupby("date")
    s = pd.DataFrame({"Ta": g.Ta.median(), "Ta_lo": g.Ta.min(), "Ta_hi": g.Ta.max(),
                      "RH": g.RH.median(), "RH_lo": g.RH.min(), "RH_hi": g.RH.max(),
                      "Twb": g.Twb.median(), "Twb_lo": g.Twb.min(), "Twb_hi": g.Twb.max()}).reindex(DATES)
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    x = np.arange(len(DATES))
    for k, (v, lab, col) in enumerate([("Ta", "気温", "tab:red"), ("Twb", "湿球温度", "tab:blue")]):
        ax[0].bar(x + (k - 0.5) * 0.38, s[v], 0.38, color=col, alpha=0.8, label=lab,
                  yerr=[s[v] - s[v + "_lo"], s[v + "_hi"] - s[v]], capsize=2)
    ax[0].set_ylim(10, 38); ax[0].set_ylabel("温度 [℃]"); ax[0].legend(fontsize=8.5, loc="lower left")
    ax[0].set_title("(a) 気温と湿球温度（棒＝中央値、ひげ＝最小〜最大）", fontsize=10)
    ax[1].bar(x, s.RH, 0.5, color="tab:green", alpha=0.8, yerr=[s.RH - s.RH_lo, s.RH_hi - s.RH], capsize=2)
    ax[1].set_ylim(0, 70); ax[1].set_ylabel("相対湿度 [%]")
    ax[1].set_title("(b) 相対湿度", fontsize=10)
    for a in ax:
        a.set_xticks(x, [DLAB[d] for d in DATES])
    fig.tight_layout()
    save(fig, "fig3_weather.png")

    rows = []
    for d in DATES:
        e = ev[ev.date == d]
        dist = e.dist.dropna()
        dist_s = "、".join(f"{v:.1f}" for v in sorted(dist.unique())) if len(dist) else "記録なし"
        if 0 < len(dist) < len(e):
            dist_s += f"（{len(e) - len(dist)}回は記録なし）"
        rows.append({"実験日": DLAB[d], "回数": len(e),
                     "5分／10分": f"{(e.dur_min == 5).sum()}／{(e.dur_min == 10).sum()}",
                     "距離 [m]": dist_s,
                     "時間帯": f"{e.t_on.min():%H:%M}〜{e.t_off.max():%H:%M}",
                     "外気計": e.amb.iloc[0], "ミスト内": e.plume.iloc[0],
                     "気温 [℃]": fmt_range(e.Ta.min(), e.Ta.max()),
                     "相対湿度 [%]": fmt_range(e.RH.min(), e.RH.max(), 0),
                     "湿球温度 [℃]": fmt_range(e.Twb.min(), e.Twb.max())})
    rows.append({"実験日": "計", "回数": len(ev), "5分／10分": f"{(ev.dur_min == 5).sum()}／{(ev.dur_min == 10).sum()}",
                 "距離 [m]": "", "時間帯": "", "外気計": "", "ミスト内": "",
                 "気温 [℃]": fmt_range(ev.Ta.min(), ev.Ta.max()), "相対湿度 [%]": fmt_range(ev.RH.min(), ev.RH.max(), 0),
                 "湿球温度 [℃]": fmt_range(ev.Twb.min(), ev.Twb.max())})
    write_table("tab3_days.md", pd.DataFrame(rows), ["---", "--:", ":-:", "---", ":-:", ":-:", ":-:", "--:", "--:", "--:"])


def table_other_days():
    h = pd.read_csv(OUT / "holdout_0926.csv")
    ind = pd.read_csv(OUT / "indoor_phases.csv")
    rows = [
        {"日付": "7/21", "区分": "屋外（メモなし）", "使い方": "湿球温度の確認だけ（5-4節）",
         "内容": "噴霧2回を熱流束から検出。熱流束がほかの日の約4倍（前側の h ≈ 41〜60 W/(m²K)）で、装置の構成が違っていた可能性があるため、熱流束の解析には入れない［要確認：実験条件］"},
        {"日付": "8/1", "区分": "屋外（メモなし）", "使い方": "1回を主解析に加える",
         "内容": "熱流束から検出した5分の噴霧1回（14:15〜14:20）を使う。記録の開始時にすでに噴霧中だった区間と、20分以上続いた連続噴霧の区間は使わない"},
        {"日付": "9/26", "区分": "屋外（メモなし）", "使い方": "検証日（第9章）",
         "内容": f"噴霧区間{h.groupby(['on', 'off']).ngroups}つを熱流束から検出。外気 {fmt_range(h.Ta.min(), h.Ta.max())} ℃、"
                    f"{fmt_range(h.RH.min(), h.RH.max(), 0)}%、湿球温度 {fmt_range(h.Twb.min(), h.Twb.max())} ℃［要確認：実験条件］"},
    ]
    for d, lab in [("2025-10-24", "10/24"), ("2025-10-28", "10/28")]:
        e = ind[ind.date == d]
        ph = e.drop_duplicates("phase")
        span = f"{ph.start.min()}〜{ph.end.max()}"
        rows.append({"日付": lab, "区分": "室内（ミストなし）", "使い方": "基準測定（第8章）",
                     "内容": f"{span}、{len(ph)}段。センサー温度 {fmt_range(e['T'].min(), e['T'].max())} ℃、"
                                f"熱流束 {fmt_range(e.q.min(), e.q.max(), 0)} W/m²"})
    write_table("tab3_other.md", pd.DataFrame(rows))


# 熱流束センサーのラベルの番号（写真の順に入力した data_loading.HEAT_FLUX_SENSITIVITY と同じ並び。04_device_and_sensor_checks.py で確認）
SENSOR_IDS = ["6410-557", "6410-561", "6410-931", "6410-558", "5802-545", "5802-544", "5802-546", "6410-559"]


def table_positions():
    rows = []
    for j in range(1, 9):
        lab = POS[j - 1]
        rows.append({"位置": f"P{j}", "ラベル": lab, "容器": lab[0], "前後": "前（ファン側）" if "前" in lab else "後",
                     "GL840": f"第{j}組", "GL820（$T_{{in}}$）": f"CH{j}", "センサー": SENSOR_IDS[j - 1],
                     "感度定数 [µV/(W/m²)]": f"{S[j - 1] * 1000:.2f}"})
    write_table("tab3_positions.md", pd.DataFrame(rows), [":-:", ":-:", ":-:", ":-:", ":-:", ":-:", ":-:", "--:"])


def fig_photo_placeholders():
    for name, lab in [("photo_setup", "［写真：装置全体］"), ("photo_fan", "［写真：ミストファン］"), ("photo_thermal", "［写真：熱画像］")]:
        fig, ax = plt.subplots(figsize=(3.2, 2.4))
        ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        for sp in ax.spines.values():
            sp.set_linestyle("--"); sp.set_color("0.5")
        ax.text(0.5, 0.55, lab, ha="center", va="center", fontsize=11)
        ax.text(0.5, 0.35, "（差し替え予定）", ha="center", va="center", fontsize=9, color="0.4")
        save(fig, f"fig3_{name}.png")


# =====================================================================
# 第4章
# =====================================================================
def table_timing():
    t = pd.read_csv(OUT / "timing_check.csv")
    rows = []
    for d in DATES:
        g = t[t.date == d]
        if g.empty:  # メモが無い日（8/1）は照合しない
            continue
        lag = float(np.median(np.r_[g.lag_on_s, g.lag_off_s]))
        rows.append({"実験日": DLAB[d], "回数": len(g),
                     "開始のずれ 中央値 [秒]": f"{g.lag_on_s.median():+.1f}",
                     "停止のずれ 中央値 [秒]": f"{g.lag_off_s.median():+.1f}",
                     "開始のずれ 範囲 [秒]": f"{g.lag_on_s.min():+.0f}〜{g.lag_on_s.max():+.0f}",
                     "採用した補正 [秒]": f"{lag:+.1f}"})
    write_table("tab4_timing.md", pd.DataFrame(rows), [":-:", "--:", "--:", "--:", ":-:", "--:"])


def fig_windows():
    w = pd.read_csv(OUT / "timeseries_windows.csv", parse_dates=["time"])
    date, run, pos = "2025-09-19", 4, 8
    s = w[(w.date == date) & (w.run == run) & (w.pos == pos)]
    e = ev[(ev.date == date) & (ev.run == run)].iloc[0]
    def t(x):
        return (x - e.t_on).dt.total_seconds() / 60 if isinstance(x, pd.Series) else (x - e.t_on).total_seconds() / 60
    fig, ax = plt.subplots(2, 1, figsize=(9, 5.4), sharex=True)
    ax[0].plot(t(s.time), s.q, color="tab:gray", lw=1.2, label=f"熱流束 q（P{pos} {POS[pos - 1]}、10秒中央値）")
    ax[1].plot(t(s.time), s["T"], color="tab:gray", lw=1.2, label="センサー温度 $T_s$")
    q0, T0 = s.q0.iloc[0], s.T0.iloc[0]
    ax[0].hlines(q0, -3, t(s.time.max()), color="k", ls=":", lw=1); ax[0].text(-2.95, q0 + 8, "$q_0$", fontsize=9)
    ax[1].hlines(T0, -3, t(s.time.max()), color="k", ls=":", lw=1); ax[1].text(-2.95, T0 + 0.15, "$T_{s0}$", fontsize=9)
    dur = e.dur_min
    spans = [(-3, -31 / 60, "#ffe699", "基準区間\n（開始180〜31秒前）"),
             (0, dur, "#bdd7ee", "噴霧区間"),
             (2, dur, "#9dc3e6", None),
             (dur, dur + 10, "#e2f0d9", "回復区間（停止後10分、\n次の噴霧の60秒前まで）")]
    for a in ax:
        for x0, x1, c, _ in spans:
            a.axvspan(x0, x1, color=c, alpha=0.6, lw=0)
    for x0, x1, c, lab in spans:
        if lab:
            ax[0].text((x0 + x1) / 2, 245, lab, ha="center", va="top", fontsize=8)
    ax[0].annotate("h の解析に使う区間\n（開始2分後〜停止）", xy=(6, 160), xytext=(6, 60), ha="center", fontsize=8,
                   arrowprops=dict(arrowstyle="->", lw=0.8))
    ax[0].set_ylim(-10, 250); ax[0].set_ylabel("熱流束 [W/m²]"); ax[0].legend(fontsize=8, loc="center right")
    ax[1].set_ylabel("温度 [℃]"); ax[1].set_xlabel("噴霧開始からの時間 [分]"); ax[1].legend(fontsize=8, loc="lower right")
    ax[0].set_title(f"区間の定義（{DLAB[date]} 第{run}回、{dur:.0f}分噴霧）", fontsize=10)
    ax[1].set_xlim(-3.2, dur + 10.2)
    fig.tight_layout()
    save(fig, "fig4_windows.png")


def fig_ambient():
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
    for d in DATES:
        g = ev[ev.date == d]
        if g.plume.isna().all():  # ミスト内の計が無い日（8/1）
            continue
        ax[0].scatter(g.RH, g.plume_rh_max, color=DCOL[d], s=30, edgecolor="k", lw=0.4, label=f"{DLAB[d]}（外気 {g.amb.iloc[0]}／ミスト内 {g.plume.iloc[0]}）")
        ax[1].scatter(g.Ta, g.plume_air_min, color=DCOL[d], s=30, edgecolor="k", lw=0.4)
    ax[0].plot([0, 100], [0, 100], "k:", lw=0.8); ax[1].plot([20, 40], [20, 40], "k:", lw=0.8)
    ax[0].set_xlim(15, 105); ax[0].set_ylim(15, 105)
    ax[0].set_xlabel("外気計の相対湿度（中央値）[%]"); ax[0].set_ylabel("ミスト内の計の最大湿度 [%]")
    ax[0].set_title("(a) 湿度：ミスト内の計は大きく上がる", fontsize=10); ax[0].legend(fontsize=7, loc="lower right")
    ax[1].set_xlim(18, 37); ax[1].set_ylim(18, 37)
    ax[1].set_xlabel("外気計の気温（中央値）[℃]"); ax[1].set_ylabel("ミスト内の計の最低気温 [℃]")
    ax[1].set_title("(b) 気温：ミスト内の計は下がる", fontsize=10)
    fig.tight_layout()
    save(fig, "fig4_ambient.png")


def fig_cv():
    fig, ax = plt.subplots(figsize=(8, 3.3))
    for i in range(len(DATES)):
        for j, d in enumerate(DATES):
            test = i == j
            ax.add_patch(mpatches.Rectangle((j, len(DATES) - 1 - i), 0.95, 0.8, fc="tab:orange" if test else "#d9d9d9", ec="w"))
            ax.text(j + 0.475, len(DATES) - 1 - i + 0.4, "予測" if test else "学習", ha="center", va="center", fontsize=8)
        ax.text(-0.1, len(DATES) - 1 - i + 0.4, f"{i + 1}回目", ha="right", va="center", fontsize=9)
    for j, d in enumerate(DATES):
        ax.text(j + 0.475, len(DATES), DLAB[d], ha="center", fontsize=9)
    ax.text(len(DATES) + 0.2, len(DATES) / 2, f"1日を丸ごと抜いて\n残り{len(DATES) - 1}日で係数を決め、\n抜いた日を予測する。\n{len(DATES)}回くり返して\n全日の予測誤差を集計する。", fontsize=8.5, va="center")
    ax.set_xlim(-1.0, len(DATES) + 2.6); ax.set_ylim(-0.2, len(DATES) + 0.5); ax.axis("off")
    save(fig, "fig4_cv.png")


# =====================================================================
# 付録
# =====================================================================
def table_events():
    en = pd.read_csv(REPO / "analysis" / "data" / "events_notes.csv", dtype=str)
    rows = []
    for _, e in en.iterrows():
        k = ev[(ev.date == e.date) & (ev.run == int(e.run))].iloc[0]
        wide = f"{e.wide_start}〜{e.wide_end}" if isinstance(e.wide_start, str) and isinstance(e.wide_end, str) else (
            f"{e.wide_start}〜" if isinstance(e.wide_start, str) else "—")
        rows.append({"日付": DLAB[e.date], "回": e.run, "噴霧（メモ）": f"{e.mist_start}〜{e.mist_end}",
                     "2つ目の時間帯（メモ）": wide, "距離 [m]": e.distance_m if isinstance(e.distance_m, str) else "—",
                     "補正後の噴霧区間": f"{k.t_on:%H:%M:%S}〜{k.t_off:%H:%M:%S}",
                     "備考": e.note if isinstance(e.note, str) else ""})
    write_table("tabA_events.md", pd.DataFrame(rows), [":-:", "--:", ":-:", ":-:", "--:", ":-:", "---"])


if __name__ == "__main__":
    fig_concept()
    fig_layers(); fig_circuit(); fig_psat(); fig_psychro(); fig_response(); table_psychro_example()
    fig_layout(); fig_schedule(); fig_weather_and_table(); table_other_days(); table_positions(); fig_photo_placeholders()
    table_timing(); fig_windows(); fig_ambient(); fig_cv()
    table_events()
