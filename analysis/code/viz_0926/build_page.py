"""9/26 の可視化ページを組み立てる：テンプレートにデータ（と、あれば plotly.js）を埋め込む

使い方   .venv/bin/python analysis/code/viz_0926/build_page.py [plotly.min.js のパス]
         （先に prep_0926.py でデータを作っておく）
入力     page_template.html（このフォルダ）、data_0926.json（prep_0926.py の出力）
出力     元データのフォルダの viz_0926/9月26日のデータ.html（リポジトリの外。生データ由来のため。
         場所は settings.VIZ_0926_OUTPUT_DIR）
plotly.js のパスを渡すとページに埋め込み、ネットにつながっていなくても開けるようにする。渡さなければ cdnjs から読む。
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # analysis/code の共通の部品を読めるようにする
from settings import VIZ_0926_OUTPUT_DIR  # noqa: E402

template = (HERE / "page_template.html").read_text(encoding="utf-8")
data_json = (VIZ_0926_OUTPUT_DIR / "data_0926.json").read_text(encoding="utf-8")
# テンプレートの「/*DATA*/null」の所に、prep_0926.py が作ったデータ（JSON）を入れる
html = template.replace("/*DATA*/null", data_json)
# plotly.js のパスが渡されたら、cdnjs から読む <script> タグを、ファイルの中身そのものに置き換える
# （中身の「</script」は書き換えて、途中でタグが閉じないようにする）
if len(sys.argv) > 1:
    plotly_js = Path(sys.argv[1]).read_text(encoding="utf-8")
    cdn_tag = '<script src="https://cdnjs.cloudflare.com/ajax/libs/plotly.js/2.27.0/plotly.min.js"></script>'
    assert cdn_tag in html
    html = html.replace(cdn_tag, "<script>" + plotly_js.replace("</script", "<\\/script") + "</script>")
output_path = VIZ_0926_OUTPUT_DIR / "9月26日のデータ.html"
output_path.write_text(html, encoding="utf-8")
print(output_path, round(output_path.stat().st_size / 1e6, 2), "MB")
