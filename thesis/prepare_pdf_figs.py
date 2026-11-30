"""PDF（Typst）の render の前に、リポジトリ直下の fig/ を thesis/_fig/ にコピーする。

Typst はプロジェクト（thesis/）の外のファイルを読めないため、../fig/ の図をそのままでは使えない。
filters.lua が Typst のときだけ ../fig/xxx.png を _fig/xxx.png に書き換える。
"""
import shutil
from pathlib import Path

here = Path(__file__).resolve().parent
shutil.copytree(here.parent / "fig", here / "_fig", dirs_exist_ok=True)
