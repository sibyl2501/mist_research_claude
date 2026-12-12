"""Post-process pandoc output into v.4 docx.

usage: python post.py unraw un25 outdir_unpacked
 - cover from v.2.5 (first line -> v.3)
 - TOC title + TOC field
 - table column widths from content
 - remove unused media carried over from reference doc
 - settings: updateFields
 - v.4: tables get thin borders on every cell edge (except the photo grid);
        heading 2 and 3 are not bold
"""
import copy
import os
import re
import sys
from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
W14 = 'http://schemas.microsoft.com/office/word/2010/wordml'
NS = {'w': W, 'r': R, 'm': M}
TEXTW = 9070
V3LINE = '［卒業論文（仮）v.4（2026-12-07）：提出時にこの行は消す］'
# 見出しなどがページの最後に1行だけ残ったとき、その前で改ページする段落の文字（Word で確かめて足す）
FORCE_BREAK = {
    '(2)\u3000直列の熱抵抗と装置の層構成',
    '2-4\u3000比べる2つの式',
    '(3)\u3000容器の内面の温度と湿球温度だけで表す式',
    '(1)\u3000ミストファン',
}


def q(tag):
    p, t = tag.split(':')
    return '{%s}%s' % (NS[p], t)


def ptext(el):
    return ''.join(el.xpath('.//w:t/text()|.//m:t/text()', namespaces=NS))


def clean(el):
    for e in el.iter():
        for a in list(e.attrib):
            if a.startswith('{%s}' % W14) or re.match(r'\{%s\}rsid' % re.escape(W), a):
                del e.attrib[a]
    for e in el.xpath('.//w:lastRenderedPageBreak|.//w:bookmarkStart|.//w:bookmarkEnd', namespaces=NS):
        e.getparent().remove(e)
    return el


def add_borders(tbl):
    """表の外枠と、すべてのセルの境に細い線を引く（v.4）"""
    tblPr = tbl.find(q('w:tblPr'))
    if tblPr is None:
        tblPr = etree.Element(q('w:tblPr'))
        tbl.insert(0, tblPr)
    old = tblPr.find(q('w:tblBorders'))
    if old is not None:
        tblPr.remove(old)
    b = etree.Element(q('w:tblBorders'))
    for side, sz in (('top', 8), ('left', 4), ('bottom', 8), ('right', 4), ('insideH', 4), ('insideV', 4)):
        e = etree.SubElement(b, q('w:' + side))
        e.set(q('w:val'), 'single'); e.set(q('w:sz'), str(sz)); e.set(q('w:space'), '0'); e.set(q('w:color'), '404040')
    # schema order: ... tblInd, tblBorders, shd, tblLayout, tblCellMar, tblLook ...
    after = [q('w:shd'), q('w:tblLayout'), q('w:tblCellMar'), q('w:tblLook'), q('w:tblCaption'), q('w:tblDescription')]
    pos = len(tblPr)
    for i, ch in enumerate(tblPr):
        if ch.tag in after:
            pos = i
            break
    tblPr.insert(pos, b)
    # セル単位の罫線指定（見出し行の下線など）は表の罫線に任せる
    for tcb in tbl.xpath('.//w:tcPr/w:tcBorders', namespaces=NS):
        tcb.getparent().remove(tcb)


