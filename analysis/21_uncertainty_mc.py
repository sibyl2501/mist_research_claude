"""不確かさのモンテカルロ計算（2026-12-03）

卒論 4.7節では不確かさを文章で見積もっていた。ここでは誤差の源を乱数で振って解析をやり直し、
主な結果（h の値、日ごとの h の範囲、気温より湿球温度で説明できるという判断）がどれだけぶれるかを分布で示す。

振る誤差（仮定。センサーの仕様が不明なものは、ありそうな大きさを置いた）
  S1 感度定数と個体の対応：8個の値（0.00971〜0.01145 mV/(W/m²)）を位置にでたらめに割り当て直す
  S2 感度定数の校正誤差：センサーごとに ±5%（一様分布）
  S3 熱流束のゼロ点：位置ごとに、室内の2日で測ったゼロ点の範囲（−2.0〜−11.1 W/m²）から一様に選んで補正する
  S4 湿球温度：日ごとに、気温 ±0.3 ℃・相対湿度 ±3%（標準偏差）の温湿度計の誤差と、Stull の式の誤差（標準偏差 0.35 K）
  S4b 湿球温度（悲観的）：気温 ±0.5 ℃・相対湿度 ±5%
  S5 時刻：日ごとに ±20秒（一様分布）。噴霧の開始と停止を同じだけずらし、元データから区間（開始2分後〜停止10秒前）を切り直す
  S5b 時刻（回ごと）：開始と停止を、回ごとに別々に ±20秒ずらして切り直す（悲観的。メモと熱流束の変化のずれは、
      日ごとの中央値からほとんど数秒以内なので、これは大きめの見積もり）
  ALL  S1〜S5 を同時に
  ALL+U  ALL に、熱流束センサー自身の熱抵抗による過小評価（Ducharme ら 1990）を加える：
         測った熱流束は真の値の (1 − u) 倍、u は 0〜35% の一様分布（全センサー共通）
対象：09_h_wet.py と同じ噴霧中の点（results/csv/mist_phase_points.csv、晴れの6日、開始2分後〜停止10秒前の10秒値）。
時刻をずらせるよう、09_h_wet.py と同じ方法で、区間の前後に20秒の余白をつけて元データから切り出し直す
（2026-12-03 修正：以前の S5 は、切り出し済みの点から停止側の点を落とすだけで、開始側のずれと、遅れる向きのずれを扱っていなかった）。

後半では、日ごとのまとまりを考えた検定をする（同じ日の回は似るので、回を独立とみなした p 値は高めに出る）：
  停止5分後の残存率と日射、回ごとの h と日射・風速について、日単位のブートストラップと、日の平均どうしの順位相関の正確な並べ替え検定。

出力: results/csv/mc_draws.csv（「すべて同時」の2通りの各回の結果）, results/csv/mc_summary.csv（全シナリオの中央値と95%範囲）,
      results/csv/cluster_tests.csv, results/figures/K_uncertainty.png
"""
import itertools

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from mistlib import REPO, S, read_gl820, read_gl840, wet_bulb

OUT, FIG = REPO / "results/csv", REPO / "results/figures"
rng = np.random.default_rng(20261203)
N_DRAW = 5000
FRONT = np.array([1, 2, 7, 8])

SHIFT = 20  # 時刻をずらす最大の幅 [秒]


def load_points():
    """09_h_wet.py と同じ切り出しを、区間の前後に SHIFT 秒の余白をつけて行う。
    rel_on・rel_off は、補正後の噴霧開始・停止からの時間 [秒]"""
    M0 = pd.read_csv(OUT / "mist_phase_points.csv")
    f = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"])
    ev = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first"), Twb=("Twb", "first"),
                                         Ta=("Ta", "first"), RH=("RH", "first")).reset_index()
    ev = ev[ev.date.isin(M0.date.unique())]
    rows = []
    for date, g in ev.groupby("date"):
        d = read_gl840(date).resample("10s").median()
        gi = read_gl820(date).resample("10s").median()
        for _, e in g.iterrows():
            w = d[e.t_on + pd.Timedelta(seconds=120 - SHIFT): e.t_off + pd.Timedelta(seconds=-10 + SHIFT)]
            wi = gi.reindex(w.index, method="nearest")
            for j in range(1, 9):
                rows.append(pd.DataFrame({"time": w.index, "date": date, "run": e.run, "pos": j,
                                          "q": w[f"q{j}"].values, "Ts": w[f"T{j}"].values, "Tin": wi[f"CH{j}"].values,
                                          "Twb": e.Twb, "Ta": e.Ta, "RH": e.RH,
                                          "rel_on": (w.index - e.t_on).total_seconds(),
                                          "rel_off": (w.index - e.t_off).total_seconds()}))
    E = pd.concat(rows).dropna().sort_values(["date", "run", "pos", "time"]).reset_index(drop=True)
    # 余白を除いた点が mist_phase_points.csv と一致することを確かめる
    b = E[(E.rel_on >= 120) & (E.rel_off <= -10)]
    assert len(b) == len(M0) and np.allclose(b.q.sum(), M0.q.sum()), (len(b), len(M0))
    return E


