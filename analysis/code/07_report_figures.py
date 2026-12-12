"""報告書・卒論の図（図A〜H、図J）

ほかの解析が results/csv に書き出した結果（と一部の元データ）から図を描く。
図H だけは、図に使う数値（fig_H_runs.csv）もここで計算する。08_clothing_water_model.py の評価がこの CSV を使う。

  図A  代表的な噴霧回（9/19 第4回）の熱流束・温度・温湿度
  図B  メモの噴霧時刻と、熱流束が跳ねた時刻のずれ
  図C  湿球温度の確認（ミスト内の空気、濡れる熱電対 CH9）
  図D  室内の基準測定
  図E  内側の熱収支モデルの予測例と係数
  図F  噴霧中の熱流束と、湿球温度差・気温差
  図G  停止後の冷却の持続（残存率）
  図H  9/26 の外れの内訳（日射つきの式の予測、残存率と日射、交差検証の R²）
  図J  9/26 の一日の流れ（成果まとめ資料用）

入力   results/csv の各 CSV（features, timing_check, timeseries_*, mist_phase_points, h_wet_by_pos, persistence*,
       baseline_points, baseline_model_cv, drying_by_run）、元データ（GL840・GL820・温湿度計）
出力   results/figures/A_example_event.png 〜 G_persistence.png、H_0926_explained.png、J_0926_day.png、
       results/csv/fig_H_runs.csv
卒論   第4〜8章の図
実行   .venv/bin/python analysis/code/07_report_figures.py
"""
from __future__ import annotations

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from data_loading import read_gl820, read_gl840, read_thermohygrometers
from settings import (BACK_POSITIONS, BLUE, CSV_DIR, DARK_GRAY, DAY_0926, FIGURE_DIR, FRONT_POSITIONS, GRAY,
                      INDOOR_DAYS, MAGENTA, ORANGE, POSITION_LABELS, VIOLET, setup_figure_style)
from spray_runs import read_features, spray_intervals_0926

# 位置 P1〜P8 の色（matplotlib の標準の10色の最初の8色）
POSITION_COLORS = plt.cm.tab10.colors


# ============================================================================
# 図A〜G（報告書用）
# ============================================================================
def figure_a_example_event(features: pd.DataFrame) -> None:
    """図A：代表例 9/19 第4回（10分噴霧）。上から熱流束、温度、温湿度計と濡れる熱電対。実線＝前側、破線＝後側。"""
    date, run_number = "2025-09-19", 4
    run = features[(features.date == date) & (features.run == run_number)].iloc[0]
    logger_smooth = read_gl840(date).rolling(10, center=True).median()
    inner_smooth = read_gl820(date).rolling(10, center=True).median()
    sensors = read_thermohygrometers(date)
    # 噴霧開始の6分前〜停止の17分後を切り出す
    view_start, view_end = run.t_on - pd.Timedelta("6min"), run.t_off + pd.Timedelta("17min")
    window, inner_window = logger_smooth[view_start:view_end], inner_smooth[view_start:view_end]
    fig, ax = plt.subplots(3, 1, figsize=(8, 8.5), sharex=True)
    for position in range(1, 9):
        line_style = "-" if position in FRONT_POSITIONS else "--"
        ax[0].plot(window.index, window[f"q{position}"], line_style, lw=1, color=POSITION_COLORS[position - 1],
                   label=f"P{position} {POSITION_LABELS[position - 1]}")
        ax[1].plot(window.index, window[f"T{position}"], line_style, lw=1, color=POSITION_COLORS[position - 1])
    # 温度の段に、GL820 の CH1〜8 の平均（容器側の温度と見ている）を太い黒線で重ねる
    ax[1].plot(inner_window.index, inner_window[[f"CH{k}" for k in range(1, 9)]].mean(axis=1), color="k", lw=1.5,
               label="GL820 CH1–8 平均（容器側？）")
    ax[2].plot(inner_window.index, inner_window["CH9"], color="tab:olive", lw=1.2, label="GL820 CH9（濡れる熱電対）")
    # 下の段：ミスト内と外気の温湿度計の気温、濡れる熱電対 CH9、外気の湿球温度を並べる
    plume, ambient = sensors[run.plume][view_start:view_end], sensors[run.amb][view_start:view_end]
    ax[2].plot(plume.index, plume.air, color="tab:blue", lw=1.2, label=f"{run.plume} 気温（ミスト内）")
    ax[2].plot(ambient.index, ambient.air, color="tab:red", lw=1.2, label=f"{run.amb} 気温（外気）")
    ax[2].axhline(run.Twb, color="tab:purple", ls=":", lw=1.5, label=f"外気の湿球温度 {run.Twb:.1f}°C")
    for panel in ax:
        panel.axvspan(run.t_on, run.t_off, color="tab:blue", alpha=0.1)
    ax[0].set_ylabel("熱流束 [W/m²]"); ax[1].set_ylabel("温度 [°C]"); ax[2].set_ylabel("温度 [°C]")
    ax[0].legend(ncol=4, fontsize=7.5, loc="upper right"); ax[1].legend(fontsize=8, loc="lower right")
    ax[2].legend(fontsize=8, ncol=2, loc="lower right")
    ax[0].set_title("9月19日 第4回（10分噴霧、青帯＝噴霧中）。実線＝前側（ファン側）、破線＝後側")
    ax[2].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "A_example_event.png", dpi=150); plt.close(fig)


