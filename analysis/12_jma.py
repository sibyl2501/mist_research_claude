"""気象庁「過去の気象データ」から、堺（アメダス）と大阪（大阪管区気象台）の10分値と1時間値を取得する

実験地点（大阪市内の大学構内）では風速・日射を測っていないため、近くの観測所の値を参考に使う。
- 風速・気温・湿度：堺（アメダス、堺市堺区、気象庁の「過去の気象データ」での番号 1062）。実験地点から約4.5 km
- 全天日射量・日照時間・気圧：大阪（大阪管区気象台、大阪市中央区、地点番号 47772）。実験地点から約10 km
  （堺では日射と気圧を観測していない。堺の日照時間は2021年3月から衛星による推計値なので使わない）
どちらも実験地点とは場所も風速計の高さも違うので、値は「その日・その時間帯の相対的な風の強さ・日差しの指標」として扱う。
出力: results/csv/jma_sakai_10min.csv, jma_sakai_hourly.csv, jma_osaka_10min.csv, jma_osaka_hourly.csv
堺の列名は、後の解析で同じ名前で読めるように大阪の列名にそろえる。
"""
import io
import time
import pandas as pd
import requests
from mistlib import REPO

DAYS = ["2025-08-01", "2025-08-18", "2025-08-22", "2025-09-06", "2025-09-19", "2025-09-22", "2025-09-26", "2025-09-27"]
URL = "https://www.data.jma.go.jp/stats/etrn/view/{kind}_{t}1.php?prec_no=62&block_no={block}&year={y}&month={m}&day={d}&view="
STATIONS = {"osaka": dict(block="47772", t="s"),   # 気象官署は *_s1.php
            "sakai": dict(block="1062", t="a")}    # アメダスは *_a1.php
SAKAI_COLS = {  # 堺（アメダス）の列名 → 大阪の列名
    "10min": {"風向・風速_平均_風速(m/s)": "風向・風速(m/s)_平均", "風向・風速_平均_風向": "風向・風速(m/s)_風向",
              "風向・風速_最大瞬間_風速(m/s)": "風向・風速(m/s)_最大瞬間", "風向・風速_最大瞬間_風向": "風向・風速(m/s)_風向.1",
              "日照 時間 (min)": "日照 時間 (分)"},
    "hourly": {"風速・風向_平均風速 (m/s)": "風向・風速(m/s)_風速", "風速・風向_風向": "風向・風速(m/s)_風向"},
}


# 観測所・種類（10分値／1時間値）・日を指定して、気象庁のページの表を読み、1つの表にして返す
def fetch(station, kind, day):
    t = pd.Timestamp(day)
    r = requests.get(URL.format(kind=kind, y=t.year, m=t.month, d=t.day, **STATIONS[station]), timeout=30)
    r.raise_for_status()
    r.encoding = "utf-8"
    # ページの中で、いちばん行の多い表がデータの表
    tabs = pd.read_html(io.StringIO(r.text))
    x = max(tabs, key=lambda d: d.shape[0])
    # 2段の見出しを「上_下」の1つの列名にする（上下が同じなら1つだけ）
    x.columns = ["_".join(dict.fromkeys(str(c) for c in col)) for col in x.columns]
    # 堺の列名を大阪の列名にそろえる。見つからない列があれば止まる
    if station == "sakai":
        missing = set(SAKAI_COLS[kind]) - set(x.columns)
        assert not missing, f"堺 {kind} {day}: 列が見つからない {missing}"
        x = x.rename(columns=SAKAI_COLS[kind])
    x.insert(0, "date", day)
    return x


# 観測所 × 種類ごとに、全実験日のデータを取って CSV に保存する（気象庁のサーバーに負担をかけないよう、1秒ずつ空ける）
for st in STATIONS:
    for kind in ["10min", "hourly"]:
        rows = []
        for day in DAYS:
            rows.append(fetch(st, kind, day)); time.sleep(1)
        out = pd.concat(rows)
        out.to_csv(REPO / f"results/csv/jma_{st}_{kind}.csv", index=False)
        print(st, kind, out.shape, out.columns.tolist())
