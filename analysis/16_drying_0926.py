"""9/26 は噴霧を止めた後の濡れ残りが乾きにくかったか（10_persistence.py と同じ定義で 9/26 を足す）

残存率 = 停止後の (q − q0) / 停止直前90〜10秒の (q − q0)、前側で超過分 > 20 W/m² の系列。
9/26 の q0 は 15_baseline_models.py と同じ（開始90秒前〜10秒前の中央値）。次の噴霧の30秒前までを使う。
出力: results/csv/drying_0926.csv（9/26 の回×位置）, results/csv/drying_by_run.csv（全7日の回ごと、前側平均）
"""
import numpy as np
import pandas as pd
from scipy import stats
from mistlib import REPO, read_gl840

OUT = REPO / "results/csv"
FRONT = [1, 2, 7, 8]
D26 = "2025-09-26"
R = pd.read_csv(OUT / "baseline_runs.csv")
runs26 = pd.DataFrame([("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
                       ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")], columns=["on", "off"])
d = read_gl840(D26).resample("10s").median()
rows = []
# 9/26 の噴霧回ごとに、停止後の残存率を求める（10_persistence.py と同じ方法）
for k, e in runs26.iterrows():
    t_on, t_off = pd.Timestamp(f"{D26} {e.on}"), pd.Timestamp(f"{D26} {e.off}")
    # 観測区間の終わり：停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻
    nxt = pd.Timestamp(f"{D26} {runs26.on[k + 1]}") if k + 1 < len(runs26) else d.index[-1] + pd.Timedelta("10s")
    end = min(t_off + pd.Timedelta("12min"), nxt - pd.Timedelta("30s"), d.index[-1])
    for j in FRONT:
        q0 = R[(R.date == D26) & (R.run == k + 1) & (R.pos == j)].q0.iloc[0]
        late = d[t_off - pd.Timedelta("90s"): t_off - pd.Timedelta("10s")][f"q{j}"].median() - q0
        post = d[t_off:end][f"q{j}"] - q0
        tt = (post.index - t_off).total_seconds() / 60
        r = dict(date=D26, run=k + 1, pos=j, excess_end=late, obs_min=(end - t_off).total_seconds() / 60)
        # 停止の1・3・5・8分後（前後30秒）の残存率の中央値。停止直前の超過分が 20 W/m² 以下なら求めない
        for m in (1, 3, 5, 8):
            sel = (tt >= m - 0.5) & (tt < m + 0.5)
            r[f"frac_{m}min"] = np.nanmedian(post.values[sel] / late) if (late > 20 and sel.any()) else np.nan
        rows.append(r)
X = pd.DataFrame(rows)
X.to_csv(OUT / "drying_0926.csv", index=False)
# ほかの6日の結果（10_persistence.py）と合わせ、回ごとに前側の平均をとって、その回の条件（気温・湿球温度・日射・風速）と並べる
P = pd.read_csv(OUT / "persistence.csv")
P = P[P.pos.isin(FRONT) & (P.excess_end > 20)]
allr = pd.concat([P[["date", "run", "pos", "frac_3min", "frac_5min", "obs_min"]], X[["date", "run", "pos", "frac_3min", "frac_5min", "obs_min"]]])
cond = R.groupby(["date", "run"]).agg(Ta=("Ta", "first"), Twb=("Twb", "first"), G=("G", "first"), V=("V", "first")).reset_index()
byrun = allr.groupby(["date", "run"])[["frac_3min", "frac_5min"]].mean().reset_index().merge(cond, on=["date", "run"])
# wbd：湿球温度差（Ta − Twb）
byrun["wbd"] = byrun.Ta - byrun.Twb
byrun.to_csv(OUT / "drying_by_run.csv", index=False)
pd.set_option("display.width", 200)
print("9/26 前側の残存率（回×位置、観測できた分）")
print(X.round(2).to_string(index=False))
print("\n日ごとの残存率（前側、回の平均の中央値）と条件")
print(byrun.groupby("date").agg(f3=("frac_3min", "median"), f5=("frac_5min", "median"), n=("frac_5min", "count"),
                                 wbd=("wbd", "mean"), G=("G", "mean"), V=("V", "mean")).round(2).to_string())
# 残存率(5分) と各条件のスピアマン順位相関を、7日と（9/26 を除いた）6日で求める
for c in ["wbd", "G", "V"]:
    s = byrun.dropna(subset=["frac_5min"])
    s6 = s[s.date != D26]
    print("残存率(5分) と %s：7日 rho=%.2f (p=%.3f, n=%d)／6日 rho=%.2f (p=%.3f)" % (c, *stats.spearmanr(s[c], s.frac_5min), len(s), *stats.spearmanr(s6[c], s6.frac_5min)))