def figure_b_timing() -> None:
    """図B：左＝日ごとの、メモの時刻と熱流束が跳ねた時刻のずれ。右＝8/18 第1回の例（ロガーの時計が約100秒遅れ）。"""
    timing = pd.read_csv(CSV_DIR / "timing_check.csv")
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.1, 1]})
    dates = sorted(timing.date.unique())
    # 左：日ごとに、開始（青）と停止（橙）のずれを点で並べる
    for i, date in enumerate(dates):
        day = timing[timing.date == date]
        ax[0].scatter(np.full(len(day), i) - 0.1, day.lag_on_s, color="tab:blue", s=25, label="開始" if i == 0 else None)
        ax[0].scatter(np.full(len(day), i) + 0.1, day.lag_off_s, color="tab:orange", s=25, label="停止" if i == 0 else None)
    ax[0].axhline(0, color="k", lw=0.8)
    ax[0].set_xticks(range(len(dates)), [d[5:] for d in dates])
    ax[0].set_ylabel("熱流束の変化時刻 − メモの時刻 [秒]")
    ax[0].set_title("メモの噴霧時刻と、熱流束が跳ねた時刻のずれ"); ax[0].legend()
    # 右：8/18 第1回の熱流束に、メモの時刻・補正後の噴霧区間・予備解析（ChatGPT 版）の基準区間を帯で重ねる
    logger_smooth = read_gl840("2025-08-18").rolling(10, center=True).median()
    window = logger_smooth["2025-08-18 12:28":"2025-08-18 12:45"]
    for position in FRONT_POSITIONS:
        ax[1].plot(window.index, window[f"q{position}"], lw=1, color=POSITION_COLORS[position - 1], label=f"P{position}")

    def at(clock_text):
        return pd.Timestamp("2025-08-18 " + clock_text)

    clock_delay = pd.Timedelta("100s")
    bands = [(-30, (at("12:34"), at("12:39")), "tab:gray", "メモの噴霧時刻"),
             (-42, (at("12:34") - clock_delay, at("12:39") - clock_delay), "tab:blue", "補正後の噴霧区間（−100秒）"),
             (-54, (at("12:34") - pd.Timedelta("180s"), at("12:34") - pd.Timedelta("31s")), "tab:red",
              "ChatGPT版の「噴霧前」基準区間")]
    for y, (band_start, band_end), color, label in bands:
        ax[1].plot([band_start, band_end], [y, y], color=color, lw=6, solid_capstyle="butt", label=label)
    ax[1].set_ylim(-62, None)
    ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax[1].set_title("8月18日 第1回：ロガー時計がメモより約100秒遅れ"); ax[1].set_ylabel("熱流束 [W/m²]")
    ax[1].legend(fontsize=7.5)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "B_timing.png", dpi=150); plt.close(fig)


