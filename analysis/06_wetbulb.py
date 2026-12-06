"""ミストによる熱流束増加 Δq と外気条件の関係

仮説: Δq ≈ k_j (T_s0 - T_wb)
  T_s0: 噴霧前のセンサー温度（服の内側＝皮膚相当）
  T_wb: 外気の湿球温度（濡れた面が蒸発で冷えうる下限）
比較: 気温, 湿度, 飽差, 湿球温度差(Ta-Twb), 定数のみ
検証: 1日を丸ごと抜く交差検証（6分割）
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mistlib import *

plt.rcParams["font.family"] = "Hiragino Sans"
f = pd.read_csv(REPO / "results/csv/features.csv")
# 説明変数の候補：x_Tswb＝噴霧前のセンサー温度 − 外気の湿球温度、x_dTwb＝気温 − 湿球温度（湿球温度差）、
# x_VPD＝飽差、x_Ta＝気温、x_RHdef＝100 − 相対湿度
f["x_Tswb"] = f["T0"] - f["Twb"]
f["x_dTwb"] = f["Ta"] - f["Twb"]
f["x_VPD"] = f["VPD"]
f["x_Ta"] = f["Ta"]
f["x_RHdef"] = 100 - f["RH"]
# 目的変数：噴霧中の熱流束の増加 Δq（03_features.py の dq_mist）
Y = "dq_mist"
# 比べるモデル：名前 -> (説明変数, 切片を入れるか)。None は位置ごとの平均だけ（説明変数なし）
models = {
    "定数（位置別平均）": None,
    "k(Ts0−Twb) 原点通過": ("x_Tswb", False),
    "a+k(Ts0−Twb)": ("x_Tswb", True),
    "k(Ta−Twb) 原点通過": ("x_dTwb", False),
    "a+k(Ta−Twb)": ("x_dTwb", True),
    "a+k·飽差": ("x_VPD", True),
    "a+k·気温": ("x_Ta", True),
    "a+k(100−RH)": ("x_RHdef", True),
}


# 学習データで位置（P1〜P8）ごとに係数を決め、テストデータの Δq を予測する
def fit_predict(train, test, spec):
    pred = pd.Series(index=test.index, dtype=float)
    for j in range(1, 9):
        tr, te = train[train.pos == j], test[test.pos == j]
        if spec is None:
            pred[te.index] = tr[Y].mean(); continue
        x, icpt = spec
        # 切片ありなら [1, x]、原点通過なら [x] を並べて、最小二乗で係数を求める
        A = np.c_[np.ones(len(tr)), tr[x]] if icpt else tr[[x]].values
        b = np.linalg.lstsq(A, tr[Y].values, rcond=None)[0]
        B = np.c_[np.ones(len(te)), te[x]] if icpt else te[[x]].values
        pred[te.index] = B @ b
    return pred


rows = []
preds = {}
# モデルごとに、1日ずつ抜いて残りの日で係数を決め、抜いた日を予測する（日をまたいだ予測の力を見る）
for name, spec in models.items():
    p = pd.Series(index=f.index, dtype=float)
    for day in f.date.unique():
        tr, te = f[f.date != day], f[f.date == day]
        p[te.index] = fit_predict(tr, te, spec)
    preds[name] = p
    err = f[Y] - p
    # 全位置・前側・後側に分けて、予測誤差の RMSE・MAE・R² を求める
    for grp, sel in [("全位置", f.pos > 0), ("前側 P1,2,7,8", f.pos.isin([1, 2, 7, 8])), ("後側 P3-6", f.pos.isin([3, 4, 5, 6]))]:
        e = err[sel]
        rows.append(dict(model=name, group=grp, RMSE=np.sqrt((e ** 2).mean()), MAE=e.abs().mean(),
                         R2=1 - (e ** 2).sum() / ((f[Y][sel] - f[Y][sel].mean()) ** 2).sum()))
cv = pd.DataFrame(rows)
cv.to_csv(REPO / "results/csv/wetbulb_cv.csv", index=False)
pd.set_option("display.width", 200)
print(cv.pivot_table(index="model", columns="group", values="RMSE").round(1).sort_values("全位置"))
print(cv.pivot_table(index="model", columns="group", values="R2").round(2).sort_values("全位置", ascending=False))

# 全データでの k_j（原点通過）とブートストラップ（日単位）
ks = []
rng = np.random.default_rng(0)
days = f.date.unique()
for j in range(1, 9):
    s = f[f.pos == j]
    # 原点を通る直線 Δq = k·x の最小二乗解：k = Σxy / Σx²
    k = (s.x_Tswb * s[Y]).sum() / (s.x_Tswb ** 2).sum()
    boot = []
    # 日を単位に、重複を許して日を選び直す（ブートストラップ）のを2000回くり返し、k の95%区間を求める
    for _ in range(2000):
        dd = rng.choice(days, len(days), replace=True)
        bb = pd.concat([s[s.date == d] for d in dd])
        boot.append((bb.x_Tswb * bb[Y]).sum() / (bb.x_Tswb ** 2).sum())
    ks.append(dict(pos=j, label=POS[j - 1], k=k, lo=np.percentile(boot, 2.5), hi=np.percentile(boot, 97.5),
                   n=len(s)))
ks = pd.DataFrame(ks)
ks.to_csv(REPO / "results/csv/wetbulb_k.csv", index=False)
print(ks.round(2))

# 図
fig, ax = plt.subplots(1, 2, figsize=(13, 5.2))
cols = dict(zip(sorted(f.date.unique()), plt.cm.tab10.colors))
for grp, sel, a in [("前側 P1,P2,P7,P8", f.pos.isin([1, 2, 7, 8]), ax[0]), ("後側 P3–P6", f.pos.isin([3, 4, 5, 6]), ax[1])]:
    # 噴霧回ごとに、その群の位置で平均した点を1つ描き、原点を通る直線を重ねる
    e = f[sel].groupby(["date", "run"]).agg(x=("x_Tswb", "mean"), y=(Y, "mean")).reset_index()
    for d, g in e.groupby("date"):
        a.scatter(g.x, g.y, color=cols[d], label=d[5:], s=40)
    kk = (e.x * e.y).sum() / (e.x ** 2).sum()
    xx = np.linspace(0, e.x.max() * 1.05, 10)
    a.plot(xx, kk * xx, "k--", lw=1, label=f"Δq = {kk:.1f}·(Ts0−Twb)")
    a.set_xlabel("噴霧前センサー温度 − 外気湿球温度  Ts0−Twb [K]")
    a.set_ylabel("噴霧中の熱流束増加 Δq [W/m²]")
    a.set_title(grp + "（各点は1回の噴霧、位置平均）"); a.grid(alpha=0.3); a.set_xlim(0, None); a.set_ylim(0, None)
    a.legend(fontsize=8)
fig.tight_layout(); fig.savefig(REPO / "results/figures/wetbulb_scatter.png", dpi=120)
