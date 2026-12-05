"""気象庁「過去の気象データ」から、大阪（地点番号 47772）の10分値と1時間値を取得する

実験地点では風速・日射を測っていないため、最寄りの気象官署の値を参考に使う。
大阪管区気象台（大阪市中央区）は実験地点から数 km 離れており、風速計の高さも違うので、
値は「その日・その時間帯の相対的な風の強さ・日差しの指標」として扱う。
出力: results/csv/jma_10min.csv, results/csv/jma_hourly.csv
"""
import io
import time
import pandas as pd
import requests
from mistlib import REPO

DAYS = ["2025-08-01", "2025-08-18", "2025-08-22", "2025-09-06", "2025-09-19", "2025-09-22", "2025-09-26", "2025-09-27"]
BASE = "https://www.data.jma.go.jp/stats/etrn/view/{kind}_s1.php?prec_no=62&block_no=47772&year={y}&month={m}&day={d}&view="


def fetch(kind, day):
    t = pd.Timestamp(day)
    r = requests.get(BASE.format(kind=kind, y=t.year, m=t.month, d=t.day), timeout=30)
    r.raise_for_status()
    r.encoding = "utf-8"
    tabs = pd.read_html(io.StringIO(r.text))
    x = max(tabs, key=lambda d: d.shape[0])
    x.columns = ["_".join(dict.fromkeys(str(c) for c in col)) for col in x.columns]
    x.insert(0, "date", day)
    return x


rows10, rowsh = [], []
for day in DAYS:
    rows10.append(fetch("10min", day)); time.sleep(1)
    rowsh.append(fetch("hourly", day)); time.sleep(1)
t10 = pd.concat(rows10)
th = pd.concat(rowsh)
t10.to_csv(REPO / "results/csv/jma_10min.csv", index=False)
th.to_csv(REPO / "results/csv/jma_hourly.csv", index=False)
print(t10.columns.tolist()); print(th.columns.tolist())
print(th[th.date == "2025-09-19"].iloc[10:16].to_string())