def figure_c_wetbulb_check(features: pd.DataFrame) -> None:
    """図C：外気の湿球温度と、ミスト内の温湿度計から求めた湿球温度（左）、濡れる熱電対 CH9 の最低値（右）。"""
    runs = features.groupby(["date", "run"]).first().reset_index()   # 噴霧回ごとに1行
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.6))
    day_colors = dict(zip(sorted(runs.date.unique()), POSITION_COLORS))
    for date, day_runs in runs.groupby("date"):
        ax[0].scatter(day_runs.Twb, day_runs.plume_Twb_mist, color=day_colors[date], label=date[5:])
        ax[1].scatter(day_runs.Twb, day_runs.CH9_min_mist, color=day_colors[date], label=date[5:])
    for panel in ax:   # 点線は 1:1 の線
        panel.plot([14, 30], [14, 30], "k--", lw=0.8)
        panel.set_xlabel("外気の湿球温度 Twb [°C]（ミストを浴びていない温湿度計）")
    ax[0].set_ylabel("ミスト内の温湿度計から求めた湿球温度 [°C]")
    ax[0].set_title("ミスト内の空気は外気と同じ湿球温度の線上にある")
    ax[1].set_ylabel("GL820 CH9 の噴霧中最低値 [°C]")
    ax[1].set_title("濡れた熱電対（CH9）は9月の各日で湿球温度近くまで下がる")
    ax[0].legend(fontsize=8); ax[1].legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "C_wetbulb_check.png", dpi=150); plt.close(fig)


def figure_d_indoor() -> None:
    """図D：室内の基準測定（上＝センサー面の温度、下＝熱流束）。点線は見えた段差の時刻。"""
    fig, ax = plt.subplots(2, 2, figsize=(12, 6.5), sharey="row")
    step_marks = {"2025-10-24": ["15:14", "15:53"], "2025-10-28": ["13:38", "14:11"]}
    for column, date in enumerate(INDOOR_DAYS):
        logger_smooth = read_gl840(date).rolling(30, center=True).median()
        for position in range(1, 9):
            ax[0, column].plot(logger_smooth.index, logger_smooth[f"T{position}"], lw=0.9,
                               color=POSITION_COLORS[position - 1], label=f"P{position} {POSITION_LABELS[position - 1]}")
            ax[1, column].plot(logger_smooth.index, logger_smooth[f"q{position}"], lw=0.9,
                               color=POSITION_COLORS[position - 1])
        for panel in ax[:, column]:
            for mark in step_marks[date]:
                panel.axvline(pd.Timestamp(f"{date} {mark}"), color="k", ls=":")
            panel.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        ax[0, column].set_title(f"{date}（推定。ロガー表示は+8日）室内・ミストなし")
    ax[0, 0].set_ylabel("センサー温度 [°C]"); ax[1, 0].set_ylabel("熱流束 [W/m²]")
    ax[0, 1].legend(fontsize=7, ncol=2)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "D_indoor.png", dpi=150); plt.close(fig)


