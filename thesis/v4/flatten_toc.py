"""Word で更新した目次を、見出しと連動しない普通の文字にする。

使い方: python flatten_toc.py 入力.docx 出力.docx（同じパスでもよい）

- 目次の欄（TOC と、各行のページ番号の PAGEREF）を外し、表示されている文字だけ残す
- 各行のリンク（w:hyperlink）を外し、リンクの色・スタイルも消す
- 見出しに付いた目次用のしおり（_Toc...）を消す
- 目次の行の段落スタイル（toc 1・toc 2）を「標準」に替え、字下げと点線のタブは直接の書式で残す
"""
import re
import shutil
import sys
import tempfile
import zipfile

from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'w': W}


def q(tag):
    return '{%s}%s' % (W, tag)


def style_ids(styles_xml):
    root = etree.fromstring(styles_xml)
    ids, normal = {}, None
    for st in root.findall(q('style')):
        name = st.find(q('name'))
        if name is None:
            continue
        n = name.get(q('val'))
        sid = st.get(q('styleId'))
        if n.lower() in ('toc 1', 'toc 2', 'toc 3'):
            ids[sid] = int(n[-1])
        if n == 'Normal':
            normal = sid
        if n == 'Hyperlink':
            ids['__hyperlink__'] = sid
    return ids, normal


def flatten(doc_xml, ids, normal):
    root = etree.fromstring(doc_xml)
    body = root.find(q('body'))
    link_style = ids.pop('__hyperlink__', None)

    # 1) TOC と PAGEREF の欄を外す（表示中の結果の文字は残す）
    runs = list(body.iter(q('r')))
    stack, drop = [], []
    for r in runs:
        fc = r.find(q('fldChar'))
        it = r.find(q('instrText'))
        if fc is not None:
            t = fc.get(q('fldCharType'))
            if t == 'begin':
                stack.append({'type': None, 'runs': [r], 'instr': []})
            elif stack:
                stack[-1]['runs'].append(r)
                if t == 'end':
                    f = stack.pop()
                    if f['type'] in ('TOC', 'PAGEREF'):
                        drop += f['runs'] + f['instr']
        elif it is not None and stack:
            f = stack[-1]
            f['instr'].append(r)
            if f['type'] is None and (it.text or '').strip():
                f['type'] = (it.text or '').split()[0].upper()
    for r in drop:
        r.getparent().remove(r)
    nfield = len(drop)

    # 2) 目次の行の段落：リンクを外し、スタイルを標準に
    ntoc = 0
    for p in body.iter(q('p')):
        ps = p.find('w:pPr/w:pStyle', NS)
        if ps is None or ps.get(q('val')) not in ids:
            continue
        level = ids[ps.get(q('val'))]
        ntoc += 1
        ps.set(q('val'), normal)
        ppr = p.find(q('pPr'))
        if level >= 2 and ppr.find(q('ind')) is None:
            ind = etree.Element(q('ind'))
            ind.set(q('leftChars'), str(100 * (level - 1)))
            ind.set(q('left'), str(210 * (level - 1)))
            # w:ind は w:tabs・w:spacing の後、w:jc・w:rPr の前に置く
            anchor = None
            for tag in ('jc', 'rPr'):
                anchor = ppr.find(q(tag))
                if anchor is not None:
                    break
            if anchor is not None:
                anchor.addprevious(ind)
            else:
                ppr.append(ind)
        for h in p.findall('.//w:hyperlink', NS):
            parent = h.getparent()
            i = parent.index(h)
            for child in list(h):
                parent.insert(i, child)
                i += 1
            parent.remove(h)
        for r in p.iter(q('r')):
            rpr = r.find(q('rPr'))
            if rpr is None:
                continue
            for tag in ('color', 'webHidden', 'u'):
                for e in rpr.findall(q(tag)):
                    rpr.remove(e)
            rs = rpr.find(q('rStyle'))
            if rs is not None and (link_style is None or rs.get(q('val')) == link_style):
                rpr.remove(rs)

    # 3) 目次用のしおり（_Toc...）を消す
    nbm = 0
    toc_ids = set()
    for b in list(body.iter(q('bookmarkStart'))):
        if (b.get(q('name')) or '').startswith('_Toc'):
            toc_ids.add(b.get(q('id')))
            b.getparent().remove(b)
            nbm += 1
    for b in list(body.iter(q('bookmarkEnd'))):
        if b.get(q('id')) in toc_ids:
            b.getparent().remove(b)

    out = etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)
    return out, nfield, ntoc, nbm


def main(src, dst):
    with zipfile.ZipFile(src) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    data = dict((i.filename, b) for i, b in items)
    ids, normal = style_ids(data['word/styles.xml'])
    new_doc, nfield, ntoc, nbm = flatten(data['word/document.xml'], ids, normal)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.docx')
    tmp.close()
    with zipfile.ZipFile(tmp.name, 'w', zipfile.ZIP_DEFLATED) as z:
        for info, b in items:
            z.writestr(info, new_doc if info.filename == 'word/document.xml' else b)
    shutil.move(tmp.name, dst)
    print(f'欄の部品 {nfield} 個を外した / 目次の行 {ntoc} 行を標準にした / しおり {nbm} 個を消した')
    if ntoc == 0:
        sys.exit('目次の行が見つからない（Word で目次を更新してから使う）')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
