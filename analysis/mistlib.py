"""ミスト服実験データの読み込み（Claude作業用）

- GL840: 外側（センサー面）の温度8ch + 熱流束電圧8ch, 1秒
- GL820: "inside" と呼ばれていたロガー。温度10ch + (熱電対断線ch + 電圧ch)
- 温湿度計 C / T2 / T7: 10秒間隔
- GL840 の内部時計は 8/22 以降 +8日ずれている（GL820 と開始時刻が1秒以内で一致することで確認）
"""
from __future__ import annotations

import csv
import io
import os
from pathlib import Path

import numpy as np
import pandas as pd

# リポジトリの直下（このファイルは analysis/ にある）。
# 結果は REPO / "results/csv"・REPO / "results/figures"、噴霧時刻のメモは REPO / "data/events_notes.csv" に置く。
REPO = Path(__file__).resolve().parent.parent
# 元データのフォルダ（250818☆/ などの日付フォルダがあるところ）。生データはリポジトリに入れていない。
# 環境変数 MIST_DATA で指定できる。指定しなければ、リポジトリの1つ上のフォルダを使う。
ROOT = Path(os.environ.get("MIST_DATA", REPO.parent)).expanduser().resolve()

# 感度定数 mV/(W/m2)。2025年に撮ったセンサーのラベル写真を見て、写真の順に打ち込んだ値（旧 mist_charts.py と同じ）。
# 値はラベルと一致する。並びは写真の順だが、室内の一様な状態の電圧の比とよく合う（全並びの上位0.18%）ので、
# 少なくとも 931 が第3組、544・546 が第6・7組なのは確か。残り5本は値が1.5%しか違わない。確認は 22_sensor_order_check.py。
S = np.array([0.00978, 0.00985, 0.01145, 0.00985, 0.00971, 0.01073, 0.01056, 0.00975])
# GL840 の ch ペア j=1..8 の位置ラベル
# 旧凡例は A前左,A前右,A後右,A後左,B前左,B前右,B後右,B後左 だったが、
# 「値が高い方が前（ファン側）」というユーザー回答（2026-11-30）に合わせ、Bの前後を入れ替えた。
# 左右は確認できないので 1/2 で表す。
POS = ["A前1", "A前2", "A後1", "A後2", "B後1", "B後2", "B前1", "B前2"]

# 実験日 -> GL840 ファイル（実日付, ロガー内部日付とのずれ[日]）
GL840 = {
    "2025-07-21": ("250721☆/250721-125157.CSV", 0),
    "2025-08-01": ("250801☆/250801-140051.CSV", 0),
    "2025-08-18": ("250818☆/250818-120548.CSV", 0),
    "2025-08-22": ("250822☆/250822-121425.CSV", 8),
    "2025-09-06": ("250906☆/250906_outside_py.CSV", 8),
    "2025-09-19": ("250919☆/250919-111929.CSV", 8),
    # ☆フォルダ版はExcel再保存で秒が消えている。原本を使う
    "2025-09-22": ("どれかがミストを使わずに室内でやったやつ/250930/250930-125649.CSV", 8),
    "2025-09-26": ("どれかがミストを使わずに室内でやったやつ/251004/251004-120305.CSV", 8),
    "2025-09-27": ("250927☆/250927-123540.CSV", 8),
    "2025-10-24": ("どれかがミストを使わずに室内でやったやつ/251101/251101-135823.CSV", 8),
    "2025-10-28": ("どれかがミストを使わずに室内でやったやつ/251105/251105-115342.CSV", 8),
}

# 実験日 -> GL820（容器側の温度 CH1〜8 と外気温の熱電対 CH9・CH10、1秒）のファイル。ファイルがある日だけ載せる
GL820 = {
    "2025-07-21": "250721☆/250721-125341_UG.CSV",
    "2025-08-01": "250801☆/250801-140237_UG.CSV",
    "2025-08-18": "250818☆/250818-120734_UG.CSV",
    "2025-08-22": "250822☆/250822-121423_UG.CSV",
    "2025-09-06": "250906☆/250906-122610_UG.CSV",
    "2025-09-19": "250919☆/250919-111928_UG.CSV",
    "2025-09-22": "250922☆/250922-125648_UG.CSV",
    "2025-09-27": "250927☆/250927-inside.CSV",
}

