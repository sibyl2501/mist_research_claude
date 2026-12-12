"""9/26 をいろいろな見方で見るための、可視化ページ用のデータ（JSON）を作る

使い方   .venv/bin/python analysis/code/viz_0926/prep_0926.py   （その後 build_page.py でページを組み立てる）
入力     元データ（GL840・温湿度計）、results/csv/features.csv, h_wet_by_pos.csv, jma_osaka_hourly.csv, jma_sakai_hourly.csv
出力     元データのフォルダの viz_0926/data_0926.json（リポジトリの外。場所は settings.VIZ_0926_OUTPUT_DIR）

JSON の中身（キーの名前は page_template.html が使うので変えない）
  day    : 9/26 の時系列（GL840 の5秒中央値、温湿度計の10秒値）
  sprays : 9/26 の噴霧区間（熱流束の跳ねから検出）と、ほかの日の噴霧区間
  align  : 噴霧開始で揃えた前側・後側の熱流束（全7日、10秒）
  ev     : 噴霧回ごとの要約（全7日、位置ごと）
  jma    : 気象庁の時別値（実験の時間帯）。風・気温・湿度は堺、日射・日照は大阪
  h      : 位置ごとの h と、前側・後側の平均（03_wetbulb_heat_transfer.py の結果）
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # analysis/code の共通の部品を読めるようにする
from data_loading import read_gl840, read_thermohygrometers  # noqa: E402
from psychrometrics import wet_bulb_temperature  # noqa: E402
from settings import (BACK_POSITIONS, CSV_DIR, DAY_0926, FRONT_POSITIONS, SPRAY_INTERVALS_0926,  # noqa: E402
                      VIZ_0926_OUTPUT_DIR)


def rounded_list(values, digits=2):
    """数値の並びを、小数 digits 桁に丸めたリストにする（NaN や無限大は JSON の null にする）"""
    array = np.asarray(values, dtype=float)
    return [None if not np.isfinite(v) else round(float(v), digits) for v in array]


def clock_texts(timestamps):
    """時刻の並びを「時:分:秒」の文字列のリストにする"""
    return [t.strftime("%H:%M:%S") for t in timestamps]


# ---------------- 9/26 の時系列 ----------------
logger_1s = read_gl840(DAY_0926)
# 熱流束と温度は5秒ごとの中央値にして、ページで描く点を減らす
logger_5s = logger_1s.resample("5s").median()
# 噴霧の検出に使った信号：前側平均を10秒中央値にし、20秒（2点）の差をとる
change_20s = logger_1s[[f"q{p}" for p in FRONT_POSITIONS]].mean(axis=1).resample("10s").median().diff(2)
# 5秒の時刻に合わせる（いちばん近い10秒の値のうち、5秒以内のもの）
change_20s = change_20s.reindex(logger_5s.index, method="nearest", tolerance=pd.Timedelta("5s"))
sensors = read_thermohygrometers(DAY_0926)
day = {"t": clock_texts(logger_5s.index), "diff20": rounded_list(change_20s, 1)}
for position in range(1, 9):
    day[f"q{position}"] = rounded_list(logger_5s[f"q{position}"], 1)
    day[f"T{position}"] = rounded_list(logger_5s[f"T{position}"], 2)
sensor_series = {}
# 温湿度計ごとに、記録の前後5分までの気温・湿度と、そこから求めた湿球温度
for name, table in sensors.items():
    table = table[(table.index >= logger_1s.index[0] - pd.Timedelta("5min"))
                  & (table.index <= logger_1s.index[-1] + pd.Timedelta("5min"))]
    wet_bulb = wet_bulb_temperature(table.air.values, table.rh.clip(upper=99).values)
    sensor_series[name] = {"t": clock_texts(table.index), "air": rounded_list(table.air, 1),
                           "rh": rounded_list(table.rh, 0), "twb": rounded_list(wet_bulb, 2)}
day["env"] = sensor_series

# ---------------- 噴霧区間 ----------------
features = pd.read_csv(CSV_DIR / "features.csv", parse_dates=["t_on", "t_off"])
runs = features.drop_duplicates(["date", "run"])[["date", "run", "t_on", "t_off", "dur_min", "dist", "Ta", "RH", "Twb", "amb"]]
sprays = []
# ほかの日の噴霧区間：開始・停止の時刻、長さ [分]、前の噴霧の停止からの間隔 [分]、距離
for date, day_runs in runs.groupby("date"):
    day_runs = day_runs.sort_values("t_on")
    previous_off = None
    for _, run in day_runs.iterrows():
        sprays.append(dict(date=date, run=int(run.run), on=run.t_on.strftime("%H:%M:%S"), off=run.t_off.strftime("%H:%M:%S"),
                           dur=round((run.t_off - run.t_on).total_seconds() / 60, 1),
                           gap=None if previous_off is None else round((run.t_on - previous_off).total_seconds() / 60, 1),
                           dist=None if pd.isna(run.dist) else float(run.dist)))
        previous_off = run.t_off
previous_off = None
# 9/26 は、検出した区間を同じ形で加える
for run_number, (start_text, stop_text) in enumerate(SPRAY_INTERVALS_0926, 1):
    spray_on, spray_off = pd.Timestamp(f"{DAY_0926} {start_text}"), pd.Timestamp(f"{DAY_0926} {stop_text}")
    sprays.append(dict(date=DAY_0926, run=run_number, on=start_text, off=stop_text,
                       dur=round((spray_off - spray_on).total_seconds() / 60, 1),
                       gap=None if previous_off is None else round((spray_on - previous_off).total_seconds() / 60, 1),
                       dist=None))
    previous_off = spray_off

# ---------------- 噴霧開始で揃えた応答 ----------------
lag_seconds = np.arange(-180, 15 * 60 + 1, 10)   # 噴霧開始からの秒数（−3分〜+15分、10秒おき）
aligned_runs = []
logger_cache = {}


def logger_of(date):
    """GL840 のデータは日ごとに一度だけ読み、2回目からは読んだものを使う"""
    if date not in logger_cache:
        logger_cache[date] = read_gl840(date)
    return logger_cache[date]


def add_aligned(date, spray_on, spray_off, run_number):
    """噴霧開始を0として、−3分〜+15分を10秒おきに、前側・後側の熱流束と前側の温度の平均を取り出す（10秒の移動中央値）。
    噴霧前（開始90〜10秒前）の熱流束の中央値も添える。"""
    logger = logger_of(date)
    front_heat_flux = logger[[f"q{p}" for p in FRONT_POSITIONS]].mean(axis=1)
    back_heat_flux = logger[[f"q{p}" for p in BACK_POSITIONS]].mean(axis=1)
    front_temperature = logger[[f"T{p}" for p in FRONT_POSITIONS]].mean(axis=1)
    out = {}
    for key, series in (("qf", front_heat_flux), ("qb", back_heat_flux), ("Tf", front_temperature)):
        smoothed = series.rolling(10, center=True, min_periods=5).median()
        values = smoothed.reindex(spray_on + pd.to_timedelta(lag_seconds, unit="s"), method="nearest",
                                  tolerance=pd.Timedelta("2s")).values
        out[key] = rounded_list(values, 1 if key != "Tf" else 2)
    before_front = np.nanmedian(front_heat_flux[spray_on - pd.Timedelta("90s"): spray_on - pd.Timedelta("10s")])
    before_back = np.nanmedian(back_heat_flux[spray_on - pd.Timedelta("90s"): spray_on - pd.Timedelta("10s")])
    aligned_runs.append(dict(date=date, run=run_number, dur=round((spray_off - spray_on).total_seconds() / 60, 1),
                             base_f=round(float(before_front), 1), base_b=round(float(before_back), 1), **out))


# ほかの日のすべての回と、9/26 の回をそろえる
for _, run in runs.iterrows():
    add_aligned(run.date, run.t_on, run.t_off, int(run.run))
for run_number, (start_text, stop_text) in enumerate(SPRAY_INTERVALS_0926, 1):
    add_aligned(DAY_0926, pd.Timestamp(f"{DAY_0926} {start_text}"), pd.Timestamp(f"{DAY_0926} {stop_text}"), run_number)

# ---------------- 噴霧回ごとの要約（位置ごと） ----------------
# 噴霧中（開始90秒後〜停止10秒前）と噴霧前（開始90〜10秒前）の中央値を、位置ごとに求める
# （窓は 03_wetbulb_heat_transfer.py の 3. の 9/26 の確認と同じ）
summaries = []
h_by_position = pd.read_csv(CSV_DIR / "h_wet_by_pos.csv").set_index("pos")
for _, run in runs.iterrows():
    logger = logger_of(run.date)
    during = logger[run.t_on + pd.Timedelta("90s"): run.t_off - pd.Timedelta("10s")]
    before = logger[run.t_on - pd.Timedelta("90s"): run.t_on - pd.Timedelta("10s")]
    for position in range(1, 9):
        summaries.append(dict(date=run.date, run=int(run.run), pos=position, q=during[f"q{position}"].median(),
                              Ts=during[f"T{position}"].median(), q0=before[f"q{position}"].median(),
                              Ta=run.Ta, RH=run.RH, Twb=run.Twb))
logger = logger_of(DAY_0926)
# 9/26 は、外気を温湿度計 C の値（噴霧開始5分前〜停止の中央値）から求める
for run_number, (start_text, stop_text) in enumerate(SPRAY_INTERVALS_0926, 1):
    spray_on, spray_off = pd.Timestamp(f"{DAY_0926} {start_text}"), pd.Timestamp(f"{DAY_0926} {stop_text}")
    ambient = sensors["C"][spray_on - pd.Timedelta("5min"): spray_off]
    air_temperature, humidity = ambient.air.median(), ambient.rh.median()
    wet_bulb = float(wet_bulb_temperature(air_temperature, humidity))
    during = logger[spray_on + pd.Timedelta("90s"): spray_off - pd.Timedelta("10s")]
    before = logger[spray_on - pd.Timedelta("90s"): spray_on - pd.Timedelta("10s")]
    for position in range(1, 9):
        summaries.append(dict(date=DAY_0926, run=run_number, pos=position, q=during[f"q{position}"].median(),
                              Ts=during[f"T{position}"].median(), q0=before[f"q{position}"].median(),
                              Ta=air_temperature, RH=humidity, Twb=wet_bulb))
summaries = pd.DataFrame(summaries)
# 位置ごとの h で、q = h(Ts − Twb) の予測を付ける
summaries["h_pos"] = summaries.pos.map(h_by_position.h_wet)
summaries["pred"] = summaries.h_pos * (summaries.Ts - summaries.Twb)
# 表を列ごとのリストにして、JSON に入れる形にする
summaries_json = {c: (rounded_list(summaries[c], 2) if summaries[c].dtype.kind == "f" else summaries[c].tolist())
                  for c in summaries.columns}

# ---------------- 気象庁（時別値）：風・気温・湿度は堺、日射・日照は大阪 ----------------
jma_hourly = pd.read_csv(CSV_DIR / "jma_osaka_hourly.csv")[["date", "時", "全天 日射量 (MJ/㎡)", "日照 時間 (h)"]].merge(
    pd.read_csv(CSV_DIR / "jma_sakai_hourly.csv")[["date", "時", "風向・風速(m/s)_風速", "気温 (℃)", "湿度 (％)"]],
    on=["date", "時"], how="left", validate="1:1")
jma_hourly = jma_hourly[jma_hourly["時"].between(11, 16)]   # 実験の時間帯（11〜16時）だけ残す
jma_rows = []
for _, hour in jma_hourly.iterrows():
    jma_rows.append(dict(date=hour.date, hour=int(hour["時"]),
                         rad=pd.to_numeric(hour["全天 日射量 (MJ/㎡)"], errors="coerce"),
                         wind=pd.to_numeric(hour["風向・風速(m/s)_風速"], errors="coerce"),
                         sun=pd.to_numeric(hour["日照 時間 (h)"], errors="coerce"),
                         Ta=pd.to_numeric(hour["気温 (℃)"], errors="coerce"),
                         RH=pd.to_numeric(hour["湿度 (％)"], errors="coerce")))
jma_rows = pd.DataFrame(jma_rows)
jma_json = {c: (rounded_list(jma_rows[c], 2) if jma_rows[c].dtype.kind == "f" else jma_rows[c].tolist())
            for c in jma_rows.columns}

# 前側・後側の h の平均と、位置ごとの h をページに渡す
h_front = float(h_by_position.loc[FRONT_POSITIONS, "h_wet"].mean())
h_back = float(h_by_position.loc[BACK_POSITIONS, "h_wet"].mean())
output = dict(day=day, sprays=sprays, lag=lag_seconds.tolist(), align=aligned_runs, ev=summaries_json, jma=jma_json,
              h={"front": round(h_front, 2), "back": round(h_back, 2),
                 "pos": {int(k): round(float(v), 2) for k, v in h_by_position.h_wet.items()}})
VIZ_0926_OUTPUT_DIR.mkdir(exist_ok=True)
(VIZ_0926_OUTPUT_DIR / "data_0926.json").write_text(json.dumps(output, ensure_ascii=False, allow_nan=False))
print("written", (VIZ_0926_OUTPUT_DIR / "data_0926.json").stat().st_size, "bytes; h_front", round(h_front, 2),
      "h_back", round(h_back, 2))

# 確認用の要約：日 × 前後ごとの、噴霧中の熱流束・予測・噴霧前の熱流束の平均
summaries["side"] = np.where(summaries.pos.isin(FRONT_POSITIONS), "前", "後")
print(summaries.groupby(["date", "side"])[["q", "pred", "q0"]].mean().round(1).unstack().to_string())
