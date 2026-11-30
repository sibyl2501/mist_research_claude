"""render の後に、リポジトリ直下の fig/ を本の出力先（_book/fig/）へコピーする。

本文では図を ../fig/xxx.png の相対パスで参照している。
HTML の本は _book/ に出力されるので、そこから ../fig/ は見えない。
そこで filters.lua が HTML の参照を fig/xxx.png に書き換え、このスクリプトが図をコピーする。
"""
import os
import shutil
from pathlib import Path

here = Path(__file__).resolve().parent
out = here / os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "_book")
if out.exists():
    shutil.copytree(here.parent / "fig", out / "fig", dirs_exist_ok=True)
