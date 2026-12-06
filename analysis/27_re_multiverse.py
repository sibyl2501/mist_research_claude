"""再解析 A4：マルチバース分析（解析の分かれ道をすべて組み合わせて、主な数値がどれだけ動くかを見る）（2026-12-05）

分かれ道（3×3×3×2×2×2×2 = 432通り）
  days   : 晴れの7日（卒論） / 8/1 を除く6日（メモなしの日を除く） / 9/26 を含む8日
  bfront : 容器Bの前後＝今の決め方（P7・P8 が前） / 旧凡例（P5・P6 が前。8/1 は今と同じ） / 容器Aだけ
  start  : 噴霧開始 1分後 / 2分後（卒論） / 3分後 から
  amb    : 外気＝卒論の外気計（自動選択） / 気象庁 堺の10分値
  wbf    : 湿球温度＝Stull の式（卒論） / 気圧を入れた厳密な計算
  zero   : 熱流束のゼロ点＝補正しない（卒論） / 室内2日のゼロ点（位置ごとの平均）で補正
  weight : 系列ごとに等しい重み（卒論） / 点ごとに等しい重み
見る数値（前側）
  h_front   : 前側まとめの h（原点を通る比例、09_h_wet.py と同じ）
  R2_wb, R2_db, R2_dbi, R2_two : 1日抜きの R²（湿球温度、気温、気温・切片、2項）
  win_dbi, win_two : 抜いた日ごとに、湿球温度の式が勝った日の割合
  ratio_ba  : 2項の式の b/a（位置ごとの値の中央値）
  h_day_min, h_day_max : 日ごとの h（前側の位置平均）の範囲
出力: re_multiverse.csv, figures/reanalysis/re_multiverse.png
"""
import itertools

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from reanalib import D26, FIG, MAIN7, OUT, r2_rmse, wls

plt.rcParams["font.family"] = "Hiragino Sans"
plt.rcParams["font.size"] = 13
P = pd.read_csv(OUT / "re_panel.csv")
R = pd.read_csv(OUT / "re_runs.csv")
Z = pd.read_csv(OUT / "indoor_phases.csv").groupby("pos").zero.mean()   # 位置ごとのゼロ点 [W/m²]（負の値）
SWAPPED = {"2025-08-01"}  # 8/1 は読み込み時に B の前後を入れ替え済み（mistlib.SWAP_B）。旧凡例の前は今と同じ

# 開始1分後からの点を取っておき（分かれ道 start で絞る）、回ごとの外気の値を付ける
base = P[(P.t_rel >= 60) & (P.t_post <= -10)].dropna(subset=["q", "Ts"]).merge(
    R[["date", "run", "Ta", "RH", "Twb", "Twb_exact", "Ta_jma", "RH_jma", "Twb_jma", "Twb_jma_exact"]], on=["date", "run"])

# 分かれ道ごとの選択肢
DAYS = {"7日": MAIN7, "8/1除く6日": [d for d in MAIN7 if d != "2025-08-01"], "9/26含む8日": MAIN7 + [D26]}
BFRONT = ["今の決め方", "旧凡例", "Aだけ"]
STARTS = [60, 120, 180]
AMB = ["外気計", "気象庁"]
WBF = ["Stull", "厳密"]
ZERO = ["なし", "室内"]
WEIGHT = ["系列", "点"]


def front_positions(df, bfront):
    """前側の位置（P1..P8 の番号）を、日ごとに返す"""
    if bfront == "今の決め方":
        return df.pos.isin([1, 2, 7, 8])
    if bfront == "Aだけ":
        return df.pos.isin([1, 2])
    old = np.where(df.date.isin(SWAPPED), df.pos.isin([1, 2, 7, 8]), df.pos.isin([1, 2, 5, 6]))
    return pd.Series(old, index=df.index)


