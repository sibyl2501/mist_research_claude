"""18_water_model.py の当てはめ結果を評価する

1. 6日の1日抜き（LOO）：抜いた日の時系列の当てはまり、噴霧中の点で卒論の式（A、B）と比べる
2. 晴れの6日で決めた値で、曇りの 9/26 を予測する（噴霧の回ごと、噴霧前の値、停止後の残り方）
3. もしもの計算：9/26 に日射や風があったら、水の積み上がりはどうなったか
出力: results/csv/water_eval_cv.csv, results/csv/water_eval_0926_runs.csv, results/csv/water_whatif_0926.csv, results/figures/I_water_model.png
"""
import importlib.util
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from mistlib import REPO

# 18_water_model.py は名前が数字で始まり、普通の import ができないので、ファイルの場所を指定して読み込む（モジュール名 wm）
spec = importlib.util.spec_from_file_location("wm", REPO / "analysis/18_water_model.py")
wm = importlib.util.module_from_spec(spec); spec.loader.exec_module(wm)
OUT, FIG, D26 = wm.OUT, REPO / "results/figures", wm.D26
FRONT, BACK = [0, 1, 6, 7], [2, 3, 4, 5]  # 配列の添字（位置1〜8 → 0〜7）
BLUE, ORANGE, GRAY, INK2, AQUA = "#2a78d6", "#eb6834", "#b9b7ae", "#52514e", "#1baf7a"


# 当てはめの結果の表から、指定した当てはめ（tag）の 8位置 × 6未知数 の値を取り出す
def theta_of(df, tag):
    return df[df.fit == tag].sort_values("pos")[wm.NAMES].values


# 決定係数 R²（w を渡せば重み付き）
def r2(o, p, w=None):
    w = np.ones_like(o) if w is None else w
    return 1 - np.average((o - p) ** 2, weights=w) / np.average((o - np.average(o, weights=w)) ** 2, weights=w)


# 使う当てはめ：6d = 晴れの6日、sep = 9月の晴れの4日（8月と9月で素材の対応が変わった可能性があるため）
MODE = sys.argv[1] if len(sys.argv) > 1 else "6d"
SUF = "" if MODE == "6d" else "_sep"
days = wm.load_all()
six = [d for d in sorted(days) if d != D26]
if MODE == "6d":
    P6 = pd.read_csv(OUT / "water_params_6d.csv"); PL = pd.read_csv(OUT / "water_params_loo.csv"); th6 = theta_of(P6, "6日")
    train = six
else:
    P6 = pd.read_csv(OUT / "water_params_sep.csv"); PL = pd.read_csv(OUT / "water_params_sep_loo.csv"); th6 = theta_of(P6, "9月4日")
    train = [d for d in six if d.startswith("2025-09")]

# ---------------- 1. LOO ----------------
sim = {}
for d in six:  # 当てはめに使った日は1日抜き、使っていない日（sep のときの8月）は全体の値で予測
    sim[d] = wm.simulate(days[d], theta_of(PL, f"抜き {d}") if d in train else th6)
# 9/26 は晴れの日で決めた値で予測し、水の量 M26 と服の表面温度 Tf26 も残す
sim[D26], M26, Tf26 = wm.simulate(days[D26], th6, return_state=True)

rows = []
# 日 × 前後ごとに、時系列全体（10秒ごとの全点）の R² と RMSE を求める
for d in sorted(days):
    o, p = days[d]["q"], sim[d]
    for sd, J in (("前側", FRONT), ("後側", BACK)):
        rows.append(dict(date=d, side=sd, R2_series=r2(o[J].ravel(), p[J].ravel()),
                         RMSE_series=np.sqrt(((o[J] - p[J]) ** 2).mean())))
ser = pd.DataFrame(rows)

# 噴霧中の点（卒論の式と同じ点、baseline_points.csv）で比べる
BP = pd.read_csv(OUT / "baseline_points.csv", parse_dates=["time"])
pred = np.full(len(BP), np.nan)
# モデルの時系列から、baseline_points.csv の各点と同じ時刻・位置の値を取り出す
for d in sorted(days):
    t = days[d]["t"]
    idx = pd.Series(range(len(t)), index=t)
    sel = BP.date == d
    k = idx.reindex(BP.time[sel]).values
    ok = ~np.isnan(k)
    pj = BP.pos[sel].values - 1
    v = np.full(sel.sum(), np.nan)
    v[ok] = sim[d][pj[ok], k[ok].astype(int)]
    pred[np.where(sel)[0]] = v
