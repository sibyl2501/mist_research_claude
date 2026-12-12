"""気象（風・日射）と 9/26 の外れ

目的
  実験地点では風速と日射を測っていないので、近くの気象庁の観測所の値を使って、
  「噴霧中の熱流束の式 q = h(Ts − Twb) に、風や日射を足すと良くなるか」「曇りの 9/26 で式が外れたのはなぜか」を調べる。

  0. 気象庁のデータの取得（ネット接続が必要。結果は保存済みなので、取り直すときだけ `fetch` を付けて実行する）
  1. 回ごとの h と気象（風速・日照・日射）の関係
  2. 日射を加えた式 q = h(Ts − Twb) − c·G で、9/26 を予測できるか
  3. 噴霧前の熱流束（乾いた状態の熱の逃げ方と濡れ残り）を入れた式の比較（9/26 を含む7日）

気象庁の観測所
  風速・気温・湿度：堺（アメダス、堺市堺区、「過去の気象データ」での番号 1062）。実験地点から約4.5 km
  全天日射量・日照時間・気圧：大阪（大阪管区気象台、大阪市中央区、地点番号 47772）。実験地点から約10 km
  （堺では日射と気圧を観測していない。堺の日照時間は2021年3月から衛星による推計値なので使わない）
  どちらも実験地点とは場所も風速計の高さも違うので、値は「その日・その時間帯の相対的な風の強さ・日差しの指標」として扱う。

入力   results/csv/features.csv、mist_phase_points.csv、jma_*.csv、元データ（GL840・温湿度計）
出力   0. jma_sakai_10min.csv, jma_sakai_hourly.csv, jma_osaka_10min.csv, jma_osaka_hourly.csv
       1. weather_h_by_run.csv
       2. solar_model_cv.csv, solar_model_coef.csv
       3. baseline_points.csv, baseline_runs.csv（ほかの解析も使う）, baseline_model_cv.csv, baseline_model_coef.csv
卒論   第6章（風と日射、9/26 での確認）
実行   .venv/bin/python analysis/code/05_weather_and_0926.py          # 1〜3
       .venv/bin/python analysis/code/05_weather_and_0926.py fetch    # 0 で気象庁のデータを取り直してから 1〜3
"""
from __future__ import annotations

import io
import sys
import time

import numpy as np
import pandas as pd
from scipy import stats

from data_loading import read_gl840, read_thermohygrometers
from psychrometrics import wet_bulb_temperature
from settings import BACK_POSITIONS, CSV_DIR, DAY_0926, FRONT_POSITIONS
from spray_runs import read_features, runs_from_features, spray_intervals_0926

# 気象庁のデータを使う実験日（9/26 を含む8日）
JMA_DAYS = ["2025-08-01", "2025-08-18", "2025-08-22", "2025-09-06", "2025-09-19", "2025-09-22", "2025-09-26",
            "2025-09-27"]


def to_number(values: pd.Series) -> pd.Series:
    """気象庁の表の値を数値にする。品質の印（「)」「]」）や空白を取り除き、数値にできないものは NaN にする。"""
    return pd.to_numeric(values.astype(str).str.replace(r"[\)\]\s]", "", regex=True), errors="coerce")


# ============================================================================
# 0. 気象庁のデータの取得
# ============================================================================
JMA_URL = ("https://www.data.jma.go.jp/stats/etrn/view/{kind}_{station_type}1.php"
           "?prec_no=62&block_no={block}&year={y}&month={m}&day={d}&view=")
JMA_STATIONS = {"osaka": dict(block="47772", station_type="s"),   # 気象官署のページは *_s1.php
                "sakai": dict(block="1062", station_type="a")}    # アメダスのページは *_a1.php
# 堺（アメダス）の列名 → 大阪の列名。後の解析で同じ名前で読めるように、堺の列名を大阪にそろえる
SAKAI_TO_OSAKA_COLUMNS = {
    "10min": {"風向・風速_平均_風速(m/s)": "風向・風速(m/s)_平均", "風向・風速_平均_風向": "風向・風速(m/s)_風向",
              "風向・風速_最大瞬間_風速(m/s)": "風向・風速(m/s)_最大瞬間", "風向・風速_最大瞬間_風向": "風向・風速(m/s)_風向.1",
              "日照 時間 (min)": "日照 時間 (分)"},
    "hourly": {"風速・風向_平均風速 (m/s)": "風向・風速(m/s)_風速", "風速・風向_風向": "風向・風速(m/s)_風向"},
}


