"""噴霧回（1回の噴霧）を扱う共通の処理

「噴霧回」は、ミストを出し始めてから止めるまでの1回分のこと。実験日ごとに数回ずつある。
噴霧の時刻は手書きのメモ（analysis/data/events_notes.csv）にあるが、ロガーの時計とずれていることがあるので、
熱流束が跳ねた時刻とのずれ（日ごとの中央値）で補正して使う（01_prepare_features.py が補正の量を求める）。

このファイルにあるもの
  - 噴霧時刻のメモ、時刻の補正量、特徴量の表（features.csv）の読み込み
  - 特徴量の表から「噴霧回の一覧」（1回1行）を作る処理
  - 9/26（メモのない日）の噴霧区間
  - 停止後の観測区間の終わりを決める処理
  - 外気として使う温湿度計と、ミストを浴びた温湿度計の選び方
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from data_loading import read_thermohygrometers
from settings import CSV_DIR, DAY_0926, SPRAY_INTERVALS_0926, SPRAY_NOTES_CSV


# ============================================================================
# 読み込み
# ============================================================================
def read_spray_notes() -> pd.DataFrame:
    """噴霧時刻のメモを読む（すべて文字列のまま）。

    列：date 実験日、run 何回目、mist_start・mist_end 噴霧の開始・停止（メモの時刻）、
        wide_start・wide_end メモにある広い時間帯（送風を含む）、distance_m ノズルからの距離、
        status（detected ならメモがなく熱流束から検出した回）、note 備考
    """
    return pd.read_csv(SPRAY_NOTES_CSV, dtype=str)


def read_clock_offsets() -> dict[str, float]:
    """日ごとの時刻の補正量 [秒]（メモの時刻に足す）。timing_check.csv から求める。

    補正量 = その日の「立ち上がりのずれ」と「立ち下がりのずれ」をまとめた中央値。
    ずれ = 熱流束が跳ねた時刻 − メモの時刻（正なら、ロガーの時計がメモより遅れている）。
    timing_check.csv に無い日（メモが無く熱流束から検出した日）の補正は 0 とする。
    """
    timing = pd.read_csv(CSV_DIR / "timing_check.csv")
    return {date: float(np.median(np.r_[day.lag_on_s, day.lag_off_s])) for date, day in timing.groupby("date")}


def read_features() -> pd.DataFrame:
    """特徴量の表（features.csv、噴霧回 × 位置で1行）を、時刻の列 t_on・t_off を日時にして読む。"""
    return pd.read_csv(CSV_DIR / "features.csv", parse_dates=["t_on", "t_off"])


def runs_from_features(features: pd.DataFrame, **extra_columns: str) -> pd.DataFrame:
    """特徴量の表（噴霧回 × 位置）から、噴霧回の一覧（1回1行）を作る。

    いつも入る列：date, run, t_on（補正後の噴霧開始）, t_off（補正後の噴霧停止）
    extra_columns：ほかに欲しい列を「新しい列名="features.csv の列名"」で渡す（例：Twb="Twb", dur="dur_min"）。
    同じ回の位置ごとの行は値が同じなので、最初の行の値を使う。
    """
    columns = dict(t_on=("t_on", "first"), t_off=("t_off", "first"))
    columns.update({new_name: (source, "first") for new_name, source in extra_columns.items()})
    return features.groupby(["date", "run"]).agg(**columns).reset_index()


def spray_intervals_0926() -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """9/26 の噴霧区間（開始, 停止）を日時の組のリストで返す（settings.SPRAY_INTERVALS_0926 を日時にしたもの）。"""
    return [(pd.Timestamp(f"{DAY_0926} {start}"), pd.Timestamp(f"{DAY_0926} {stop}"))
            for start, stop in SPRAY_INTERVALS_0926]


# ============================================================================
# 区間の決め方
# ============================================================================
def next_spray_start(spray_starts, this_start, default):
    """this_start より後で最初の噴霧開始の時刻。後に噴霧がなければ default を返す。"""
    return min([start for start in spray_starts if start > this_start], default=default)


def after_spray_window_end(spray_off, next_start, data_end, minutes_after_stop, margin_before_next):
    """停止後の観測区間の終わり：「停止の minutes_after_stop 分後」「次の噴霧の margin_before_next 前」
    「データの終わり」のうち、いちばん早い時刻。"""
    return min(spray_off + pd.Timedelta(minutes=minutes_after_stop), next_start - margin_before_next, data_end)


# ============================================================================
# 温湿度計の選び方
# ============================================================================
def select_ambient_and_plume_sensors(date: str, spray_windows) -> tuple[str, str | None, pd.Series]:
    """噴霧中に湿度がいちばん動かなかった温湿度計を「外気」、いちばん動いたものを「ミスト内」とする。

    spray_windows: [(噴霧開始, 噴霧停止), ...]
    返す値：(外気の温湿度計の名前, ミスト内の温湿度計の名前（無ければ None）, 温湿度計ごとの点数)
    """
    sensors = read_thermohygrometers(date)
    # 温湿度計ごとに、各噴霧区間（前後2分を含む）の湿度の振れ幅を求め、その中央値を点数にする
    score = {}
    for name, table in sensors.items():
        ranges = []
        for start, stop in spray_windows:
            window = table[start - pd.Timedelta("2min"): stop + pd.Timedelta("2min")]
            if len(window) > 3:
                ranges.append(window.rh.max() - window.rh.min())
        score[name] = np.nanmedian(ranges) if ranges else np.nan
    # 点数が最も小さい1台を外気計、最も大きい1台をミスト内の計とする（振れ幅が15%以下なら、ミスト内の計はなしとする）
    score = pd.Series(score).dropna().sort_values()
    ambient = score.index[0]
    plume = score.index[-1] if score.iloc[-1] > 15 else None
    return ambient, plume, score