def main(raw, ref, out):
    doc = etree.parse(os.path.join(raw, 'word/document.xml'))
    body = doc.getroot().find(q('w:body'))
    ref_doc = etree.parse(os.path.join(ref, 'word/document.xml'))
    ref_body = ref_doc.getroot().find(q('w:body'))
    ref_paras = [e for e in ref_body if e.tag in (q('w:p'), q('w:tbl'))]

    # --- cover
    cover_ph = [p for p in body.iter(q('w:p')) if ptext(p).strip() == 'COVERPLACEHOLDER'][0]
    idx = body.index(cover_ph)
    body.remove(cover_ph)
    cover = [clean(copy.deepcopy(p)) for p in ref_paras[0:9]]
    assert '卒業論文' in ptext(cover[0]), [ptext(c) for c in cover]
    ts = cover[0].xpath('.//w:t', namespaces=NS)
    ts[0].text = V3LINE
    for t in ts[1:]:
        t.getparent().remove(t)
    for i, p in enumerate(cover):
        body.insert(idx + i, p)

    # --- TOC
    toc_ph = [p for p in body.iter(q('w:p')) if ptext(p).strip() == 'TOCPLACEHOLDER'][0]
    idx = body.index(toc_ph)
    body.remove(toc_ph)
    title = clean(copy.deepcopy(ref_paras[13]))
    assert ptext(title) == '目次', ptext(title)
    fld = etree.fromstring(
        '<w:p xmlns:w="%s"><w:pPr><w:pStyle w:val="11"/><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9060"/></w:tabs></w:pPr>'
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-2" \\h \\z \\u </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        '<w:r><w:t>（目次：Word で「フィールドの更新」をすると表示される）</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>' % W)
    body.insert(idx, title)
    body.insert(idx + 1, fld)

    # --- tables: column widths
    def tlen(s):
        return sum(2 if ord(c) > 0x2E7F else 1 for c in s)

    ntab = 0
    for tbl in body.iter(q('w:tbl')):
        grid = tbl.find(q('w:tblGrid'))
        cols = grid.findall(q('w:gridCol'))
        n = len(cols)
        rows = tbl.findall(q('w:tr'))
        has_img = bool(tbl.xpath('.//w:drawing', namespaces=NS))
        if has_img or n == 1:
            widths = [TEXTW // n] * n
        else:
            texts = [[] for _ in range(n)]
            for tr in rows:
                tcs = tr.findall(q('w:tc'))
                if len(tcs) != n:
                    continue
                for j, tc in enumerate(tcs):
                    texts[j].append(ptext(tc))
            UNIT, PAD = 105, 230   # half-width char at 10.5pt, cell margins
            mins, prefs = [], []
            for j in range(n):
                head = tlen(texts[j][0]) if texts[j] else 4
                body_l = sorted(tlen(t) for t in texts[j][1:]) or [head]
                p80 = body_l[min(len(body_l) - 1, int(0.8 * len(body_l)))]
                runs = [len(r) for t in texts[j] for r in re.findall(r'[A-Za-z0-9.,:;+\-−/%()=²³·×_\[\]]+', t)]
                longest = int(1.2 * max(runs)) + 1 if runs else 0
                mn = max(longest, -(-head // 2), min(head, 4), 2)
                pf = max(min(max(p80, head), 70), mn)
                mins.append(mn * UNIT + PAD)
                prefs.append(pf * UNIT + PAD)
            if sum(prefs) <= TEXTW:
                s = sum(prefs)
                widths = [int(TEXTW * p / s) for p in prefs]
            elif sum(mins) >= TEXTW:
                s = sum(mins)
                widths = [int(TEXTW * m / s) for m in mins]
            else:
                # max-min fair: short columns get their preferred width first
                widths = [None] * n
                remaining, free = TEXTW, list(range(n))
                while True:
                    share = remaining / len(free)
                    fix = [j for j in free if prefs[j] <= share]
                    if not fix:
                        break
                    for j in fix:
                        widths[j] = prefs[j]
                        remaining -= prefs[j]
                        free.remove(j)
                    if not free:
                        break
                if free:
                    share = remaining / len(free)
                    lo = [j for j in free if mins[j] > share]
                    for j in lo:
                        widths[j] = mins[j]
                        remaining -= mins[j]
                    rest = [j for j in free if j not in lo]
                    for j in rest:
                        widths[j] = remaining / len(rest)
                widths = [int(w) for w in widths]
            widths[-1] += TEXTW - sum(widths)
        for c, w in zip(cols, widths):
            c.set(q('w:w'), str(w))
        for tr in rows:
            tcs = tr.findall(q('w:tc'))
            if len(tcs) != n:
                continue
            for tc, w in zip(tcs, widths):
                tcPr = tc.find(q('w:tcPr'))
                if tcPr is None:
                    tcPr = etree.SubElement(tc, q('w:tcPr'))
                    tc.remove(tcPr)
                    tc.insert(0, tcPr)
                old = tcPr.find(q('w:tcW'))
                if old is not None:
                    tcPr.remove(old)
                tcw = etree.Element(q('w:tcW'))
                tcw.set(q('w:w'), str(w))
                tcw.set(q('w:type'), 'dxa')
                tcPr.insert(0, tcw)
        # repeat header row on page breaks
        if rows and not has_img:
            trPr = rows[0].find(q('w:trPr'))
            if trPr is None:
                trPr = etree.Element(q('w:trPr'))
                tcs0 = rows[0].find(q('w:tblPrEx'))
                rows[0].insert(0 if tcs0 is None else 1, trPr)
            if trPr.find(q('w:tblHeader')) is None:
                etree.SubElement(trPr, q('w:tblHeader'))
        if not has_img:
            add_borders(tbl)
        ntab += 1

    # --- 改ページ（v.4）：見出しのスタイルの「段落前で改ページ」をやめたので（下の styles を参照）、
    #     章の見出し（スタイル 1）と FORCE_BREAK の段落の前に、改ページだけの段落を置く
    nbr = 0
    for p in list(body):
        if p.tag != q('w:p'):
            continue
        ps = p.find('w:pPr/w:pStyle', NS)
        is_ch = ps is not None and ps.get(q('w:val')) == '1'
        if not (is_ch or ptext(p).strip() in FORCE_BREAK):
            continue
        anchor = p
        prev = anchor.getprevious()
        while prev is not None and prev.tag in (q('w:bookmarkStart'), q('w:bookmarkEnd')):
            anchor = prev
            prev = anchor.getprevious()
        anchor.addprevious(etree.fromstring(
            '<w:p xmlns:w="%s"><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>'
            '<w:r><w:br w:type="page"/></w:r></w:p>' % W))
        nbr += 1

    doc.write(os.path.join(raw, 'word/document.xml'), xml_declaration=True, encoding='UTF-8', standalone=True)

    # --- unused media
    rels_p = os.path.join(raw, 'word/_rels/document.xml.rels')
    rels = etree.parse(rels_p)
    used = set()
    for part in os.listdir(os.path.join(raw, 'word')):
        if part.endswith('.xml'):
            txt = open(os.path.join(raw, 'word', part), encoding='utf8').read()
            used |= set(re.findall(r'r:(?:embed|id|link)="([^"]+)"', txt))
    removed = 0
    for rel in list(rels.getroot()):
        if rel.get('Type').endswith('/image') and rel.get('Id') not in used:
            f = os.path.join(raw, 'word', rel.get('Target'))
            if os.path.exists(f):
                os.remove(f)
            rels.getroot().remove(rel)
            removed += 1
    rels.write(rels_p, xml_declaration=True, encoding='UTF-8', standalone=True)

    # --- content types: defaults for images, drop overrides of missing parts
    cp = os.path.join(raw, '[Content_Types].xml')
    ct = open(cp, encoding='utf8').read()

    def keep(m):
        part = m.group(1)
        return m.group(0) if os.path.exists(os.path.join(raw, part.lstrip('/'))) else ''
    ct = re.sub(r'<Override PartName="([^"]+)"[^>]*/>', keep, ct)
    for ext, mime in (('png', 'image/png'), ('jpg', 'image/jpeg'), ('jpeg', 'image/jpeg')):
        if 'Extension="%s"' % ext not in ct:
            ct = ct.replace('<Default Extension="xml"', '<Default Extension="%s" ContentType="%s" /><Default Extension="xml"' % (ext, mime), 1)
    open(cp, 'w', encoding='utf8').write(ct)

    # --- settings
    sp = os.path.join(raw, 'word/settings.xml')
    st = open(sp, encoding='utf8').read()
    st = st.replace('<w:updateFields w:val="true" />', '')  # TOC is updated in Word (select all + F9)
    open(sp, 'w', encoding='utf8').write(st)
    # --- styles: 節（2-1）と小節（(1)）の見出しは太字にしない（v.4）
    stp = os.path.join(raw, 'word/styles.xml')
    sty = etree.parse(stp)
    for sid in ('2', '3'):
        st_el = sty.getroot().xpath('w:style[@w:styleId="%s"]' % sid, namespaces=NS)
        if not st_el:
            continue
        rpr = st_el[0].find(q('w:rPr'))
        for tag in ('w:b', 'w:bCs'):
            e = rpr.find(q(tag))
            if e is None:
                e = etree.SubElement(rpr, q(tag))
            e.set(q('w:val'), '0')
    # --- styles: 「次の段落と分離しない」「段落を分割しない」「段落前で改ページ」を外す（v.4）
    #     Word で編集記号を表示したときに、見出し・図・表題の前に出る小さな四角（■）はこれらの印
    nkeep = 0
    for e in sty.getroot().xpath('//w:pPr/w:keepNext | //w:pPr/w:keepLines | //w:pPr/w:pageBreakBefore',
                                 namespaces=NS):
        e.getparent().remove(e)
        nkeep += 1
    sty.write(stp, xml_declaration=True, encoding='UTF-8', standalone=True)
    print('tables', ntab, 'removed media', removed, 'page breaks', nbr, 'keep props removed', nkeep)


if __name__ == '__main__':
    main(*sys.argv[1:4])