def fetch_jma_data() -> None:
    """気象庁「過去の気象データ」から、堺と大阪の10分値と1時間値を取得して CSV に保存する。"""
    import requests  # このときだけ使う

    def fetch_one(station, kind, day):
        """観測所・種類（10min／hourly）・日を指定して、気象庁のページの表を読み、1つの表にして返す。"""
        date = pd.Timestamp(day)
        response = requests.get(JMA_URL.format(kind=kind, y=date.year, m=date.month, d=date.day, **JMA_STATIONS[station]),
                                timeout=30)
        response.raise_for_status()
        response.encoding = "utf-8"
        # ページの中で、いちばん行の多い表がデータの表
        tables = pd.read_html(io.StringIO(response.text))
        table = max(tables, key=lambda t: t.shape[0])
        # 2段の見出しを「上_下」の1つの列名にする（上下が同じなら1つだけ）
        table.columns = ["_".join(dict.fromkeys(str(c) for c in column)) for column in table.columns]
        # 堺の列名を大阪の列名にそろえる。見つからない列があれば止まる
        if station == "sakai":
            missing = set(SAKAI_TO_OSAKA_COLUMNS[kind]) - set(table.columns)
            assert not missing, f"堺 {kind} {day}: 列が見つからない {missing}"
            table = table.rename(columns=SAKAI_TO_OSAKA_COLUMNS[kind])
        table.insert(0, "date", day)
        return table

    # 観測所 × 種類ごとに、全実験日のデータを取って CSV に保存する（気象庁のサーバーに負担をかけないよう、1秒ずつ空ける）
    for station in JMA_STATIONS:
        for kind in ["10min", "hourly"]:
            tables = []
            for day in JMA_DAYS:
                tables.append(fetch_one(station, kind, day))
                time.sleep(1)
            combined = pd.concat(tables)
            combined.to_csv(CSV_DIR / f"jma_{station}_{kind}.csv", index=False)
            print(station, kind, combined.shape, combined.columns.tolist())