M = load_points()
# 毎回の計算を速くするため、点ごとの値を numpy の配列にしておく（日・位置・前側かどうか・回 × 位置の番号など）
days = sorted(M.date.unique()); D = len(days)
day_id = M.date.map({d: i for i, d in enumerate(days)}).values
pos_id = M.pos.values - 1
is_front = np.isin(M.pos.values, FRONT)
q0, Ts, Ta0, RH0 = M.q.values, M.Ts.values, M.Ta.values, M.RH.values
rel_on, rel_off = M.rel_on.values, M.rel_off.values
grp_id = M.groupby(["date", "run", "pos"]).ngroup().values
# 回ごとの一覧（湿球温度を回ごとに計算し直すのに使う）と、各点がどの回に当たるか
runs = M[["date", "run", "Ta", "RH"]].drop_duplicates(["date", "run"]).reset_index(drop=True)
run_key = pd.MultiIndex.from_frame(M[["date", "run"]])
run_idx = pd.MultiIndex.from_frame(runs[["date", "run"]]).get_indexer(run_key)
run_day = runs.date.map({d: i for i, d in enumerate(days)}).values
KEEP0 = (rel_on >= 120) & (rel_off <= -10)  # 今の解析の区間（開始2分後〜停止10秒前）


def weights(keep):
    """09_h_wet.py と同じく、回 × 位置ごとの点の数の逆数で重みをつける"""
    n = np.bincount(grp_id[keep], minlength=grp_id.max() + 1)
    w = np.zeros(len(keep))
    w[keep] = 1.0 / n[grp_id[keep]]
    return w


w = weights(KEEP0)
# ゼロ点の範囲：室内の2日で測ったゼロ点の、位置ごとの最小と最大（S3 で使う）
ind = pd.read_csv(OUT / "indoor_phases.csv").drop_duplicates(["date", "pos"])
Z_LO = ind.groupby("pos").zero.min().reindex(range(1, 9)).values
Z_HI = ind.groupby("pos").zero.max().reindex(range(1, 9)).values


def analyse(q, Twb, Ta, keep, w=w):
    """1回分の解析。09_h_wet.py と同じ重み付きの原点を通る比例と、1日抜きの交差検証"""
    k = keep
    out = {}
    for name, x in (("wb", Ts - Twb), ("db", Ts - Ta)):
        # 位置 × 日ごとに Σw·x·q と Σw·x² を足し上げる（bincount で一度に計算する）
        g = pos_id[k] * D + day_id[k]
        sxy = np.bincount(g, w[k] * x[k] * q[k], minlength=8 * D).reshape(8, D)
        sxx = np.bincount(g, w[k] * x[k] ** 2, minlength=8 * D).reshape(8, D)
        # 1日抜きの h：その日を除いた和から求める（ループで当てはめ直さずにすむ）
        h_loo = (sxy.sum(1, keepdims=True) - sxy) / (sxx.sum(1, keepdims=True) - sxx)  # (8, D)
        pred = h_loo[pos_id[k], day_id[k]] * x[k]
        for side, sel in (("前側", is_front[k]), ("後側", ~is_front[k])):
            y, ww, e = q[k][sel], w[k][sel], (q[k] - pred)[sel]
            out[f"R2_{name}_{side}"] = 1 - np.sum(ww * e ** 2) / np.sum(ww * (y - np.average(y, weights=ww)) ** 2)
        if name == "wb":
            # 全日の h（位置ごと・前側まとめ・後側まとめ）と、前側の日ごとの h
            hp = sxy.sum(1) / sxx.sum(1)
            for j in range(8):
                out[f"h_P{j + 1}"] = hp[j]
            fr = FRONT - 1
            out["h_前側"] = sxy[fr].sum() / sxx[fr].sum()
            out["h_後側"] = sxy[[2, 3, 4, 5]].sum() / sxx[[2, 3, 4, 5]].sum()
            hd = sxy[fr].sum(0) / sxx[fr].sum(0)
            for i, d in enumerate(days):
                out[f"h_前側_{d}"] = hd[i]
            out["h_前側_日_最小"], out["h_前側_日_最大"] = hd.min(), hd.max()
            out["h_前側_日_変動係数"] = hd.std(ddof=1) / hd.mean()
    # dR2：湿球の式の R² − 気温の式の R²（正なら、湿球温度の方がよく説明する）
    out["dR2_前側"] = out["R2_wb_前側"] - out["R2_db_前側"]
    out["dR2_後側"] = out["R2_wb_後側"] - out["R2_db_後側"]
    return out


