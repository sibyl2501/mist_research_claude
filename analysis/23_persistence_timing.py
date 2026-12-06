"""停止後の残存率は、噴霧の開始・停止の時刻のずれに対して頑健か（2026-12-03）

外部レビュー（ChatGPT）の指摘4への対応。21_uncertainty_mc.py では噴霧中の h だけを時刻をずらして計算し直した。
ここでは、10_persistence.py（晴れの6日）と 16_drying_0926.py（9/26）と同じ定義の停止後の量を、
噴霧の開始・停止をずらして元データから計算し直す。

  残存率 r(t) = 停止 t 分後の (q − q0) / 停止の90〜10秒前の (q − q0)（超過分が 20 W/m² を超える系列だけ）
  q0：6日は開始の180〜31秒前、9/26 は開始の90〜10秒前の中央値（1秒値）
  追加の放熱の比 = 停止後10分の超過熱量 / 噴霧中の超過熱量

ずらし方
  一律：すべての回の開始と停止を同じだけ（−20, −10, +10, +20 秒）ずらす
  日ごと：日ごとに ±20秒（一様分布）。開始と停止を同じだけ（21 の S5 と同じ）。1,000回
  回ごと：回ごとに、開始と停止を別々に ±20秒（21 の S5b と同じ、悲観的）。1,000回

見る量（卒論 第7章の数値）
  前側の残存率の中央値（1・3・5・8分後）、後側（1・3・5分後）、追加の放熱の比の中央値、
  8月に A前の3分後の残存率が0.1未満だった回の数、5分後の残存率と日射・乾燥度（気温 − 湿球温度）の順位相関、
  9/26 の5分後の残存率と、それが7日の中で最大か

出力: results/csv/persistence_timing.csv（ずらし方ごとの中央値と95%範囲）
"""
import numpy as np
import pandas as pd
from scipy import stats

from mistlib import REPO, read_gl840

OUT = REPO / "results/csv"
FRONT, BACK = [1, 2, 7, 8], [3, 4, 5, 6]
D26 = "2025-09-26"
rng = np.random.default_rng(20261205)
N_DRAW = 1000
SHIFT = 20

