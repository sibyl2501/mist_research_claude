"""元データ（ロガーと温湿度計の CSV）の読み込み

実験で使った記録装置
  GL840（グラフテック）  : 外側＝センサー面の温度 8ch と、熱流束センサーの電圧 8ch。1秒ごと。
                           熱流束 [W/m²] は、電圧 [mV] を感度定数 [mV/(W/m²)] で割って求める。
  GL820（グラフテック）  : 容器側の温度 CH1〜8 と、外気温の熱電対 CH9・CH10。1秒ごと。
                           元のファイルでは "inside" と呼ばれていた。ファイルがある日だけ使える。
  温湿度計 C・T2・T7・M  : 気温と相対湿度。10秒ごと。日によってどれが外気でどれがミストを浴びたかが違うので、
                           噴霧中の湿度の振れ方から選ぶ（spray_runs.select_ambient_and_plume_sensors）。

データの癖（読み込むときに直している）
  - GL840 の内部時計の日付は、8/22 以降 8日進んでいた（GL820 と記録の開始時刻が1秒以内で一致することで確認）。
    下の GL840_FILES に日ごとのずれ（日数）を書き、読み込むときに引く。
  - Excel で保存し直したファイルは時刻の秒が消えている。そのときは「開始時刻 + 番号（秒）」で時刻を作り直す。
  - 7/21・8/01 は、容器 B の前後の組が他の日と逆だった。読み込むときに入れ替えて、P5〜P8 の意味をそろえる。

読み込んだ表の列名（どのスクリプトもこの名前で使う）
  read_gl840 : T1〜T8 センサー面の温度 [°C]、V1〜V8 熱流束センサーの電圧 [mV]、q1〜q8 熱流束 [W/m²]
  read_gl820 : CH1〜CH20（使っているのは CH1〜CH10）。CH1〜8 は容器側の温度 [°C]、CH9 は濡れる熱電対
  read_thermohygrometers : 温湿度計ごとの表。air 気温 [°C]、rh 相対湿度 [%]
  どの表も、行の見出し（index）は実際の日時。
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

import numpy as np
import pandas as pd

from settings import RAW_DATA_DIR

# ============================================================================
# 熱流束センサーの感度定数と、ファイルの一覧
# ============================================================================
# 感度定数 [mV/(W/m²)]。GL840 の組の順（P1〜P8）に並べてある。
# 2025年に撮ったセンサーのラベル写真を見て、写真の順に打ち込んだ値（旧 mist_charts.py と同じ）。値はラベルと一致する。
# 並びは写真の順だが、室内の一様な状態の電圧の比とよく合う（全並びの上位0.18%）ので、少なくとも 6410-931 が第3組、
# 5802-544・546 が第6・7組なのは確か。残り5本は値が1.5%しか違わない。確認は 04_device_and_sensor_checks.py の
# 「センサーの対応」の節。
HEAT_FLUX_SENSITIVITY = np.array([0.00978, 0.00985, 0.01145, 0.00985, 0.00971, 0.01073, 0.01056, 0.00975])

# 実験日 → GL840 のファイル（元データのフォルダからの場所, ロガーの内部日付のずれ [日]）
GL840_FILES = {
    "2025-07-21": ("250721☆/250721-125157.CSV", 0),
    "2025-08-01": ("250801☆/250801-140051.CSV", 0),
    "2025-08-18": ("250818☆/250818-120548.CSV", 0),
    "2025-08-22": ("250822☆/250822-121425.CSV", 8),
    "2025-09-06": ("250906☆/250906_outside_py.CSV", 8),
    "2025-09-19": ("250919☆/250919-111929.CSV", 8),
    # ☆フォルダの版は Excel で保存し直して秒が消えているので、原本を使う
    "2025-09-22": ("どれかがミストを使わずに室内でやったやつ/250930/250930-125649.CSV", 8),
    "2025-09-26": ("どれかがミストを使わずに室内でやったやつ/251004/251004-120305.CSV", 8),
    "2025-09-27": ("250927☆/250927-123540.CSV", 8),
    "2025-10-24": ("どれかがミストを使わずに室内でやったやつ/251101/251101-135823.CSV", 8),
    "2025-10-28": ("どれかがミストを使わずに室内でやったやつ/251105/251105-115342.CSV", 8),
}

# 実験日 → GL820 のファイル。ファイルがある日だけ載せている（9/26 と室内の2日は無い）
GL820_FILES = {
    "2025-07-21": "250721☆/250721-125341_UG.CSV",
    "2025-08-01": "250801☆/250801-140237_UG.CSV",
    "2025-08-18": "250818☆/250818-120734_UG.CSV",
    "2025-08-22": "250822☆/250822-121423_UG.CSV",
    "2025-09-06": "250906☆/250906-122610_UG.CSV",
    "2025-09-19": "250919☆/250919-111928_UG.CSV",
    "2025-09-22": "250922☆/250922-125648_UG.CSV",
    "2025-09-27": "250927☆/250927-inside.CSV",
}

# 実験日 → 温湿度計（C・T2・T7・M）の CSV が入っているフォルダ
THERMOHYGROMETER_FOLDERS = {
    "2025-07-21": "250721☆", "2025-08-01": "250801☆", "2025-08-18": "250818☆",
    "2025-08-22": "250822☆", "2025-09-06": "250906☆", "2025-09-19": "250919☆",
    "2025-09-22": "250922☆", "2025-09-26": "temp250926", "2025-09-27": "250927☆",
    "2025-09-01": "temp_250901",
}

# 容器 B の前後の組が逆だった日。7/21・8/01 は、容器 B で第5・6組の方が大きく応答した（ほかの日は第7・8組）。
# 「値が高い方が前（ファン側）」の決め方に合わせ、この2日は B の前後の組を入れ替えて P5〜P8 に当てる。
DAYS_WITH_CONTAINER_B_SWAPPED = {"2025-07-21", "2025-08-01"}


# ============================================================================
# CSV を読むための小さな道具
# ============================================================================
def _read_csv_rows(path: Path) -> list[list[str]]:
    """CSV を「行のリスト」として読む。ロガーの出力は Shift_JIS（cp932）が多いので、文字コードを順に試す。"""
    raw_bytes = path.read_bytes()
    for encoding in ("cp932", "utf-8-sig", "utf-8"):
        try:
            return list(csv.reader(io.StringIO(raw_bytes.decode(encoding))))
        except UnicodeDecodeError:
            continue
    raise ValueError(f"文字コードが分からない: {path}")


def _to_number(text) -> float:
    """文字列を数値にする（空白と「+」を取り除く）。数値にできなければ NaN を返す。"""
    try:
        return float(str(text).replace(" ", "").replace("+", ""))
    except (TypeError, ValueError):
        return np.nan


def _recording_start_time(rows) -> pd.Timestamp:
    """ロガーの CSV の頭にある「開始時刻」の行から、記録を始めた日時を読む。"""
    for row in rows[:40]:
        if row and row[0] == "開始時刻":
            date_text, time_text = row[1], row[2]
            return pd.Timestamp(date_text.replace("/", "-") + " " + time_text)
    raise ValueError("開始時刻の行が見つからない")


def _header_and_data_rows(rows):
    """「番号」の行を見出しとして返し、その2行下から始まるデータの行（先頭が数値の行）を取り出す。"""
    header_index = next(i for i, row in enumerate(rows) if row and row[0].strip() in ("番号",))
    data_rows = [row for row in rows[header_index + 2:] if row and np.isfinite(_to_number(row[0]))]
    return rows[header_index], data_rows


def _timestamps_or_rebuilt(rows, data_rows) -> pd.DatetimeIndex:
    """データの行の時刻を読む。秒が消えて同じ時刻が並ぶとき（Excel で保存し直したファイル）や、
    読めない時刻があるときは、「開始時刻 + 番号（秒）」で時刻を作り直す。"""
    times = pd.to_datetime([row[1].replace("/", "-") for row in data_rows], errors="coerce")
    if pd.Series(times).duplicated().any() or pd.isna(times).any():
        numbers = np.array([int(_to_number(row[0])) for row in data_rows])
        times = _recording_start_time(rows) + pd.to_timedelta(numbers - numbers[0], unit="s")
    return pd.DatetimeIndex(times)


def _swap_container_b_front_back(table: pd.DataFrame) -> pd.DataFrame:
    """容器 B の前後の組（第5・6組 ⇔ 第7・8組）の列を入れ替える。T・V・q（GL840）と CH（GL820）のどれにも使う。"""
    table = table.copy()
    for group_a, group_b in ((5, 7), (6, 8)):
        for prefix in ("T", "V", "q", "CH"):
            column_a, column_b = f"{prefix}{group_a}", f"{prefix}{group_b}"
            if column_a in table.columns and column_b in table.columns:
                table[[column_a, column_b]] = table[[column_b, column_a]].values
    return table


# ============================================================================
# 読み込みの関数
# ============================================================================
def read_gl840(date: str) -> pd.DataFrame:
    """GL840 の1秒データを読む。

    返す表の列：T1〜T8 [°C]、V1〜V8 [mV]、q1〜q8 [W/m²]。行の見出しは、時計のずれを直した実際の日時。
    """
    relative_path, clock_offset_days = GL840_FILES[date]
    rows = _read_csv_rows(RAW_DATA_DIR / relative_path)
    _, data_rows = _header_and_data_rows(rows)
    # GL840 の内部時計のずれ（8/22 以降は +8日）を引いて、実際の日時にする
    times = _timestamps_or_rebuilt(rows, data_rows) - pd.Timedelta(days=clock_offset_days)
    table = pd.DataFrame(index=times)
    # GL840 の列は、4列目から「温度・電圧」の組が8組並ぶ。電圧を感度定数で割って熱流束にする
    for group in range(8):
        table[f"T{group + 1}"] = [_to_number(row[3 + 2 * group]) for row in data_rows]
        table[f"V{group + 1}"] = [_to_number(row[4 + 2 * group]) for row in data_rows]
        table[f"q{group + 1}"] = table[f"V{group + 1}"] / HEAT_FLUX_SENSITIVITY[group]
    table.index.name = "time"
    # 直した日付が実験日と合っているかを確かめる（合わなければ止まる）
    assert str(table.index[0].date()) == date, (date, table.index[0])
    if date in DAYS_WITH_CONTAINER_B_SWAPPED:
        table = _swap_container_b_front_back(table)
    return table


def read_gl820(date: str) -> pd.DataFrame:
    """GL820 の1秒データを読む。列は CH1〜CH20（使っているのは CH1〜CH10）。"""
    rows = _read_csv_rows(RAW_DATA_DIR / GL820_FILES[date])
    header, data_rows = _header_and_data_rows(rows)
    times = _timestamps_or_rebuilt(rows, data_rows)
    # 見出しから列名を取り、各列を数値にして表にする
    column_names = [name.strip() for name in header[3:23]]
    table = pd.DataFrame({name: [_to_number(row[3 + k]) for row in data_rows] for k, name in enumerate(column_names)},
                         index=times)
    table.index.name = "time"
    if date in DAYS_WITH_CONTAINER_B_SWAPPED:  # 容器側の温度も、熱流束センサーの組と同じく入れ替える
        table = _swap_container_b_front_back(table)
    return table


def read_thermohygrometers(date: str) -> dict[str, pd.DataFrame]:
    """温湿度計 C・T2・T7・M の10秒データを読む。その日にファイルがあるものだけを、
    {温湿度計の名前: 表（列 air 気温 [°C]、rh 相対湿度 [%]）} の形で返す。"""
    folder = RAW_DATA_DIR / THERMOHYGROMETER_FOLDERS[date]
    yymmdd = pd.Timestamp(date).strftime("%y%m%d")
    sensors = {}
    for name in ("C", "T2", "T7", "M"):
        path = folder / f"{yymmdd}{name}.csv"   # 例：250919C.csv
        if not path.exists():
            continue
        rows = _read_csv_rows(path)
        data_rows = [row for row in rows[3:] if row and row[0]]   # 頭の3行は見出し
        table = pd.DataFrame({
            "air": [_to_number(row[2]) for row in data_rows],
            "rh": [_to_number(row[3]) for row in data_rows],
        }, index=pd.to_datetime([row[0] for row in data_rows]))
        table.index.name = "time"
        sensors[name] = table
    return sensors
