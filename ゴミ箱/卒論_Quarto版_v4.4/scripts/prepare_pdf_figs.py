"""PDF（Typst）の render の前に、リポジトリの results/figures/ を thesis/_fig/ にコピーする。

Typst はプロジェクト（thesis/）の外のファイルを読めないため、../results/figures/ の図をそのままでは使えない。
filters.lua が Typst のときだけ ../results/figures/xxx.png を _fig/xxx.png に書き換える。
_quarto-pdf.yml の pre-render から呼ばれる。
"""
import shutil
from pathlib import Path

th = Path(__file__).resolve().parents[1]  # thesis/（このファイルは thesis/scripts/ にある）
shutil.copytree(th.parent / "results" / "figures", th / "_fig", dirs_exist_ok=True)
