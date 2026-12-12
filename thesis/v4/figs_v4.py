"""卒論 v.4 の第1・2章の図を、本文に貼る大きさ（幅 約6インチ）で描き直す。

v.3 までの図は幅9〜10インチで描いて縮めて貼っていたので、図の中の文字が小さく粗く見えた。
v.4 では、貼る大きさとほぼ同じ大きさ・300 dpi で描き、文字を本文に近い大きさにする。
記号は v.4 に合わせる（容器の内面の温度は T_s'）。元の make_figs.py は変更しない。

実行（リポジトリの直下で）:
    .venv/bin/python thesis/v4/figs_v4.py thesis/v4/figs
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "thesis/scripts"))
import make_figs as mf  # noqa: E402  （results/csv の値と、湿り空気の関数を使う）
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patches as mpatches  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "figs"
OUT.mkdir(exist_ok=True)
plt.rcParams.update({"font.size": 9, "savefig.dpi": 300, "axes.titlesize": 9, "axes.labelsize": 9,
                     "legend.fontsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8})
psat_kpa, dpdT, GAMMA, ev, x_from = mf.psat_kpa, mf.dpdT, mf.GAMMA, mf.ev, mf.x_from
TS2 = "$T_\\mathrm{s}'$"   # 容器の内面の温度
DARK = "0.2"


def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    print("fig:", name)


def fig_concept():
    """図1.1 本研究の問い"""
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.7))
    for ax, wet in zip(axes, [False, True]):
        ax.set_xlim(0, 10); ax.set_ylim(0, 6.3); ax.axis("off")
        ax.add_patch(mpatches.Rectangle((0.3, 0.6), 2.2, 4.9, color="#f4b183"))
        ax.text(1.4, 3.05, "体\n（容器）\n約37 ℃", ha="center", va="center", fontsize=8.5)
        ax.add_patch(mpatches.Rectangle((2.5, 0.6), 0.5, 4.9, color="#9dc3e6" if wet else "#d9d9d9"))
        ax.text(2.75, 5.7, "服", ha="center", fontsize=8.5)
        ax.annotate("", xy=(6.2, 3.0), xytext=(3.1, 3.0),
                    arrowprops=dict(arrowstyle="-|>", lw=2.6 if wet else 1.4, color="tab:red"))
        ax.text(4.6, 3.35, "熱流束 $q$", ha="center", color="tab:red", fontsize=8.5)
        if wet:
            rng = np.random.default_rng(1)
            ax.plot(rng.uniform(6.6, 9.6, 30), rng.uniform(3.6, 5.0, 30), "o", ms=2, color="tab:blue")
            ax.text(8.1, 5.35, "ミスト＋送風", ha="center", color="tab:blue", fontsize=8.5)
            ax.text(3.6, 1.2, "濡れた服の表面は\n湿球温度 $T_\\mathrm{wb}$ へ近づく", fontsize=8)
            ax.set_title("ミストで濡れた服：$q = h\\,(T_\\mathrm{s} - T_\\mathrm{wb})$ ？", fontsize=9)
        else:
            ax.text(7.6, 4.3, "外気 $T_\\mathrm{a}$", ha="center", fontsize=8.5)
            ax.text(3.6, 1.2, "乾いた服では\n気温との差で熱が逃げる", fontsize=8)
            ax.set_title("乾いた服：$q = h_\\mathrm{d}\\,(T_\\mathrm{s} - T_\\mathrm{a})$", fontsize=9)
        ax.text(2.75, 0.12, "$T_\\mathrm{s}$：服の内側", ha="center", fontsize=8)
    fig.suptitle("問い：濡れた服では、$T_\\mathrm{s}$ との差をとる相手の温度に何を使えばよいか", y=1.07, fontsize=9)
    save(fig, "fig1_concept.png")


def fig_layers():
    """図2.1 層構成"""
    layers = [("温水\n（37 ℃ 近傍）", 1.5, "#bdd7ee"), ("容器壁", 0.55, "#a6a6a6"),
              ("シリコン布\n（皮膚を模擬）", 0.75, "#ffe699"),
              ("熱流束・温度\nセンサー\n(M55A)", 0.4, "#c00000"),
              ("作業服素材\n（綿／ポリエステル）", 1.1, "#c5e0b4"), ("外気\n（ミスト・送風）", 1.9, "#ffffff")]
    fig, ax = plt.subplots(figsize=(6.4, 2.9))
    x = 0
    edges = []
    for k, (name, w, c) in enumerate(layers):
        ax.add_patch(mpatches.Rectangle((x, 0), w, 3, facecolor=c, edgecolor="k", lw=0.7))
        yl = -0.2 if k % 2 == 0 else -1.25
        ax.plot([x + w / 2, x + w / 2], [0, yl + 0.05], color="0.5", lw=0.5)
        ax.text(x + w / 2, yl, name, ha="center", va="top", fontsize=7.8)
        edges.append(x)
        x += w
    x_in = layers[0][1]                                     # 容器の内面（温水と容器壁の境）
    xs = x_in + layers[1][1] + layers[2][1] + layers[3][1] / 2   # センサー面
    ax.annotate(f"{TS2}（GL820 CH1〜8：容器の内面）", xy=(x_in, 3.0), xytext=(-0.1, 3.75), fontsize=8,
                arrowprops=dict(arrowstyle="->", lw=0.7))
    ax.annotate("$T_\\mathrm{s}$, $q$（GL840：センサー面）", xy=(xs, 3.0), xytext=(xs - 0.2, 4.45), fontsize=8,
                arrowprops=dict(arrowstyle="->", lw=0.7))
    ax.annotate("", xy=(x - 0.25, 1.5), xytext=(0.35, 1.5), arrowprops=dict(arrowstyle="-|>", lw=1.8, color="tab:red"))
    ax.text(x - 0.3, 1.7, "熱の流れ", color="tab:red", ha="right", fontsize=8)
    ax.annotate("", xy=(x_in, 0.45), xytext=(xs, 0.45), arrowprops=dict(arrowstyle="<->", lw=0.7))
    ax.text((x_in + xs) / 2, 0.6, "$R_\\mathrm{in}$, $C$", ha="center", fontsize=8.5)
    ax.annotate("", xy=(xs, 0.45), xytext=(x - 0.9, 0.45), arrowprops=dict(arrowstyle="<->", lw=0.7))
    ax.text((xs + x - 0.9) / 2, 0.6, "外側の熱抵抗 $1/h$", ha="center", fontsize=8.5)
    ax.set_xlim(-0.15, x + 0.1); ax.set_ylim(-2.45, 4.9); ax.axis("off")
    save(fig, "fig2_layers.png")


def _resistor(ax, x0, x1, y, label, sub=None):
    n = 6
    xx = np.linspace(x0 + 0.15 * (x1 - x0), x1 - 0.15 * (x1 - x0), 2 * n + 1)
    yy = y + np.r_[0, np.tile([0.12, -0.12], n)][: len(xx)]
    yy[-1] = y
    ax.plot([x0, xx[0]], [y, y], "k", lw=1.0); ax.plot(xx, yy, "k", lw=1.0); ax.plot([xx[-1], x1], [y, y], "k", lw=1.0)
    ax.text((x0 + x1) / 2, y + 0.24, label, ha="center", fontsize=9)
    if sub:
        ax.text((x0 + x1) / 2, y - 0.42, sub, ha="center", fontsize=7.8, color=DARK)


def fig_circuit():
    """図2.2 熱抵抗の直列回路"""
    fig, axes = plt.subplots(2, 1, figsize=(6.4, 3.4))
    for ax, wet in zip(axes, [False, True]):
        ax.set_xlim(-0.7, 10.7); ax.set_ylim(-1.15, 1.05); ax.axis("off")
        nodes = [0, 3, 5.6, 10] if wet else [0, 3, 6.3, 10]
        _resistor(ax, nodes[0], nodes[1], 0, "$R_\\mathrm{in}$", "容器壁＋シリコン布")
        _resistor(ax, nodes[1], nodes[2], 0, "$R_\\mathrm{cl}$", "服（伝導）")
        if wet:
            _resistor(ax, nodes[2], nodes[3], 0, "$1/\\{h_\\mathrm{c}(1+\\varepsilon)\\}$", "濡れた表面→空気（顕熱＋蒸発）")
            names = [TS2, "$T_\\mathrm{s}$", "濡れた表面 $T_\\mathrm{w}$", "$T_\\mathrm{wb}$"]
        else:
            _resistor(ax, nodes[2], nodes[3], 0, "$1/h_\\mathrm{c}$", "乾いた表面→空気（対流）")
            names = [TS2, "$T_\\mathrm{s}$", "表面", "$T_\\mathrm{a}$"]
        for xn, nm in zip(nodes, names):
            ax.plot(xn, 0, "ko", ms=4); ax.text(xn, 0.4, nm, ha="center", fontsize=9)
        ax.plot([nodes[1], nodes[1]], [0, -0.55], "k", lw=0.9)
        ax.plot([nodes[1] - 0.25, nodes[1] + 0.25], [-0.55, -0.55], "k", lw=1.8)
        ax.plot([nodes[1] - 0.25, nodes[1] + 0.25], [-0.68, -0.68], "k", lw=1.8)
        ax.text(nodes[1] + 0.35, -0.75, "$C$", fontsize=9)
        ax.annotate("", xy=(nodes[1] + 0.75, 0.66), xytext=(nodes[1] + 0.1, 0.66),
                    arrowprops=dict(arrowstyle="-|>", color="tab:red", lw=1.3))
        ax.text(nodes[1] + 0.85, 0.66, "$q$（測定）", color="tab:red", fontsize=8.5, va="center")
        ax.set_title("(b) ミストで濡れた場合（湿球温度の式）" if wet else "(a) 乾いた場合（気温の式）", loc="left", fontsize=9)
    fig.tight_layout(h_pad=0.4)
    save(fig, "fig2_circuit.png")


def fig_psychro():
    """図2.3 簡易湿り空気線図"""
    T = np.linspace(10, 40, 200)
    fig, ax = plt.subplots(figsize=(6.0, 3.9))
    for rh in range(10, 101, 10):
        ax.plot(T, x_from(T, rh), color="0.6" if rh < 100 else "k", lw=0.6 if rh < 100 else 1.2)
        Tl = 39.0 if x_from(39.0, rh) < 28.5 else T[np.argmin(np.abs(x_from(T, rh) - 28.5))]
        if rh < 100:
            ax.text(Tl, x_from(Tl, rh), f"{rh}%", fontsize=6.8, color="0.3", va="bottom", ha="right",
                    bbox=dict(fc="w", ec="none", pad=0.2))
    for twb in range(12, 31, 2):
        tt = np.linspace(twb, 40, 50)
        xx = mf.wb_line(twb, tt)
        ok = xx > 0
        ax.plot(tt[ok], xx[ok], color="tab:green", lw=0.6, ls="--")
        ax.text(twb - 0.3, x_from(twb, 100) + 0.3, f"{twb}", color="tab:green", fontsize=6.8, ha="right")
    for d in mf.DATES:
        g = ev[ev.date == d]
        ax.scatter(g.Ta, x_from(g.Ta, g.RH), s=16, color=mf.DCOL[d], edgecolor="k", lw=0.3, label=mf.DLAB[d], zorder=3)
    g = ev[ev.date == "2025-09-22"]
    Ta0, rh0 = g.Ta.median(), g.RH.median()
    twb0 = float(mf.wet_bulb(Ta0, rh0))
    tt = np.linspace(Ta0, twb0 + 2.5, 2)
    ax.annotate("", xy=(tt[1], mf.wb_line(twb0, tt[1])), xytext=(tt[0], x_from(Ta0, rh0)),
                arrowprops=dict(arrowstyle="-|>", color="tab:blue", lw=1.6))
    ax.text(tt[1] + 2.2, mf.wb_line(twb0, tt[1]) - 7.4, "水が蒸発すると\nこの向きに動く\n（湿球温度は一定）",
            color="tab:blue", fontsize=7.5, ha="center", bbox=dict(fc="w", ec="none", alpha=0.85, pad=0.5))
    ax.set_xlim(10, 40); ax.set_ylim(0, 30)
    ax.set_xlabel("気温 [℃]"); ax.set_ylabel("絶対湿度 [g/kg(DA)]")
    h, lab = ax.get_legend_handles_labels()
    h += [Line2D([], [], color="0.6", lw=0.6), Line2D([], [], color="tab:green", ls="--", lw=0.6)]
    lab += ["相対湿度一定", "湿球温度一定（数字は℃）"]
    ax.legend(h, lab, fontsize=7, loc="upper left", ncol=2, framealpha=0.9)
    ax.grid(alpha=0.25)
    save(fig, "fig2_psychro.png")


def fig_wetsurface():
    """図2.4 濡れた面の熱収支（新しく作る説明図）"""
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.75))
    for ax, inner in zip(axes, [False, True]):
        ax.set_xlim(0, 10); ax.set_ylim(0, 6.2); ax.axis("off")
        # 濡れた面（服の外側）
        ax.add_patch(mpatches.Rectangle((2.6, 0.5), 0.45, 4.8, color="#9dc3e6"))
        ax.text(2.82, 5.5, "濡れた面 $T_\\mathrm{w}$", ha="center", fontsize=8)
        ax.text(7.6, 5.5, "空気 $T_\\mathrm{a}$, $x_\\mathrm{a}$", ha="center", fontsize=8)
        if inner:
            ax.add_patch(mpatches.Rectangle((0.4, 0.5), 2.2, 4.8, color="#c5e0b4"))
            ax.text(1.5, 2.9, "服\n$R_\\mathrm{cl}$", ha="center", va="center", fontsize=8)
            ax.text(0.4, 0.15, "センサー面 $T_\\mathrm{s}$", fontsize=7.5)
            ax.annotate("", xy=(2.55, 3.9), xytext=(0.6, 3.9), arrowprops=dict(arrowstyle="-|>", color="tab:red", lw=1.6))
            ax.text(1.5, 4.15, "$q$", ha="center", color="tab:red", fontsize=8.5)
            # 顕熱と潜熱がどちらも外へ
            ax.annotate("", xy=(5.9, 3.6), xytext=(3.15, 3.6), arrowprops=dict(arrowstyle="-|>", color="tab:orange", lw=1.4))
            ax.text(4.55, 3.8, "顕熱", ha="center", color="tab:orange", fontsize=7.8)
            ax.annotate("", xy=(5.9, 2.2), xytext=(3.15, 2.2), arrowprops=dict(arrowstyle="-|>", color="tab:blue", lw=1.4))
            ax.text(4.55, 2.4, "蒸発（潜熱）", ha="center", color="tab:blue", fontsize=7.8)
            ax.text(5.0, 1.05, "まとめると\n$q = h_\\mathrm{c}(1+\\varepsilon)(T_\\mathrm{w}-T_\\mathrm{wb})$",
                    fontsize=8, ha="left", va="center",
                    bbox=dict(fc="#f2f2f2", ec="0.6", lw=0.5, boxstyle="round,pad=0.3"))
            ax.set_title("(b) 内側から熱が来る場合（服の外側が濡れている）", loc="left", fontsize=8.5)
        else:
            ax.annotate("", xy=(3.1, 3.6), xytext=(5.9, 3.6), arrowprops=dict(arrowstyle="-|>", color="tab:orange", lw=1.4))
            ax.text(4.75, 3.8, "顕熱（空気から）", ha="center", color="tab:orange", fontsize=7.8)
            ax.annotate("", xy=(5.9, 2.2), xytext=(3.15, 2.2), arrowprops=dict(arrowstyle="-|>", color="tab:blue", lw=1.4))
            ax.text(4.55, 2.4, "蒸発（潜熱）", ha="center", color="tab:blue", fontsize=7.8)
            ax.text(5.0, 1.05, "釣り合うと\n$T_\\mathrm{w} = T_\\mathrm{wb}$（湿球温度）", fontsize=8, ha="left", va="center",
                    bbox=dict(fc="#f2f2f2", ec="0.6", lw=0.5, boxstyle="round,pad=0.3"))
            ax.text(0.2, 0.15, "内側からの熱なし（$q = 0$）", fontsize=7.5)
            ax.set_title("(a) 湿球温度計（内側から熱が来ない）", loc="left", fontsize=8.5)
    fig.tight_layout(w_pad=0.6)
    save(fig, "fig2_wetsurface.png")


def fig_psat():
    """図2.5 飽和水蒸気圧と蒸発による倍率"""
    T = np.linspace(0, 45, 200)
    fig, ax = plt.subplots(1, 2, figsize=(6.4, 2.6))
    ax[0].plot(T, psat_kpa(T), "k", lw=1)
    for T0 in (20, 30):
        s = dpdT(T0)
        tt = np.linspace(T0 - 7, T0 + 7, 10)
        ax[0].plot(tt, psat_kpa(T0) + s * (tt - T0), "--", color="tab:red", lw=0.8)
        ax[0].plot(T0, psat_kpa(T0), "o", color="tab:red", ms=3.5)
        ax[0].text(T0 - 1, psat_kpa(T0) + 0.8, f"傾き {s:.2f} kPa/K", fontsize=7, color="tab:red", ha="right")
    ax[0].axvspan(ev.Twb.min(), ev.Twb.max(), color="tab:blue", alpha=0.12, label="実験日の湿球温度")
    ax[0].set_xlabel("温度 [℃]"); ax[0].set_ylabel("飽和水蒸気圧 [kPa]")
    ax[0].set_title("(a) 飽和水蒸気圧"); ax[0].legend(fontsize=7, loc="upper left")
    ax[1].plot(T, 1 + dpdT(T) / GAMMA, "tab:blue", lw=1.2, label="$1+\\varepsilon$（蒸発があるとき）")
    ax[1].axhline(1, color="k", lw=0.8, ls="--", label="蒸発がないとき（顕熱だけ）")
    ax[1].axvspan(ev.Twb.min(), ev.Twb.max(), color="tab:blue", alpha=0.12)
    ax[1].set_xlabel("濡れた面の温度（≒湿球温度）[℃]"); ax[1].set_ylabel("熱伝達の倍率 [-]")
    ax[1].set_title("(b) 蒸発による熱伝達の倍率"); ax[1].legend(fontsize=7, loc="upper left")
    ax[1].set_ylim(0, None)
    for a in ax:
        a.grid(alpha=0.25)
    fig.tight_layout(w_pad=1.0)
    save(fig, "fig2_psat.png")


def fig_response():
    """図2.6 一次遅れ系の応答"""
    c = pd.read_csv(REPO / "results/csv/timeseries_coef.csv")
    p = c[c.model == "PHYS"].copy()
    p["tau"] = p.b2 * 60 / p.b1
    taus = [p.tau.min(), p.tau.max()]
    t = np.linspace(0, 600, 601)
    fig, ax = plt.subplots(1, 2, figsize=(6.4, 2.6))
    for tau, ls in zip(taus, ["-", "--"]):
        ax[0].plot(t, 1 - np.exp(-t / tau), "k", ls=ls, lw=1, label=f"$\\tau$ = {tau:.0f} 秒")
        ax[0].plot(tau, 1 - np.exp(-1), "o", color="tab:red", ms=3.5)
    ax[0].axhline(1 - np.exp(-1), color="tab:red", lw=0.7, ls=":")
    ax[0].text(420, 1 - np.exp(-1) - 0.1, "63%", color="tab:red", fontsize=7.5)
    ax[0].set_xlabel("条件が変わってからの時間 [秒]"); ax[0].set_ylabel("温度変化の割合 [-]")
    ax[0].set_title("(a) ステップ応答"); ax[0].legend(fontsize=7)
    tau = float(p.tau.median())
    tt = np.linspace(-60, 900, 961)
    on = (tt >= 0) & (tt < 300)
    Ts = np.where(tt < 0, 0, np.where(on, 1 - np.exp(-tt / tau), (1 - np.exp(-300 / tau)) * np.exp(-(tt - 300) / tau)))
    ax[1].plot(tt, Ts, "tab:blue", lw=1.2, label="センサー温度の低下（割合）")
    ax[1].step(tt, on.astype(float), "tab:red", where="post", lw=0.9, label="外側の条件（噴霧の有無）")
    ax[1].axvspan(0, 300, color="tab:blue", alpha=0.08)
    ax[1].set_xlabel("噴霧開始からの時間 [秒]"); ax[1].set_ylabel("割合 [-]")
    ax[1].set_title(f"(b) 5分噴霧に対する遅れ（$\\tau$ = {tau:.0f} 秒）"); ax[1].legend(fontsize=6.8, loc="center right")
    for a in ax:
        a.grid(alpha=0.25)
    fig.tight_layout(w_pad=1.0)
    save(fig, "fig2_response.png")


fig_concept(); fig_layers(); fig_circuit(); fig_psychro(); fig_wetsurface(); fig_psat(); fig_response()
