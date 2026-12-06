"""9/26 を色々な視点で見るためのデータを作る（可視化ページ用 JSON）

出力: 元データのフォルダの viz_0926/data_0926.json（リポジトリの外）
- day:   9/26 の時系列（GL840 5秒中央値、温湿度計10秒）
- spray: 9/26 の噴霧区間（11_checks.py と同じ検出結果）と、ほかの日の噴霧区間
- align: 噴霧開始で揃えた前側・後側の熱流束（全7日、10秒）
- ev:    噴霧回ごとの要約（全7日、位置ごと）
- jma:   気象庁の時別値（実験時間帯）。風・気温・湿度は堺、日射・日照は大阪
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mistlib import REPO, ROOT, read_gl840, read_env, wet_bulb  # noqa: E402

OUT = REPO / "results/csv"
DATE = "2025-09-26"
OUTDIR = ROOT / "viz_0926"  # 生データ由来なのでリポジトリの外に出す
FRONT, BACK = [1, 2, 7, 8], [3, 4, 5, 6]

# 11_checks.py で熱流束の立ち上がり・立ち下がりから検出した 9/26 の噴霧区間
ON26 = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
        ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]


# 数値の並びを、小数 n 桁に丸めたリストにする（NaN や無限大は JSON の null にする）
def r(x, n=2):
    a = np.asarray(x, dtype=float)
    return [None if not np.isfinite(v) else round(float(v), n) for v in a]


# 時刻の並びを「時:分:秒」の文字列のリストにする
def hhmmss(ts):
    return [t.strftime("%H:%M:%S") for t in ts]


# ---------------- 9/26 の時系列 ----------------
g = read_gl840(DATE)
# 熱流束と温度は5秒ごとの中央値にして、ページで描く点を減らす
g5 = g.resample("5s").median()
# 噴霧の検出に使った信号：前側平均を10秒中央値にし、20秒（2点）の差をとる
diff20 = g[[f"q{j}" for j in FRONT]].mean(axis=1).resample("10s").median().diff(2)
# 5秒の時刻に合わせる（いちばん近い10秒の値のうち、5秒以内のもの）
diff20 = diff20.reindex(g5.index, method="nearest", tolerance=pd.Timedelta("5s"))
env = read_env(DATE)
day = {"t": hhmmss(g5.index), "diff20": r(diff20, 1)}
for j in range(1, 9):
    day[f"q{j}"] = r(g5[f"q{j}"], 1)
    day[f"T{j}"] = r(g5[f"T{j}"], 2)
envd = {}
# 温湿度計ごとに、記録の前後5分までの気温・湿度と、そこから求めた湿球温度
for k, e in env.items():
    e = e[(e.index >= g.index[0] - pd.Timedelta("5min")) & (e.index <= g.index[-1] + pd.Timedelta("5min"))]
    wb = wet_bulb(e.air.values, e.rh.clip(upper=99).values)
    envd[k] = {"t": hhmmss(e.index), "air": r(e.air, 1), "rh": r(e.rh, 0), "twb": r(wb, 2)}
day["env"] = envd

# ---------------- 噴霧区間 ----------------
feat = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"])
runs = feat.drop_duplicates(["date", "run"])[["date", "run", "t_on", "t_off", "dur_min", "dist", "Ta", "RH", "Twb", "amb"]]
sprays = []
# ほかの日の噴霧区間：開始・停止の時刻、長さ（分）、前の噴霧の停止からの間隔（分）、距離
for date, gr in runs.groupby("date"):
    gr = gr.sort_values("t_on")
    prev = None
    for _, e in gr.iterrows():
        sprays.append(dict(date=date, run=int(e.run), on=e.t_on.strftime("%H:%M:%S"), off=e.t_off.strftime("%H:%M:%S"),
                           dur=round((e.t_off - e.t_on).total_seconds() / 60, 1),
                           gap=None if prev is None else round((e.t_on - prev).total_seconds() / 60, 1),
                           dist=None if pd.isna(e.dist) else float(e.dist)))
        prev = e.t_off
prev = None
# 9/26 は、検出した区間を同じ形で加える
for k, (a, b) in enumerate(ON26, 1):
    t0, t1 = pd.Timestamp(f"{DATE} {a}"), pd.Timestamp(f"{DATE} {b}")
    sprays.append(dict(date=DATE, run=k, on=a, off=b, dur=round((t1 - t0).total_seconds() / 60, 1),
                       gap=None if prev is None else round((t0 - prev).total_seconds() / 60, 1), dist=None))
    prev = t1

# ---------------- 噴霧開始で揃えた応答 ----------------
lag = np.arange(-180, 15 * 60 + 1, 10)  # 秒
align = []
cache = {}


# GL840 のデータは日ごとに一度だけ読み、2回目からは読んだものを使う
def gl(date):
    if date not in cache:
        cache[date] = read_gl840(date)
    return cache[date]


# 噴霧開始 t0 を0として、−3分〜+15分を10秒おきに、前側・後側の熱流束と前側の温度の平均を取り出す（10秒の移動中央値）。
# 噴霧前（開始90〜10秒前）の熱流束の中央値も添える
def aligned(date, t0, t1, run):
    d = gl(date)
    qf = d[[f"q{j}" for j in FRONT]].mean(axis=1)
    qb = d[[f"q{j}" for j in BACK]].mean(axis=1)
    tf = d[[f"T{j}" for j in FRONT]].mean(axis=1)
    out = {}
    for name, s in (("qf", qf), ("qb", qb), ("Tf", tf)):
        s10 = s.rolling(10, center=True, min_periods=5).median()
        v = s10.reindex(t0 + pd.to_timedelta(lag, unit="s"), method="nearest", tolerance=pd.Timedelta("2s")).values
        out[name] = r(v, 1 if name != "Tf" else 2)
    base_f = np.nanmedian(qf[t0 - pd.Timedelta("90s"): t0 - pd.Timedelta("10s")])
    base_b = np.nanmedian(qb[t0 - pd.Timedelta("90s"): t0 - pd.Timedelta("10s")])
    align.append(dict(date=date, run=run, dur=round((t1 - t0).total_seconds() / 60, 1),
                      base_f=round(float(base_f), 1), base_b=round(float(base_b), 1), **out))


# ほかの日のすべての回と、9/26 の回をそろえる
for _, e in runs.iterrows():
    aligned(e.date, e.t_on, e.t_off, int(e.run))
for k, (a, b) in enumerate(ON26, 1):
    aligned(DATE, pd.Timestamp(f"{DATE} {a}"), pd.Timestamp(f"{DATE} {b}"), k)

# ---------------- 噴霧回ごとの要約（位置ごと） ----------------
# 窓は 11_checks.py と同じ：開始90秒後〜終了10秒前の中央値
ev = []
hp = pd.read_csv(OUT / "h_wet_by_pos.csv").set_index("pos")
# 噴霧中（開始90秒後〜停止10秒前）と噴霧前（開始90〜10秒前）の中央値を、位置ごとに求める
for _, e in runs.iterrows():
    d = gl(e.date)
    w = d[e.t_on + pd.Timedelta("90s"): e.t_off - pd.Timedelta("10s")]
    pre = d[e.t_on - pd.Timedelta("90s"): e.t_on - pd.Timedelta("10s")]
    for j in range(1, 9):
        ev.append(dict(date=e.date, run=int(e.run), pos=j, q=w[f"q{j}"].median(), Ts=w[f"T{j}"].median(),
                       q0=pre[f"q{j}"].median(), Ta=e.Ta, RH=e.RH, Twb=e.Twb))
d = gl(DATE)
# 9/26 は、外気を C の温湿度計の値（噴霧開始5分前〜停止の中央値）から求める
for k, (a, b) in enumerate(ON26, 1):
    t0, t1 = pd.Timestamp(f"{DATE} {a}"), pd.Timestamp(f"{DATE} {b}")
    amb = env["C"][t0 - pd.Timedelta("5min"): t1]
    Ta, RH = amb.air.median(), amb.rh.median()
    Twb = float(wet_bulb(Ta, RH))
    w = d[t0 + pd.Timedelta("90s"): t1 - pd.Timedelta("10s")]
    pre = d[t0 - pd.Timedelta("90s"): t0 - pd.Timedelta("10s")]
    for j in range(1, 9):
        ev.append(dict(date=DATE, run=k, pos=j, q=w[f"q{j}"].median(), Ts=w[f"T{j}"].median(),
                       q0=pre[f"q{j}"].median(), Ta=Ta, RH=RH, Twb=Twb))
ev = pd.DataFrame(ev)
# 09_h_wet.py で求めた位置ごとの h で、q = h(Ts − Twb) の予測を付ける
ev["h_pos"] = ev.pos.map(hp.h_wet)
ev["pred"] = ev.h_pos * (ev.Ts - ev.Twb)
# 表を列ごとのリストにして、JSON に入れる形にする
evj = {c: (r(ev[c], 2) if ev[c].dtype.kind == "f" else ev[c].tolist()) for c in ev.columns}

# ---------------- 気象庁（時別値）：風・気温・湿度は堺、日射・日照は大阪 ----------------
jh = pd.read_csv(OUT / "jma_osaka_hourly.csv")[["date", "時", "全天 日射量 (MJ/㎡)", "日照 時間 (h)"]].merge(
    pd.read_csv(OUT / "jma_sakai_hourly.csv")[["date", "時", "風向・風速(m/s)_風速", "気温 (℃)", "湿度 (％)"]],
    on=["date", "時"], how="left", validate="1:1")
# 実験の時間帯（11〜16時）だけ残す
jh = jh[jh["時"].between(11, 16)]
jma = []
for _, x in jh.iterrows():
    jma.append(dict(date=x.date, hour=int(x["時"]), rad=pd.to_numeric(x["全天 日射量 (MJ/㎡)"], errors="coerce"),
                    wind=pd.to_numeric(x["風向・風速(m/s)_風速"], errors="coerce"),
                    sun=pd.to_numeric(x["日照 時間 (h)"], errors="coerce"),
                    Ta=pd.to_numeric(x["気温 (℃)"], errors="coerce"), RH=pd.to_numeric(x["湿度 (％)"], errors="coerce")))
jma = pd.DataFrame(jma)
jmaj = {c: (r(jma[c], 2) if jma[c].dtype.kind == "f" else jma[c].tolist()) for c in jma.columns}

# 前側・後側の h の平均と、位置ごとの h をページに渡す
h_front = float(hp.loc[FRONT, "h_wet"].mean())
h_back = float(hp.loc[BACK, "h_wet"].mean())
out = dict(day=day, sprays=sprays, lag=lag.tolist(), align=align, ev=evj, jma=jmaj,
           h={"front": round(h_front, 2), "back": round(h_back, 2),
              "pos": {int(k): round(float(v), 2) for k, v in hp.h_wet.items()}})
OUTDIR.mkdir(exist_ok=True)
(OUTDIR / "data_0926.json").write_text(json.dumps(out, ensure_ascii=False, allow_nan=False))
print("written", (OUTDIR / "data_0926.json").stat().st_size, "bytes; h_front", round(h_front, 2), "h_back", round(h_back, 2))

# 確認用の要約
ev["side"] = np.where(ev.pos.isin(FRONT), "前", "後")
s = ev.groupby(["date", "side"]).agg(q=("q", "mean"), pred=("pred", "mean"), dq=("q", lambda x: np.nan)).q.unstack()
print(ev.groupby(["date", "side"])[["q", "pred", "q0"]].mean().round(1).unstack().to_string())