# 実験日 -> 温湿度計（C・T2・T7・M、10秒）の CSV が入っているフォルダ
ENV_DIR = {
    "2025-07-21": "250721☆", "2025-08-01": "250801☆", "2025-08-18": "250818☆",
    "2025-08-22": "250822☆", "2025-09-06": "250906☆", "2025-09-19": "250919☆",
    "2025-09-22": "250922☆", "2025-09-26": "temp250926", "2025-09-27": "250927☆",
    "2025-09-01": "temp_250901",
}


def ambient_sensor(date: str, windows) -> tuple[str, str | None, pd.DataFrame]:
    """噴霧区間で湿度の変化が最も小さい温湿度計を「外気」、最も大きいものを「ミスト内」とする。
    windows: [(t_on, t_off), ...]"""
    env = read_env(date)
    # 温湿度計ごとに、各噴霧区間（前後2分を含む）の湿度の振れ幅を求め、その中央値を点数にする
    score = {}
    for k, e in env.items():
        r = []
        for a, b in windows:
            w = e[a - pd.Timedelta("2min"): b + pd.Timedelta("2min")]
            if len(w) > 3:
                r.append(w.rh.max() - w.rh.min())
        score[k] = np.nanmedian(r) if r else np.nan
    # 点数が最も小さい1台を外気計、最も大きい1台をミスト内の計とする（振れ幅が15%以下なら、ミスト内の計はなしとする）
    sc = pd.Series(score).dropna().sort_values()
    amb = sc.index[0]
    plume = sc.index[-1] if sc.iloc[-1] > 15 else None
    return amb, plume, sc


# CSV を行のリストとして読む。ロガーの出力は Shift_JIS（cp932）が多いので、文字コードを順に試す
def _rows(path: Path):
    raw = path.read_bytes()
    for enc in ("cp932", "utf-8-sig", "utf-8"):
        try:
            return list(csv.reader(io.StringIO(raw.decode(enc))))
        except UnicodeDecodeError:
            continue
    raise ValueError(path)


# 文字列を数値にする（空白と「+」を取り除く）。数値にできなければ NaN を返す
def _num(x):
    try:
        return float(str(x).replace(" ", "").replace("+", ""))
    except (TypeError, ValueError):
        return np.nan


# ロガーの CSV の頭にある「開始時刻」の行から、記録を始めた日時を読む
def _start_time(rows):
    for r in rows[:40]:
        if r and r[0] == "開始時刻":
            d, t = r[1], r[2]
            return pd.Timestamp(d.replace("/", "-") + " " + t)
    raise ValueError("開始時刻 not found")


# 「番号」の行を見出しとして、その2行下から始まるデータの行（先頭が数値の行）を取り出す
def _body(rows):
    h = next(i for i, r in enumerate(rows) if r and r[0].strip() in ("番号",))
    body = [r for r in rows[h + 2:] if r and np.isfinite(_num(r[0]))]
    return rows[h], body


def read_gl840(date: str) -> pd.DataFrame:
    """1秒データ。列 T1..T8 [degC], V1..V8 [mV], q1..q8 [W/m2]。index は実時刻。"""
    rel, offset = GL840[date]
    rows = _rows(ROOT / rel)
    header, body = _body(rows)
    idx = np.array([int(_num(r[0])) for r in body])
    # 時刻列（秒が残っていれば使う。無ければ開始時刻+番号で再構成）
    t_raw = pd.to_datetime([r[1].replace("/", "-") for r in body], errors="coerce")
    if pd.Series(t_raw).duplicated().any() or pd.isna(t_raw).any():
        t_raw = _start_time(rows) + pd.to_timedelta(idx - idx[0], unit="s")
    # GL840 の内部時計のずれ（8/22 以降は+8日）を引いて、実際の日時にする
    t = pd.DatetimeIndex(t_raw) - pd.Timedelta(days=offset)
    d = pd.DataFrame(index=t)
    # GL840 の列は「温度・電圧」の組が8組並ぶ。電圧を感度定数で割って熱流束にする
    for j in range(8):
        d[f"T{j+1}"] = [_num(r[3 + 2 * j]) for r in body]
        d[f"V{j+1}"] = [_num(r[4 + 2 * j]) for r in body]
        d[f"q{j+1}"] = d[f"V{j+1}"] / S[j]
    d.index.name = "time"
    # 補正した日付が実験日と合っているかを確かめる（合わなければ止まる）
    assert str(d.index[0].date()) == date, (date, d.index[0])
    if date in SWAP_B:
        d = _swap_b(d, "{}{}")
    return d


