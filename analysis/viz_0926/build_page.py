"""9/26 可視化ページを組み立てる：テンプレートにデータ（と、あれば plotly.js）を埋め込む

使い方: .venv/bin/python analysis/viz_0926/build_page.py [plotly.min.js のパス]（先に prep_0926.py を実行する）
出力: 元データのフォルダの viz_0926/9月26日のデータ.html（リポジトリの外。生データ由来のため）
plotly.js のパスを渡すとページに埋め込み、オフラインでも開けるようにする。渡さなければ cdnjs から読む。
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mistlib import ROOT  # noqa: E402  元データのフォルダ

OUTDIR = ROOT / "viz_0926"
tpl = (HERE / "page_template.html").read_text(encoding="utf-8")
data = (OUTDIR / "data_0926.json").read_text(encoding="utf-8")
# テンプレートの「/*DATA*/null」の所に、prep_0926.py が作ったデータ（JSON）を入れる
html = tpl.replace("/*DATA*/null", data)
# plotly.js のパスが渡されたら、cdnjs から読む <script> タグを、ファイルの中身そのものに置き換える
# （中身の「</script」は書き換えて、途中でタグが閉じないようにする）
if len(sys.argv) > 1:
    js = Path(sys.argv[1]).read_text(encoding="utf-8")
    tag = '<script src="https://cdnjs.cloudflare.com/ajax/libs/plotly.js/2.27.0/plotly.min.js"></script>'
    assert tag in html
    html = html.replace(tag, "<script>" + js.replace("</script", "<\\/script") + "</script>")
out = OUTDIR / "9月26日のデータ.html"
out.write_text(html, encoding="utf-8")
print(out, round(out.stat().st_size / 1e6, 2), "MB")