# ============================================================================
# 1. 回ごとの h と気象
# ============================================================================
def relate_h_to_weather() -> None:
    """噴霧回ごとの h（前側4位置）と、気象庁の風速・日照・日射の関係を順位相関で見る。
    あわせて、気象庁の気温・湿度から求めた湿球温度と、実験地点の外気計の湿球温度を比べる。"""
    features = read_features()
    points = pd.read_csv(CSV_DIR / "mist_phase_points.csv")
    points["x"] = points.Ts - points.Twb
    # 風速・気温・湿度は堺の10分値、日照時間は大阪の10分値（堺の日照は推計値なので使わない）
    jma_10min = pd.read_csv(CSV_DIR / "jma_sakai_10min.csv").drop(columns="日照 時間 (分)").merge(
        pd.read_csv(CSV_DIR / "jma_osaka_10min.csv")[["date", "時分", "日照 時間 (分)"]],
        on=["date", "時分"], how="left", validate="1:1")
    jma_hourly = pd.read_csv(CSV_DIR / "jma_osaka_hourly.csv")  # 全天日射量・天気は大阪

    # 10分値の「時分」は区間の終わりの時刻
    hour_minute = jma_10min["時分"].astype(str).str.split(":", expand=True).astype(int)
    jma_10min["end"] = (pd.to_datetime(jma_10min.date) + pd.to_timedelta(hour_minute[0], unit="h")
                        + pd.to_timedelta(hour_minute[1], unit="min"))
    jma_10min["wind"] = to_number(jma_10min["風向・風速(m/s)_平均"])
    jma_10min["gust"] = to_number(jma_10min["風向・風速(m/s)_最大瞬間"])
    jma_10min["sun"] = to_number(jma_10min["日照 時間 (分)"])
    jma_10min["Ta_j"] = to_number(jma_10min["気温 (℃)"])
    jma_10min["RH_j"] = to_number(jma_10min["相対湿度 (％)"])
    jma_hourly["hour"] = pd.to_datetime(jma_hourly.date) + pd.to_timedelta(to_number(jma_hourly["時"]), unit="h")  # その時刻までの1時間
    jma_hourly["rad"] = to_number(jma_hourly["全天 日射量 (MJ/㎡)"])

    # 噴霧回の一覧（補正後の時刻と、実験地点の外気計の値）
    runs = runs_from_features(features, Ta="Ta", RH="RH", Twb="Twb", dur="dur_min", dist="dist")
    rows = []
    for _, run in runs.iterrows():
        # 回ごとの h：前側4位置の噴霧中の点から、原点を通る重み付きの比例 h = Σw·x·q / Σw·x² で求める
        run_points = points[(points.date == run.date) & (points.run == run.run) & points.pos.isin(FRONT_POSITIONS)]
        h = np.sum(run_points.w * run_points.x * run_points.q) / np.sum(run_points.w * run_points.x ** 2)
        # 噴霧区間に重なる10分値（終わりの時刻が噴霧開始より後〜停止の10分後まで）と、噴霧開始を含む1時間の値
        overlapping = jma_10min[(jma_10min.end > run.t_on) & (jma_10min.end <= run.t_off + pd.Timedelta("10min"))]
        that_hour = jma_hourly[(jma_hourly.hour > run.t_on) & (jma_hourly.hour <= run.t_on + pd.Timedelta("1h"))]
        # sun_frac：日照のあった割合（10分値の日照時間の合計 ÷ 区間の長さ）
        rows.append(dict(date=run.date, run=run.run, dur=run.dur, dist=run.dist, h_front=h,
                         q_front=run_points.groupby("pos").q.median().mean(),
                         wind=overlapping.wind.mean(), gust=overlapping.gust.max(),
                         sun_frac=overlapping.sun.sum() / (10 * len(overlapping)) if len(overlapping) else np.nan,
                         rad_MJ=that_hour.rad.mean(), Ta=run.Ta, RH=run.RH, Twb=run.Twb,
                         Ta_jma=overlapping.Ta_j.mean(), RH_jma=overlapping.RH_j.mean()))
    by_run = pd.DataFrame(rows)
    # 気象庁の気温・湿度からも湿球温度を求め、実験地点の外気計の値と比べる
    by_run["Twb_jma"] = wet_bulb_temperature(by_run.Ta_jma, by_run.RH_jma)
    by_run.to_csv(CSV_DIR / "weather_h_by_run.csv", index=False)
    pd.set_option("display.width", 200)
    print(by_run.round(2).to_string())
    difference = by_run.Twb - by_run.Twb_jma
    print("\n外気計の湿球温度 − 気象庁の湿球温度: 平均 %.2f K, SD %.2f K, 範囲 %.2f〜%.2f K"
          % (difference.mean(), difference.std(), difference.min(), difference.max()))
    print("\n回ごとの h と気象（Spearman）")
    # 回ごとの h と、各気象の値のスピアマン順位相関
    for column in ["wind", "gust", "sun_frac", "rad_MJ", "Twb", "Ta", "RH"]:
        result = stats.spearmanr(by_run[column], by_run.h_front, nan_policy="omit")
        print(f"  h vs {column:8s}: rho={result[0]:+.2f} p={result[1]:.3f}")
    # 日の平均を引いた値どうしで相関を見る（日ごとの違いを除いて、同じ日の中で関係があるかを見る）
    for column in ["wind", "sun_frac", "rad_MJ"]:
        x_within = by_run[column] - by_run.groupby("date")[column].transform("mean")
        y_within = by_run.h_front - by_run.groupby("date").h_front.transform("mean")
        ok = x_within.notna() & y_within.notna()
        result = stats.spearmanr(x_within[ok], y_within[ok])
        print(f"  日内 h vs {column:8s}: rho={result[0]:+.2f} p={result[1]:.3f}")
    by_day = by_run.groupby("date")[["h_front", "wind", "gust", "sun_frac", "rad_MJ", "Twb", "Twb_jma"]].mean()
    print("\n日ごと"); print(by_day.round(2).to_string())
    # 9/26 の実験時間帯の気象
    day_0926 = jma_10min[(jma_10min.date == DAY_0926) & (jma_10min.end >= "2025-09-26 12:40")
                         & (jma_10min.end <= "2025-09-26 14:10")]
    print("\n9/26 12:40-14:10: 風速 %.1f m/s, 最大瞬間 %.1f, 日照 %.0f%%"
          % (day_0926.wind.mean(), day_0926.gust.max(), 100 * day_0926.sun.sum() / (10 * len(day_0926))))
    print(jma_hourly[(jma_hourly.date == DAY_0926) & (jma_hourly.hour.dt.hour.between(12, 15))]
          [["hour", "rad", "天気"]].to_string())


