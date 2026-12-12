"""解析全体で共通の設定：ファイルの場所、実験の決めごと、図の体裁

どのスクリプトも、場所や実験条件の決めごとをここから読み込みます。
値を変えたいときは、このファイルの1か所を直せば全体に反映されます。

このファイルにあるもの
  1. ファイルの場所（リポジトリ、元データ、結果の CSV と図）
  2. センサーの位置（P1〜P8）と、前側・後側の分け方
  3. 実験日の分け方（晴れの7日、9/26、室内の2日）と、9/26 の噴霧区間
  4. 図の体裁（フォントは卒論に合わせて游ゴシック）と、図で使う色
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

# ============================================================================
# 1. ファイルの場所
# ============================================================================
CODE_DIR = Path(__file__).resolve().parent        # analysis/code（このファイルがあるところ）
ANALYSIS_DIR = CODE_DIR.parent                     # analysis
REPO_DIR = ANALYSIS_DIR.parent                     # リポジトリの直下

# 噴霧時刻のメモ（実験日・何回目・噴霧の開始と停止の時刻など）。列の意味は analysis/README.md を参照
SPRAY_NOTES_CSV = ANALYSIS_DIR / "data" / "events_notes.csv"

# 元データ（ロガーと温湿度計の CSV）のフォルダ。250818☆/ などの日付フォルダが並んでいるところ。
# 生データはリポジトリに入れていない。環境変数 MIST_DATA で場所を指定できる。
# 指定しなければ、リポジトリの1つ上のフォルダ（ふだんの置き方では「2025ミスト服」フォルダ）を使う。
RAW_DATA_DIR = Path(os.environ.get("MIST_DATA", REPO_DIR.parent)).expanduser().resolve()

# 結果の置き場所。CSV は results/csv、図は results/figures（再解析の図は results/figures/reanalysis）
CSV_DIR = REPO_DIR / "results" / "csv"
FIGURE_DIR = REPO_DIR / "results" / "figures"
REANALYSIS_FIGURE_DIR = FIGURE_DIR / "reanalysis"
# 9/26 の可視化ページ（viz_0926/）の出力先。生データから作るので、リポジトリの外（元データのフォルダの viz_0926/）に置く。
# 環境変数 MIST_VIZ_OUT で別の場所を指定できる。
VIZ_0926_OUTPUT_DIR = Path(os.environ.get("MIST_VIZ_OUT", RAW_DATA_DIR / "viz_0926")).expanduser().resolve()

# ============================================================================
# 2. センサーの位置
# ============================================================================
# 熱流束センサーと温度センサーは8組（P1〜P8）。容器 A と容器 B に4組ずつ、前（ファン側）と後に2組ずつ付けた。
# 左右は確認できないので 1・2 で表す。
#   旧凡例は A前左, A前右, A後右, A後左, B前左, B前右, B後右, B後左 だったが、
#   「値が高い方が前（ファン側）」というユーザーの回答（2026-11-30）に合わせて、B の前後を入れ替えた。
POSITION_LABELS = ["A前1", "A前2", "A後1", "A後2", "B後1", "B後2", "B前1", "B前2"]  # P1〜P8 の順
ALL_POSITIONS = [1, 2, 3, 4, 5, 6, 7, 8]
FRONT_POSITIONS = [1, 2, 7, 8]   # 前側（ファン側。ミストが直接当たる）：A前 P1・P2、B前 P7・P8
BACK_POSITIONS = [3, 4, 5, 6]    # 後側：A後 P3・P4、B後 P5・P6

# ============================================================================
# 3. 実験日と、9/26 の噴霧区間
# ============================================================================
# 晴れの7日：卒論の主な解析に使う日（噴霧時刻のメモがある日。8/1 はメモがなく、熱流束の跳ねから検出した）
SUNNY_DAYS = ["2025-08-01", "2025-08-18", "2025-08-22", "2025-09-06", "2025-09-19", "2025-09-22", "2025-09-27"]
# 9/26：曇りの日。噴霧時刻のメモがないので、主な解析には使わず、決めた式が当てはまるかの確認に使う
DAY_0926 = "2025-09-26"
# 室内（ミストなし）で測った2日。熱流束のゼロ点と、装置の熱の伝わり方を調べるのに使う
INDOOR_DAYS = ["2025-10-24", "2025-10-28"]

# 9/26 の噴霧区間（開始, 停止）。メモがないので、前側の熱流束の20秒差分の跳ね（> 30 W/m² の立ち上がりと
# < −25 W/m² の立ち下がりの組）から検出した。9/26 を扱うすべての解析でこの区間を使う。
SPRAY_INTERVALS_0926 = [("12:41:23", "12:51:33"), ("12:53:35", "12:57:36"), ("13:05:25", "13:09:57"),
                        ("13:17:29", "13:22:04"), ("13:41:17", "13:45:14"), ("14:03:24", "14:07:11")]

# ============================================================================
# 4. 図の体裁と色
# ============================================================================
# 日本語のフォント。卒論の本文（Word）が游ゴシックなので、図も游ゴシックにそろえる。
# 游ゴシックが無い環境（Linux など）では、後ろに並べたフォントのうち見つかったものを使う。
JAPANESE_FONTS = ["YuGothic", "Yu Gothic", "Hiragino Sans", "IPAexGothic", "Noto Sans CJK JP"]

# 図で使う色（青＝前側・9/26 など、橙＝後側、灰＝ほかの日、濃い灰＝文字や実測の線）
BLUE = "#2a78d6"
ORANGE = "#eb6834"
GRAY = "#b9b7ae"
DARK_GRAY = "#52514e"
AQUA = "#1baf7a"
MAGENTA = "#e87ba4"
VIOLET = "#6250d6"


def setup_figure_style(style: str = "plain", font_size: float | None = None) -> None:
    """matplotlib の体裁を整える。図を描く前に呼ぶ（呼ぶたびに設定し直す）。

    style:
      "plain"  : フォントだけ設定する（探索用の図。目盛りの線は図ごとに付ける）
      "report" : 文字の大きさ10、薄い目盛りの線を付ける（報告書・卒論の図）
      "clean"  : "report" に加えて、上と右の枠線を消す（成果まとめの図）
    font_size: 文字の大きさを指定したいときだけ渡す（再解析の図は 13）
    """
    import matplotlib
    matplotlib.use("Agg")  # 画面を開かずにファイルへ保存する
    import matplotlib.pyplot as plt

    plt.rcdefaults()  # 前に設定した体裁を消してから設定し直す（1つのスクリプトで体裁を切り替えるときのため）
    # 見つからないフォントの警告は出さない（後ろの候補に切り替わるだけなので）
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    plt.rcParams["font.family"] = JAPANESE_FONTS
    plt.rcParams["axes.unicode_minus"] = False  # 日本語フォントで負の記号が欠けないようにする
    if style in ("report", "clean"):
        plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": 0.3})
    if style == "clean":
        plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False})
    if font_size is not None:
        plt.rcParams["font.size"] = font_size
