"""熱流束センサーの感度定数と位置の対応の確認（2026-12-03）

経緯
  mistlib.py の感度定数8個は、2025年に撮ったセンサーのラベル写真を見て、ユーザーが写真の順に打ち込んだもの
  （本人の回答、2026-12-03）。値はラベルと一致する。並び（どの組がどのセンサーか）は写真の順なので、
  それが GL840 の組の順と同じかは記録からは分からない。
  同じく2025年の写真で、ケーブルに巻いたテープに GL840 のチャンネル番号らしき数字が書かれていたものが3本ある。
  GL840 は CH(2j−1) が温度、CH(2j) が熱流束の電圧なので、「3,4」は第2組、「9,10」は第5組、「11,12」は第6組にあたる。

  センサー（ラベルの値, mV/(W/m²)）とテープ
    6410-557 0.00978 / 6410-561 0.00985「9,10」/ 6410-931 0.01145 / 6410-558 0.00985 /
    5802-545 0.00971「11,12」/ 5802-544 0.01073 / 5802-546 0.01056 / 6410-559 0.00975「3,4」

1. 室内の一様な状態での確認
  室内測定（10/24・10/28）には、8位置の熱流束がほぼ同じになる状態がある（05_indoor.py の 10/24 第2段・10/28 第1段）。
  8位置に同じ熱流束が流れていれば、出力電圧 V_j は位置 j のセンサーの感度に比例する。
  そこで、8個の感度のあらゆる並び（40,320通り、値の重複を除くと20,160通り）について、V_j / S_j のばらつき
  （変動係数、2つの段の平均）を求め、今の並びが何番目に均一かを調べる。
  結果：今の並び（変動係数0.030）より均一な並びは0.18%しかなく、それらはすべて 931 を第3組、544・546 を第6・7組に置く。
  931 を第3組以外に置くと、最良でも0.040。残り5本（0.00971〜0.00985）は値が1.5%しか違わず、データでは並びを決められない。
  テープ「3,4」（559 を第2組）と「9,10」（561 を第5組）はこれと矛盾しないが、「11,12」（545 を第6組）は矛盾する
  （545 の写真は、ラベルとテープが同じケーブルか断言できなかった）。

2. 並びを変えたときの h
  21_uncertainty_mc.py と同じ解析（09_h_wet.py と同じ噴霧中の点、原点を通る重み付きの比例、1日抜きの交差検証）を、
  次の並びでやり直す。熱流束は位置ごとに q = V/S なので、別の並びでは q に S_今 / S_新 をかけ直せばよい。
    室内データに合う並び：1. の結果から、931 を第3組、544・546 を第6・7組に置き、残り5本を残りの組に並べる（240通り）
    室内データ＋テープ2本：上に加えて、559 を第2組、561 を第5組に置く（12通り）
    テープ3本（参考）：559 第2組、561 第5組、545 第6組に固定し、残り5本を並べる（120通り）

出力: results/csv/sensor_order_indoor.csv（1. の位置ごとの電圧比）, results/csv/sensor_order_check.csv（2. の並びごとの結果）,
      results/csv/sensor_order_summary.csv（2. の範囲）
"""
import itertools

import numpy as np
import pandas as pd

from mistlib import REPO, S

OUT = REPO / "results/csv"
FRONT = np.array([1, 2, 7, 8])

LABELS = pd.DataFrame([
    ("6410-557", 0.00978, ""), ("6410-561", 0.00985, "9,10"), ("6410-931", 0.01145, ""), ("6410-558", 0.00985, ""),
    ("5802-545", 0.00971, "11,12"), ("5802-544", 0.01073, ""), ("5802-546", 0.01056, ""), ("6410-559", 0.00975, "3,4"),
], columns=["sensor", "S", "tape"])
NAMES = LABELS.sensor.tolist()
SEN = LABELS.set_index("sensor").S
# 写真の順に打ち込んだので、コードの並びは写真の順と同じはず
assert np.allclose(LABELS.S.values, S), "mistlib.py の感度定数がラベルの写真の順と一致しない"

# ---------- 1. 室内の一様な状態 ----------
UNIFORM = [("2025-10-24", 2), ("2025-10-28", 1)]
ind = pd.read_csv(OUT / "indoor_phases.csv")
# 一様な2つの段の、位置ごとの出力電圧 V = q × S（今の並びの感度で熱流束に直す前の値に戻す）
V = [ind[(ind.date == a) & (ind.phase == b)].sort_values("pos").q.values * S for a, b in UNIFORM]  # mV