def figure_e_inner_model() -> None:
    """図E：左＝9/22 第2回を、9/22 を除いた日で決めた内側の熱収支モデルで予測した例。右＝位置ごとの係数の比較。"""
    points = pd.read_csv(CSV_DIR / "timeseries_windows.csv", parse_dates=["time"])
    coefficients = pd.read_csv(CSV_DIR / "timeseries_coef.csv")
    fig = plt.figure(figsize=(12, 4.6))
    grid = fig.add_gridspec(1, 2, width_ratios=[1.4, 1])
    panel = fig.add_subplot(grid[0])
    # 9/22 を除いた日で PHYS モデル q = a + b(Tin − T) + c·v の係数を決めて予測する（04_device_and_sensor_checks.py と同じ式）
    example = points[(points.date == "2025-09-22") & (points.run == 2)]
    train_all = points[(points.date != "2025-09-22")]
    # 前側の P2・P7 と、後側の P4 の3か所を描く
    for position, color in [(2, POSITION_COLORS[1]), (7, POSITION_COLORS[6]), (4, POSITION_COLORS[3])]:
        train = train_all[train_all.pos == position]
        design = np.c_[np.ones(len(train)), train.Tin - train["T"], train.v]
        sqrt_weights = np.sqrt(train.w.values)
        fitted = np.linalg.lstsq(design * sqrt_weights[:, None], train.q.values * sqrt_weights, rcond=None)[0]
        test = example[example.pos == position]
        predicted = np.c_[np.ones(len(test)), test.Tin - test["T"], test.v] @ fitted
        panel.plot(test.time, test.q, color=color, lw=1.2, label=f"P{position} 実測")
        panel.plot(test.time, predicted, color=color, lw=1.2, ls="--", label=f"P{position} モデル")
    panel.axvspan(example.time.min(), example[example.mist == 1].time.max(), color="tab:blue", alpha=0.1)
    panel.set_title("9/22 第2回：9/22を除いた5日で係数を決めて予測（基準値は使わない）", fontsize=9.5)
    panel.set_ylabel("熱流束 [W/m²]"); panel.legend(fontsize=7.5, ncol=3)
    panel.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    bars = fig.add_subplot(grid[1])
    # 右：位置ごとの 1/R（PHYS の係数 b1）と、M2 の温度係数を棒で比べる
    physical = coefficients[coefficients.model == "PHYS"].set_index("pos")
    empirical = coefficients[coefficients.model == "M2"].set_index("pos")
    x = np.arange(1, 9)
    bars.bar(x - 0.2, physical.b1, width=0.4, label="内側モデルの 1/R（GL820使用）")
    bars.bar(x + 0.2, empirical.b1, width=0.4, label="ChatGPT式 M2 の温度係数 bT")
    bars.axhspan(21, 42, color="tab:green", alpha=0.15, label="室内の段差から求めた 1/R の範囲")
    bars.set_xticks(x, [f"P{p}" for p in x]); bars.set_ylabel("W/(m²·K)")
    bars.set_title("容器〜センサー間の熱コンダクタンス", fontsize=9.5); bars.legend(fontsize=7.5)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "E_inner_model.png", dpi=150); plt.close(fig)
    print("done")


def figure_f_heat_transfer() -> None:
    """図F：噴霧中の熱流束と、湿球温度差（左）・気温差（右）。前側4位置 × 33回の中央値。"""
    points = pd.read_csv(CSV_DIR / "mist_phase_points.csv")
    # 回 × 位置ごとに、噴霧中の熱流束とセンサー面の温度の中央値をとる
    by_series = points.groupby(["date", "run", "pos"]).agg(q=("q", "median"), Ts=("Ts", "median"),
                                                           Twb=("Twb", "first"), Ta=("Ta", "first")).reset_index()
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    day_colors = dict(zip(sorted(by_series.date.unique()), POSITION_COLORS))
    front = by_series[by_series.pos.isin(FRONT_POSITIONS)]
    for date, day_series in front.groupby("date"):
        ax[0].scatter(day_series.Ts - day_series.Twb, day_series.q, color=day_colors[date], s=18, label=date[5:])
        ax[1].scatter(day_series.Ts - day_series.Ta, day_series.q, color=day_colors[date], s=18, label=date[5:])
    # 原点を通る直線の傾き h = Σxq / Σx²（x = Ts − Twb、重みなし）
    h = np.sum((front.Ts - front.Twb) * front.q) / np.sum((front.Ts - front.Twb) ** 2)
    x_line = np.linspace(0, 16, 10)
    ax[0].plot(x_line, h * x_line, "k--", lw=1, label=f"q = {h:.1f}·(Ts − Twb)")
    ax[0].set_xlabel("センサー温度 − 外気の湿球温度  [K]"); ax[0].set_xlim(0, 16)
    ax[1].axvline(0, color="k", lw=0.8)
    ax[1].set_xlabel("センサー温度 − 外気の気温  [K]")
    ax[1].text(-2.9, 15, "← 服の内側が気温より冷たいのに\n　 熱が外へ流れている", fontsize=9)
    ax[0].set_ylabel("噴霧中の熱流束 [W/m²]（基準を引かない値）")
    ax[0].set_title("湿球温度との差：右上がり（ただし回ごとのばらつきは大きい）", fontsize=10)
    ax[1].set_title("気温との差：関係が見えない。左半分は服の内側が気温より冷たい", fontsize=10)
    for panel in ax:
        panel.set_ylim(0, None); panel.legend(fontsize=8)
    fig.suptitle("前側4位置 × 33回（噴霧開始2分後〜停止の中央値）", fontsize=10)
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "F_hwet.png", dpi=150); plt.close(fig)