# シナリオ sc の誤差を乱数で1回分振り、解析をやり直した結果を返す
def draw(sc):
    # on(f)：このシナリオで誤差の源 f を振るか（ALL・ALL+U ではすべて。S4b は S4 の、S5b は S5 の悲観版）
    on = lambda f: sc in (f, "ALL", "ALL+U") or (f == "S4" and sc == "S4b") or (f == "S5" and sc == "S5b")
    scale = np.ones(8)
    if on("S1"):
        scale *= S / S[rng.permutation(8)]  # q = V/S → 別の S で割り直す
    if on("S2"):
        scale *= 1 / (1 + rng.uniform(-0.05, 0.05, 8))
    # S3：ゼロ点の補正。位置ごとに、範囲の中から一様に選んで引く
    z = rng.uniform(Z_LO, Z_HI) if on("S3") else np.zeros(8)
    q = (q0 - z[pos_id]) * scale[pos_id]
    # ALL+U：センサー自身による過小評価。測った値を (1 − u) で割って、真の値に戻す
    u = rng.uniform(0, 0.35) if sc == "ALL+U" else 0.0
    q = q / (1 - u)
    Ta, Twb = Ta0.copy(), M.Twb.values.copy()
    # S4：日ごとに気温・湿度・湿球温度の式に誤差を足し、回ごとの湿球温度を計算し直す
    if on("S4"):
        sT, sR = (0.5, 5.0) if sc == "S4b" else (0.3, 3.0)
        dT, dR, dS = rng.normal(0, sT, D), rng.normal(0, sR, D), rng.normal(0, 0.35, D)
        ta_r = runs.Ta.values + dT[run_day]
        rh_r = np.clip(runs.RH.values + dR[run_day], 5, 99)
        twb_r = wet_bulb(ta_r, rh_r) + dS[run_day]
        Ta, Twb = ta_r[run_idx], twb_r[run_idx]
    keep, ww = KEEP0, w
    if on("S5"):
        # 本当の開始・停止が t + d だったとして、区間 [開始 + d + 120 s, 停止 + d − 10 s] を切り直す
        if sc == "S5b":
            d_on = rng.uniform(-SHIFT, SHIFT, len(runs))[run_idx]
            d_off = rng.uniform(-SHIFT, SHIFT, len(runs))[run_idx]
        else:
            d_on = d_off = rng.uniform(-SHIFT, SHIFT, D)[day_id]
        keep = (rel_on >= 120 + d_on) & (rel_off <= -10 + d_off)
        ww = weights(keep)
    r = analyse(q, Twb, Ta, keep, ww)
    r["u"] = u
    return r


# 誤差を振らない、今の解析の結果（基準）
base = analyse(q0, M.Twb.values, Ta0, KEEP0)
print("基準（今の解析）：h 前側 %.2f、後側 %.2f、R² 湿球 前 %.2f 後 %.2f、気温 前 %.2f 後 %.2f" % (
    base["h_前側"], base["h_後側"], base["R2_wb_前側"], base["R2_wb_後側"], base["R2_db_前側"], base["R2_db_後側"]))
print("日ごとの h（前側）:", [round(base[f"h_前側_{d}"], 1) for d in days])

SCEN = {"S1": "感度定数の対応", "S2": "感度定数の校正 ±5%", "S3": "ゼロ点", "S4": "湿球温度", "S4b": "湿球温度（悲観的）",
        "S5": "時刻 ±20秒", "S5b": "時刻（回ごと・開始と停止を別々）", "ALL": "すべて同時", "ALL+U": "すべて＋センサーの過小評価"}
