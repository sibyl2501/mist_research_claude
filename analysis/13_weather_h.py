"""気象庁の風速・日照・日射と、噴霧回ごとの h の関係（風速・気温・湿度は堺、日照・日射は大阪。12_jma.py を参照）

- 回ごとの h：前側4位置の噴霧中（開始2分後〜停止）の q と (Ts − Twb) から、原点を通る比例で求める
- 気象：噴霧区間に重なる10分値の平均風速・日照時間、その時の1時間値の全天日射量
- あわせて、気象庁の気温・湿度から求めた湿球温度と、実験地点の外気計の湿球温度を比べる
"""
import numpy as np
import pandas as pd
from scipy import stats
from mistlib import REPO, wet_bulb

OUT = REPO / "results/csv"
FRONT = [1, 2, 7, 8]
f = pd.read_csv(OUT / "features.csv", parse_dates=["t_on", "t_off"])
M = pd.read_csv(OUT / "mist_phase_points.csv")
M["x"] = M.Ts - M.Twb
# 風速・気温・湿度は堺の10分値、日照時間は大阪の10分値（堺の日照は推計値なので使わない）
t10 = pd.read_csv(OUT / "jma_sakai_10min.csv").drop(columns="日照 時間 (分)").merge(
    pd.read_csv(OUT / "jma_osaka_10min.csv")[["date", "時分", "日照 時間 (分)"]], on=["date", "時分"], how="left", validate="1:1")
th = pd.read_csv(OUT / "jma_osaka_hourly.csv")  # 全天日射量・天気は大阪


# 気象庁の表の値を数値にする。品質の印（「)」「]」）や空白を取り除き、数値にできないものは NaN にする
def to_num(s):
    return pd.to_numeric(s.astype(str).str.replace(r"[\)\]\s]", "", regex=True), errors="coerce")


# 10分値：時分は区間の終わりの時刻
hm = t10["時分"].astype(str).str.split(":", expand=True).astype(int)
t10["end"] = pd.to_datetime(t10.date) + pd.to_timedelta(hm[0], unit="h") + pd.to_timedelta(hm[1], unit="min")
t10["wind"] = to_num(t10["風向・風速(m/s)_平均"]); t10["gust"] = to_num(t10["風向・風速(m/s)_最大瞬間"])
t10["sun"] = to_num(t10["日照 時間 (分)"]); t10["Ta_j"] = to_num(t10["気温 (℃)"]); t10["RH_j"] = to_num(t10["相対湿度 (％)"])
th["hour"] = pd.to_datetime(th.date) + pd.to_timedelta(to_num(th["時"]), unit="h")  # その時刻までの1時間
th["rad"] = to_num(th["全天 日射量 (MJ/㎡)"])

# 噴霧回の一覧（補正後の時刻と、実験地点の外気計の値）
ev = f.groupby(["date", "run"]).agg(t_on=("t_on", "first"), t_off=("t_off", "first"), Ta=("Ta", "first"),
                                     RH=("RH", "first"), Twb=("Twb", "first"), dur=("dur_min", "first"),
                                     dist=("dist", "first")).reset_index()
rows = []
for _, e in ev.iterrows():
    # 回ごとの h：前側4位置の噴霧中の点から、原点を通る重み付きの比例 h = Σw·x·q / Σw·x² で求める
    m = M[(M.date == e.date) & (M.run == e.run) & M.pos.isin(FRONT)]
    h = np.sum(m.w * m.x * m.q) / np.sum(m.w * m.x ** 2)
    # 噴霧区間に重なる10分値（終わりの時刻が噴霧開始より後〜停止の10分後まで）と、噴霧開始を含む1時間の値を取り出す
    w = t10[(t10.end > e.t_on) & (t10.end <= e.t_off + pd.Timedelta("10min"))]
    hr = th[(th.hour > e.t_on) & (th.hour <= e.t_on + pd.Timedelta("1h"))]
    # sun_frac：日照のあった割合（10分値の日照時間の合計 ÷ 区間の長さ）
    rows.append(dict(date=e.date, run=e.run, dur=e.dur, dist=e.dist, h_front=h, q_front=m.groupby("pos").q.median().mean(),
                     wind=w.wind.mean(), gust=w.gust.max(), sun_frac=w.sun.sum() / (10 * len(w)) if len(w) else np.nan,
                     rad_MJ=hr.rad.mean(), Ta=e.Ta, RH=e.RH, Twb=e.Twb,
                     Ta_jma=w.Ta_j.mean(), RH_jma=w.RH_j.mean()))
R = pd.DataFrame(rows)
# 気象庁の気温・湿度からも湿球温度を求め、実験地点の外気計の値と比べる
R["Twb_jma"] = wet_bulb(R.Ta_jma, R.RH_jma)
R.to_csv(OUT / "weather_h_by_run.csv", index=False)
pd.set_option("display.width", 200)
print(R.round(2).to_string())
print("\n外気計の湿球温度 − 気象庁の湿球温度: 平均 %.2f K, SD %.2f K, 範囲 %.2f〜%.2f K"
      % ((R.Twb - R.Twb_jma).mean(), (R.Twb - R.Twb_jma).std(), (R.Twb - R.Twb_jma).min(), (R.Twb - R.Twb_jma).max()))
print("\n回ごとの h と気象（Spearman）")
# 回ごとの h と、各気象の値のスピアマン順位相関
for c in ["wind", "gust", "sun_frac", "rad_MJ", "Twb", "Ta", "RH"]:
    r = stats.spearmanr(R[c], R.h_front, nan_policy="omit")
    print(f"  h vs {c:8s}: rho={r[0]:+.2f} p={r[1]:.3f}")
# 日内の関係（日の平均を引く）
for c in ["wind", "sun_frac", "rad_MJ"]:
    # 日の平均を引いた値どうしで相関を見る（日ごとの違いを除いて、同じ日の中で関係があるかを見る）
    xc = R[c] - R.groupby("date")[c].transform("mean"); yc = R.h_front - R.groupby("date").h_front.transform("mean")
    ok = xc.notna() & yc.notna()
    r = stats.spearmanr(xc[ok], yc[ok])
    print(f"  日内 h vs {c:8s}: rho={r[0]:+.2f} p={r[1]:.3f}")
# 日ごとの平均
D = R.groupby("date")[["h_front", "wind", "gust", "sun_frac", "rad_MJ", "Twb", "Twb_jma"]].mean()
print("\n日ごと"); print(D.round(2).to_string())
# 9/26 の気象
t = t10[(t10.date == "2025-09-26") & (t10.end >= "2025-09-26 12:40") & (t10.end <= "2025-09-26 14:10")]
print("\n9/26 12:40-14:10: 風速 %.1f m/s, 最大瞬間 %.1f, 日照 %.0f%%" % (t.wind.mean(), t.gust.max(), 100 * t.sun.sum() / (10 * len(t))))
print(th[(th.date == "2025-09-26") & (th.hour.dt.hour.between(12, 15))][["hour", "rad", "天気"]].to_string())
