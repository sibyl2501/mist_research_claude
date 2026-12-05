"""メモの噴霧時刻と、熱流束の立ち上がり・立ち下がり時刻のずれを調べる"""
import numpy as np
import pandas as pd
from mistlib import *

ev = pd.read_csv(ROOT / "claude_work/events_notes.csv", dtype=str)
ev = ev[ev.status != "detected"]  # メモが無く熱流束から検出した回は照合しない（補正0）
out = []
for date, g in ev.groupby("date"):
    d = read_gl840(date)
    qf = d[["q1", "q2", "q7", "q8"]].mean(axis=1).rolling(15, center=True).median()
    dq = qf.diff(20)  # 20秒差分
    for _, e in g.iterrows():
        t0 = pd.Timestamp(f"{date} {e.mist_start}")
        t1 = pd.Timestamp(f"{date} {e.mist_end}")
        w = dq[t0 - pd.Timedelta("6min"): t0 + pd.Timedelta("3min")]
        on = w.idxmax() - pd.Timedelta("10s")
        w2 = dq[t1 - pd.Timedelta("4min"): min(t1 + pd.Timedelta("4min"), dq.index[-1])]
        off = w2.idxmin() - pd.Timedelta("10s")
        out.append(dict(date=date, run=e.run, note_on=e.mist_start, det_on=on.strftime("%H:%M:%S"),
                        lag_on_s=(on - t0).total_seconds(), jump=w.max(),
                        note_off=e.mist_end, det_off=off.strftime("%H:%M:%S"),
                        lag_off_s=(off - t1).total_seconds(), drop=w2.min()))
o = pd.DataFrame(out)
o.to_csv(ROOT / "claude_work/out/timing_check.csv", index=False)
print(o.round(0).to_string())
print(o.groupby("date")[["lag_on_s", "lag_off_s"]].median())
