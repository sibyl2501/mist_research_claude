"""探索用の図：実験日ごとの全体図と、噴霧回ごとの拡大図

目的
  データをひととおり目で見るための図を作る。卒論の付録A（全測定日の時系列）で使う。
  個々の噴霧回の応答を確かめたいときは、拡大図（events/）を見る。

  1. 日ごとの全体図：GL840 の温度・熱流束、GL820、温湿度計の時系列を縦4段に並べる
  2. 噴霧回ごとの拡大図：日ごとに1枚。列＝その日の噴霧回、行＝熱流束・温度・容器側の温度・温湿度計 C

入力   元データ、analysis/data/events_notes.csv
出力   results/figures/overview/<日付>.png、results/figures/events/<日付>.png
卒論   付録A
実行   .venv/bin/python analysis/code/02_plot_overview.py
"""
from __future__ import annotations

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from data_loading import GL820_FILES, GL840_FILES, THERMOHYGROMETER_FOLDERS, read_gl820, read_gl840, read_thermohygrometers
from settings import FIGURE_DIR, POSITION_LABELS, setup_figure_style
from spray_runs import read_spray_notes


# ============================================================================
# 1. 日ごとの全体図
# ============================================================================
def plot_daily_overview() -> None:
    """GL840 のファイルがあるすべての日について、1日分の時系列を縦4段の図にする。"""
    output_dir = FIGURE_DIR / "overview"
    for date in GL840_FILES:
        # 1秒のデータを10秒ごとの中央値にまとめて、描く点を減らす
        logger_10s = read_gl840(date).resample("10s").median()
        fig, ax = plt.subplots(4, 1, figsize=(13, 13), sharex=True)
        # 1段目に8か所の温度、2段目に8か所の熱流束を描く
        for group in range(8):
            ax[0].plot(logger_10s.index, logger_10s[f"T{group + 1}"], lw=0.8,
                       label=f"P{group + 1} {POSITION_LABELS[group]}")
            ax[1].plot(logger_10s.index, logger_10s[f"q{group + 1}"], lw=0.8, label=f"P{group + 1}")
        ax[0].set_ylabel("GL840 温度 [°C]"); ax[0].legend(ncol=4, fontsize=8)
        ax[1].set_ylabel("熱流束 [W/m²]")
        # 3段目：GL820 の各チャンネル。半分以上が欠けている列と、値が200を超える（センサーがつながっていない）列は描かない
        if date in GL820_FILES:
            inner_logger_10s = read_gl820(date).resample("10s").median()
            for channel in inner_logger_10s.columns:
                values = inner_logger_10s[channel]
                if values.notna().mean() > 0.5 and values.abs().max() < 200:
                    ax[2].plot(inner_logger_10s.index, values, lw=0.8, label=channel)
            ax[2].legend(ncol=8, fontsize=7)
        ax[2].set_ylabel("GL820 [°C / mV]")
        # 4段目：温湿度計の気温（左の軸、実線）と相対湿度（右の軸、破線）
        if date in THERMOHYGROMETER_FOLDERS:
            sensors = read_thermohygrometers(date)
            for name, table in sensors.items():
                ax[3].plot(table.index, table["air"], lw=1, label=f"{name} 気温")
            humidity_axis = ax[3].twinx()
            for name, table in sensors.items():
                humidity_axis.plot(table.index, table["rh"], lw=0.8, ls="--", label=f"{name} RH")
            humidity_axis.set_ylabel("RH [%]")
            ax[3].legend(loc="upper left"); humidity_axis.legend(loc="upper right")
        ax[3].set_ylabel("気温 [°C]")
        ax[3].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        ax[3].set_xlim(logger_10s.index[0], logger_10s.index[-1])
        for panel in ax:
            panel.grid(alpha=0.3)
        fig.suptitle(date)
        fig.tight_layout()
        fig.savefig(output_dir / f"{date}.png", dpi=80)
        plt.close(fig)
        print(date, len(logger_10s), logger_10s.index[0], logger_10s.index[-1])


# ============================================================================
# 2. 噴霧回ごとの拡大図
# ============================================================================
def plot_spray_zooms() -> None:
    """噴霧時刻のメモにある日ごとに、噴霧回を横に並べた拡大図を作る（時刻はメモのまま。補正しない）。"""
    notes = read_spray_notes()
    output_dir = FIGURE_DIR / "events"
    for date, day_notes in notes.groupby("date"):
        # 10点（10秒）の移動中央値でならしてから描く
        logger_smooth = read_gl840(date).rolling(10, center=True).median()
        sensors = read_thermohygrometers(date)
        inner_smooth = read_gl820(date).rolling(10, center=True).median() if date in GL820_FILES else None
        n_runs = len(day_notes)
        fig, ax = plt.subplots(4, n_runs, figsize=(4.2 * n_runs, 11), sharey="row", squeeze=False)
        for column, (_, note) in enumerate(day_notes.iterrows()):
            noted_on = pd.Timestamp(f"{date} {note.mist_start}")
            noted_off = pd.Timestamp(f"{date} {note.mist_end}")
            # 噴霧開始の8分前から、噴霧停止の20分後までを切り出す
            view_start, view_end = noted_on - pd.Timedelta("8min"), noted_off + pd.Timedelta("20min")
            window = logger_smooth[view_start: view_end]
            for group in range(8):
                ax[0, column].plot(window.index, window[f"q{group + 1}"], lw=0.8, label=f"P{group + 1}")
                ax[1, column].plot(window.index, window[f"T{group + 1}"], lw=0.8)
            if inner_smooth is not None:
                inner_window = inner_smooth[view_start: view_end]
                for channel in [f"CH{i}" for i in range(1, 11)]:
                    if channel in inner_window:
                        ax[2, column].plot(inner_window.index, inner_window[channel], lw=0.8, label=channel)
            if "C" in sensors:
                sensor_c = sensors["C"][view_start: view_end]
                ax[3, column].plot(sensor_c.index, sensor_c["air"], label="C 気温")
                humidity_axis = ax[3, column].twinx()
                humidity_axis.plot(sensor_c.index, sensor_c["rh"], "--", c="tab:cyan")
                humidity_axis.set_ylim(20, 100)
            # 噴霧区間を青く塗り、メモにある広い時間帯（wide_start〜wide_end）を点線で示す
            for panel in ax[:, column]:
                panel.axvspan(noted_on, noted_off, color="tab:blue", alpha=0.12)
                if isinstance(note.wide_start, str):
                    panel.axvline(pd.Timestamp(f"{date} {note.wide_start}"), c="k", ls=":")
                if isinstance(note.wide_end, str):
                    panel.axvline(pd.Timestamp(f"{date} {note.wide_end}"), c="k", ls=":")
                panel.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M")); panel.grid(alpha=0.3)
            ax[0, column].set_title(f"{date} 第{note.run}回 {note.mist_start}-{note.mist_end}")
        ax[0, 0].set_ylabel("熱流束 W/m²"); ax[1, 0].set_ylabel("GL840 温度")
        ax[2, 0].set_ylabel("GL820 温度"); ax[3, 0].set_ylabel("C 気温")
        ax[0, 0].legend(fontsize=7, ncol=2); ax[2, 0].legend(fontsize=6, ncol=2)
        fig.tight_layout(); fig.savefig(output_dir / f"{date}.png", dpi=70); plt.close(fig)
        print(date)


if __name__ == "__main__":
    setup_figure_style("plain")
    plot_daily_overview()
    plot_spray_zooms()
