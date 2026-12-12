"""v.3 用に、記号を整理した図（図1.1・2.1・2.2・2.3）を作り直す。元の make_figs.py は変更しない。"""
import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "thesis/scripts"))
import make_figs as mf
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
mf.FIGS = Path(sys.argv[1])
mf.FIGS.mkdir(exist_ok=True)
psat_kpa, dpdT, GAMMA, ev = mf.psat_kpa, mf.dpdT, mf.GAMMA, mf.ev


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
        ax.text(4.6, 3.35, "熱流束 $q$", ha="center", color="tab:red")
        if wet:
            rng = np.random.default_rng(1)
            ax.plot(rng.uniform(6.6, 9.6, 30), rng.uniform(3.6, 5.0, 30), "o", ms=2.5, color="tab:blue")
            ax.text(8.1, 5.3, "ミスト＋送風", ha="center", color="tab:blue")
            ax.text(5.3, 1.3, "濡れた服の表面は\n湿球温度 $T_\\mathrm{wb}$ へ近づく", fontsize=9)
            ax.set_title("ミストで濡れた服：$q = h\\,(T_\\mathrm{s} - T_\\mathrm{wb})$ ？", fontsize=11)
        else:
            ax.text(7.6, 4.3, "外気 $T_\\mathrm{a}$", ha="center")
            ax.text(5.3, 1.3, "乾いた服では\n気温との差で熱が逃げる", fontsize=9)
            ax.set_title("乾いた服：$q = h_\\mathrm{d}\\,(T_\\mathrm{s} - T_\\mathrm{a})$", fontsize=11)
        ax.text(2.75, 0.15, "$T_\\mathrm{s}$：服の内側", ha="center", fontsize=9)
    fig.suptitle("問い：濡れた服では、$T_\\mathrm{s}$ との差をとる相手の温度に何を使えばよいか", y=1.02)
    mf.save(fig, "fig1_concept.png")


