#!/bin/zsh
# 卒業論文 v.3 を md から作り直す。出力は out/v3.docx（目次は Word で全選択→F9 で更新して保存する）
set -e
cd "${0:a:h}"
PY="${0:a:h}/../../.venv/bin/python"          # lxml が入っている claude_work の venv
mkdir -p out
python3 build.py md out/all.md                 # 章・図表・式の番号と参照を振る
quarto pandoc out/all.md -f markdown -o out/v3_raw.docx --reference-doc=src/v25user.docx --resource-path=.
rm -rf out/work out/un25 && mkdir -p out/work out/un25
python3 -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" out/v3_raw.docx out/work
python3 -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" src/v25user.docx out/un25
"$PY" post.py out/work out/un25 x               # 表紙・目次・表の列幅・不要な画像の削除
(cd out/work && rm -f ../v3.docx && zip -qXrD ../v3.docx .)
echo "out/v3.docx を作った"