def figure_g_persistence() -> None:
    """図G：停止後の残存率（中央値と四分位の範囲）。8月（左）と9月（右）、容器・前後ごと。"""
    curves = pd.read_csv(CSV_DIR / "persistence_curves.csv")
    persistence = pd.read_csv(CSV_DIR / "persistence.csv")
    # 停止直前の超過分が 20 W/m² を超える系列だけを使う（06_after_spray_persistence.py と同じ条件）
    usable = persistence[(persistence.excess_end > 20)][["date", "run", "pos"]]
    curves = curves.merge(usable, on=["date", "run", "pos"])
    curves["tb"] = (curves.t_min * 2).round() / 2   # 停止からの時間を30秒ごとにまとめる
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.3), sharey=True)
    for panel, months, title in [(ax[0], ("2025-08",), "8月（8/18・8/22）"), (ax[1], ("2025-09",), "9月（9/06〜9/27）")]:
        month_curves = curves[curves.date.str[:7].isin(months)]
        for positions, color, label in [([1, 2], "tab:blue", "A前（P1, P2）"), ([7, 8], "tab:red", "B前（P7, P8）"),
                                        ([3, 4, 5, 6], "tab:gray", "後側（P3〜P6）")]:
            # 位置の群ごとに、残存率の中央値と四分位の範囲（25〜75%）を描く（停止から10分まで）
            grouped = month_curves[month_curves.pos.isin(positions)].groupby("tb").frac
            median, lower, upper = grouped.median(), grouped.quantile(0.25), grouped.quantile(0.75)
            median = median[median.index <= 10]; lower = lower[median.index]; upper = upper[median.index]
            panel.plot(median.index, median.values, color=color, lw=1.8, label=label)
            panel.fill_between(median.index, lower.values, upper.values, color=color, alpha=0.12)
        panel.axhline(0, color="k", lw=0.8); panel.set_xlabel("噴霧停止からの時間 [分]"); panel.set_title(title, fontsize=10)
        panel.set_xlim(0, 10); panel.legend(fontsize=8)
    ax[0].set_ylabel("熱流束の超過分の残存率\n（停止直前 = 1、噴霧前 = 0）")
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "G_persistence.png", dpi=150); plt.close(fig)
    print("F, G done")