def lodo(M, cols, days):
    """前側の位置ごとの係数で1日抜きの予測"""
    pred = pd.Series(np.nan, index=M.index)
    for day in days:
        for j in M.pos.unique():
            tr = M[(M.date != day) & (M.pos == j)]
            te = M[(M.date == day) & (M.pos == j)]
            if len(te) and len(tr):
                pred[te.index] = te[cols].values @ wls(tr[cols].values, tr.q.values, tr.w.values)
    return pred


rows = []
# 7つの分かれ道の選択肢をすべて組み合わせ（432通り）、1通りずつ解析をやり直す
combos = list(itertools.product(DAYS, BFRONT, STARTS, AMB, WBF, ZERO, WEIGHT))
for n, (dk, bf, st, amb, wbf, zero, wt) in enumerate(combos):
    days = DAYS[dk]
    M = base[base.date.isin(days) & (base.t_rel >= st)].copy()
    if zero == "室内":  # ゼロ点はセンサー（位置の番号）ごとなので、位置を付け替える前に補正する
        M["q"] = M.q - M.pos.map(Z)
    M = M[front_positions(M, bf).values].copy()
    if bf == "旧凡例":  # 8/1 以外の P5・P6 を「容器Bの前」として P7・P8 の番号に揃える（どの日も同じ ch5・6 のセンサー）
        mv = ~M.date.isin(SWAPPED) & M.pos.isin([5, 6])
        M.loc[mv, "pos"] = M.loc[mv, "pos"] + 2
    # 外気の値（外気計か気象庁か）と、湿球温度の計算方法（Stull か厳密か）を選ぶ
    if amb == "外気計":
        M["Ta_"] = M.Ta
        M["Twb_"] = M.Twb if wbf == "Stull" else M.Twb_exact
    else:
        M["Ta_"] = M.Ta_jma
        M["Twb_"] = M.Twb_jma if wbf == "Stull" else M.Twb_jma_exact
    # 重み：系列ごとに等しく（合計1）するか、点ごとに等しく（すべて1）するか
    M["w"] = 1 / M.groupby(["date", "run", "pos"]).q.transform("size") if wt == "系列" else 1.0
    # 説明変数：xw＝Ts − Twb、xd＝Ts − Ta、dep＝Ta − Twb、one＝切片
    M["xw"], M["xd"], M["dep"], M["one"] = M.Ts - M.Twb_, M.Ts - M.Ta_, M.Ta_ - M.Twb_, 1.0
    M = M.reset_index(drop=True)
    # 前側まとめの h（原点を通る重み付きの比例）
    h_front = np.sum(M.w * M.xw * M.q) / np.sum(M.w * M.xw ** 2)
    out = dict(days=dk, bfront=bf, start=st, amb=amb, wbf=wbf, zero=zero, weight=wt, n_pts=len(M), h_front=h_front)
    # 湿球・気温・気温＋切片・2項の4つの式で1日抜きの予測をし、R² を求める
    preds = {k: lodo(M, c, days) for k, c in [("wb", ["xw"]), ("db", ["xd"]), ("dbi", ["one", "xd"]), ("two", ["xd", "dep"])]}
    for k, p in preds.items():
        out[f"R2_{k}"] = r2_rmse(M.q, p, M.w)[0]
    # 抜いた日ごとの RMSE を比べ、湿球温度の式が勝った日の割合を求める
    rm = {k: [np.sqrt(np.average((M.q[M.date == d] - p[M.date == d]) ** 2, weights=M.w[M.date == d])) for d in days] for k, p in preds.items()}
    out["win_dbi"] = np.mean(np.array(rm["wb"]) < np.array(rm["dbi"]))
    out["win_two"] = np.mean(np.array(rm["wb"]) < np.array(rm["two"]))
    ratios = []
    # 位置ごとに2項の式を当てはめ、b/a の中央値を求める
    for j in M.pos.unique():
        s = M[M.pos == j]
        a, b = wls(s[["xd", "dep"]].values, s.q.values, s.w.values)
        ratios.append(b / a)
    out["ratio_ba"] = float(np.median(ratios))
    # 日 × 位置ごとの h を求め、日ごとに位置で平均する
    hd = M.groupby(["date", "pos"]).apply(lambda s: np.sum(s.w * s.xw * s.q) / np.sum(s.w * s.xw ** 2), include_groups=False).groupby("date").mean()
    out["h_day_min"], out["h_day_max"] = hd.min(), hd.max()
    rows.append(out)
    if n % 50 == 0:
        print(n, "/", len(combos))