# ============================================================================
# 2. 日射を加えた式と 9/26
# ============================================================================
def hourly_solar_radiation(strip_quality_marks: bool = True) -> pd.Series:
    """大阪の1時間ごとの全天日射量 G [W/m²]。見出しは、その1時間の終わりの時刻。
    1時間の積算 [MJ/m²] を平均の [W/m²] に直す（× 10⁶ ÷ 3600）。
    strip_quality_marks=False は、品質の印を取り除かずに数値にする（3. の元の書き方。今のデータでは結果は同じ）。"""
    jma_hourly = pd.read_csv(CSV_DIR / "jma_osaka_hourly.csv")  # 日射は大阪（堺では観測していない）
    jma_hourly["end"] = pd.to_datetime(jma_hourly.date) + pd.to_timedelta(
        pd.to_numeric(jma_hourly["時"], errors="coerce"), unit="h")
    radiation = jma_hourly["全天 日射量 (MJ/㎡)"]
    radiation = to_number(radiation) if strip_quality_marks else pd.to_numeric(radiation, errors="coerce")
    jma_hourly["G"] = radiation * 1e6 / 3600
    return jma_hourly.set_index("end").G


def mist_points_0926(start_after: str) -> pd.DataFrame:
    """9/26 の噴霧中の点（10秒中央値）。外気の湿球温度は、温湿度計 C の噴霧開始5分前〜停止の中央値から求める。
    start_after は、噴霧開始の何秒後から使うか（"90s" など）。停止の10秒前までを使う。"""
    logger_10s = read_gl840(DAY_0926).resample("10s").median()
    sensor_c = read_thermohygrometers(DAY_0926)["C"]
    tables = []
    for run_number, (spray_on, spray_off) in enumerate(spray_intervals_0926(), start=1):
        ambient = sensor_c[spray_on - pd.Timedelta("5min"): spray_off]
        wet_bulb = float(wet_bulb_temperature(ambient.air.median(), ambient.rh.median()))
        window = logger_10s[spray_on + pd.Timedelta(start_after): spray_off - pd.Timedelta("10s")]
        for position in range(1, 9):
            tables.append(pd.DataFrame({"time": window.index, "date": DAY_0926, "run": run_number, "pos": position,
                                        "q": window[f"q{position}"].values, "Ts": window[f"T{position}"].values,
                                        "Twb": wet_bulb}))
    return pd.concat(tables)