rows = []
# シナリオごとに、乱数で振って解析をくり返す（すべて同時は5000回、ほかは2000回）
for sc in SCEN:
    n = N_DRAW if sc.startswith("ALL") else 2000
    for _ in range(n):
        r = draw(sc); r["scenario"] = sc; rows.append(r)
DR = pd.DataFrame(rows)
DR[DR.scenario.str.startswith("ALL")].to_csv(OUT / "mc_draws.csv", index=False, float_format="%.4g")  # 個別の誤差源は mc_summary.csv に要約

METRICS = ["h_前側", "h_後側", "h_前側_日_最小", "h_前側_日_最大", "h_前側_日_変動係数",
           "R2_wb_前側", "R2_db_前側", "dR2_前側", "R2_wb_後側", "R2_db_後側", "dR2_後側"]
summ = []
# シナリオ × 指標ごとに、基準の値・中央値・95%範囲（2.5〜97.5%）をまとめる
for sc, g in DR.groupby("scenario", sort=False):
    for m in METRICS:
        v = g[m].values
        summ.append(dict(scenario=sc, name=SCEN[sc], metric=m, base=base[m], median=np.median(v),
                         p2_5=np.percentile(v, 2.5), p97_5=np.percentile(v, 97.5)))
    # 湿球の式の方が良かった（dR2 > 0）回の割合
    summ.append(dict(scenario=sc, name=SCEN[sc], metric="湿球の方が良い割合_前側", base=float(base["dR2_前側"] > 0),
                     median=(g["dR2_前側"] > 0).mean(), p2_5=np.nan, p97_5=np.nan))
    summ.append(dict(scenario=sc, name=SCEN[sc], metric="湿球の方が良い割合_後側", base=float(base["dR2_後側"] > 0),
                     median=(g["dR2_後側"] > 0).mean(), p2_5=np.nan, p97_5=np.nan))
SM = pd.DataFrame(summ)
SM.to_csv(OUT / "mc_summary.csv", index=False)
pd.set_option("display.width", 220)
print(SM.pivot_table(index=["scenario"], columns="metric", values="median", sort=False)[
    ["h_前側", "h_後側", "R2_wb_前側", "R2_db_前側", "湿球の方が良い割合_前側", "湿球の方が良い割合_後側"]].round(2).to_string())
for sc in ("ALL", "ALL+U"):
    s = SM[SM.scenario == sc].set_index("metric")
    print(f"\n{SCEN[sc]}（{N_DRAW}回）の 95% 範囲")
    print(s.loc[METRICS, ["base", "median", "p2_5", "p97_5"]].round(3).to_string())


# ---------------- 日ごとのまとまりを考えた検定 ----------------
rng_ct = np.random.default_rng(20261204)  # 検定の乱数は MC と別にする（MC の回数を変えても検定の結果が変わらないように）


# x と y の順位相関を、日のまとまりを考えた3通りで確かめる：
# (1) 日単位のブートストラップの95%区間、(2) 日の平均どうしの順位相関と、その正確な並べ替え検定、
# (3) 日の平均を引いた値どうしの順位相関（同じ日の中での関係）
def cluster_tests(df, x, y, label, n_boot=5000):
    df = df.dropna(subset=[x, y])
    dd = sorted(df.date.unique())
    rho, p_naive = stats.spearmanr(df[x], df[y])
    bs = []
    for _ in range(n_boot):
        # 日を、重複を許して選び直して順位相関を計算する（x の値が2種類以下になったときは飛ばす）
        pick = rng_ct.choice(dd, len(dd))
        b = pd.concat([df[df.date == d] for d in pick])
        if b[x].nunique() > 2:
            bs.append(stats.spearmanr(b[x], b[y])[0])
    dm = df.groupby("date")[[x, y]].mean()
    rho_day = stats.spearmanr(dm[x], dm[y])[0]
    # y の日平均の並べ方をすべて試し（6日なら720通り）、今の相関と同じかそれより強くなる割合を p 値とする
    perms = [stats.spearmanr(dm[x].values, np.array(p))[0] for p in itertools.permutations(dm[y].values)]
    p_perm = np.mean(np.abs(perms) >= abs(rho_day) - 1e-12)
    # 日の平均を引いた値どうしの順位相関
    wd = df.assign(xd=df[x] - df.groupby("date")[x].transform("mean"), yd=df[y] - df.groupby("date")[y].transform("mean"))
    rho_within, p_within = stats.spearmanr(wd.xd, wd.yd)
    return dict(test=label, n_runs=len(df), n_days=len(dd), rho_runs=rho, p_naive=p_naive,
                boot_lo=np.nanpercentile(bs, 2.5), boot_hi=np.nanpercentile(bs, 97.5),
                rho_days=rho_day, p_perm_days=p_perm, rho_within_day=rho_within, p_within_day=p_within)