U = pd.DataFrame(rows)
U["dR2_wb_db"] = U.R2_wb - U.R2_db
U["dR2_wb_dbi"] = U.R2_wb - U.R2_dbi
U["dR2_wb_two"] = U.R2_wb - U.R2_two
U.to_csv(OUT / "re_multiverse.csv", index=False)

pd.set_option("display.width", 220)
# 卒論と同じ組み合わせ（7日・今の決め方・2分後・外気計・Stull・補正なし・系列の重み）
spec0 = (U.days == "7日") & (U.bfront == "今の決め方") & (U.start == 120) & (U.amb == "外気計") & (U.wbf == "Stull") & (U.zero == "なし") & (U.weight == "系列")
print("卒論の組み合わせ:\n", U[spec0].round(3).T.to_string())
cols = ["h_front", "R2_wb", "R2_db", "R2_dbi", "R2_two", "dR2_wb_dbi", "dR2_wb_two", "win_dbi", "win_two", "ratio_ba", "h_day_min", "h_day_max"]
print("\n全432通りの分布:")
print(U[cols].describe(percentiles=[0.025, 0.5, 0.975]).round(3).T.to_string())
print("\n湿球温度の式が 気温・切片 より R² が高い割合:", (U.dR2_wb_dbi > 0).mean().round(3),
      " 2項より高い割合:", (U.dR2_wb_two > 0).mean().round(3), " 気温（原点）より高い割合:", (U.dR2_wb_db > 0).mean().round(3))
print("b/a > 1 の割合:", (U.ratio_ba > 1).mean().round(3))
# 分かれ道ごとの効き（各数値の、選択肢ごとの中央値）
for c in ["h_front", "dR2_wb_dbi", "dR2_wb_two", "ratio_ba"]:
    print(f"\n== {c}: 分かれ道ごとの中央値")
    for k in ["days", "bfront", "start", "amb", "wbf", "zero", "weight"]:
        print(" ", k, U.groupby(k)[c].median().round(3).to_dict())

# ---------------- 図：4つの数値の分布と、分かれ道ごとの中央値 ----------------
fig, axes = plt.subplots(2, 2, figsize=(11, 6.4))
axes = axes.ravel()
items = [("h_front", "前側の h [W/(m²K)]", None), ("dR2_wb_dbi", "R²(湿球) − R²(気温・切片)", 0),
         ("dR2_wb_two", "R²(湿球) − R²(2項)", 0), ("ratio_ba", "2項の式の b/a", 1)]
for ax, (c, lab, ref) in zip(axes, items):
    # はみ出した値（両端0.5%）は端に寄せてからヒストグラムを描く。黒線は卒論の組み合わせ、赤い破線は比べる基準の値
    v = U[c].clip(U[c].quantile(0.005), U[c].quantile(0.995))
    ax.hist(v, bins=30, color="#8fb9b2", edgecolor="white")
    ax.axvline(U.loc[spec0, c].iloc[0], color="#172B36", lw=1.6, label="卒論の組み合わせ")
    if ref is not None:
        ax.axvline(ref, color="#B03A5B", lw=1.0, ls="--")
    ax.set_xlabel(lab, fontsize=13)
    ax.set_yticks([])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
axes[0].legend(fontsize=11, frameon=False)
fig.tight_layout()
fig.savefig(FIG / "re_multiverse.png", dpi=200)
print("saved")