BP["pred_dyn"] = pred


# 卒論の式（A：h(Ts−Twb)、B：日射つき）も、同じ当てはめの日の組で1日抜きにし、それ以外の日は全体の値で予測する
def static_pred(m):
    out = pd.Series(np.nan, index=BP.index)
    X = lambda s: np.c_[s.Ts - s.Twb] if m == "A" else np.c_[s.Ts - s.Twb, -s.G]
    for d in sorted(days):
        for j in range(1, 9):
            tr = BP[BP.date.isin([x for x in train if x != d]) & (BP.pos == j)]
            te = BP[(BP.date == d) & (BP.pos == j)]
            W_ = np.sqrt(tr.w.values)
            b = np.linalg.lstsq(X(tr) * W_[:, None], tr.q.values * W_, rcond=None)[0]
            out[te.index] = X(te) @ b
    return out


for m in ("A", "B"):
    BP[f"pred_{m}"] = static_pred(m)
res = []
lab = "6日" if MODE == "6d" else "9月4日"
# 当てはめに使った日・9/26・（8月 または 7日全体）の組ごとに、前側・後側の R²・RMSE・平均を、動的モデルと式 A・B で比べる
for days_lab, S in ((lab, BP[BP.date.isin(train)]), ("9/26", BP[BP.date == D26]), ("8月（当てはめに不使用）", BP[BP.date.str.startswith("2025-08")]) if MODE != "6d" else ("7日", BP)):
    S = S.dropna(subset=["pred_dyn"])
    for sd, J in (("前側", [1, 2, 7, 8]), ("後側", [3, 4, 5, 6])):
        s = S[S.pos.isin(J)]
        row = dict(days=days_lab, side=sd)
        for m in ("dyn", "A", "B"):
            row[f"R2_{m}"] = r2(s.q.values, s[f"pred_{m}"].values, s.w.values)
            row[f"RMSE_{m}"] = np.sqrt(np.average((s.q - s[f"pred_{m}"]) ** 2, weights=s.w))
        row["obs"] = np.average(s.q, weights=s.w)
        for m in ("dyn", "A", "B"):
            row[f"mean_{m}"] = np.average(s[f"pred_{m}"], weights=s.w)
        res.append(row)
cvdf = pd.DataFrame(res)
cvdf.to_csv(OUT / f"water_eval_cv{SUF}.csv", index=False)
pd.set_option("display.width", 220)
print("== 時系列全体の当てはまり（6日は1日抜き、9/26 は6日で決めた値で予測）")
print(ser.pivot(index="date", columns="side", values="R2_series").round(2).to_string())
print("\n== 噴霧中の点（開始2分後〜停止10秒前）の R²：動的モデル（1日抜き／9/26 は6日で予測）と、卒論の式の1日抜き")
print(cvdf.round(2).to_string(index=False))


# ---------------- 2. 9/26 の回ごとの比較 ----------------
# 噴霧回 × 前後ごとに、噴霧中（開始2分後〜停止10秒前）と噴霧前（90秒前〜10秒前）の熱流束の中央値を、実測とモデルで並べる
# M（水の量）を渡せば、噴霧直前の水の量 [g/m²] も加える
def run_table(day, q, M=None):
    t = day["t"]; out = []
    for run, a, b in day["windows"]:
        sp = (t >= a + pd.Timedelta("2min")) & (t <= b - pd.Timedelta("10s"))
        pre = (t >= a - pd.Timedelta("90s")) & (t <= a - pd.Timedelta("10s"))
        for sd, J in (("前側", FRONT), ("後側", BACK)):
            r = dict(run=run, side=sd, obs=np.median(day["q"][J][:, sp], axis=1).mean(), dyn=np.median(q[J][:, sp], axis=1).mean(),
                     obs_q0=np.median(day["q"][J][:, pre], axis=1).mean() if pre.any() else np.nan,
                     dyn_q0=np.median(q[J][:, pre], axis=1).mean() if pre.any() else np.nan)
            if M is not None:
                r["m_start_g"] = M[J][:, pre].mean() * 1000 if pre.any() else np.nan
            out.append(r)
    return pd.DataFrame(out)