# ---------------- 元データ ----------------
f = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"])
ev = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first")).reset_index()
runs26 = pd.DataFrame([("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
                       ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")], columns=["on", "off"])
# 9/26 はメモがないので、熱流束から検出した区間を使う
ev26 = pd.DataFrame({"date": D26, "run": range(1, 7),
                     "t_on": pd.to_datetime(D26 + " " + runs26.on), "t_off": pd.to_datetime(D26 + " " + runs26.off)})
EV = pd.concat([ev, ev26], ignore_index=True).sort_values(["date", "t_on"]).reset_index(drop=True)
EV["is26"] = EV.date == D26
sec = lambda t: ((pd.DatetimeIndex(t) - pd.Timestamp("2025-01-01")) / pd.Timedelta("1s")).values  # noqa: E731  # 単位に依らず秒にする
EV["on"], EV["off"] = sec(EV.t_on), sec(EV.t_off)

# 日ごとに、1秒値と10秒中央値の時刻（秒）と8位置の熱流束を配列にしておく（くり返しの計算を速くするため）
DATA = {}
for date in EV.date.unique():
    d1 = read_gl840(date)
    d = d1.resample("10s").median()
    q = [f"q{j}" for j in range(1, 9)]
    DATA[date] = (sec(d1.index), d1[q].values, sec(d.index), d[q].values)

# 回ごとの条件（気温・湿球温度・日射）と、乾燥度 wbd（気温 − 湿球温度）を付ける
cond = pd.read_csv(OUT / "baseline_runs.csv").groupby(["date", "run"]).agg(
    Ta=("Ta", "first"), Twb=("Twb", "first"), G=("G", "first")).reset_index()
cond["wbd"] = cond.Ta - cond.Twb
EV = EV.merge(cond, on=["date", "run"], how="left")


# NaN を除いた中央値（全部が NaN のときの警告は出さない）
def _med(x, axis=0):
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            return np.nanmedian(x, axis=axis)


def persistence(d_on, d_off):
    """d_on, d_off：回ごとのずれ [秒]（EV の行の順）。回 × 位置の表を返す"""
    # ずらした後の開始・停止の時刻 [秒]
    on, off = EV.on.values + d_on, EV.off.values + d_off
    rows = []
    for date, idx in EV.groupby("date").indices.items():
        t1, Q1, t10, Q10 = DATA[date]
        ons = np.sort(on[idx])
        for i in idx:
            a, b = on[i], off[i]
            # 観測区間の終わり：停止の12分後、次の噴霧の30秒前、データの終わりのうち、いちばん早い時刻
            later = ons[ons > a]
            nxt = later[0] if len(later) else t10[-1] + 10
            end = min(b + 720, nxt - 30, t10[-1])
            # 噴霧前の熱流束 q0（1秒値）：9/26 は開始の90〜10秒前、ほかの6日は180〜31秒前の中央値
            if EV.is26[i]:
                q0 = _med(Q1[(t1 >= a - 90) & (t1 <= a - 10)])
            else:
                q0 = _med(Q1[(t1 >= a - 180) & (t1 <= a - 31)])
            # late：停止の90〜10秒前の超過分、post：停止後の超過分、mist：噴霧中の超過分（10秒値、8位置まとめて）
            late = _med(Q10[(t10 >= b - 90) & (t10 <= b - 10)]) - q0
            pm = (t10 >= b) & (t10 <= end)
            post = Q10[pm] - q0
            tt = (t10[pm] - b) / 60
            mist = Q10[(t10 >= a) & (t10 <= b)] - q0
            obs = (end - b) / 60
            for j in range(8):
                ok = late[j] > 20
                r = dict(i=i, date=date, run=EV.run[i], pos=j + 1, excess_end=late[j])
                # 残存率（停止直前の超過分が 20 W/m² 以下なら求めない）と、その1・3・5・8分後の中央値
                fr = post[:, j] / late[j] if ok else np.full(len(post), np.nan)
                for m in (1, 3, 5, 8):
                    sel = (tt >= m - 0.5) & (tt < m + 0.5)
                    r[f"frac_{m}min"] = _med(fr[sel]) if (sel.any() and np.isfinite(fr[sel]).any()) else np.nan
                # 超過熱量 [kJ/m²] = 超過分 × 10秒 の合計 ÷ 1000（停止後の分は、10分まで見られた回だけ）
                r["E_mist"] = np.nansum(mist[:, j]) * 10 / 1000
                r["E_post10"] = np.nansum(post[tt < 10, j]) * 10 / 1000 if obs >= 10 else np.nan
                rows.append(r)
    return pd.DataFrame(rows)


# 回 × 位置の表から、卒論 第7章で使う数値（残存率の中央値、放熱の比、8月の回の数、順位相関、9/26 の値）をまとめる
def metrics(P):
    out = {}
    s6 = P[P.date != D26]
    # 6日の前側で、停止直前の超過分が 20 W/m² を超える系列
    fr = s6[s6.pos.isin(FRONT) & (s6.excess_end > 20)].copy()
    for m in (1, 3, 5, 8):
        out[f"前側_r{m}"] = fr[f"frac_{m}min"].median()
    bk = s6[s6.pos.isin(BACK) & (s6.excess_end > 20)]
    for m in (1, 3, 5):
        out[f"後側_r{m}"] = bk[f"frac_{m}min"].median()
    ratio = (fr.E_post10 / fr.E_mist).dropna()
    out["放熱の比"], out["放熱の比_q1"], out["放熱の比_q3"] = ratio.median(), ratio.quantile(.25), ratio.quantile(.75)
    fr["box"] = np.where(fr.pos.isin([1, 2]), "A", "B")
    # 8月の回ごとに、A前（P1・P2）と B前（P7・P8）の3分後の残存率を平均し、条件に当てはまる回を数える
    aug = fr[fr.date.str.startswith("2025-08")].groupby(["date", "run", "box"]).frac_3min.mean().unstack()
    out["8月_A前r3<0.1_回"] = int((aug.A < 0.1).sum())
    out["8月_比べた回"] = int(aug.A.notna().sum())
    out["8月_B前r3>=0.3_回"] = int((aug.B >= 0.3).sum())
    out["8月_B比べた回"] = int(aug.B.notna().sum())
    # 回ごと（前側の平均、9/26 を含む7日）
    f7 = P[P.pos.isin(FRONT) & (P.excess_end > 20)]
    byrun = f7.groupby("i")[["frac_5min"]].mean().join(EV[["date", "G", "wbd"]]).dropna(subset=["frac_5min"])
    b6 = byrun[byrun.date != D26]
    out["rho_r5_日射_7日"], out["p_r5_日射_7日"] = stats.spearmanr(byrun.G, byrun.frac_5min)
    out["rho_r5_日射_6日"], out["p_r5_日射_6日"] = stats.spearmanr(b6.G, b6.frac_5min)
    out["rho_r5_乾燥度_7日"], out["p_r5_乾燥度_7日"] = stats.spearmanr(byrun.wbd, byrun.frac_5min)
    out["rho_r5_乾燥度_6日"], out["p_r5_乾燥度_6日"] = stats.spearmanr(b6.wbd, b6.frac_5min)
    # 日ごとの5分後の残存率（回の中央値）と、9/26 が7日の中で最大か
    day = byrun.groupby("date").frac_5min.median()
    out["9/26_r5"] = day[D26]
    out["9/26_r5_ほかの日の最大"] = day.drop(D26).max()
    out["9/26_が最大"] = float(day.idxmax() == D26)
    return out


# ---------------- 計算 ----------------
n = len(EV)
P0 = persistence(np.zeros(n), np.zeros(n))
# ずらさない場合が 10_persistence.py・16_drying_0926.py の結果と一致することを確かめる
ref = pd.read_csv(OUT / "persistence.csv")
chk = P0[P0.date != D26].merge(ref, on=["date", "run", "pos"], suffixes=("", "_ref"))
assert len(chk) == len(ref) and np.allclose(chk.frac_5min, chk.frac_5min_ref, equal_nan=True) \
    and np.allclose(chk.E_post10, chk.E_post10_kJ, equal_nan=True) and np.allclose(chk.E_mist, chk.E_mist_kJ)
ref26 = pd.read_csv(OUT / "drying_0926.csv")
chk26 = P0[P0.date == D26].merge(ref26, on=["date", "run", "pos"], suffixes=("", "_ref"))
assert np.allclose(chk26.frac_5min, chk26.frac_5min_ref, equal_nan=True)
base = metrics(P0)

rows = [dict(scenario="ずらさない", n=1, stat="値", **base)]
# 一律のずらし：すべての回を同じだけずらす
for s in (-20, -10, 10, 20):
    rows.append(dict(scenario=f"一律 {s:+d}秒", n=1, stat="値", **metrics(persistence(np.full(n, s), np.full(n, s)))))
day_id = EV.date.map({d: k for k, d in enumerate(EV.date.unique())}).values
# 乱数のずらし（日ごと・回ごと）を1000回くり返し、各数値の中央値と95%範囲、条件に当てはまった割合をまとめる
for name in ("日ごと ±20秒", "回ごと・開始と停止を別々 ±20秒"):
    draws = []
    for _ in range(N_DRAW):
        if name.startswith("日ごと"):
            dd = rng.uniform(-SHIFT, SHIFT, day_id.max() + 1)[day_id]
            draws.append(metrics(persistence(dd, dd)))
        else:
            draws.append(metrics(persistence(rng.uniform(-SHIFT, SHIFT, n), rng.uniform(-SHIFT, SHIFT, n))))
    Dr = pd.DataFrame(draws)
    for stat, fn in (("中央値", lambda c: c.median()), ("2.5%", lambda c: c.quantile(.025)), ("97.5%", lambda c: c.quantile(.975))):
        rows.append(dict(scenario=name, n=N_DRAW, stat=stat, **{k: fn(Dr[k]) for k in Dr.columns}))
    rows.append(dict(scenario=name, n=N_DRAW, stat="割合：9/26 が最大", **{"9/26_が最大": Dr["9/26_が最大"].mean()}))
    rows.append(dict(scenario=name, n=N_DRAW, stat="割合：日射の相関 p<0.05（6日）", **{"p_r5_日射_6日": (Dr["p_r5_日射_6日"] < 0.05).mean()}))
    rows.append(dict(scenario=name, n=N_DRAW, stat="割合：日射の相関 p<0.05（7日）", **{"p_r5_日射_7日": (Dr["p_r5_日射_7日"] < 0.05).mean()}))
T = pd.DataFrame(rows)
T.to_csv(OUT / "persistence_timing.csv", index=False, float_format="%.4g")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
show = ["前側_r1", "前側_r3", "前側_r5", "前側_r8", "後側_r1", "後側_r3", "後側_r5", "放熱の比", "8月_A前r3<0.1_回", "8月_比べた回",
        "8月_B前r3>=0.3_回", "8月_B比べた回", "rho_r5_日射_6日", "p_r5_日射_6日", "rho_r5_日射_7日", "p_r5_日射_7日",
        "rho_r5_乾燥度_6日", "p_r5_乾燥度_6日", "rho_r5_乾燥度_7日", "9/26_r5", "9/26_r5_ほかの日の最大", "9/26_が最大"]
print(T.set_index(["scenario", "stat"])[show].round(3).T.to_string())