# 7/21・8/01 は、容器 B で第5・6組の方が大きく応答した（ほかの日は第7・8組）。
# 「値が高い方が前（ファン側）」の決め方に合わせ、この2日は B の前後の組を入れ替えて位置 P5〜P8 に当てる。
SWAP_B = {"2025-07-21", "2025-08-01"}


# 容器 B の前後の組（第5・6組 ⇔ 第7・8組）の列を入れ替える。fmt は列名の形（"{}{}" なら T5・q5・CH5 など）
def _swap_b(d, fmt):
    d = d.copy()
    for a, b in ((5, 7), (6, 8)):
        for pre in ("T", "V", "q", "CH"):
            ca, cb = fmt.format(pre, a), fmt.format(pre, b)
            if ca in d.columns and cb in d.columns:
                d[[ca, cb]] = d[[cb, ca]].values
    return d


# GL820 を読む。列は CH1〜CH20（使っているのは CH1〜10）。時刻の秒が消えていれば、開始時刻と番号から作り直す
def read_gl820(date: str) -> pd.DataFrame:
    rel = GL820[date]
    rows = _rows(ROOT / rel)
    header, body = _body(rows)
    t = pd.to_datetime([r[1].replace("/", "-") for r in body], errors="coerce")
    if pd.Series(t).duplicated().any() or pd.isna(t).any():
        idx = np.array([int(_num(r[0])) for r in body])
        t = _start_time(rows) + pd.to_timedelta(idx - idx[0], unit="s")
    # 見出しから列名を取り、各列を数値にして表にする
    cols = [c.strip() for c in header[3:23]]
    d = pd.DataFrame({c: [_num(r[3 + k]) for r in body] for k, c in enumerate(cols)},
                     index=pd.DatetimeIndex(t))
    d.index.name = "time"
    if date in SWAP_B:  # 容器側の温度も、熱流束センサーの組と同じく入れ替える
        d = _swap_b(d, "{}{}")
    return d


def read_env(date: str) -> dict[str, pd.DataFrame]:
    """C, T2, T7 の温湿度（10秒）。存在するものだけ返す。"""
    folder = ROOT / ENV_DIR[date]
    ymd = pd.Timestamp(date).strftime("%y%m%d")
    out = {}
    for key in ("C", "T2", "T7", "M"):
        f = folder / f"{ymd}{key}.csv"
        if not f.exists():
            continue
        rows = _rows(f)
        body = [r for r in rows[3:] if r and r[0]]
        d = pd.DataFrame({
            "air": [_num(r[2]) for r in body],
            "rh": [_num(r[3]) for r in body],
        }, index=pd.to_datetime([r[0] for r in body]))
        d.index.name = "time"
        out[key] = d
    return out


# GL240（別のロガー）の CSV を読む。ファイルのパスを直接渡す
def read_gl240(path: str) -> pd.DataFrame:
    rows = _rows(ROOT / path)
    header, body = _body(rows)
    t = pd.to_datetime([r[1].replace("/", "-") for r in body])
    cols = [c.strip() for c in header[3:] if c.strip().startswith("CH")]
    d = pd.DataFrame({c: [_num(r[3 + k]) for r in body] for k, c in enumerate(cols)},
                     index=pd.DatetimeIndex(t))
    return d


# ---- 湿り空気 ----
def psat_kpa(T):
    """飽和水蒸気圧 [kPa]（Magnus-Tetens）"""
    T = np.asarray(T, float)
    return 0.61094 * np.exp(17.625 * T / (T + 243.04))


def wet_bulb(T, rh):
    """湿球温度 [degC]（Stull 2011 の近似式, 5-99%RH, -20-50degC で誤差 <1K 程度）"""
    T = np.asarray(T, float)
    rh = np.asarray(rh, float)
    return (T * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
            + np.arctan(T + rh) - np.arctan(rh - 1.676331)
            + 0.00391838 * rh ** 1.5 * np.arctan(0.023101 * rh) - 4.686035)