# 感度の並び Sn で V/S に直したときの、8位置のばらつき（変動係数）を2つの段で平均して返す。小さいほど均一
def spread(Sn):
    Sn = np.asarray(Sn)
    return float(np.mean([np.std(v / Sn) / np.mean(v / Sn) for v in V]))


# 8個の感度のすべての並び（8! = 40,320通り）について、ばらつきを計算する
perms = list(itertools.permutations(range(8)))
score = np.array([spread(S[list(p)]) for p in perms])
s_now = spread(S)
# 今の並びより均一な並びの割合
frac_better = float(np.mean(score < s_now - 1e-12))
# 今の並びと同じか、それより均一な並び（重複込み）で、各組に来るセンサーの割合
top = [perms[i] for i in np.where(score <= s_now + 1e-12)[0]]
pinned = {j + 1: pd.Series([NAMES[p[j]] for p in top]).value_counts(normalize=True) for j in range(8)}
alt931 = float(score[[NAMES[p[2]] != "6410-931" for p in perms]].min())  # 931 が第3組でない並びの最良

# 位置ごとに、電圧の比・今の感度の比・より均一な並びで最も多く来るセンサーを表にする
ratio = pd.DataFrame({"pos": range(1, 9),
                      **{f"V比_{a[5:]}_{b}段": v / v.mean() for (a, b), v in zip(UNIFORM, V)},
                      "V比_平均": np.mean([v / v.mean() for v in V], axis=0),
                      "S比_今の並び": S / S.mean(), "今の並びのセンサー": NAMES,
                      "より均一な並びで最も多いセンサー": [pinned[j].index[0] for j in range(1, 9)],
                      "その割合": [pinned[j].iloc[0] for j in range(1, 9)]})
ratio.to_csv(OUT / "sensor_order_indoor.csv", index=False, float_format="%.4g")

print("1. 室内の一様な状態（10/24 第2段、10/28 第1段）")
print("   今の並びの V/S の変動係数 %.3f。これより均一な並びは全体の %.2f%%" % (s_now, 100 * frac_better))
print("   今の並びと同じか、より均一な並び %d 通り（重複込み）のすべてで、931 は第3組、544・546 は第6・7組：%s" % (
    len(top), all(NAMES[p[2]] == "6410-931" and {NAMES[p[5]], NAMES[p[6]]} == {"5802-544", "5802-546"} for p in top)))
print("   931 を第3組以外に置いた並びの最良の変動係数 %.3f" % alt931)
print(ratio.round(3).to_string(index=False))

# ---------- 2. 並びを変えたときの h（21_uncertainty_mc.py と同じ解析、乱数なし） ----------
M = pd.read_csv(OUT / "mist_phase_points.csv", parse_dates=["time"])
M = M.sort_values(["date", "run", "pos", "time"]).reset_index(drop=True)
days = sorted(M.date.unique()); D = len(days)
day_id = M.date.map({d: i for i, d in enumerate(days)}).values
pos_id = M.pos.values - 1
is_front = np.isin(M.pos.values, FRONT)
w, q0, Ts, Ta, Twb = M.w.values, M.q.values, M.Ts.values, M.Ta.values, M.Twb.values


# 21_uncertainty_mc.py の analyse と同じ計算（乱数なし）：h、1日抜きの R²、日ごとの h を求める
def analyse(q):
    out = {}
    for name, x in (("wb", Ts - Twb), ("db", Ts - Ta)):
        # 位置 × 日ごとに Σw·x·q と Σw·x² を足し上げ、その日を除いた和から1日抜きの h を求める
        g = pos_id * D + day_id
        sxy = np.bincount(g, w * x * q, minlength=8 * D).reshape(8, D)
        sxx = np.bincount(g, w * x ** 2, minlength=8 * D).reshape(8, D)
        h_loo = (sxy.sum(1, keepdims=True) - sxy) / (sxx.sum(1, keepdims=True) - sxx)
        pred = h_loo[pos_id, day_id] * x
        for side, sel in (("前側", is_front), ("後側", ~is_front)):
            y, ww, e = q[sel], w[sel], (q - pred)[sel]
            out[f"R2_{name}_{side}"] = 1 - np.sum(ww * e ** 2) / np.sum(ww * (y - np.average(y, weights=ww)) ** 2)
        if name == "wb":
            hp = sxy.sum(1) / sxx.sum(1)
            for j in range(8):
                out[f"h_P{j + 1}"] = hp[j]
            fr = FRONT - 1
            out["h_前側"] = sxy[fr].sum() / sxx[fr].sum()
            out["h_後側"] = sxy[[2, 3, 4, 5]].sum() / sxx[[2, 3, 4, 5]].sum()
            hd = sxy[fr].sum(0) / sxx[fr].sum(0)
            out["h_前側_日_最小"], out["h_前側_日_最大"] = hd.min(), hd.max()
    out["dR2_前側"] = out["R2_wb_前側"] - out["R2_db_前側"]
    out["dR2_後側"] = out["R2_wb_後側"] - out["R2_db_後側"]
    return out