dry = pd.read_csv(OUT / "drying_by_run.csv")
wh = pd.read_csv(OUT / "weather_h_by_run.csv")
CT = pd.DataFrame([
    cluster_tests(dry, "G", "frac_5min", "停止5分後の残存率 と 日射（7日）"),
    cluster_tests(dry[dry.date != "2025-09-26"], "G", "frac_5min", "停止5分後の残存率 と 日射（9/26 を除く6日）"),
    cluster_tests(wh, "rad_MJ", "h_front", "回ごとの h（前側） と 日射（6日）"),
    cluster_tests(wh, "wind", "h_front", "回ごとの h（前側） と 風速（6日）"),
])
CT.to_csv(OUT / "cluster_tests.csv", index=False)
print("\n== 日ごとのまとまりを考えた検定")
print(CT.round(3).to_string(index=False))

# ---------------- 図K ----------------
BLUE, ORANGE, GRAY, INK2 = "#2a78d6", "#eb6834", "#b9b7ae", "#52514e"
plt.rcParams.update({"font.family": "Hiragino Sans", "font.size": 10, "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(1, 3, figsize=(14, 4.6), gridspec_kw={"width_ratios": [1.25, 1, 1]})
# (a)：シナリオごとの、前側の h の中央値と95%範囲
a = ax[0]
order = list(SCEN)
for i, sc in enumerate(order):
    v = DR[DR.scenario == sc]["h_前側"].values
    lo, hi, med = np.percentile(v, [2.5, 97.5]).tolist() + [np.median(v)]
    col = BLUE if sc.startswith("ALL") else INK2
    a.plot([lo, hi], [i, i], color=col, lw=3 if sc.startswith("ALL") else 2, solid_capstyle="round")
    a.plot(med, i, "o", color=col, ms=7, mec="white", mew=1.5)
a.axvline(base["h_前側"], color=GRAY, ls="--", lw=1)
a.set_yticks(range(len(order)), [SCEN[s] for s in order]); a.invert_yaxis()
a.set_xlabel("前側の h [W/(m²K)]（点は中央値、線は95%の範囲）")
a.set_title("(a) 誤差の源ごとの h のぶれ（破線は今の値）", fontsize=10, loc="left")
# (b)：すべて同時のときの dR2 の分布（0 より右なら、湿球温度の方が良い）
a = ax[1]
g = DR[DR.scenario == "ALL"]
for col, side in ((BLUE, "前側"), (ORANGE, "後側")):
    a.hist(g[f"dR2_{side}"], bins=60, color=col, alpha=0.6, label=f"{side}（湿球の方が良い割合 {(g[f'dR2_{side}'] > 0).mean():.0%}）")
a.axvline(0, color=INK2, lw=1)
a.set_xlabel("R²（湿球温度の式） − R²（気温の式）"); a.set_ylabel("回数")
a.set_title("(b) 湿球温度で説明できるという判断（すべて同時）", fontsize=10, loc="left"); a.legend(fontsize=8, frameon=False)
# (c)：日ごとの h（前側）の95%範囲と今の値
a = ax[2]
for i, d in enumerate(days):
    v = g[f"h_前側_{d}"].values
    lo, hi = np.percentile(v, [2.5, 97.5])
    a.plot([i, i], [lo, hi], color=BLUE, lw=3, solid_capstyle="round")
    a.plot(i, base[f"h_前側_{d}"], "o", color=INK2, ms=6, mec="white", mew=1.2)
a.set_xticks(range(D), [d[5:].replace("-", "/").lstrip("0").replace("/0", "/") for d in days])
a.set_ylabel("日ごとの h（前側） [W/(m²K)]")
a.set_title("(c) 日ごとの h（点は今の値、線は95%の範囲）", fontsize=10, loc="left")
fig.tight_layout(); fig.savefig(FIG / "K_uncertainty.png", dpi=150); plt.close(fig)
print("図: results/figures/K_uncertainty.png")
