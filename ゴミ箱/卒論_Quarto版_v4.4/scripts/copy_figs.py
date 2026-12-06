"""render の後に、リポジトリの results/figures/ を本の出力先（_book/fig/）へコピーする。

本文では図を ../results/figures/xxx.png の相対パスで参照している。
HTML の本は _book/ に出力されるので、そこから ../results/figures/ は見えない。
そこで filters.lua が HTML の参照を fig/xxx.png に書き換え、このスクリプトが図をコピーする。
_quarto.yml の post-render から呼ばれる。
"""
import os
import shutil
from pathlib import Path

th = Path(__file__).resolve().parents[1]  # thesis/（このファイルは thesis/scripts/ にある）
out = th / os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "_book")
if out.exists():
    shutil.copytree(th.parent / "results" / "figures", out / "fig", dirs_exist_ok=True)