def compare_solar_model() -> None:
    """日射を加えると、噴霧中の熱流束の式は良くなるか（9/26 の外れを説明できるか）。

    式（位置ごと）：
      日射なし：q = h (Ts − Twb)
      日射あり：q = h (Ts − Twb) − c G     G = 気象庁 大阪の全天日射量 [W/m²]（その時刻を含む1時間の平均）
    晴れの日の1日抜きの交差検証のあと、晴れの日すべてで決めた係数で 9/26 を予測する。
    """
    solar = hourly_solar_radiation()

    def radiation_at(times):
        """時刻の並びに、その時刻を含む1時間（終わりの時刻で表される）の日射量 G を付けて返す"""
        hour_ends = pd.DatetimeIndex(times).ceil("h")
        return solar.reindex(hour_ends).values

    # 晴れの日の噴霧中の点（03_wetbulb_heat_transfer.py が作ったもの）に、日射量 G を付ける
    sunny = pd.read_csv(CSV_DIR / "mist_phase_points.csv", parse_dates=["time"])
    sunny["x"] = sunny.Ts - sunny.Twb
    sunny["G"] = radiation_at(sunny.time)
    # 9/26 の噴霧中の点（開始90秒後〜停止10秒前）
    cloudy = mist_points_0926(start_after="90s").dropna().reset_index(drop=True)
    cloudy["x"] = cloudy.Ts - cloudy.Twb
    cloudy["G"] = radiation_at(cloudy.time)
    # 1つの系列（噴霧回 × 位置）の重みの合計を1にする
    cloudy["w"] = 1 / cloudy.groupby(["run", "pos"]).q.transform("size")

    def design(table, with_solar):
        """日射ありなら [x, −G]、なしなら [x] の説明変数の行列"""
        return np.c_[table.x, -table.G] if with_solar else table[["x"]].values

    def fit(train, with_solar):
        """重み付き最小二乗で係数を求める。日射ありなら [h, c]、なしなら [h]"""
        sqrt_weights = np.sqrt(train.w.values)
        return np.linalg.lstsq(design(train, with_solar) * sqrt_weights[:, None], train.q.values * sqrt_weights,
                               rcond=None)[0]

    results, coefficients = [], []
    for with_solar in [False, True]:
        label = "日射あり" if with_solar else "日射なし"
        # 晴れの日の1日抜きの交差検証
        prediction = pd.Series(index=sunny.index, dtype=float)
        for held_out_day in sunny.date.unique():
            for position in range(1, 9):
                train = sunny[(sunny.date != held_out_day) & (sunny.pos == position)]
                test = sunny[(sunny.date == held_out_day) & (sunny.pos == position)]
                prediction[test.index] = design(test, with_solar) @ fit(train, with_solar)
        # 9/26：晴れの日すべてで位置ごとの係数を決めて予測する
        prediction_0926 = pd.Series(index=cloudy.index, dtype=float)
        for position in range(1, 9):
            fitted = fit(sunny[sunny.pos == position], with_solar)
            coefficients.append(dict(model=label, pos=position, h=fitted[0], c=fitted[1] if with_solar else np.nan))
            test = cloudy[cloudy.pos == position]
            prediction_0926[test.index] = design(test, with_solar) @ fitted
        # 前側・後側ごとに、交差検証の RMSE・R² と、9/26 の実測・予測の平均と RMSE をまとめる
        for group, selected, selected_0926 in [("前側", sunny.pos.isin(FRONT_POSITIONS), cloudy.pos.isin(FRONT_POSITIONS)),
                                               ("後側", ~sunny.pos.isin(FRONT_POSITIONS), ~cloudy.pos.isin(FRONT_POSITIONS))]:
            error = (sunny.q - prediction)[selected]
            weights = sunny.w[selected]
            observed = sunny.q[selected]
            error_0926 = (cloudy.q - prediction_0926)[selected_0926]
            results.append(dict(model=label, group=group,
                                RMSE_cv=np.sqrt(np.average(error ** 2, weights=weights)),
                                R2_cv=1 - np.average(error ** 2, weights=weights)
                                / np.average((observed - np.average(observed, weights=weights)) ** 2, weights=weights),
                                obs_0926=cloudy.q[selected_0926].mean(), pred_0926=prediction_0926[selected_0926].mean(),
                                RMSE_0926=np.sqrt((error_0926 ** 2).mean())))
    results = pd.DataFrame(results)
    coefficients = pd.DataFrame(coefficients)
    results.to_csv(CSV_DIR / "solar_model_cv.csv", index=False)
    coefficients.to_csv(CSV_DIR / "solar_model_coef.csv", index=False)
    pd.set_option("display.width", 200)
    print(results.round(2).to_string()); print(coefficients.round(3).to_string())
    print("G の範囲：晴れの日 %.0f〜%.0f W/m²、9/26 %.0f〜%.0f W/m²"
          % (sunny.G.min(), sunny.G.max(), cloudy.G.min(), cloudy.G.max()))


# ============================================================================
# 3. 噴霧前の熱流束を入れた式の比較（9/26 を含む7日）
# ============================================================================
# 背景（2026-12-02、viz_0926 の可視化ページで分かったこと）
#   - 9/26 は噴霧で増えた分（q − q0）はほかの日と同程度で、外れの主な原因は噴霧前の q0 が大きいこと。
#   - q0 は日射が弱い回ほど大きい（回ごとの相関 −0.73）。回を重ねると q0 が上がるのは全日共通。
# 比べる式（位置ごとに当てはめ、1日抜きの交差検証）
#   A  q = h (Ts − Twb)                          … 卒論の式
#   B  q = h (Ts − Twb) − c G                    … 卒論の日射つきの式
#   C  q = a (Ts − Ta) + b (Ta − Twb)            … 顕熱と蒸発の推進力を分ける（a = b なら A）
#   D  q = a (Ts − Ta) + b (Ta − Twb) − c G
#   E  q = h (Ts − Twb) + β q0                   … 噴霧前の実測を使う（診断用。予測式ではない）
#   F  q = h (Ts − Twb) (1 + γ W)                … 濡れの履歴 W（直前までの噴霧の量、時定数 τ で減衰）
#   G  q = h (Ts − Twb) (1 + γ W) − c G
# G は全天日射量 [W/m²]、W は分単位の「減衰つき累積噴霧時間」。対象は噴霧開始2分後〜停止10秒前の10秒中央値。
WETTING_HISTORY_TAUS = [10, 20, 30, 60]  # 濡れの履歴の時定数 [分]
BASELINE_MODEL_NAMES = {"A": "h(Ts−Twb)", "B": "h(Ts−Twb) − cG", "C": "a(Ts−Ta) + b(Ta−Twb)",
                        "D": "a(Ts−Ta) + b(Ta−Twb) − cG", "E": "h(Ts−Twb) + βq0［診断］", "F": "h(Ts−Twb)(1+γW)",
                        "G": "h(Ts−Twb)(1+γW) − cG"}