R26 = run_table(days[D26], sim[D26], M26)
H = pd.read_csv(OUT / "fig_H_runs.csv")  # 日射つきの式（6日で決めた値）の予測
R26 = R26.merge(H[["run", "side", "predB"]], on=["run", "side"], how="left")
R26.to_csv(OUT / f"water_eval_0926_runs{SUF}.csv", index=False)
print("\n== 9/26 の回ごと（W/m²、水の量は噴霧直前 g/m²）")
print(R26.round(1).to_string(index=False))
for sd in ("前側", "後側"):
    s = R26[R26.side == sd]
    print(f"{sd} 6回平均：実測 {s.obs.mean():.0f}、動的モデル {s.dyn.mean():.0f}、日射つきの式 {s.predB.mean():.0f}")


# 停止後の残り方（前側、5分後の残存率）
# 停止5分後の残存率を、実測とモデルのそれぞれで求める（10_persistence.py と同じ定義。停止後5.5分まで見られない回は除く）
def persist(day, q):
    t = day["t"]; ons = sorted(a for _, a, _ in day["windows"]); out = []
    for run, a, b in day["windows"]:
        nxt = min([x for x in ons if x > a], default=t[-1] + pd.Timedelta("10s"))
        end = min(b + pd.Timedelta("12min"), nxt - pd.Timedelta("30s"), t[-1])
        if (end - b) < pd.Timedelta("5.5min"):
            continue
        pre = (t >= a - pd.Timedelta("90s")) & (t <= a - pd.Timedelta("10s"))
        late = (t >= b - pd.Timedelta("90s")) & (t <= b - pd.Timedelta("10s"))
        at5 = (t >= b + pd.Timedelta("4.5min")) & (t < b + pd.Timedelta("5.5min"))
        for src, qq in (("obs", day["q"]), ("dyn", q)):
            f = []
            for j in FRONT:
                q0 = np.median(qq[j][pre]); ex = np.median(qq[j][late]) - q0
                if ex > 20:
                    f.append(np.median(qq[j][at5] - q0) / ex)
            out.append(dict(date=day["date"], run=run, src=src, f5=np.mean(f) if f else np.nan, G=day["G"][late].mean()))
    return pd.DataFrame(out)


PS = pd.concat([persist(days[d], sim[d]) for d in sorted(days)])
pv = PS.pivot_table(index=["date", "run", "G"], columns="src", values="f5").reset_index()
print("\n== 停止5分後の残存率（前側）：日ごとの中央値")
print(pv.groupby("date")[["obs", "dyn", "G"]].median().round(2).to_string())

# ---------------- 3. もしもの計算 ----------------
# 9/26 の入力の一部を mod で書き換えて、晴れの日で決めた値のモデルを動かす
def whatif(mod):
    d = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in days[D26].items()}
    mod(d)
    q, M, _ = wm.simulate(d, th6, return_state=True)
    return d, q, M


# もしもの条件：晴れの日の日射・風速の中央値、9/22 の外気の絶対湿度
sunny_G = np.median(np.concatenate([days[d]["G"] for d in train]))
windy_V = np.median(np.concatenate([days[d]["V"] for d in train]))
dry_xa = days["2025-09-22"]["xa"].mean()
cases = {"実際の 9/26": lambda d: None,
         f"日射あり（{sunny_G:.0f} W/m²）": lambda d: d.__setitem__("G", np.full_like(d["G"], sunny_G)),
         f"風あり（{windy_V:.1f} m/s）": lambda d: d.__setitem__("V", np.full_like(d["V"], windy_V)),
         "乾いた空気（9/22 の湿度）": lambda d: d.__setitem__("xa", np.full_like(d["xa"], dry_xa))}
W = []; curves = {}
# 条件ごとに計算し、回ごとの値と、前側の熱流束・水の量の時系列を残す
for name, mod in cases.items():
    d, q, M = whatif(mod)
    rt = run_table(d, q, M)
    curves[name] = (d["t"], q[FRONT].mean(axis=0), M[FRONT].mean(axis=0) * 1000, M[BACK].mean(axis=0) * 1000)
    for _, r in rt.iterrows():
        W.append(dict(case=name, run=r.run, side=r.side, dyn=r.dyn, dyn_q0=r.dyn_q0, m_start_g=r.m_start_g))
