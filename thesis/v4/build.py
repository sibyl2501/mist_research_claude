"""v.4 原稿（md/*.md）を、番号を振った1つの markdown にまとめる。

見出し:  # 題 {#sec:id}        → 第N章　題（付録は {#sec:id .app} → 付録A　題）
         ## 題 {#sec:id}       → N-M　題
         ### 題 {#sec:id}      → (k)　題
         # 題 {-}              → 番号なし
図:      ![キャプション](path){#fig:id width=..}
表:      Table: キャプション {#tbl:id}
式:      $$ ... $$ {#eq:id}   （複数行でもよい。閉じの $$ の後ろにラベル）
参照:    [@fig:id] → 図 2.1、[@tbl:id] → 表 2.1、[@eq:id] → 式 (2.1)、[@eqno:id] → (2.1)、
         [@sec:id] → 第2章／2-3節／2-3節(2)／付録A／A-1節
"""
import re, sys
from pathlib import Path

SRC = Path(sys.argv[1]); OUT = Path(sys.argv[2])
files = sorted(SRC.glob("*.md"))
text = "\n\n".join(f.read_text() for f in files)
lines = text.split("\n")

labels = {}
chap = None; chap_is_app = False; ch_n = 0; app_n = 0; sec = 0; sub = 0
cnt = {}
out = []
i = 0
H = re.compile(r"^(#{1,3}) (.+?)\s*\{([^}]*)\}\s*$")
def chapkey():
    return chap
in_math = False; math_buf = []
for line in lines:
    m = H.match(line)
    if m and not in_math:
        lev, title, attr = len(m.group(1)), m.group(2), m.group(3)
        lab = re.search(r"#(sec:[\w-]+)", attr)
        unnum = "-" in attr.split() or ".unnumbered" in attr
        if lev == 1:
            sec = 0; sub = 0
            if unnum:
                chap = None; num = ""
            elif ".app" in attr:
                app_n += 1; chap = "ABCDEFG"[app_n - 1]; chap_is_app = True
                num = f"付録{chap}　"; ref = f"付録{chap}"
            else:
                ch_n += 1; chap = str(ch_n); chap_is_app = False
                num = f"第{chap}章　"; ref = f"第{chap}章"
            cnt[chap] = {"fig": 0, "tbl": 0, "eq": 0}
        elif lev == 2:
            sec += 1; sub = 0
            num = "" if unnum else f"{chap}-{sec}　"; ref = f"{chap}-{sec}節"
        else:
            sub += 1
            num = "" if unnum else f"({sub})　"; ref = f"{chap}-{sec}節({sub})"
        if lab:
            labels[lab.group(1)] = ref
        out.append(f"{m.group(1)} {num}{title} {{-}}" if num == "" else f"{m.group(1)} {num}{title}")
        continue
    # figure
    fm = re.match(r"^!\[(.*)\]\(([^)]+)\)\{(.*)\}\s*$", line)
    if fm and "#fig:" in fm.group(3):
        lab = re.search(r"#(fig:[\w-]+)", fm.group(3)).group(1)
        cnt[chap]["fig"] += 1; n = f"{chap}.{cnt[chap]['fig']}"
        labels[lab] = f"図 {n}"
        attrs = re.sub(r"#fig:[\w-]+\s*", "", fm.group(3)).strip()
        out.append(f"![**図 {n}**　{fm.group(1)}]({fm.group(2)}){{{attrs}}}")
        continue
    fc = re.match(r"^FigCaption: (.*?)\s*\{#(fig:[\w-]+)\}\s*$", line)
    if fc:
        cnt[chap]["fig"] += 1; n = f"{chap}.{cnt[chap]['fig']}"
        labels[fc.group(2)] = f"図 {n}"
        out.append(f'::: {{custom-style="Image Caption"}}\n**図 {n}**　{fc.group(1)}\n:::')
        continue
    tm = re.match(r"^Table: (.*?)\s*\{#(tbl:[\w-]+)\}\s*$", line)
    if tm:
        cnt[chap]["tbl"] += 1; n = f"{chap}.{cnt[chap]['tbl']}"
        labels[tm.group(2)] = f"表 {n}"
        out.append(f"Table: **表 {n}**　{tm.group(1)}")
        continue
    em = re.match(r"^(.*)\$\$\s*\{#(eq:[\w-]+)\}\s*$", line)
    if em:
        cnt[chap]["eq"] += 1; n = f"{chap}.{cnt[chap]['eq']}"
        labels[em.group(2)] = f"式 ({n})"
        out.append(f"{em.group(1)}\\qquad({n})$$")
        continue
    out.append(line)

res = "\n".join(out)
def rep_no(m):
    k = "eq:" + m.group(1)
    if k not in labels:
        print("参照切れ:", k, file=sys.stderr); return "［??" + k + "］"
    return labels[k].replace("式 ", "")
res = re.sub(r"\[@eqno:([\w-]+)\]", rep_no, res)
def rep(m):
    k = m.group(1)
    if k not in labels:
        print("参照切れ:", k, file=sys.stderr); return "［??" + k + "］"
    return labels[k]
res = re.sub(r"\[@((?:fig|tbl|eq|sec):[\w-]+)\]", rep, res)
left = re.findall(r"@(?:fig|tbl|eq|sec):[\w-]+", res)
if left: print("残った参照:", left, file=sys.stderr)
OUT.write_text(res)
print(f"chapters={ch_n} appendices={app_n} labels={len(labels)}")
