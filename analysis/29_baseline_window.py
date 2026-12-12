"""基準区間（噴霧前の値をとる区間）を変えたときの主要な数値の感度。結果は results/csv/baseline_window_sensitivity.csv（卒論 v.4 の表 A.3）"""
import sys
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO/"analysis"))
import numpy as np, pandas as pd
from mistlib import read_gl840, POS
f = pd.read_csv(REPO/"results/csv/features.csv", parse_dates=["t_on","t_off"])
ev = f.groupby(["date","run"]).agg(t_on=("t_on","first"), t_off=("t_off","first")).reset_index()
VARS = {"180-31(現行)":(180,31), "120-31":(120,31), "180-16":(180,16), "120-16":(120,16), "90-16":(90,16)}
FRONT=[1,2,7,8]
out = {k:[] for k in VARS}
for date, g in ev.groupby("date"):
    d1 = read_gl840(date)
    d10 = d1.resample("10s").median()
    ons = sorted(g.t_on)
    for _, e in g.iterrows():
        nxt = min([s for s in ons if s > e.t_on], default=d10.index[-1]+pd.Timedelta("10s"))
        end = min(e.t_off+pd.Timedelta("12min"), nxt-pd.Timedelta("30s"), d10.index[-1])
        obs_min = (end-e.t_off).total_seconds()/60
        for name,(a,b) in VARS.items():
            base = d1[e.t_on-pd.Timedelta(f"{a}s"): e.t_on-pd.Timedelta(f"{b}s")]
            mist1 = d1[e.t_on: e.t_off-pd.Timedelta("1s")]
            for j in range(1,9):
                q0 = base[f"q{j}"].median()
                dq = mist1[f"q{j}"].mean()-q0
                late = d10[e.t_off-pd.Timedelta("90s"): e.t_off-pd.Timedelta("10s")][f"q{j}"].median()-q0
                post = d10[e.t_off:end][f"q{j}"]-q0
                tt = (post.index-e.t_off).total_seconds()/60
                r = dict(date=date, run=e.run, pos=j, q0=q0, dq=dq, late=late)
                frac = post.values/late if late>20 else np.full(len(post), np.nan)
                for m in (1,3,5,8):
                    sel=(tt>=m-0.5)&(tt<m+0.5)
                    r[f"f{m}"] = np.nanmedian(frac[sel]) if (sel.any() and np.isfinite(frac[sel]).any()) else np.nan
                mist = d10[e.t_on:e.t_off][f"q{j}"]-q0
                r["Em"]=mist.sum()*10/1000
                r["Ep"]=post[tt<10].sum()*10/1000 if obs_min>=10 else np.nan
                out[name].append(r)
rows=[]
for name, rr in out.items():
    R=pd.DataFrame(rr)
    F=R[R.pos.isin(FRONT)]; B=R[~R.pos.isin(FRONT)]
    ex=F[F.late>20].copy(); ex["ratio"]=ex.Ep/ex.Em
    aug=ex[ex.date.isin(["2025-08-18","2025-08-22"])]
    rows.append(dict(window=name, dq_front=F.dq.median(), dq_back=B.dq.median(), q0_front=F.q0.median(),
        f1=ex.f1.median(), f3=ex.f3.median(), f5=ex.f5.median(), f8=ex.f8.median(), ratio=ex.ratio.median(), n_ratio=ex.ratio.notna().sum(),
        aug_Af3=aug[aug.pos.isin([1,2])].groupby("run").f3.mean().lt(0.1).sum(), aug_Af3_n=aug[aug.pos.isin([1,2])].groupby("run").f3.mean().notna().sum()))
T=pd.DataFrame(rows).set_index("window")
T.to_csv(REPO/"results/csv/baseline_window_sensitivity.csv")
pd.set_option("display.width",200)
print(T.round(4).to_string())