W = pd.DataFrame(W)
W.to_csv(OUT / f"water_whatif_0926{SUF}.csv", index=False)
print("\n== もしもの計算（前側、噴霧直前の水の量 g/m² と噴霧前の熱流束 W/m²）")
print(W[W.side == "前側"].pivot(index="run", columns="case", values="m_start_g").round(1).to_string())
print(W[W.side == "前側"].pivot(index="run", columns="case", values="dyn_q0").round(0).to_string())
print("条件：日射", round(sunny_G), "W/m²、風", round(windy_V, 2), "m/s、9/26 の実際の日射", round(days[D26]["G"].mean()), "風", round(days[D26]["V"].mean(), 2))

# ---------------- 図I ----------------
plt.rcParams.update({"font.family": "Hiragino Sans", "font.size": 10, "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})
d = days[D26]; t = d["t"]; tm = (t - t[0]).total_seconds() / 60
fig, ax = plt.subplots(2, 2, figsize=(13, 7.6))
# (a)(b)：9/26 の熱流束の実測とモデル（前側・後側）
for a, J, ttl in ((ax[0, 0], FRONT, "(a) 9/26 前側（4か所の平均）"), (ax[0, 1], BACK, "(b) 9/26 後側（4か所の平均）")):
    for _, on, off in d["windows"]:
        a.axvspan(((on - t[0]).total_seconds()) / 60, ((off - t[0]).total_seconds()) / 60, color=BLUE, alpha=0.08, lw=0)
    a.plot(tm, d["q"][J].mean(axis=0), color=INK2, lw=1.2, label="実測")
    a.plot(tm, sim[D26][J].mean(axis=0), color=BLUE if J == FRONT else ORANGE, lw=2, label="モデル（晴れの6日で決めた値）" if MODE == "6d" else "モデル（9月の晴れの4日で決めた値）")
    a.set_ylabel("熱流束 [W/m²]"); a.set_xlabel(f"記録開始（{t[0]:%H:%M}）からの時間 [分]")
    a.set_title(ttl, fontsize=10, loc="left"); a.legend(fontsize=8, frameon=False, loc="upper left")
# (c)：もしもの条件ごとの、前側の水の量の時系列
a = ax[1, 0]
for (name, (tt, qf, mf, mb)), col, ls in zip(curves.items(), [INK2, ORANGE, AQUA, BLUE], ["-", "--", "-.", ":"]):
    a.plot((tt - tt[0]).total_seconds() / 60, mf, color=col, ls=ls, lw=2 if name.startswith("実際") else 1.6, label=name)
for _, on, off in d["windows"]:
    a.axvspan(((on - t[0]).total_seconds()) / 60, ((off - t[0]).total_seconds()) / 60, color=BLUE, alpha=0.08, lw=0)
a.set_ylabel("服に残った水（前側の平均） [g/m²]"); a.set_xlabel(f"記録開始（{t[0]:%H:%M}）からの時間 [分]")
a.set_title("(c) モデルの中の水の量と、もしもの計算", fontsize=10, loc="left"); a.legend(fontsize=8, frameon=False, loc="upper left")
# (d)：回ごとの噴霧中の熱流束（実測・動的モデル・日射つきの式）
a = ax[1, 1]
for sd, col, off in (("前側", BLUE, -0.2), ("後側", ORANGE, 0.2)):
    s = R26[R26.side == sd]
    a.plot(s.run + off, s.obs, "o", color=col, ms=8, mec="white", mew=1.5, label=f"{sd} 実測")
    a.plot(s.run + off, s.dyn, "s", color=col, ms=7, mfc="white", mew=1.6, label=f"{sd} 動的モデル")
    a.plot(s.run + off, s.predB, "x", color=col, ms=7, mew=1.6, label=f"{sd} 日射つきの式")
a.set_xticks(range(1, 7)); a.set_xlabel("9/26 の噴霧（何回目）"); a.set_ylabel("噴霧中の熱流束 [W/m²]")
a.set_title("(d) 噴霧の回ごとの比較", fontsize=10, loc="left"); a.legend(fontsize=7.5, ncol=3, frameon=False, loc="upper left")
a.set_ylim(0, max(R26.obs.max(), R26.dyn.max()) * 1.35)
fig.tight_layout(); fig.savefig(FIG / f"I_water_model{SUF}.png", dpi=150); plt.close(fig)
print(f"図: results/figures/I_water_model{SUF}.png")