def compare_baseline_models() -> None:
    """噴霧前の熱流束や濡れの履歴を入れると、噴霧中の熱流束の式は良くなるかを比べる。"""
    # ---------------- 噴霧回の一覧（9/26 を含む） ----------------
    features = read_features()
    runs = runs_from_features(features, Twb="Twb", Ta="Ta", RH="RH")
    # 9/26 はメモがないので、熱流束から検出した区間と、温湿度計 C から求めた外気の値で噴霧回を作る
    sensor_c = read_thermohygrometers(DAY_0926)["C"]
    runs_0926 = []
    for run_number, (spray_on, spray_off) in enumerate(spray_intervals_0926(), 1):
        ambient = sensor_c[spray_on - pd.Timedelta("5min"): spray_off]
        air_temperature, humidity = ambient.air.median(), ambient.rh.median()
        runs_0926.append(dict(date=DAY_0926, run=run_number, t_on=spray_on, t_off=spray_off, Ta=air_temperature,
                              RH=humidity, Twb=float(wet_bulb_temperature(air_temperature, humidity))))
    runs = (pd.concat([runs, pd.DataFrame(runs_0926)], ignore_index=True)
            .sort_values(["date", "t_on"]).reset_index(drop=True))
    # k：その日の何回目の噴霧か、gap_min：前の噴霧の停止からの間隔 [分]
    runs["k"] = runs.groupby("date").cumcount() + 1
    runs["gap_min"] = (runs.t_on - runs.groupby("date").t_off.shift()).dt.total_seconds() / 60
    # 濡れの履歴 W：その回の開始時点での、前の噴霧の減衰つき累積時間 [分]
    for tau in WETTING_HISTORY_TAUS:
        history = []
        for _, run in runs.iterrows():
            earlier = runs[(runs.date == run.date) & (runs.t_off <= run.t_on)]
            total = 0.0
            for _, previous in earlier.iterrows():
                # 前の噴霧（開始〜停止）を、時定数 τ で指数的に小さくなる重みで積分する：
                # ∫ exp(−経過時間/τ) dt = τ (exp(−b/τ) − exp(−a/τ))。a・b は、今の回の開始から見た前の回の開始・停止までの時間 [分]
                since_start = (run.t_on - previous.t_on).total_seconds() / 60
                since_stop = (run.t_on - previous.t_off).total_seconds() / 60
                total += tau * (np.exp(-since_stop / tau) - np.exp(-since_start / tau))
            history.append(total)
        runs[f"W{tau}"] = history

    # ---------------- 気象庁（日射は大阪、風は堺） ----------------
    solar = hourly_solar_radiation(strip_quality_marks=False)
    jma_10min = pd.read_csv(CSV_DIR / "jma_sakai_10min.csv")
    # 10分値の時刻（区間の終わり）を作る。「24:00」は翌日の 0:00 に直す
    jma_10min["end"] = pd.to_datetime(jma_10min.date + " " + jma_10min["時分"].replace("24:00", "00:00"), errors="coerce")
    jma_10min.loc[jma_10min["時分"] == "24:00", "end"] += pd.Timedelta("1D")
    wind = jma_10min.set_index("end")["風向・風速(m/s)_平均"].pipe(pd.to_numeric, errors="coerce")
    wind = wind[~wind.index.duplicated()]   # 同じ時刻が2つある行は、最初の1つだけ残す

    # ---------------- 点（10秒）と回ごとの値 ----------------
    point_tables, run_rows = [], []
    for date, day_runs in runs.groupby("date"):
        logger_1s = read_gl840(date)
        logger_10s = logger_1s.resample("10s").median()
        for _, run in day_runs.iterrows():
            # during：噴霧開始の2分後〜停止の10秒前（10秒中央値）。before：噴霧開始の90秒前〜10秒前（1秒値）
            during = logger_10s[run.t_on + pd.Timedelta("2min"): run.t_off - pd.Timedelta("10s")]
            before = logger_1s[run.t_on - pd.Timedelta("90s"): run.t_on - pd.Timedelta("10s")]
            # 噴霧開始を含む1時間の日射量と、噴霧開始を含む10分の平均風速
            radiation_at_start = solar.reindex([run.t_on.ceil("h")]).iloc[0]
            wind_at_start = wind.reindex(pd.DatetimeIndex([run.t_on]).ceil("10min")).iloc[0]
            history_values = {f"W{t}": run[f"W{t}"] for t in WETTING_HISTORY_TAUS}
            for position in range(1, 9):
                heat_flux_before, sensor_temp_before = before[f"q{position}"].median(), before[f"T{position}"].median()
                # run_rows は回 × 位置ごとに1行（中央値）、point_tables は10秒ごとの点（交差検証に使う）
                run_rows.append(dict(date=date, run=run.run, k=run.k, pos=position, q0=heat_flux_before,
                                     Ts0=sensor_temp_before, Ta=run.Ta, Twb=run.Twb, G=radiation_at_start,
                                     V=wind_at_start, gap_min=run.gap_min, **history_values,
                                     q=during[f"q{position}"].median(), Ts=during[f"T{position}"].median()))
                point_tables.append(pd.DataFrame({"time": during.index, "date": date, "run": run.run, "pos": position,
                                                  "q": during[f"q{position}"].values, "Ts": during[f"T{position}"].values,
                                                  "Ta": run.Ta, "Twb": run.Twb, "q0": heat_flux_before,
                                                  **history_values}))
    points = pd.concat(point_tables).dropna(subset=["q", "Ts"]).reset_index(drop=True)
    points["G"] = solar.reindex(pd.DatetimeIndex(points.time).ceil("h")).values   # その時刻を含む1時間の日射量
    points["w"] = 1 / points.groupby(["date", "run", "pos"]).q.transform("size")   # 系列ごとの重みの合計を1に
    # x＝Ts − Twb、xd＝Ts − Ta（顕熱の推進力）、wbd＝Ta − Twb（蒸発の推進力）
    points["x"] = points.Ts - points.Twb
    points["xd"] = points.Ts - points.Ta
    points["wbd"] = points.Ta - points.Twb
    by_run_position = pd.DataFrame(run_rows)
    points.to_csv(CSV_DIR / "baseline_points.csv", index=False)
    by_run_position.to_csv(CSV_DIR / "baseline_runs.csv", index=False)

    # ---------------- 回ごとの見かけの h と、その説明候補 ----------------
    by_run_position["x"] = by_run_position.Ts - by_run_position.Twb
    side = np.where(by_run_position.pos.isin(FRONT_POSITIONS), "前側", "後側")
    # 回 × 前後ごとに、見かけの h（原点を通る比例の傾き）と、その回の q0・日射・風速・何回目か・間隔・濡れの履歴をまとめる
    apparent_h = by_run_position.assign(side=side).groupby(["date", "run", "side"]).apply(
        lambda s: pd.Series({"h_app": (s.q * s.x).sum() / (s.x ** 2).sum(), "q0": s.q0.mean(), "G": s.G.iloc[0],
                             "V": s.V.iloc[0], "k": s.k.iloc[0], "gap": s.gap_min.iloc[0],
                             **{f"W{t}": s[f"W{t}"].iloc[0] for t in WETTING_HISTORY_TAUS}}),
        include_groups=False).reset_index()
    print("== 回ごとの見かけの h（= q/(Ts − Twb)）と各量の順位相関（7日、9/26 を除いた6日）")
    for side_name in ["前側", "後側"]:
        h_side = apparent_h[apparent_h.side == side_name]
        without_0926 = h_side[h_side.date != DAY_0926]
        # スピアマンの順位相関を、7日と（9/26 を除いた）6日の2通りで求める
        correlations = {column: (round(h_side.h_app.corr(h_side[column], method="spearman"), 2),
                                 round(without_0926.h_app.corr(without_0926[column], method="spearman"), 2))
                        for column in ["G", "V", "k", "gap", "q0"] + [f"W{t}" for t in WETTING_HISTORY_TAUS]}
        print(side_name, correlations)
    print(apparent_h.groupby(["date", "side"]).h_app.mean().unstack().round(1).to_string())

    # ---------------- 候補の式の比較 ----------------
    def design(table, model, tau=20):
        """候補の式（A〜G）ごとに、説明変数の並びを返す。tau は濡れの履歴 W の時定数 [分]"""
        history = table[f"W{tau}"].values
        if model == "A": return np.c_[table.x]
        if model == "B": return np.c_[table.x, -table.G]
        if model == "C": return np.c_[table.xd, table.wbd]
        if model == "D": return np.c_[table.xd, table.wbd, -table.G]
        if model == "E": return np.c_[table.x, table.q0]
        if model == "F": return np.c_[table.x, table.x * history]
        if model == "G": return np.c_[table.x, table.x * history, -table.G]

    def fit(train, model, tau):
        """重み付き最小二乗で係数を求める"""
        sqrt_weights = np.sqrt(train.w.values)
        return np.linalg.lstsq(design(train, model, tau) * sqrt_weights[:, None], train.q.values * sqrt_weights,
                               rcond=None)[0]

    def score(observed, predicted, weights):
        """重み付きの RMSE と R² を返す"""
        error = observed - predicted
        return (np.sqrt(np.average(error ** 2, weights=weights)),
                1 - np.average(error ** 2, weights=weights)
                / np.average((observed - np.average(observed, weights=weights)) ** 2, weights=weights))

    results, coefficients = [], []
    for tau in WETTING_HISTORY_TAUS:
        for model in BASELINE_MODEL_NAMES:
            # 時定数 τ を変えて試すのは、W を使う F・G だけ（ほかは τ = 20 の1回だけ）
            if tau != 20 and model not in ("F", "G"):
                continue
            uses_history = model in ("F", "G")
            # 7日すべてと、9/26 を除いた6日の2通りで、1日抜きの交差検証をする
            all_days = sorted(points.date.unique())
            for day_set, day_label in [(all_days, "7日"), ([d for d in all_days if d != DAY_0926], "6日")]:
                subset = points[points.date.isin(day_set)]
                prediction = pd.Series(index=subset.index, dtype=float)
                for held_out_day in day_set:
                    for position in range(1, 9):
                        train = subset[(subset.date != held_out_day) & (subset.pos == position)]
                        test = subset[(subset.date == held_out_day) & (subset.pos == position)]
                        prediction[test.index] = design(test, model, tau) @ fit(train, model, tau)
                for side_name, selected in [("前側", subset.pos.isin(FRONT_POSITIONS)),
                                            ("後側", subset.pos.isin(BACK_POSITIONS))]:
                    rmse, r2 = score(subset.q[selected], prediction[selected], subset.w[selected])
                    row = dict(model=model, name=BASELINE_MODEL_NAMES[model], tau=tau if uses_history else None,
                               days=day_label, side=side_name, RMSE=rmse, R2=r2)
                    # 7日の場合は、9/26 の実測と予測の平均と、9/26 の RMSE も残す
                    if day_label == "7日":
                        on_0926 = selected & (subset.date == DAY_0926)
                        row.update(obs_0926=np.average(subset.q[on_0926], weights=subset.w[on_0926]),
                                   pred_0926=np.average(prediction[on_0926], weights=subset.w[on_0926]),
                                   RMSE_0926=score(subset.q[on_0926], prediction[on_0926], subset.w[on_0926])[0])
                        # 9/26 以外の日の当てはまり（7日の交差検証のうち）
                        others = selected & (subset.date != DAY_0926)
                        row.update(RMSE_others=score(subset.q[others], prediction[others], subset.w[others])[0],
                                   R2_others=score(subset.q[others], prediction[others], subset.w[others])[1])
                    results.append(row)
            if tau == 20 or uses_history:
                # 全7日で、位置ごとの係数を求めて残す（b0, b1, ... は design の列の順）
                for position in range(1, 9):
                    fitted = fit(points[points.pos == position], model, tau)
                    coefficients.append(dict(model=model, tau=tau if uses_history else None, pos=position,
                                             **{f"b{i}": v for i, v in enumerate(fitted)}))
    results = pd.DataFrame(results)
    coefficients = pd.DataFrame(coefficients)
    results.to_csv(CSV_DIR / "baseline_model_cv.csv", index=False)
    coefficients.to_csv(CSV_DIR / "baseline_model_coef.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print("\n== 1日抜きの交差検証（W/m²）")
    print(results[results.days == "7日"].round(2).drop(columns=["days"]).to_string(index=False))
    print(results[results.days == "6日"].round(2)[["model", "tau", "side", "RMSE", "R2"]].to_string(index=False))
    print("\n== 係数（全7日、位置ごと）")
    print(coefficients.round(3).to_string(index=False))


if __name__ == "__main__":
    if "fetch" in sys.argv[1:]:
        fetch_jma_data()
    relate_h_to_weather()
    compare_solar_model()
    compare_baseline_models()