# 感度の並びを S_new に変えたときの解析結果。q = V/S なので、q に S_今 / S_新 をかけ直す
def run(S_new):
    return analyse(q0 * (S / np.asarray(S_new))[pos_id])


def orders(groups):
    """groups: [(組のリスト, センサーのリスト), ...]。各グループの中でセンサーを組に並べる組み合わせをすべて返す"""
    choices = [list(itertools.permutations(sens)) for _, sens in groups]
    seen = set()
    for combo in itertools.product(*choices):
        names = [""] * 8
        for (pos, _), perm in zip(groups, combo):
            for j, s in zip(pos, perm):
                names[j - 1] = s
        Sn = np.array([SEN[s] for s in names])
        key = tuple(names)
        if key not in seen:
            seen.add(key)
            yield Sn, names


# 感度が 0.00971〜0.00985 の5本（値がほとんど同じで、データでは並びを決められない）
LOW5 = ["6410-557", "6410-561", "6410-558", "5802-545", "6410-559"]
# 確かめる並びのケース：[(組のリスト, そこに並べるセンサーのリスト), ...]
CASES = {
    "室内データに合う": [([3], ["6410-931"]), ([6, 7], ["5802-544", "5802-546"]), ([1, 2, 4, 5, 8], LOW5)],
    "室内データ＋テープ2本": [([3], ["6410-931"]), ([6, 7], ["5802-544", "5802-546"]), ([2], ["6410-559"]), ([5], ["6410-561"]),
                      ([1, 4, 8], ["6410-557", "6410-558", "5802-545"])],
    "テープ3本（参考）": [([2], ["6410-559"]), ([5], ["6410-561"]), ([6], ["5802-545"]),
                   ([1, 3, 4, 7, 8], ["6410-557", "6410-931", "6410-558", "5802-544", "5802-546"])],
}
# 今の並びと、各ケースのすべての並びで、解析をやり直す
base = run(S)
rows = [dict(case="今の並び", 室内の変動係数=s_now, **{f"P{j + 1}": NAMES[j] for j in range(8)}, **base)]
for case, groups in CASES.items():
    for Sn, names in orders(groups):
        rows.append(dict(case=case, 室内の変動係数=spread(Sn), **{f"P{j + 1}": names[j] for j in range(8)}, **run(Sn)))
R = pd.DataFrame(rows)
R.to_csv(OUT / "sensor_order_check.csv", index=False, float_format="%.5g")

METRICS = ["室内の変動係数", "h_前側", "h_後側", "h_前側_日_最小", "h_前側_日_最大", "R2_wb_前側", "R2_db_前側", "dR2_前側",
           "R2_wb_後側", "R2_db_後側", "dR2_後側"] + [f"h_P{j}" for j in range(1, 9)]
summ = []
# ケース × 指標ごとに、今の値と、並びを変えたときの最小・中央値・最大をまとめる
for case, g in R[R.case != "今の並び"].groupby("case", sort=False):
    for m in METRICS:
        now = s_now if m == "室内の変動係数" else base[m]
        summ.append(dict(case=case, n=len(g), metric=m, now=now, min=g[m].min(), median=g[m].median(), max=g[m].max()))
    for side in ("前側", "後側"):
        summ.append(dict(case=case, n=len(g), metric=f"湿球の方が良い割合_{side}", now=float(base[f"dR2_{side}"] > 0),
                         min=np.nan, median=(g[f"dR2_{side}"] > 0).mean(), max=np.nan))
SM = pd.DataFrame(summ)
SM.to_csv(OUT / "sensor_order_summary.csv", index=False, float_format="%.4g")

print("\n2. 並びを変えたときの h（今の並び：前側 %.2f、後側 %.2f）" % (base["h_前側"], base["h_後側"]))
show = SM[SM.metric.isin(["室内の変動係数", "h_前側", "h_後側", "h_前側_日_最小", "h_前側_日_最大", "dR2_前側", "dR2_後側",
                          "湿球の方が良い割合_前側", "湿球の方が良い割合_後側"])]
print(show.round(3).to_string(index=False))
