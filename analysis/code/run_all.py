"""解析をすべて、正しい順に実行する

解析のファイルは、名前の先頭の番号（01〜10）の順に実行する。このファイルの STEPS に、その順と、各ステップに渡す引数を書いてある。
後のステップは、前のステップが results/csv に書き出した結果を読む。

使い方（リポジトリの直下で）
  .venv/bin/python analysis/code/run_all.py                         # すべて（気象庁の取り直しと、水のモデルの1日抜きは除く）
  .venv/bin/python analysis/code/run_all.py --from 05_weather_and_0926 # 途中のステップから最後まで
  .venv/bin/python analysis/code/run_all.py --only 07_report_figures   # 1つ（または複数）のステップだけ
  .venv/bin/python analysis/code/run_all.py --list                  # ステップの一覧を表示するだけ
  オプション
    --fetch-jma  気象庁のデータを取り直す（ネット接続が必要。ふだんは保存済みの results/csv/jma_*.csv を使う）
    --with-loo   服の水の量のモデルの1日抜きの当てはめ（並列でも時間がかかる）もやり直す
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent

# (ステップの名前, 実行するスクリプト, 引数, 何をするか)。上から順に実行する
STEPS = [
    ("01_prepare_features", "01_prepare_features.py", [], "噴霧時刻の補正と、噴霧回 × 位置の特徴量（features.csv）"),
    ("02_plot_overview", "02_plot_overview.py", [], "日ごとの全体図と、噴霧回ごとの拡大図（探索用）"),
    ("03_wetbulb_heat_transfer", "03_wetbulb_heat_transfer.py", [], "噴霧中の熱流束と湿球温度（h）、9/26 での確認"),
    ("04_device_and_sensor_checks", "04_device_and_sensor_checks.py", [], "室内の基準測定、装置の熱特性、センサーの対応"),
    ("05_weather_and_0926", "05_weather_and_0926.py", [], "風・日射と h、日射つきの式、噴霧前の値を入れた式"),
    ("06_after_spray_persistence", "06_after_spray_persistence.py", [], "停止後の冷却の持続（残存率）と、時刻のずれへの頑健性"),
    ("07_report_figures", "07_report_figures.py", [], "報告書・卒論の図 A〜H、J"),
    ("08_clothing_water_model_fit", "08_clothing_water_model.py", ["fit"], "服の水の量のモデル：晴れの6日で当てはめ"),
    ("08_clothing_water_model_fit_sep", "08_clothing_water_model.py", ["fit_sep"], "同：9月の4日だけで当てはめ"),
    ("08_clothing_water_model_evaluate", "08_clothing_water_model.py", ["evaluate"], "同：評価と図I（6日版）"),
    ("08_clothing_water_model_evaluate_sep", "08_clothing_water_model.py", ["evaluate", "sep"], "同：評価（9月4日版）"),
    ("09_uncertainty_and_sensitivity", "09_uncertainty_and_sensitivity.py", [], "不確かさのモンテカルロ計算、日単位の検定、基準区間の感度"),
    ("10_reanalysis", "10_reanalysis.py", [], "再解析（入れ子の式、物理の式、マルチバース、瞬時の h）"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="解析をすべて正しい順に実行する")
    parser.add_argument("--from", dest="start_from", help="このステップから最後まで実行する")
    parser.add_argument("--only", nargs="+", help="指定したステップだけを実行する")
    parser.add_argument("--list", action="store_true", help="ステップの一覧を表示するだけ")
    parser.add_argument("--fetch-jma", action="store_true", help="気象庁のデータを取り直す（ネット接続が必要）")
    parser.add_argument("--with-loo", action="store_true", help="服の水の量のモデルの1日抜きの当てはめもやり直す")
    options = parser.parse_args()

    steps = list(STEPS)
    if options.fetch_jma:  # 気象のステップの前に、気象庁のデータを取り直す
        steps = [(name, script, (["fetch"] if name == "05_weather_and_0926" else arguments), note)
                 for name, script, arguments, note in steps]
    if options.with_loo:   # 当てはめの後、評価の前に1日抜きを入れる
        at = [name for name, *_ in steps].index("08_clothing_water_model_evaluate")
        steps[at:at] = [("08_clothing_water_model_loo", "08_clothing_water_model.py", ["loo"], "同：6日の1日抜き"),
                        ("08_clothing_water_model_loo_sep", "08_clothing_water_model.py", ["loo_sep"], "同：9月4日の1日抜き")]
    names = [name for name, *_ in steps]
    if options.list:
        for name, script, arguments, note in steps:
            print(f"{name:36s} {script} {' '.join(arguments):14s} {note}")
        return
    if options.start_from:
        steps = steps[names.index(options.start_from):]
    if options.only:
        unknown = set(options.only) - set(names)
        if unknown:
            sys.exit(f"知らないステップ: {sorted(unknown)}（--list で一覧を表示）")
        steps = [step for step in steps if step[0] in options.only]

    for name, script, arguments, note in steps:
        print(f"\n===== {name}：{note}", flush=True)
        started = time.time()
        # 各スクリプトは、同じ Python で、analysis/code を作業場所にして実行する（共通の部品を import できるように）
        result = subprocess.run([sys.executable, str(CODE_DIR / script), *arguments], cwd=CODE_DIR)
        if result.returncode != 0:
            sys.exit(f"{name} が失敗しました（終了コード {result.returncode}）。ここで止めます。")
        print(f"----- {name} 完了（{time.time() - started:.0f} 秒）", flush=True)


if __name__ == "__main__":
    main()