def fig_layers():
    layers = [("温水\n（37 ℃ 近傍）", 1.6, "#bdd7ee"), ("容器壁", 0.5, "#a6a6a6"), ("シリコン布", 0.7, "#ffe699"),
              ("熱流束・\n温度センサー\n(M55A)", 0.35, "#c00000"),
              ("作業服素材\n（綿／ポリエステル）", 1.1, "#c5e0b4"), ("外気\n（ミスト・送風）", 2.0, "#ffffff")]
    fig, ax = plt.subplots(figsize=(9, 3.3))
    x = 0
    for k, (name, w, c) in enumerate(layers):
        ax.add_patch(mpatches.Rectangle((x, 0), w, 3, facecolor=c, edgecolor="k", lw=0.8))
        yl = -0.2 if k % 2 == 0 else -1.15
        ax.plot([x + w / 2, x + w / 2], [0, yl + 0.05], color="0.5", lw=0.6)
        ax.text(x + w / 2, yl, name, ha="center", va="top", fontsize=8.5)
        x += w
    xs = 1.6 + 0.5 + 0.7 + 0.175
    ax.annotate("$T_\\mathrm{in}$（GL820 CH1〜8：温水に接する部分）", xy=(1.6, 3.0), xytext=(0.0, 3.6), fontsize=9,
                arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.annotate("$T_\\mathrm{s}$, $q$（GL840）", xy=(xs, 3.0), xytext=(xs - 0.4, 3.9), fontsize=9,
                arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.annotate("", xy=(x - 0.3, 1.5), xytext=(0.4, 1.5), arrowprops=dict(arrowstyle="-|>", lw=2, color="tab:red"))
    ax.text(x - 0.35, 1.7, "熱の流れ", color="tab:red", ha="right", fontsize=9)
    ax.annotate("", xy=(1.6, 0.4), xytext=(xs, 0.4), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text((1.6 + xs) / 2, 0.55, "$R_\\mathrm{in}$, $C$", ha="center", fontsize=9)
    ax.annotate("", xy=(xs, 0.4), xytext=(x - 1.0, 0.4), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text((xs + x - 1.0) / 2, 0.55, "外側の熱抵抗 $1/h$", ha="center", fontsize=9)
    ax.set_xlim(-0.1, x + 0.1); ax.set_ylim(-2.3, 4.3); ax.axis("off")
    ax.set_title("容器から外気までの層構成（模式図、厚さは実寸ではない）", fontsize=10)
    mf.save(fig, "fig2_layers.png")


def fig_circuit():
    fig, axes = plt.subplots(2, 1, figsize=(9, 4.4))
    for ax, wet in zip(axes, [False, True]):
        ax.set_xlim(-0.6, 10.6); ax.set_ylim(-1.2, 1.0); ax.axis("off"); ax.grid(False)
        nodes = [0, 3, 5.6, 10] if wet else [0, 3, 6.3, 10]
        mf._resistor(ax, nodes[0], nodes[1], 0, "$R_\\mathrm{in}$", "容器壁＋シリコン布")
        mf._resistor(ax, nodes[1], nodes[2], 0, "$R_\\mathrm{cl}$", "服（伝導）")
        if wet:
            mf._resistor(ax, nodes[2], nodes[3], 0, "$1/\\{h_\\mathrm{c}(1+\\varepsilon)\\}$", "濡れた表面→空気（顕熱＋蒸発）")
            names = ["$T_\\mathrm{in}$", "$T_\\mathrm{s}$", "濡れた表面", "$T_\\mathrm{wb}$"]
        else:
            mf._resistor(ax, nodes[2], nodes[3], 0, "$1/h_\\mathrm{c}$", "乾いた表面→空気（対流）")
            names = ["$T_\\mathrm{in}$", "$T_\\mathrm{s}$", "表面", "$T_\\mathrm{a}$"]
        for xn, nm in zip(nodes, names):
            ax.plot(xn, 0, "ko", ms=5); ax.text(xn, 0.42, nm, ha="center", fontsize=10)
        ax.plot([nodes[1], nodes[1]], [0, -0.55], "k", lw=1)
        ax.plot([nodes[1] - 0.25, nodes[1] + 0.25], [-0.55, -0.55], "k", lw=2)
        ax.plot([nodes[1] - 0.25, nodes[1] + 0.25], [-0.68, -0.68], "k", lw=2)
        ax.text(nodes[1] + 0.35, -0.72, "$C$", fontsize=10)
        ax.annotate("", xy=(nodes[1] + 0.75, 0.62), xytext=(nodes[1] + 0.1, 0.62),
                    arrowprops=dict(arrowstyle="-|>", color="tab:red", lw=1.5))
        ax.text(nodes[1] + 0.85, 0.62, "$q$（測定）", color="tab:red", fontsize=9, va="center")
        ax.set_title("(b) ミストで濡れた場合（湿球温度の式）" if wet else "(a) 乾いた場合（気温の式）", loc="left", fontsize=10)
    fig.tight_layout()
    mf.save(fig, "fig2_circuit.png")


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
    ax[0].set_xlabel("温度 [℃]"); ax[0].set_ylabel("飽和水蒸気圧 [kPa]")
    ax[0].set_title("(a) 飽和水蒸気圧"); ax[0].legend(fontsize=8.5, loc="upper left")
    ax[1].plot(T, 1 + dpdT(T) / GAMMA, "tab:blue", label="$1+\\varepsilon$（蒸発があるときの倍率）")
    ax[1].axhline(1, color="k", lw=1, ls="--", label="蒸発がないとき（顕熱だけ）")
    ax[1].axvspan(ev.Twb.min(), ev.Twb.max(), color="tab:blue", alpha=0.12)
    ax[1].set_xlabel("濡れた面の温度（≒湿球温度）[℃]"); ax[1].set_ylabel("熱伝達の倍率 [-]")
    ax[1].set_title("(b) 蒸発による熱伝達の倍率"); ax[1].legend(fontsize=8.5, loc="upper left")
    ax[1].set_ylim(0, None)
    fig.tight_layout()
    mf.save(fig, "fig2_psat.png")


fig_concept(); fig_layers(); fig_circuit(); fig_psat()