# ============================================================================
# 図H：9/26 の外れの内訳
# ============================================================================
def figure_h_0926_explained() -> None:
    """図H と、その数値（fig_H_runs.csv）。

    (a) 9/26 の回ごとの噴霧中の熱流束：実測と、晴れの日で決めた日射つきの式 q = h(Ts−Twb) − cG の予測
    (b) 停止5分後の残存率（前側）と日射（全7日の回）
    (c) 1日抜きの交差検証（7日）の R²：卒論の式、日射つき、噴霧前の実測 q0 を使う式
    """
    # (a) 晴れの日で決めた式で 9/26 を予測（位置ごと）
    points = pd.read_csv(CSV_DIR / "baseline_points.csv")
    tables = []
    for position in range(1, 9):
        train = points[(points.date != DAY_0926) & (points.pos == position)]
        # 日射つきの式 q = h(Ts − Twb) − cG を、重み付き最小二乗で当てはめる（predB）
        design = np.c_[train.Ts - train.Twb, -train.G]
        sqrt_weights = np.sqrt(train.w.values)
        fitted = np.linalg.lstsq(design * sqrt_weights[:, None], train.q.values * sqrt_weights, rcond=None)[0]
        test = points[(points.date == DAY_0926) & (points.pos == position)].copy()
        test["predB"] = np.c_[test.Ts - test.Twb, -test.G] @ fitted
        # 卒論の式 q = h(Ts − Twb)（原点を通る比例）でも予測する（predA）
        test["predA"] = (test.Ts - test.Twb) * (np.sum(train.w * (train.Ts - train.Twb) * train.q)
                                                / np.sum(train.w * (train.Ts - train.Twb) ** 2))
        tables.append(test)
    predicted = pd.concat(tables)
    predicted["side"] = np.where(predicted.pos.isin(FRONT_POSITIONS), "前側", "後側")
    # 9/26 の回 × 前後ごとに、実測と予測を重み付きで平均する
    by_run = predicted.groupby(["run", "side"]).apply(
        lambda g: pd.Series({"obs": np.average(g.q, weights=g.w), "predB": np.average(g.predB, weights=g.w),
                             "predA": np.average(g.predA, weights=g.w)}), include_groups=False).reset_index()
    by_run.to_csv(CSV_DIR / "fig_H_runs.csv", index=False)

    fig, ax = plt.subplots(1, 3, figsize=(14, 4.4), gridspec_kw={"width_ratios": [1.15, 1, 0.9]})
    panel = ax[0]
    # 前側（青）と後側（橙）について、実測を実線、日射つきの式の予測を破線で描く
    for side, color in (("前側", BLUE), ("後側", ORANGE)):
        side_runs = by_run[by_run.side == side]
        panel.plot(side_runs.run, side_runs.obs, "-o", color=color, lw=2, ms=7, mec="white", mew=1.5, label=f"{side} 実測")
        panel.plot(side_runs.run, side_runs.predB, "--", color=color, lw=1.5, marker="o", ms=6, mfc="white",
                   label=f"{side} 日射つきの式")
        panel.annotate(f"{side}", (6.15, side_runs.obs.iloc[-1]), color=color, va="center", fontsize=9)
    panel.set_xticks(range(1, 7)); panel.set_xlim(0.7, 6.6); panel.set_ylim(0, None)
    panel.set_xlabel("9/26 の噴霧（何回目）"); panel.set_ylabel("噴霧中の熱流束 [W/m²]")
    panel.set_title("(a) 9/26：1回目は式と合い、2回目から離れる", fontsize=10, loc="left")
    panel.legend(fontsize=8, ncol=2, loc="lower right", frameon=False)

    # (b) 残存率と日射
    drying = pd.read_csv(CSV_DIR / "drying_by_run.csv").dropna(subset=["frac_5min"])
    panel = ax[1]
    other_days, day_0926 = drying[drying.date != DAY_0926], drying[drying.date == DAY_0926]
    panel.scatter(other_days.G, other_days.frac_5min, s=40, color=GRAY, edgecolor="white", lw=1, label="ほかの7日")
    panel.scatter(day_0926.G, day_0926.frac_5min, s=60, color=BLUE, edgecolor="white", lw=1.5, label="9/26", zorder=3)
    # 停止5分後の残存率と日射のスピアマン順位相関（9/26 を含む場合と、除く場合）
    rho, p = stats.spearmanr(drying.G, drying.frac_5min)
    rho_without, p_without = stats.spearmanr(other_days.G, other_days.frac_5min)
    panel.text(0.0, 1.0, f"順位相関 {rho:.2f}（p={p:.3f}）／9/26 を除くと {rho_without:.2f}（p={p_without:.3f}）",
               transform=panel.transAxes, ha="left", va="bottom", fontsize=7.5, color=DARK_GRAY)
    panel.set_xlabel("全天日射量（気象庁 大阪、1時間平均） [W/m²]"); panel.set_ylabel("停止5分後の残存率（前側）")
    panel.set_title("(b) 日射が弱いほど、止めた後も冷却が残る\n", fontsize=10, loc="left")
    panel.legend(fontsize=8, loc="lower left", frameon=False)

    # (c) 交差検証の R²（05_weather_and_0926.py の 3. の結果から、式 A・B・E の行）
    cross_validation = pd.read_csv(CSV_DIR / "baseline_model_cv.csv")
    cross_validation = cross_validation[(cross_validation.days == "7日") & cross_validation.model.isin(["A", "B", "E"])]
    labels = {"A": "卒論の式\nh(Ts−Twb)", "B": "日射つき\n− cG を追加", "E": "噴霧前の実測\n+ βq0 を追加"}
    panel = ax[2]
    x = np.arange(3)
    # 式ごとに、前側・後側の R² を棒で並べ、値を書き添える
    for k, (side, color) in enumerate((("前側", BLUE), ("後側", ORANGE))):
        values = [cross_validation[(cross_validation.model == m) & (cross_validation.side == side)].R2.iloc[0]
                  for m in ["A", "B", "E"]]
        panel.bar(x + (k - 0.5) * 0.36, values, width=0.34, color=color, edgecolor="white", lw=2, label=side)
        for bar_x, value in zip(x + (k - 0.5) * 0.36, values):
            panel.text(bar_x, value + (0.02 if value >= 0 else -0.02), f"{value:.2f}", ha="center",
                       va="bottom" if value >= 0 else "top", fontsize=8, color=DARK_GRAY)
    panel.axhline(0, color="#c3c2b7", lw=1)
    panel.set_xticks(x, [labels[m] for m in ["A", "B", "E"]], fontsize=8); panel.set_ylim(-0.15, 1)
    panel.set_ylabel("1日抜きの交差検証の R²（9/26 を含む8日）")
    panel.set_title("(c) 噴霧前の値を入れると後側はよく合う", fontsize=10, loc="left")
    panel.legend(fontsize=8, frameon=False, loc="upper left")
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "H_0926_explained.png", dpi=150); plt.close(fig)
    print(by_run.round(1).to_string(index=False))


# ============================================================================
# 図J：9/26 の一日の流れ
# ============================================================================
def figure_j_0926_day() -> None:
    """図J：(a) 熱流束（前側・後側の4か所平均、細線は各位置）、(b) センサー面の温度（同）、(c) 温湿度計 C・T2 の相対湿度。
    青い帯は熱流束の跳ねから検出した噴霧区間。"""
    logger_10s = read_gl840(DAY_0926).resample("10s").median()
    sensors = read_thermohygrometers(DAY_0926)
    intervals = spray_intervals_0926()
    fig, ax = plt.subplots(3, 1, figsize=(10, 7.2), sharex=True, gridspec_kw={"height_ratios": [1.3, 1, 0.8]})
    # 3段すべてに噴霧区間を青い帯で塗り、1段目には何回目かの番号を書く
    for panel in ax:
        for spray_on, spray_off in intervals:
            panel.axvspan(spray_on, spray_off, color=BLUE, alpha=0.08, lw=0)
    for run_number, (spray_on, _) in enumerate(intervals, 1):
        ax[0].text(spray_on, 1.0, f" {run_number}", transform=ax[0].get_xaxis_transform(), va="top", fontsize=8, color=BLUE)
    # (a)(b)：各位置を細線、前側・後側の平均を太線で描く
    for panel, column_prefix, title, unit in ((ax[0], "q", "(a) 熱流束", "W/m²"), (ax[1], "T", "(b) センサー面の温度", "℃")):
        for positions, color, label in ((FRONT_POSITIONS, BLUE, "前側（ファン側）"), (BACK_POSITIONS, ORANGE, "後側")):
            for position in positions:
                panel.plot(logger_10s.index, logger_10s[f"{column_prefix}{position}"], color=color, lw=0.6, alpha=0.35)
            panel.plot(logger_10s.index, logger_10s[[f"{column_prefix}{p}" for p in positions]].mean(axis=1),
                       color=color, lw=2, label=f"{label}の平均")
        panel.set_ylabel(unit); panel.set_title(title, fontsize=10, loc="left")
    ax[0].legend(fontsize=8, frameon=False, loc="upper left")
    # (c)：温湿度計 C と T2 の相対湿度
    for name, color, label in (("C", MAGENTA, "温湿度計 C（外気に使用）"),
                               ("T2", VIOLET, "温湿度計 T2（ミストの近く、水が直接かかった）")):
        table = sensors[name][logger_10s.index[0]: logger_10s.index[-1]]
        ax[2].plot(table.index, table.rh, color=color, lw=1.8, label=label)
    ax[2].set_ylabel("相対湿度 [％]"); ax[2].set_title("(c) 相対湿度", fontsize=10, loc="left")
    ax[2].legend(fontsize=8, frameon=False, loc="center right")
    ax[2].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    fig.tight_layout(); fig.savefig(FIGURE_DIR / "J_0926_day.png", dpi=130); plt.close(fig)
    print("results/figures/J_0926_day.png")


if __name__ == "__main__":
    features = read_features()
    setup_figure_style("report")
    figure_a_example_event(features)
    figure_b_timing()
    figure_c_wetbulb_check(features)
    figure_d_indoor()
    figure_e_inner_model()
    figure_f_heat_transfer()
    figure_g_persistence()
    setup_figure_style("clean")
    figure_h_0926_explained()   # fig_H_runs.csv も作る（08_clothing_water_model.py の評価が使う）
    figure_j_0926_day()
