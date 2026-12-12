// 拡充した説明ページ（全体の地図と、区間ごとの拡大ページ）。build.js から呼ぶ。
// 使う部品は build.js から受け取る（H にまとめて渡す）。
const t = String.raw;

module.exports = function makeMore(H) {
  const { ctx, theme, fonts, S, X0, W, COL, rect, oval, seg, para, badge, resistor, node, capacitor, droplets, label, messageBand, row, contentSlide, C } = H;
  const BLUE = "295F8B", RED = "B4452F", AMBER = "9A560F";
  const Y0 = 1.92, YB = 7.1, BAND_H = 0.65;

  // ---------- 部品 ----------
  function card2(slide, box, title, body, head, o = {}) {
    const hh = o.headH || 0.3;
    rect(slide, box.x, box.y, box.w, box.h, "FFFFFF", theme.rule, { round: true });
    rect(slide, box.x, box.y, box.w, hh, head, null, { round: true });
    rect(slide, box.x, box.y + hh / 2, box.w, hh / 2, head, null);
    let tx = 0.09;
    if (o.n) { badge(slide, box.x + 0.07, box.y + (hh - 0.17) / 2, o.n); tx = 0.29; }
    para(slide, { x: box.x + tx, y: box.y, w: box.w - tx - 0.05, h: hh }, [title], { size: o.titleSize || 9.6, bold: true, color: theme.primaryDark, valign: "middle" });
    const inner = { x: box.x + 0.1, y: box.y + hh + 0.06, w: box.w - 0.19, h: box.h - hh - 0.1 };
    if (body && body.length) para(slide, inner, body, { size: o.size || 9, after: o.after ?? 2.5 });
    return inner;
  }
  function poly(slide, pts, color, width = 1.25, o = {}) {
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    const w = Math.max(Math.max(...xs) - x, 0.001), h = Math.max(Math.max(...ys) - y, 0.001);
    const points = pts.map((p, i) => ({ x: p[0] - x, y: p[1] - y, ...(i === 0 ? { moveTo: true } : {}) }));
    if (o.fill) points.push({ close: true });
    slide.addShape(S.CUSTOM_GEOMETRY, {
      x, y, w, h, points,
      fill: o.fill ? { color: o.fill, transparency: o.transp ?? 0 } : { type: "none" },
      line: color ? { color, width, dashType: o.dash } : { type: "none" },
      objectName: ctx.nm("curve"),
    });
  }
  // 座標軸つきの描画領域。box はデータを描く長方形
  function plot(slide, box, xr, yr, o = {}) {
    const X = (v) => box.x + ((v - xr[0]) / (xr[1] - xr[0])) * box.w;
    const Y = (v) => box.y + box.h - ((v - yr[0]) / (yr[1] - yr[0])) * box.h;
    for (const v of o.grid || []) seg(slide, box.x, Y(v), box.x + box.w, Y(v), "E3E8E6", 0.5);
    seg(slide, box.x, box.y + box.h, box.x + box.w, box.y + box.h, theme.muted, 0.75);
    seg(slide, box.x, box.y, box.x, box.y + box.h, theme.muted, 0.75);
    for (const v of o.xt || []) {
      const [val, txt] = Array.isArray(v) ? v : [v, String(v)];
      seg(slide, X(val), box.y + box.h, X(val), box.y + box.h + 0.04, theme.muted, 0.75);
      para(slide, { x: X(val) - 0.3, y: box.y + box.h + 0.05, w: 0.6, h: 0.17 }, [txt], { size: 7.5, align: "center", color: theme.muted });
    }
    for (const v of o.yt || []) {
      const [val, txt] = Array.isArray(v) ? v : [v, String(v)];
      seg(slide, box.x - 0.04, Y(val), box.x, Y(val), theme.muted, 0.75);
      para(slide, { x: box.x - 0.5, y: Y(val) - 0.085, w: 0.44, h: 0.17 }, [txt], { size: 7.5, align: "right", color: theme.muted });
    }
    if (o.xl) para(slide, { x: box.x, y: box.y + box.h + 0.23, w: box.w, h: 0.2 }, [o.xl], { size: 8, align: "center", color: theme.muted });
    if (o.yl) para(slide, { x: box.x - 0.45, y: box.y - 0.27, w: 3.2, h: 0.2 }, [o.yl], { size: 8, color: theme.muted });
    const P = (x, y) => [X(x), Y(y)];
    return { X, Y, P, curve: (f, a, b, n = 60) => Array.from({ length: n + 1 }, (_, i) => { const x = a + ((b - a) * i) / n; return P(x, f(x)); }) };
  }
  function dot(slide, cx, cy, color, d = 0.08) { oval(slide, cx - d / 2, cy - d / 2, d, color); }
  function txt(slide, x, y, w, h, lines, o = {}) { para(slide, { x, y, w, h }, Array.isArray(lines) ? lines : [lines], { size: o.size || 8.5, color: o.color, bold: o.bold, align: o.align, valign: o.valign || "middle", after: o.after ?? 0 }); }

  const MAP = [["温水", COL.water], ["容器壁", COL.wall], ["センサー", COL.sensor], ["作業服", COL.cloth], ["濡れ面", COL.film], ["境界層", COL.bl], ["ミスト", COL.mist], ["外気", COL.air]];
  const MAP_H = [["深部", COL.core], ["血流", COL.tissue], ["皮膚", COL.skin], ["作業服", COL.cloth], ["濡れ面", COL.film], ["境界層", COL.bl], ["ミスト", COL.mist], ["外気", COL.air]];
  function miniMap(slide, box, hi, map) {
    para(slide, { x: box.x, y: box.y, w: 0.62, h: box.h }, ["図の場所"], { size: 8, bold: true, color: theme.muted, valign: "middle" });
    const x0 = box.x + 0.64, w = (box.w - 0.64) / map.length;
    map.forEach(([n, c], i) => {
      const on = hi.includes(i);
      rect(slide, x0 + i * w, box.y, w - 0.03, box.h, c, on ? theme.primaryDark : null, { transp: on ? 0 : 60, lw: 1.75 });
      para(slide, { x: x0 + i * w, y: box.y, w: w - 0.03, h: box.h }, [n], { size: 7.5, bold: on, align: "center", valign: "middle", color: on ? theme.ink : "9AA6A3" });
    });
  }
  function question(slide, box, q) {
    rect(slide, box.x, box.y, box.w, box.h, "FFFFFF", theme.rule, { round: true });
    slide.addText("この頁の問い", { x: box.x + 0.06, y: box.y + 0.07, w: 0.95, h: box.h - 0.14, fontFace: fonts.jp, fontSize: 8, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, fill: { color: theme.primary }, objectName: ctx.nm("chip") });
    para(slide, { x: box.x + 1.1, y: box.y, w: box.w - 1.18, h: box.h }, [q], { size: 9.5, bold: true, color: theme.primaryDark, valign: "middle" });
  }
  function zoomHead(slide, hi, q, map = MAP) {
    const mapW = 5.0;
    if (hi) miniMap(slide, { x: X0, y: 1.32, w: mapW, h: 0.44 }, hi, map);
    const qx = hi ? X0 + mapW + 0.15 : X0;
    question(slide, { x: qx, y: 1.32, w: X0 + W - qx, h: 0.44 }, q);
  }
  function band(slide, chip, lines) { messageBand(slide, { x: X0, y: YB, w: W, h: BAND_H }, chip, lines, { size: 9.5 }); }
  function newSlide(spec, section, chapter) { return contentSlide(ctx, { chapter, ...spec }, section); }
  const SRC = "出典：ミスト服研究_基礎ノート（わかりやすい版／式と物理の詳しい解説、12月6日版）";

  // =====================================================================
  // 全体の地図
  // =====================================================================
  function overview() {
    const { slide } = newSlide({
      title: "全体の地図：熱は5つの区間を通り、3つの考え方で読める",
      lead: "細かい記号は2頁。まず区間ごとに何が起きているかをつかみ、3つの鍵で式を読む（この資料の読み方）",
      source: SRC + "。値は卒論v.2の解析（7日・33回）",
    }, "ミスト実験", "ミスト実験：全体の地図");
    // 矢印
    const yA = 1.43;
    para(slide, { x: X0, y: 1.32, w: 2.4, h: 0.22 }, ["熱の流れ（容器側→外へ）"], { size: 8.5, bold: true, color: theme.primary, valign: "middle" });
    seg(slide, X0 + 2.0, yA, X0 + 4.6, yA, theme.primary, 2.25, { arrow: true });
    para(slide, { x: 9.55, y: 1.32, w: 1.7, h: 0.22 }, ["ファンの風とミスト"], { size: 8.5, bold: true, color: BLUE, valign: "middle" });
    seg(slide, 9.5, yA, 7.0, yA, BLUE, 2.25, { arrow: true });

    const Z = [
      { name: "温水と容器壁", w: 2.0, fill: COL.water, b: [1], pg: "4・5頁", role: "温度が一定の熱源（体の代わり）。壁は熱をためる＝遅れの原因", f: t`$C\,dT_s/dt=$ 入る − 出る` },
      { name: "センサー面", w: 1.75, fill: COL.sensor, b: [2], pg: "4頁", role: t`熱流束 $q$ と面温度 $T_s$ を測る所（服の内側）`, f: t`$q$：1 m² を毎秒通る熱` },
      { name: "作業服＋空気層", w: 1.95, fill: COL.cloth, b: [3], pg: "3・8頁", role: t`熱を通しにくい層。温度は主にここで落ちる`, f: t`$q=(T_s-T_w)/R_{cl}$` },
      { name: "濡れた外面と境界層", w: 2.6, fill: COL.film, b: [4, 5, 6, 7], pg: "7・9頁", role: "熱の出口が2つ：対流（温度の差）と蒸発（湿り気の差）", f: t`$q\approx h_{wet}(T_w-T_{wb})$` },
      { name: "ミストの層と外気", w: 2.49, fill: COL.mist, b: [8, 9], pg: "6頁", role: "蒸発で気温は下がるが、湿球温度は不変", f: t`$c_p\Delta T_a+L\Delta x=0$` },
    ];
    const sy = 1.62, sh = 2.05;
    let x = X0;
    for (const z of Z) { z.x = x; z.cx = x + z.w / 2; x += z.w; }
    for (const z of Z) rect(slide, z.x, sy, z.w, sh, z.fill, null);
    Z.forEach((z, i) => { if (i) seg(slide, z.x, sy, z.x, sy + sh, "FFFFFF", 1.5); });
    for (const z of Z) {
      para(slide, { x: z.x + 0.07, y: sy + 0.05, w: z.w - 0.75, h: 0.24 }, [z.name], { size: 10, bold: true, color: theme.primaryDark, valign: "middle" });
      para(slide, { x: z.x + z.w - 0.72, y: sy + 0.07, w: 0.66, h: 0.2 }, ["→ " + z.pg], { size: 8, bold: true, color: theme.primary, align: "right", valign: "middle" });
      let bx = z.x + 0.07;
      for (const n of z.b) { badge(slide, bx, sy + 0.33, n); bx += 0.19; }
      para(slide, { x: z.x + 0.07, y: sy + 0.55, w: z.w - 0.13, h: 0.5 }, [z.role], { size: 8.8, after: 0 });
      para(slide, { x: z.x + 0.07, y: sy + 1.07, w: z.w - 0.13, h: 0.26 }, [z.f], { size: 9, bold: true, color: theme.primaryDark, valign: "middle" });
    }
    droplets(slide, Z[4].x + 1.7, Z[4].x + Z[4].w - 0.08, sy + 0.32, sy + 0.55, 10);
    // 熱の回路
    const wy = sy + 1.68;
    const nx = { tin: Z[0].x + 0.32, ts: Z[1].cx, tw: Z[3].x + 0.45, twb: Z[4].x + 0.55 };
    seg(slide, nx.tin, wy, nx.twb, wy, theme.ink, 1.25);
    resistor(slide, Z[0].x + 1.4, wy);
    resistor(slide, Z[2].cx, wy);
    resistor(slide, Z[3].x + 1.65, wy);
    capacitor(slide, nx.ts, wy);
    for (const k of Object.keys(nx)) node(slide, nx[k], wy);
    label(slide, Z[0].x + 1.4, wy - 0.27, t`$R_{in}$`);
    label(slide, Z[2].cx, wy - 0.27, t`$R_{cl}$`);
    label(slide, Z[3].x + 1.65, wy - 0.29, t`$1/h_{wet}$`);
    label(slide, nx.tin, wy + 0.06, t`$T_{in}$`, { w: 0.4 });
    label(slide, nx.ts + 0.27, wy + 0.04, t`$T_s$`, { w: 0.3 });
    label(slide, nx.ts - 0.22, wy + 0.08, t`$C$`, { w: 0.2 });
    label(slide, nx.tw, wy + 0.06, t`$T_w$`, { w: 0.4 });
    label(slide, nx.twb, wy + 0.06, t`$T_{wb}$`, { w: 0.45 });
    para(slide, { x: nx.twb + 0.3, y: wy - 0.12, w: Z[4].x + Z[4].w - nx.twb - 0.35, h: 0.36 }, ["熱の回路：温度差＝電圧、", t`$q$＝電流、$R$＝抵抗`], { size: 7.5, color: theme.muted, after: 0 });

    // 3つの鍵
    const ky = 3.82, kh = 2.02;
    const K = row([3.53, 3.53, 3.53], ky, kh);
    card2(slide, K[0], "鍵1　差 × 通しやすさ（3・8頁）", [
      t`- どの区間も **熱流束 ＝ 差 × 通しやすさ $h$**`,
      t`- $h$［W/(m²K)］：差 1 K で 1 m² から毎秒出る J`,
      t`- 通しにくさ $R=1/h$（熱抵抗）。直列なら $R$ を足す`,
      t`- 例：$h_c=10$、差 3 K → 30 W/m²`,
      t`- ==注意==：研究の $h$ は物性値ではなく、服・風・濡れ方をまとめた見かけの値`,
    ], COL.cloth, { size: 9.8, after: 3 });
    card2(slide, K[1], "鍵2　たまる量と流れ（4・5・9頁）", [
      t`- 温度が変わるのは **入る熱 ≠ 出る熱** のときだけ`,
      t`- $C\,\frac{dT}{dt}=$ 入る − 出る（残高の増え方 ＝ 収入 − 支出）`,
      t`- 差が同じ割合で縮む → 指数関数、時定数 $\tau=RC$`,
      t`- J ＝ 熱の量、W ＝ J/s ＝ 熱の流れの速さ`,
      t`- ==注意==：熱流束が増えても、器に熱が残る分だけ温度は遅れて下がる`,
    ], COL.wall, { size: 9.8, after: 3 });
    card2(slide, K[2], "鍵3　温度と湿り気の両替（6・7頁）", [
      t`- 蒸発は温度の熱（顕熱）を湿り気の熱（潜熱）に**移すだけ**で、熱は消えない`,
      t`- 両替レート：湿度比 1 g/kg ≒ 気温 2.4 K`,
      t`- 合計（エンタルピー）と湿球温度は変わらない`,
      t`- $\gamma$：気温 1 K ＝ 水蒸気圧 0.067 kPa`,
      t`- ==注意==：ミストで気温が下がっても、冷やせる限界（湿球温度）は下がらない`,
    ], COL.mist, { size: 9.8, after: 3 });

    // 読む順番
    const ry = 6.0, rh = 0.98;
    para(slide, { x: X0, y: ry, w: 0.85, h: 0.5 }, ["読む順番"], { size: 9, bold: true, color: theme.primaryDark, valign: "middle" });
    para(slide, { x: X0, y: ry + 0.48, w: 0.88, h: 0.48 }, ["茶色の枠＝つまずきやすい所"], { size: 7, color: AMBER, after: 0 });
    const P = [[2, ["詳細な", "対応図"]], [3, ["差 ×", "通しやすさ"], 1], [4, ["容器側の", "熱収支"], 1], [5, ["時定数"], 1], [6, ["温度と湿り", "気の両替"], 1], [7, ["濡れた", "外面"], 1], [8, ["直列に", "つなぐ"], 1], [9, ["水分", "モデル"]], [10, ["係数の", "決め方"], 1], [11, ["人体の", "対応図"]], [12, ["人と装置", "の違い"]], [13, ["人の", "熱収支"]]];
    const cx0 = X0 + 0.95, cw = (W - 0.95) / P.length;
    P.forEach(([n, name, hot], i) => {
      const bx = cx0 + i * cw;
      const human = n >= 11;
      rect(slide, bx, ry, cw - 0.06, rh, human ? "FBF1EC" : "FFFFFF", hot ? AMBER : theme.rule, { round: true, lw: hot ? 1.75 : 0.75 });
      para(slide, { x: bx, y: ry + 0.05, w: cw - 0.06, h: 0.3 }, [String(n)], { size: 13, bold: true, align: "center", color: human ? RED : theme.primary, valign: "middle" });
      para(slide, { x: bx + 0.01, y: ry + 0.38, w: cw - 0.08, h: 0.56 }, name, { size: 7.8, align: "center", after: 0 });
    });
    band(slide, "ゴール", [
      t`区間ごとの式を直列につなぐと、研究の式 $q=h\,(T_s-T_{wb})$ になる（8頁）`,
      t`$h$ は服の通しにくさ・風・濡れ方をまとめた「見かけの係数」。前側で約13 W/(m²K)`,
    ]);
  }

  // =====================================================================
  // 3頁：差 × 通しやすさ
  // =====================================================================
  function conductance() {
    const { slide, rec } = newSlide({
      title: "伝導・対流・放射は、どれも「差 × 通しやすさ」の形",
      lead: t`図の③⑥⑦の式を一つの形で読む。通しやすさ $h$ の逆数が通しにくさ $R$（熱抵抗）で、回路の抵抗にあたる`,
      source: SRC + "。数値例は説明用",
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, [3, 4, 5], "伝導・対流・放射の式は、なぜ同じ形に書けるのか？");
    const cols = row([3.5, 3.5, 3.5], Y0, 3.45);
    const dh = 1.3;
    // --- 伝導
    let b = cols[0];
    let inner = card2(slide, b, "伝導：服の中（③）", null, COL.cloth, { n: 3 });
    {
      const x0 = inner.x + 0.75, x1 = inner.x + 2.15, y0 = inner.y + 0.08, y1 = inner.y + dh - 0.3;
      rect(slide, x0, y0, x1 - x0, y1 - y0, COL.cloth, theme.muted, { lw: 0.5 });
      seg(slide, x0, y0 + 0.12, x1, y1 - 0.15, RED, 2);
      dot(slide, x0, y0 + 0.12, RED); dot(slide, x1, y1 - 0.15, RED);
      txt(slide, inner.x, y0 + 0.02, 0.72, 0.2, t`$T_s$（高）`, { size: 8, color: RED, align: "right" });
      txt(slide, x1 + 0.05, y1 - 0.25, 0.9, 0.2, t`$T_w$（低）`, { size: 8, color: RED });
      seg(slide, x0, y1 + 0.05, x1, y1 + 0.05, theme.muted, 0.75);
      txt(slide, x0 - 0.3, y1 + 0.07, x1 - x0 + 0.6, 0.18, t`厚さ $L_{layer}$`, { size: 7.5, color: theme.muted, align: "center" });
      seg(slide, x1 + 0.1, y0 + 0.25, x1 + 0.8, y0 + 0.25, theme.primary, 1.75, { arrow: true });
      txt(slide, x1 + 0.1, y0 + 0.02, 0.8, 0.2, t`熱 $q$`, { size: 8, color: theme.primary, bold: true });
    }
    para(slide, { x: inner.x, y: inner.y + dh + 0.08, w: inner.w, h: b.h - dh - 0.5 }, [
      t`$$q=\frac{T_s-T_w}{R_{cl}},\qquad R_{cl}=\frac{L_{layer}}{k}$$`,
      t`- 厚いほど、熱伝導率 $k$ が小さいほど通しにくい`,
      t`- 例：$R_{cl}=0.05$ m²K/W で 100 W/m² 流すには **5 K** の差が要る`,
      t`- 静止空気 1 mm で約0.038。服の $R_{cl}$（0.04〜0.07）は空気 1〜2 mm 分`,
      t`- ==直感==：温度の坂が急なほど、熱はたくさん流れ下る`,
    ], { size: 9, after: 2.5 });
    // --- 対流
    b = cols[1];
    inner = card2(slide, b, "対流：境界層（⑦）", null, COL.bl, { n: 7 });
    {
      const sx = inner.x + 0.35, y0 = inner.y + 0.05, y1 = inner.y + dh - 0.05;
      rect(slide, sx - 0.18, y0, 0.18, y1 - y0, COL.film, null);
      rect(slide, sx, y0, 0.72, y1 - y0, "D6E6F0", null, { transp: 20 });
      txt(slide, sx, y0 + 0.02, 0.72, 0.32, ["動かない", "空気の毛布"], { size: 7, color: BLUE, align: "center", after: 0 });
      seg(slide, sx, y1 - 0.08, sx + 0.72, y1 - 0.08, theme.muted, 0.75);
      txt(slide, sx - 0.1, y1 - 0.27, 0.92, 0.18, "厚さ δ", { size: 7.5, color: theme.muted, align: "center" });
      const crv = []; for (let i = 0; i <= 20; i++) { const u = i / 20; crv.push([sx + u * 1.9, y0 + 0.2 + (y1 - y0 - 0.45) * (1 - Math.exp(-u * 3.6)) / (1 - Math.exp(-3.6))]); }
      poly(slide, crv, RED, 1.75);
      txt(slide, sx + 0.78, y0 + 0.4, 1.2, 0.2, "空気の温度", { size: 7.5, color: RED });
      for (const yy of [y0 + 0.25, y0 + 0.55, y0 + 0.85]) seg(slide, sx + 2.65, yy, sx + 2.0, yy, BLUE, 1.25, { arrow: true });
      txt(slide, sx + 2.0, y1 - 0.18, 0.75, 0.18, "風", { size: 8, color: BLUE, bold: true, align: "center" });
    }
    para(slide, { x: inner.x, y: inner.y + dh + 0.08, w: inner.w, h: b.h - dh - 0.5 }, [
      t`$$q=h_c\,(T_{surf}-T_a),\qquad h_c\approx\frac{k_{air}}{\delta}$$`,
      t`- 熱は表面に張りつく毛布（境界層）を伝導で横切る`,
      t`- 例：$h_c=10$、差 3 K → **30 W/m²**（ニュートンの冷却の法則）`,
      t`- 風速 2 倍 → 毛布は 0.66 倍 → $h_c$ は約 1.5 倍（$2^{0.6}$）`,
      t`- $h_c$ は物性値ではなく、風と形で決まる`,
      t`- ==直感==：風は毛布をはぎ取る係。毛布が薄いほど熱が通る`,
    ], { size: 9, after: 2.5 });
    // --- 放射
    b = cols[2];
    inner = card2(slide, b, "放射：赤外線のやりとり（⑥）", null, COL.film, { n: 6 });
    {
      const sx = inner.x + 0.55, y0 = inner.y + 0.05, y1 = inner.y + dh - 0.05;
      rect(slide, sx - 0.25, y0, 0.25, y1 - y0, COL.film, null);
      txt(slide, inner.x - 0.04, y0 + (y1 - y0) / 2 - 0.2, 0.32, 0.4, ["布", "30 ℃"], { size: 7, align: "center", after: 0 });
      seg(slide, sx + 0.05, y0 + 0.25, sx + 1.25, y0 + 0.25, RED, 2.5, { arrow: true });
      txt(slide, sx + 1.3, y0 + 0.13, 1.6, 0.24, "出す 431 W/m²", { size: 8, color: RED, bold: true });
      seg(slide, sx + 1.25, y0 + 0.62, sx + 0.05, y0 + 0.62, BLUE, 2.4, { arrow: true });
      txt(slide, sx + 1.3, y0 + 0.5, 1.6, 0.24, "受け取る 403 W/m²", { size: 8, color: BLUE, bold: true });
      txt(slide, sx + 0.05, y1 - 0.22, 2.75, 0.2, "→ 周りが 25 ℃なら、正味は差の 28 W/m² だけ", { size: 8, bold: true, color: theme.primaryDark });
    }
    para(slide, { x: inner.x, y: inner.y + dh + 0.08, w: inner.w, h: b.h - dh - 0.5 }, [
      t`$$q\approx h_r\,(T-T_r),\qquad h_r=4\varepsilon\sigma T_m^3\approx5.5$$`,
      t`- 出す量も受け取る量も大きいが、**正味は温度差の分だけ**なので、差に比例する形に直せる`,
      t`- 4乗なので絶対温度［K］で入れる。$\sigma$ は単位の換算係数`,
      t`- 放射率 $\varepsilon$：布・皮膚・水は色によらず約 0.9`,
      t`- ==直感==：両側からボールを投げ合い、差の分だけが移る`,
    ], { size: 9, after: 2.5 });

    // 下段：単位の表と回路
    const by = Y0 + 3.57, bh = 6.98 - by;
    const bb = row([6.25, 4.4], by, bh);
    const tin = card2(slide, bb[0], "単位の「/」を「あたり」と読む", null, COL.grey);
    C.table(ctx, slide, rec, tin, {
      headers: ["記号", "単位", "「〜あたり」で読むと"],
      widths: [0.75, 1.1, 4.2],
      rows: [
        [t`$h$`, "W/(m²K)", "温度差 1 K あたり、1 m² から毎秒何 J 流れるか（通しやすさ）"],
        [t`$R=1/h$`, "m²K/W", "1 m² に 1 W 流すのに何 K の差が要るか（通しにくさ）"],
        [t`$C$`, "J/(m²K)", "1 m² の温度を 1 K 変えるのに何 J 要るか（器の大きさ、4頁）"],
      ],
    }, { range: [8.8, 8] });
    card2(slide, bb[1], "電気回路と同じ形", [
      t`- 温度の差 ＝ 電圧、熱流束 $q$ ＝ 電流、熱抵抗 $R$ ＝ 電気抵抗`,
      t`- オームの法則 $V=IR$ ⇔ $\Delta T=qR$`,
      t`- 直列につなぐと $R$ を足し算できる（8頁）`,
      t`- J は熱の量、W ＝ J/s は熱の流れの速さ（kWh と W の関係）`,
      t`- 例：服 $R_{cl}$＝0.050 と濡れ面 $1/h_{wet}$＝0.028 → 合計 0.078`,
    ], COL.grey, { size: 8.8 });
    band(slide, "まとめ", [
      t`どの経路も「差 × 通しやすさ」なので、熱抵抗 $R=1/h$ として回路につなげる`,
      "蒸発だけは「湿り気の差」が押すので、温度の差に両替する工夫が要る（6・7頁）",
    ]);
  }

  // =====================================================================
  // 4頁：容器側の熱収支
  // =====================================================================
  function nodeBalance() {
    const { slide } = newSlide({
      title: "容器側の熱収支：入る熱と出る熱の差だけ、温度が変わる",
      lead: "図の①②の式。熱流束は噴霧ですぐ増えるが、センサー面の温度はためていた熱を使いながら遅れて下がる",
      source: SRC + "。値は卒論v.2第8章（室内10/24・10/28、屋外7日分の時系列）",
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, [0, 1, 2], "噴霧で熱流束はすぐ増えるのに、面温度はなぜ遅れて下がる？");
    // 左上：貯金箱の図
    const L = { x: X0, y: Y0, w: 4.55, h: 2.45 };
    const inA = card2(slide, L, "たとえ：センサー面のまわりは「貯金箱」", null, COL.wall);
    {
      const y = inA.y + 0.12, h = 0.95;
      rect(slide, inA.x, y, 0.85, h, COL.water, null, { round: true });
      txt(slide, inA.x, y + 0.08, 0.85, 0.8, ["温水", t`$T_{in}$`, "（一定）"], { size: 8.5, align: "center", after: 0, color: "7A3F0C" });
      seg(slide, inA.x + 0.9, y + h / 2, inA.x + 1.55, y + h / 2, theme.primary, 2.25, { arrow: true });
      txt(slide, inA.x + 0.86, y + 0.05, 0.75, 0.3, t`入る $q_{in}$`, { size: 8, color: theme.primary, bold: true, align: "center" });
      rect(slide, inA.x + 1.6, y - 0.02, 1.45, h + 0.04, COL.sensor, theme.primary, { round: true, lw: 1.25 });
      txt(slide, inA.x + 1.6, y + 0.02, 1.45, 0.95, ["容器壁・布・センサー", t`たまる熱 $C\,T_s$`, "（残高）"], { size: 8.5, align: "center", after: 0 });
      seg(slide, inA.x + 3.1, y + h / 2, inA.x + 3.85, y + h / 2, theme.primary, 2.25, { arrow: true });
      txt(slide, inA.x + 3.05, y + 0.05, 0.85, 0.3, t`出る $q$`, { size: 8, color: theme.primary, bold: true, align: "center" });
      txt(slide, inA.x + 3.85, y + 0.25, 0.5, 0.5, ["外へ"], { size: 8, color: theme.muted, align: "center" });
      para(slide, { x: inA.x, y: y + h + 0.15, w: inA.w, h: 0.95 }, [
        t`- 収入 ＝ 入る熱 $q_{in}=\frac{T_{in}-T_s}{R_{in}}$、支出 ＝ 出る熱 $q$`,
        t`- 支出が急に増えても収入はすぐには増えないので、**まず貯金（たまった熱）が減る**。それが温度の低下`,
        t`- 収入 ＝ 支出 になれば残高は一定 → 温度も一定（落ち着いた状態）`,
      ], { size: 8.8, after: 2 });
    }
    // 右上：式の読み方
    const R = { x: X0 + 4.7, y: Y0, w: W - 4.7, h: 2.45 };
    const inB = card2(slide, R, "式の読み方：「器 × 温度の変わる速さ ＝ 入る − 出る」", null, COL.sensor, { n: 1 });
    para(slide, { x: inB.x, y: inB.y + 0.02, w: inB.w, h: 0.5 }, [t`$$C\,\frac{dT_s}{dt}\;=\;\frac{T_{in}-T_s}{R_{in}}\;-\;q$$`], { size: 12, after: 0 });
    {
      const ly = inB.y + 0.58, lw = (inB.w - 0.2) / 3;
      const labs = [["たまる熱の増える速さ", t`器の大きさ $C$`, "× 温度の変わる速さ"], ["入る熱", "温水側から流れ込む", "＝ 差 ÷ 通しにくさ"], ["出る熱", "外へ出る熱流束", "（センサーで測る量）"]];
      labs.forEach(([a, ...bb2], i) => {
        const lx = inB.x + 0.3 + i * lw * 0.98;
        rect(slide, lx, ly, lw - 0.15, 0.55, i === 0 ? "EEF4F2" : "F7F8F6", theme.rule, { round: true });
        txt(slide, lx + 0.03, ly + 0.02, lw - 0.21, 0.51, [`**${a}**`, ...bb2], { size: 8, align: "center", after: 0 });
      });
    }
    para(slide, { x: inB.x, y: inB.y + 1.22, w: inB.w, h: 0.85 }, [
      t`- 数値で：$C=3{,}000$ J/(m²K)、入る 100、出る 160 W/m² なら　$\frac{dT_s}{dt}=\frac{100-160}{3000}=-0.02$ K/s（1分で 1.2 K 下がる）`,
      t`- 単位：J/(m²K) × K/s ＝ W/m²。各項が「流れ」でそろう。入る ＝ 出る なら温度は止まる`,
      t`- ==直感==：左辺は「残高の増え方」。マイナスなら、ためた熱を取り崩している`,
    ], { size: 8.8, after: 2 });

    // 左下：噴霧直後の時系列（模式図）
    const LB = { x: X0, y: Y0 + 2.58, w: 4.55, h: 6.98 - Y0 - 2.58 };
    const inC = card2(slide, LB, "噴霧直後に起きること（模式図）", null, COL.grey);
    {
      const px = inC.x + 0.55, pw = inC.w - 0.7;
      const p1 = plot(slide, { x: px, y: inC.y + 0.25, w: pw, h: 0.62 }, [-60, 300], [0, 1.1], { yl: t`熱流束 $q$` });
      poly(slide, [p1.P(-60, 0.25), p1.P(0, 0.25), p1.P(0, 1.0), ...p1.curve((x) => 0.25 + 0.75 * (0.62 + 0.38 * Math.exp(-x / 90)), 0, 300, 40)], theme.primary, 1.75);
      txt(slide, p1.X(12), p1.Y(1.1) - 0.2, 1.6, 0.18, "噴霧ですぐ増える", { size: 7.5, color: theme.primary, valign: "top" });
      const p2 = plot(slide, { x: px, y: inC.y + 1.3, w: pw, h: 0.62 }, [-60, 300], [0, 1.1], { yl: t`センサー面温度 $T_s$`, xt: [[0, "噴霧開始"], [90, "90 s"], [180, "180 s"], [270, "270 s"]] });
      poly(slide, [p2.P(-60, 1.0), p2.P(0, 1.0), ...p2.curve((x) => 0.25 + 0.75 * Math.exp(-x / 90), 0, 300, 40)], RED, 1.75);
      txt(slide, p2.X(120), p2.Y(0.95), 1.9, 0.18, "ためた熱を使いながら遅れて下がる", { size: 7.5, color: RED, valign: "top" });
    }
    // 右下：R_in の求め方と経験式
    const RB = row([2.95, 3.0], Y0 + 2.58, LB.h).map((bx, i) => ({ ...bx, x: X0 + 4.7 + i * (3.03), w: i ? W - 4.7 - 3.03 : 2.95 }));
    card2(slide, RB[0], t`段差から $R_{in}$ を求める（室内）`, [
      "前後はどちらも落ち着いた状態（入る＝出る）",
      t`- 外が冷えやすくなり、出る熱が **+10 W/m²**`,
      t`- 10 多く引き出すには温度差を $10\times R_{in}$ 広げる → $T_s$ が **0.3 K** 下がる（$R_{in}=0.03$ のとき）`,
      t`- $R_{in}=-\frac{\Delta T_s}{\Delta q}=-\frac{-0.3}{10}=0.03$`,
      t`結果：室内 0.024〜0.048、屋外 0.019〜0.037 m²K/W、$C$ 1,900〜4,500 J/(m²K)`,
    ], COL.sensor, { size: 8.6, after: 2 });
    card2(slide, RB[1], "初期の経験式の正体", [
      t`$$\Delta q\approx\frac{\theta}{R_{in}}+C\frac{d\theta}{dt}$$`,
      t`- 噴霧前との差をとった熱収支の式（$\theta$：温度の下がり幅）`,
      t`- 係数 $b_T=34.8$ は $1/R_{in}$（27〜52）、$b_v\times60\approx3{,}630$ は $C$ と同じ大きさ`,
      "- 経験式はミストではなく**装置の内側の性質**を測っていた",
    ], COL.wall, { size: 8.6, after: 2 });
    band(slide, "ポイント", [
      t`$dT_s/dt$ は原因ではなく、入る熱と出る熱の**差し引きの結果**`,
      t`熱流束はすぐ変わり、温度は器（$C$）の分だけ遅れて変わる。だから冷却の強さは熱流束で測る`,
    ]);
  }

  // =====================================================================
  // 5頁：時定数
  // =====================================================================
  function timeConstant() {
    const { slide, rec } = newSlide({
      title: t`時定数 $\tau=R_{in}C$：差が同じ割合で縮むので指数関数になる`,
      lead: t`図の①の遅れの式。$\tau$ は「器の大きさ ÷ 流れ込む速さ」で、この装置では65〜110秒`,
      source: SRC + "。図と表はこの資料で計算（τ＝90秒、最初の差3 Kは説明用）",
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, [1, 2], t`温度の遅れはなぜ指数関数になり、$\tau=R_{in}C$ で表せるのか？`);
    const L = { x: X0, y: Y0, w: 5.15, h: 6.98 - Y0 };
    const inL = card2(slide, L, "落ち着く先との差が縮む様子（τ＝90 s）", null, COL.sensor, { n: 1 });
    const pl = plot(slide, { x: inL.x + 0.5, y: inL.y + 0.4, w: inL.w - 0.65, h: 2.85 }, [0, 300], [0, 3.3], {
      xt: [0, [62, "62"], [90, "90"], 150, 200, 250, 300], yt: [0, 1, [1.5, "1.5"], 2, 3], grid: [1, 2, 3], xl: "噴霧開始からの時間［秒］", yl: "落ち着く先との差［K］",
    });
    const f = (x) => 3 * Math.exp(-x / 90);
    poly(slide, [pl.P(0, 0), ...pl.curve(f, 0, 300, 60), pl.P(300, 0)], null, 0, { fill: "CFE9E2", transp: 45 });
    poly(slide, [pl.P(0, 3), pl.P(90, 3), pl.P(90, 0)], BLUE, 1, { dash: "sysDot" });
    poly(slide, pl.curve(f, 0, 300, 60), theme.primary, 2);
    seg(slide, pl.X(0), pl.Y(3), pl.X(90), pl.Y(0), AMBER, 1.5, { dash: "dash" });
    for (let k = 0; k <= 12; k++) { const v = 3 * Math.pow(1 - 10 / 90, k); dot(slide, pl.X(10 * k), pl.Y(v), theme.ink, 0.06); }
    dot(slide, pl.X(62), pl.Y(1.5), RED, 0.1); dot(slide, pl.X(90), pl.Y(1.10), RED, 0.1);
    txt(slide, pl.X(70), pl.Y(1.5) - 0.24, 1.6, 0.18, "62 s で半分（0.69τ）", { size: 8, color: RED, bold: true });
    txt(slide, pl.X(102), pl.Y(1.1) - 0.2, 2.1, 0.18, "90 s（τ）で 37％が残る＝63％進む", { size: 8, color: RED, bold: true });
    txt(slide, pl.X(95), pl.Y(2.85), 2.4, 0.18, "破線：最初の勢いのまま進むと τ で0", { size: 7.5, color: AMBER });
    txt(slide, pl.X(95), pl.Y(2.55), 2.4, 0.18, "点：10秒ずつ進めた値（0.889倍ずつ）", { size: 7.5 });
    txt(slide, pl.X(95), pl.Y(2.25), 2.4, 0.18, "点線の長方形の面積＝色の部分の面積", { size: 7.5, color: BLUE });
    para(slide, { x: inL.x, y: inL.y + 3.82, w: inL.w, h: inL.h - 3.85 }, [
      t`- 色の部分（曲線の下の面積）は **高さ × τ**：$\int_0^\infty e^{-t/\tau}dt=\tau$`,
      t`- 例：熱流束の増え分 100 W/m² が τ＝90 s で減るなら、追加で逃げる熱は 100 × 90 ＝ 9 kJ/m²`,
    ], { size: 8.6, after: 2 });

    const rx = X0 + 5.3, rw = W - 5.3;
    card2(slide, { x: rx, y: Y0, w: rw, h: 1.78 }, "次の瞬間の決め方（オイラー法）", [
      t`$$y_{\text{次}}=y_{\text{今}}+\Delta t\left(-\frac{y_{\text{今}}}{\tau}\right)=\left(1-\frac{\Delta t}{\tau}\right)y_{\text{今}}$$`,
      t`- 差 $y$ の縮む速さは、いまの差に比例（$\frac{dy}{dt}=-\frac{y}{\tau}$）`,
      t`- τ＝90 s、$\Delta t$＝10 s なら **10秒ごとに 0.889 倍**（図の点）`,
      t`- 毎回「そのときの差の一定割合」が減る → 指数関数。$\Delta t\to0$ の極限が $y=y_0e^{-t/\tau}$`,
      "- 例：3 K → 2.67 → 2.37 → 2.11 …（10秒ごと）。表計算ソフトでも同じ計算ができる",
    ], COL.sensor, { size: 8.8, after: 2 });
    card2(slide, { x: rx, y: Y0 + 1.9, w: rw, h: 1.7 }, t`$\tau=RC$ の意味：器の大きさ ÷ 流れ込む速さ`, [
      t`$$\tau=\frac{\text{必要な熱 }C\,\Delta T}{\text{最初の流れ }\Delta T/R}=RC$$`,
      t`- $\Delta T$ が消える：差が大きくても小さくても、時間の尺度は同じ`,
      "- 大きな湯船（C）に細い蛇口（大きな R）で湯をためると時間がかかる",
      "- 単位：m²K/W × J/(m²K) ＝ J/W ＝ 秒",
      t`- 時間を τ で割って測ると、どの装置も同じ曲線 $e^{-t/\tau}$ に重なる`,
    ], COL.wall, { size: 8.8, after: 2 });
    const tb = { x: rx, y: Y0 + 3.72, w: rw, h: 6.98 - Y0 - 3.72 };
    const tin = card2(slide, tb, "装置の時定数での目安", null, COL.grey);
    C.table(ctx, slide, rec, tin, {
      headers: ["時定数 τ", "半分（0.69τ）", "63％（τ）", "95％（3τ）"],
      widths: [1.2, 1.3, 1.2, 1.3],
      align: ["left", "right", "right", "right"],
      rows: [["65 秒", "45 秒", "65 秒", "195 秒（約3分）"], ["90 秒", "62 秒", "90 秒", "270 秒（4.5分）"], ["110 秒", "76 秒", "110 秒", "330 秒（5.5分）"]],
    }, { range: [8.8, 8] });
    band(slide, "なぜ2分後", [
      t`噴霧開始2分後からのデータを使うのは、τ＝90 s なら2分で変化の約74％（$1-e^{-120/90}$）まで進むため`,
      "これは装置の反応の速さで、服が乾く時間とは別のもの",
    ]);
  }

  // =====================================================================
  // 6頁：温度と湿り気の両替
  // =====================================================================
  function exchange() {
    const { slide } = newSlide({
      title: "湿り空気：蒸発は「温度の熱」を「湿り気の熱」に両替するだけ",
      lead: "図の⑧⑨の式。ミストで気温は下がるが、熱の合計（エンタルピー）と湿球温度は変わらない",
      source: SRC + "。32 ℃・40％の例はこの資料で計算（Stullの近似では22.1 ℃）",
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, [6, 7], "ミストで気温が下がっても、なぜ湿球温度は変わらないのか？");
    const L = { x: X0, y: Y0, w: 5.3, h: 6.98 - Y0 };
    const inL = card2(slide, L, "飽和水蒸気圧の曲線の上で見る（32 ℃・40％の空気）", null, COL.mist, { n: 9 });
    const ps = (T) => 0.61094 * Math.exp((17.625 * T) / (T + 243.04));
    const pl = plot(slide, { x: inL.x + 0.5, y: inL.y + 0.42, w: inL.w - 0.62, h: 3.2 }, [10, 36], [0, 6.2], {
      xt: [10, 15, 20, 25, 30, 35], yt: [0, 1, 2, 3, 4, 5, 6], grid: [1, 2, 3, 4, 5, 6], xl: "温度［℃］", yl: "水蒸気圧［kPa］",
    });
    poly(slide, pl.curve(ps, 10, 36, 60), theme.primary, 2);
    txt(slide, pl.X(27.2), pl.Y(5.9), 1.9, 0.18, "飽和水蒸気圧（上限）", { size: 8, color: theme.primary, bold: true });
    const A = pl.P(32, 1.90), D = pl.P(16.7, 1.90), V = pl.P(32, 4.75), Wb = pl.P(21.55, 2.567);
    seg(slide, A[0], A[1], D[0] + 0.03, D[1], BLUE, 1.75, { arrow: true });
    seg(slide, A[0], A[1], V[0], V[1] + 0.03, AMBER, 1.75, { arrow: true });
    seg(slide, A[0], A[1], Wb[0] + 0.03, Wb[1] + 0.01, RED, 2, { arrow: true });
    dot(slide, A[0], A[1], theme.ink, 0.11); dot(slide, D[0], D[1], BLUE, 0.1); dot(slide, Wb[0], Wb[1], RED, 0.1); dot(slide, V[0], V[1], AMBER, 0.1);
    txt(slide, A[0] - 1.25, A[1] + 0.06, 1.35, 0.32, ["この空気", "32 ℃・1.90 kPa"], { size: 7.5, align: "right", bold: true, after: 0 });
    txt(slide, D[0] - 0.05, D[1] + 0.06, 1.7, 0.32, ["露点 16.7 ℃", "（水蒸気はそのまま冷やす）"], { size: 7.5, color: BLUE, bold: true, after: 0 });
    txt(slide, V[0] - 1.18, (A[1] + V[1]) / 2 - 0.15, 1.12, 0.32, ["飽差 2.85 kPa", "（上限までの余裕）"], { size: 7.5, color: AMBER, bold: true, align: "right", after: 0 });
    txt(slide, Wb[0] - 1.35, Wb[1] - 0.5, 1.6, 0.42, ["湿球温度 21.6 ℃", "（蒸発しながら冷える）"], { size: 7.5, color: RED, bold: true, after: 0 });
    para(slide, { x: inL.x, y: inL.y + 4.12, w: inL.w, h: inL.h - 4.14 }, [
      t`- 曲線は 1 K ごとに約6％ずつ増える（複利と同じ。10 K で約1.8倍）。その傾きが $\Delta$（24 ℃で 0.18 kPa/K）`,
      t`- ミストの中の空気は、赤い矢印に沿って湿球温度へ向かう。**曲線より下には行けない**`,
    ], { size: 8.6, after: 2 });

    const rx = X0 + 5.45, rw = W - 5.45;
    const inW = card2(slide, { x: rx, y: Y0, w: rw, h: 2.2 }, "2つの財布：合計（エンタルピー H）は変わらない", null, COL.mist, { n: 8 });
    {
      const sc = 3.25 / 61.3, bx = inW.x + 1.45, bh = 0.34;
      const bars = [["32 ℃・40％の空気", 32.2, 29.1], ["湿球温度で飽和", 21.7, 39.6]];
      bars.forEach(([name, a, b], i) => {
        const by = inW.y + 0.12 + i * 0.78;
        txt(slide, inW.x, by, 1.4, bh, name, { size: 8, bold: true, align: "right" });
        rect(slide, bx, by, a * sc, bh, "F2C6A8", null);
        rect(slide, bx + a * sc, by, b * sc, bh, "B9D4EA", null);
        txt(slide, bx, by, a * sc, bh, `温度 ${a}`, { size: 8, align: "center" });
        txt(slide, bx + a * sc, by, b * sc, bh, `湿り気 ${b}`, { size: 8, align: "center" });
        txt(slide, bx + 61.3 * sc + 0.03, by, 0.6, bh, "61.3", { size: 8.5, bold: true });
      });
      seg(slide, bx + 0.9, inW.y + 0.5, bx + 0.6, inW.y + 0.86, RED, 1.5, { arrow: true });
      txt(slide, bx + 0.95, inW.y + 0.5, 3.0, 0.32, "ミストの蒸発：温度の財布から湿り気の財布へ移す", { size: 7.8, color: RED, bold: true });
      para(slide, { x: inW.x, y: inW.y + 1.36, w: inW.w, h: 0.46 }, [
        t`単位は kJ/kg（乾いた空気 1 kg あたり）。温度の財布 ＝ $c_pT_a$（温度計に見える）、湿り気の財布 ＝ $Lx_a$（水蒸気に隠れた熱）`,
      ], { size: 8, color: theme.muted, after: 0 });
    }
    card2(slide, { x: rx, y: Y0 + 2.32, w: rw, h: 1.5 }, "式で書くと", [
      t`$$c_p\,\Delta T_a+L\,\Delta x=0,\qquad H=c_pT_a+Lx_a$$`,
      t`- 両替レート $L/c_p\approx2{,}435$ K：**湿度比 1 g/kg ≒ 気温 2.4 K**（5 K 冷やすのに水 2 g/kg）`,
      t`- 湿球温度は「温度の財布を移しきった行き止まり」。$H$ だけで決まる`,
      "- ==直感==：円をドルに両替しても、財布の合計金額（H）は変わらない",
    ], COL.mist, { size: 8.8, after: 2 });
    card2(slide, { x: rx, y: Y0 + 3.94, w: rw, h: 6.98 - Y0 - 3.94 }, t`乾湿計定数 $\gamma$：気温 1 K ＝ 水蒸気圧 0.067 kPa`, [
      t`$$p_v\approx p_{sat}(T_{wb})-\gamma\,(T_a-T_{wb}),\qquad\gamma=\frac{c_p\,p}{0.622\,L}$$`,
      t`- 空気が蒸発で 1 K 冷えるごとに、水蒸気圧が 0.067 kPa 上がる（赤い矢印の傾き）`,
      t`- 確かめ：$2.57-0.067\times10.4=1.87$ kPa（実際は 1.90 kPa）`,
    ], COL.air, { size: 8.8, after: 2 });
    band(slide, "ポイント", [
      "ミストは空気を湿球温度に向かって冷やす装置。水をいくら足しても湿球温度より下には冷えない",
      "だから湿球温度を基準にできる（実測：ミストを浴びた空気と外気の湿球温度の差は平均 +0.3 K）",
    ]);
  }

  // =====================================================================
  // 7頁：濡れた外面
  // =====================================================================
  function wetSurface() {
    const { slide } = newSlide({
      title: "濡れた外面：出口は対流と蒸発の2つ、湿球温度が「0点」",
      lead: t`図の④の出発点の式から $q\approx h_{wet}(T_w-T_{wb})$ を導く。気温より冷たい面からも熱が出る理由`,
      source: SRC + "。Δ/γ は実験日の湿球温度（日ごとの中央値）から計算。前側132系列＝4位置×33回",
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, [4, 5], "センサー面が気温より冷たいのに、なぜ熱が外へ出るのか？");
    // 上：出口の図と式
    const T = { x: X0, y: Y0, w: W, h: 2.0 };
    const inT = card2(slide, T, "出発点：濡れた外面の熱の出入り", null, COL.film, { n: 4 });
    {
      const x0 = inT.x + 0.1, y0 = inT.y + 0.05, h = 1.32;
      seg(slide, x0, y0 + h / 2, x0 + 0.75, y0 + h / 2, theme.primary, 2.5, { arrow: true });
      txt(slide, x0, y0 + h / 2 - 0.3, 0.8, 0.22, t`内側から $q$`, { size: 8, color: theme.primary, bold: true });
      rect(slide, x0 + 0.8, y0, 0.3, h, COL.film, null);
      txt(slide, x0 + 0.62, y0 + h - 0.02, 0.7, 0.2, "濡れた外面", { size: 7, align: "center", color: theme.muted });
      droplets(slide, x0 + 0.82, x0 + 1.08, y0 + 0.2, y0 + h - 0.2, 6, 5);
      seg(slide, x0 + 1.15, y0 + 0.4, x0 + 2.0, y0 + 0.2, RED, 2.25, { arrow: true });
      txt(slide, x0 + 1.15, y0 - 0.02, 1.3, 0.2, "対流（顕熱）", { size: 8, color: RED, bold: true });
      seg(slide, x0 + 1.15, y0 + 0.92, x0 + 2.0, y0 + 1.1, BLUE, 2.25, { arrow: true, dash: "dash" });
      txt(slide, x0 + 1.15, y0 + 1.12, 1.3, 0.2, "蒸発（潜熱）", { size: 8, color: BLUE, bold: true });
    }
    const ex = inT.x + 2.35, ew = inT.w - 2.35;
    para(slide, { x: ex, y: inT.y, w: ew, h: 0.48 }, [t`$$q=h_c\,(T_w-T_a)+\frac{h_cL}{c_p}\left[x_s(T_w)-x_a\right]$$`], { size: 11.5, after: 0 });
    {
      const bw = (ew - 0.1) / 2, by = inT.y + 0.72;
      rect(slide, ex, by, bw - 0.05, 0.85, "FBEDE8", null, { round: true });
      para(slide, { x: ex + 0.08, y: by + 0.04, w: bw - 0.2, h: 0.8 }, [
        "**対流の出口**：温度の差が押す",
        t`面が空気より温かいと出る。面が気温より冷たいと**入ってくる**（負）`,
        t`例：$h_c$＝10、面 30 ℃・気温 32 ℃ → −20 W/m²（入る）`,
      ], { size: 8.5, after: 1 });
      rect(slide, ex + bw + 0.05, by, bw - 0.05, 0.85, "E8F1F8", null, { round: true });
      para(slide, { x: ex + bw + 0.13, y: by + 0.04, w: bw - 0.2, h: 0.8 }, [
        "**蒸発の出口**：湿り気の差が押す",
        t`運ぶ強さ $h_c/c_p$ × 湿り気の差 × 水 1 kg の熱 $L$`,
        t`例：$h_c$＝10、差 5 g/kg → 約 +122 W/m²（出る）`,
      ], { size: 8.5, after: 1 });
    }
    // 中：ステップ
    const sy = Y0 + 2.12, sh = 1.05;
    const steps = [
      ["1　内側から熱が来ないとき", ["出る熱がちょうど0になる面の温度が湿球温度", t`$$T_a-T_{wb}=\frac{L}{c_p}\left[x_s(T_{wb})-x_a\right]$$`]],
      ["2　引き算で0点を移す", [t`上の式から1の式を引くと $T_a$・$x_a$ が消える`, t`$$q=h_c(T_w-T_{wb})+\frac{h_cL}{c_p}\left[x_s(T_w)-x_s(T_{wb})\right]$$`]],
      ["3　曲線を直線に", [t`$x_s$ の差を傾き $\Delta$ で温度の差に直す`, t`$$q\approx h_c\left(1+\frac{\Delta}{\gamma}\right)(T_w-T_{wb})$$`]],
    ];
    const sw = (W - 0.5) / 3;
    steps.forEach(([h, b], i) => {
      const bx = X0 + i * (sw + 0.25);
      rect(slide, bx, sy, sw, sh, "FFFFFF", theme.primary, { round: true, lw: 1 });
      para(slide, { x: bx + 0.08, y: sy + 0.04, w: sw - 0.16, h: 0.24 }, [h], { size: 9.2, bold: true, color: theme.primaryDark, valign: "middle" });
      para(slide, { x: bx + 0.08, y: sy + 0.3, w: sw - 0.16, h: sh - 0.33 }, b, { size: 8.8, after: 3 });
      if (i < 2) C.arrowRight(ctx, slide, bx + sw + 0.125, sy + sh / 2, 0.18, theme.primary);
    });
    // 下左：数直線
    const by2 = sy + sh + 0.12, bh2 = 6.98 - by2;
    const LB = { x: X0, y: by2, w: 5.6, h: bh2 };
    const inN = card2(slide, LB, "湿球温度は濡れた面の「0点」（説明用の値）", null, COL.bl);
    {
      const x0 = inN.x + 0.3, x1 = inN.x + inN.w - 0.25, yl = inN.y + 0.36;
      const X = (v) => x0 + ((v - 22) / (34 - 22)) * (x1 - x0);
      seg(slide, x0, yl, x1, yl, theme.muted, 1);
      for (const v of [22, 24, 26, 28, 30, 32, 34]) { seg(slide, X(v), yl - 0.04, X(v), yl + 0.04, theme.muted, 0.75); txt(slide, X(v) - 0.2, yl + 0.05, 0.4, 0.15, String(v), { size: 7, color: theme.muted, align: "center" }); }
      [[24, "湿球温度 24", BLUE], [30, "センサー面 30", theme.primary], [32, "気温 32 ℃", AMBER]].forEach(([v, s, c], i) => { dot(slide, X(v), yl, c, 0.12); txt(slide, X(v) - 0.65 + (i === 2 ? 0.3 : 0) - (i === 1 ? 0.15 : 0), yl - 0.3, 1.3, 0.2, s, { size: 8, color: c, bold: true, align: "center" }); });
      seg(slide, X(24), yl + 0.26, X(30), yl + 0.26, theme.primary, 2, { arrow: true });
      txt(slide, X(24), yl + 0.28, X(30) - X(24), 0.18, "湿球温度との差 +6 K → 出る", { size: 7.8, color: theme.primary, bold: true, align: "center" });
      seg(slide, X(32), yl + 0.5, X(30), yl + 0.5, AMBER, 2, { arrow: true });
      txt(slide, X(26.6), yl + 0.52, X(32) - X(26.6) + 0.2, 0.18, "気温との差 −2 K → 入るはず", { size: 7.8, color: AMBER, bold: true, align: "right" });
      para(slide, { x: inN.x, y: yl + 0.74, w: inN.w, h: inN.y + inN.h - yl - 0.74 }, [
        "山の高さを海面から測るように、濡れた面は湿球温度から測る。湿球温度ちょうどなら出る熱は0、高いほど多く出る",
      ], { size: 8.4, after: 0 });
    }
    // 下右：Δ/γ
    const RB = { x: X0 + 5.75, y: by2, w: W - 5.75, h: bh2 };
    const inD = card2(slide, RB, t`$\Delta/\gamma$：蒸発の出口は対流の何倍開くか`, null, COL.film);
    {
      const x0 = inD.x + 1.2, u = 0.62, y = inD.y + 0.08;
      txt(slide, inD.x, y, 1.15, 0.26, "面が 1 K 高いと", { size: 8, bold: true, align: "right" });
      rect(slide, x0, y, u, 0.26, "F2C6A8", null);
      txt(slide, x0, y, u, 0.26, "対流 1", { size: 7.8, align: "center" });
      rect(slide, x0 + u, y, u * 2.7, 0.26, "B9D4EA", null);
      txt(slide, x0 + u, y, u * 2.7, 0.26, t`蒸発 $\Delta/\gamma$＝2.7`, { size: 7.8, align: "center" });
      txt(slide, x0 + u * 3.7 + 0.05, y, 1.0, 0.26, "＝ 3.7 倍", { size: 8.5, bold: true, color: theme.primaryDark });
    }
    para(slide, { x: inD.x, y: inD.y + 0.42, w: inD.w, h: inD.h - 0.44 }, [
      t`- $\Delta$：面が 1 K 温まると、面のそばの水蒸気圧が上がる幅（24 ℃で 0.18 kPa/K）。それを両替レート $\gamma$（0.067）で温度に直すと 2.7 K 分`,
      t`- 実験日では 1.7（9/22、湿球温度16 ℃）〜 3.2（8/01、27 ℃）：暖かいほど大きい`,
      "- ==直感==：暖かいほど飽和の曲線が急なので、同じ温度差でも湿り気の差が大きくなる",
    ], { size: 8.4, after: 2 });
    band(slide, "ポイント", [
      t`濡れた面の熱は「湿球温度からの高さ」に比例して出る：$q\approx h_c\left(1+\frac{\Delta}{\gamma}\right)(T_w-T_{wb})$`,
      t`実測でも、前側132系列のうち41系列は $T_s<T_a$ なのに、平均 125.4 W/m² の熱が外へ出ていた`,
    ]);
  }

  // =====================================================================
  // 8頁：直列につなぐ
  // =====================================================================
  function series() {
    const { slide, rec } = newSlide({
      title: "直列につなぐと研究の式：足し算できるのは「通しにくさ」",
      lead: t`図の③④をつないで $T_w$ を消す。$h$ は服の $R_{cl}$ と濡れた面の $h_{wet}$ をまとめた「見かけの係数」`,
      source: SRC + t`。数値例は説明用（$R_{cl}$＝0.050、$h_{wet}$＝36.2）。日射の係数は後側の当てはめ（卒論v.2第6章）`,
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, [3, 4, 5], t`服と濡れた面をつなぐと、なぜ $q=h\,(T_s-T_{wb})$ になるのか？`);
    const L = { x: X0, y: Y0, w: 5.75, h: 6.98 - Y0 };
    const inL = card2(slide, L, "熱の通り道と温度の落ち方（数値は説明用）", null, COL.cloth, { n: 3 });
    // 回路
    const wy = inL.y + 0.48, xa = inL.x + 0.45, xb = inL.x + 2.6, xc = inL.x + 4.85;
    seg(slide, xa, wy, xc, wy, theme.ink, 1.25);
    resistor(slide, (xa + xb) / 2, wy, { w: 0.62, h: 0.2, text: "0.050" });
    resistor(slide, (xb + xc) / 2, wy, { w: 0.62, h: 0.2, text: "0.028" });
    for (const xx of [xa, xb, xc]) node(slide, xx, wy);
    label(slide, (xa + xb) / 2, wy - 0.4, t`服 $R_{cl}$`, { w: 1.8 });
    label(slide, (xb + xc) / 2, wy - 0.4, t`濡れた面→空気 $1/h_{wet}$`, { w: 2.2 });
    label(slide, xa, wy + 0.08, t`$T_s$`, { w: 0.4 }); label(slide, xb, wy + 0.08, t`$T_w$`, { w: 0.4 }); label(slide, xc, wy + 0.08, t`$T_{wb}$`, { w: 0.45 });
    // 温度の階段
    const pl = plot(slide, { x: inL.x + 0.45, y: inL.y + 1.05, w: 4.4, h: 1.75 }, [0, 4.4], [23, 31], { yt: [24, 26, 28, 30], grid: [24, 26, 28, 30], yl: "温度［℃］" });
    poly(slide, [pl.P(0, 30), pl.P(0.6, 30), pl.P(2.15, 26.13), pl.P(2.7, 26.13), pl.P(4.0, 24), pl.P(4.4, 24)], RED, 2.25);
    for (const [x, y, s] of [[0.3, 30, "30.0"], [2.42, 26.13, "26.1"], [4.2, 24, "24.0"]]) { dot(slide, pl.X(x), pl.Y(y), RED, 0.09); txt(slide, pl.X(x) - 0.3, pl.Y(y) - 0.24, 0.6, 0.18, s, { size: 8, bold: true, color: RED, align: "center" }); }
    txt(slide, pl.X(0.4), pl.Y(27.5), 1.15, 0.34, ["服の中で 3.9 K", t`$=q\times R_{cl}$`], { size: 8, after: 0 });
    txt(slide, pl.X(3.15), pl.Y(27.4), 1.25, 0.34, ["面→空気で 2.1 K", t`$=q/h_{wet}$`], { size: 8, after: 0 });
    txt(slide, pl.X(0.05), pl.Y(24.9), 2.0, 0.2, t`$q=77$ W/m²（$T_s-T_{wb}=6$ K）`, { size: 8, bold: true, color: theme.primary });
    para(slide, { x: inL.x, y: inL.y + 3.12, w: inL.w, h: inL.h - 3.15 }, [
      t`$$T_s-T_w=q\,R_{cl},\qquad T_w-T_{wb}=\frac{q}{h_{wet}}$$`,
      t`$$\text{足すと }T_s-T_{wb}=q\left(R_{cl}+\frac{1}{h_{wet}}\right)\;\Rightarrow\;q=h\,(T_s-T_{wb}),\quad h=\frac{1}{R_{cl}+1/h_{wet}}$$`,
      t`- 途中の温度 $T_w$（測っていない）が足し算で消える`,
      t`- 温度は通しにくい所で大きく落ちる（服 3.9 K ＞ 面→空気 2.1 K）`,
      "- ==直感==：細い管と太い管を直列につなぐと、流れは細い管で決まる。抵抗は足し算",
    ], { size: 9, after: 2 });

    const rx = X0 + 5.9, rw = W - 5.9;
    card2(slide, { x: rx, y: Y0, w: rw, h: 1.0 }, "数値で：通しにくさを足してから逆数", [
      t`- 0.050 ＋ 0.028 ＝ 0.078 m²K/W → $h=1/0.078\approx$ **12.9**（前側の実測 約13 と同じ大きさ）`,
      t`- ✕ 通しやすさ 20 と 36 を足して 56 にするのは並列の計算`,
    ], COL.cloth, { size: 8.8, after: 2 });
    const inB = card2(slide, { x: rx, y: Y0 + 1.1, w: rw, h: 1.42 }, "いちばん通しにくい所が全体を決める", null, COL.grey);
    C.table(ctx, slide, rec, { x: inB.x, y: inB.y, w: inB.w, h: inB.h }, {
      headers: ["条件", t`$h$［W/(m²K)］`],
      widths: [3.0, 1.9], align: ["left", "right"],
      rows: [["説明用の基準", "12.9"], [t`濡れた面の $h_{wet}$ を2倍`, "15.7"], [t`服の $R_{cl}$ を半分`, "19.0"]],
    }, { range: [8.6, 8] });
    card2(slide, { x: rx, y: Y0 + 2.62, w: rw, h: 1.6 }, "日射は外面に差し込まれる熱（電気の分流）", [
      t`$$\frac{1/R_{cl}}{1/R_{cl}+h_{wet}}=\frac{h}{h_{wet}}\approx0.36$$`,
      t`- 外面で吸収した日射は「空気へ（通しやすさ36）」と「服を通って内側へ（20）」に分かれ、内側へ回った分だけ $q$ が減る`,
      t`- 後側の当てはめ：日射 $G$ の約5％分 $q$ が減った（$\alpha h/h_{wet}$＝0.043〜0.050）`,
    ], COL.film, { size: 8.6, after: 2, n: 6 });
    card2(slide, { x: rx, y: Y0 + 4.32, w: rw, h: 6.98 - Y0 - 4.32 }, "容器側までつなぐと", [
      t`$q=\dfrac{T_{in}-T_{wb}}{R_{in}+1/h}$：噴霧中の $T_s$ を使わずに予測できる`,
    ], COL.wall, { size: 8.8, after: 0 });
    band(slide, "ポイント", [
      t`前側の $h\approx13$ W/(m²K)（日ごとに 10.8〜13.6）`,
      t`$h$ は素材だけの性質ではなく、服の $R_{cl}$ と、風・濡れ方・$\Delta/\gamma$ で決まる $h_{wet}$ をまとめた見かけの係数`,
    ]);
  }

  // =====================================================================
  // 9頁：水分モデル
  // =====================================================================
  function waterModel() {
    const { slide, rec } = newSlide({
      title: "水分モデル：服の水の量を10秒ごとの家計簿で追う",
      lead: t`図の⑤の式。水の量 $m$ を「たまる量」として持ち、付く水と乾く水の差し引きで更新する（9/26の説明に使った）`,
      source: SRC + "。家計簿の値は説明用。9/26の積み上がりはモデルからの推定",
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, [4], "噴霧をくり返すと、服の水はどう増え減りするのか？");
    const L = { x: X0, y: Y0, w: 3.15, h: 3.25 };
    const inB = card2(slide, L, "服の水＝バケツ", null, COL.film, { n: 5 });
    {
      const bx = inB.x + 0.55, bw = 1.6, top = inB.y + 0.75, bot = inB.y + 2.35;
      seg(slide, bx, top, bx, bot, theme.ink, 1.5); seg(slide, bx, bot, bx + bw, bot, theme.ink, 1.5); seg(slide, bx + bw, bot, bx + bw, top, theme.ink, 1.5);
      rect(slide, bx + 0.02, top + 0.7, bw - 0.04, bot - top - 0.72, "9CC3E4", null, { transp: 25 });
      txt(slide, bx, top + 0.95, bw, 0.3, t`水の量 $m$`, { size: 9, bold: true, align: "center", color: BLUE });
      seg(slide, bx - 0.15, top, bx + bw + 0.15, top, AMBER, 1, { dash: "dash" });
      txt(slide, bx + bw - 0.05, top - 0.24, 1.1, 0.2, t`縁 $m_{max}$`, { size: 7.5, color: AMBER, bold: true });
      txt(slide, bx + bw + 0.05, bot - 0.2, 0.8, 0.2, "底 0", { size: 7.5, color: AMBER, bold: true });
      seg(slide, bx + 0.45, inB.y + 0.08, bx + 0.45, top + 0.45, BLUE, 2, { arrow: true });
      txt(slide, inB.x - 0.05, inB.y + 0.0, 0.95, 0.4, ["付く水", t`$D\,s(t)$`], { size: 7.8, color: BLUE, bold: true, after: 0, align: "right" });
      seg(slide, bx + 1.15, top + 0.45, bx + 1.15, inB.y + 0.08, RED, 2, { arrow: true, dash: "dash" });
      txt(slide, bx + 1.25, inB.y + 0.02, 1.0, 0.4, ["乾く水", t`$E$（蒸発）`], { size: 7.8, color: RED, bold: true, after: 0 });
      para(slide, { x: inB.x, y: bot + 0.08, w: inB.w, h: inB.h - (bot - inB.y) - 0.1 }, ["底より下・縁より上は切り落とす（clip）"], { size: 8, color: theme.muted, after: 0 });
    }
    const M = { x: X0 + 3.3, y: Y0, w: 4.0, h: 3.25 };
    const inM = card2(slide, M, "10秒ごとの家計簿（オイラー法）", null, COL.film);
    para(slide, { x: inM.x, y: inM.y, w: inM.w, h: 0.75 }, [
      t`$$m_{k+1}=\mathrm{clip}\left(m_k+\Delta t\,[D\,s_k-E_k],\;0,\;m_{max}\right)$$`,
      t`次 ＝ いま ＋（付く − 乾く）× 10秒。$\frac{dm}{dt}=Ds-E$ を少しずつ進める（5頁と同じ）`,
    ], { size: 8.6, after: 1.5 });
    C.table(ctx, slide, rec, { x: inM.x, y: inM.y + 0.9, w: inM.w, h: inM.h - 0.92 }, {
      headers: ["時刻", "いま", "付く", "乾く", "次"],
      widths: [1.15, 0.7, 0.65, 0.65, 0.7], align: ["left", "right", "right", "right", "right"],
      rows: [["噴霧中 0 s", "50", "3", "1", "52"], ["噴霧中 10 s", "52", "3", "1", "54"], ["止めた直後", "54", "0", "1", "53"], ["止めて60 s", "49", "0", "1", "48"]],
    }, { range: [8.6, 8] });
    const R = { x: X0 + 7.45, y: Y0, w: W - 7.45, h: 3.25 };
    const inR = card2(slide, R, "水の量と濡れた割合", null, COL.film);
    para(slide, { x: inR.x, y: inR.y, w: inR.w, h: 0.45 }, [t`$$w=1-e^{-m/m_w}$$`], { size: 9.5, after: 0 });
    C.table(ctx, slide, rec, { x: inR.x, y: inR.y + 0.5, w: inR.w, h: 1.5 }, {
      headers: [t`$m/m_w$`, t`濡れた割合 $w$`],
      widths: [1.2, 1.9], align: ["right", "right"],
      rows: [["0.5", "0.39"], ["1", "0.63"], ["2", "0.86"], ["3", "0.95"]],
    }, { range: [8.4, 8] });
    para(slide, { x: inR.x, y: inR.y + 2.08, w: inR.w, h: inR.h - 2.1 }, [t`$m_w$ を足すごとに、乾いた面積が 0.37 倍。時定数と同じ形で、横軸が水の量`], { size: 8.3, after: 0 });

    const by = Y0 + 3.37, bh = 6.98 - by;
    const B = row([3.55, 3.55, 3.45], by, bh);
    card2(slide, B[0], "乾く速さ（蒸発）", [
      t`$$E=w\,\frac{h_c}{c_p}\left[x_s(T_f)-x_a\right]$$`,
      t`- 濡れた割合 × 運ぶ強さ × 湿り気の差（7頁の蒸発の出口と同じ）`,
      t`- 風とファン：$h_c=a_VV^{0.6}+h_f\,s(t)$`,
      "- ==直感==：濡れた面積が半分なら、乾く速さもほぼ半分",
    ], COL.bl, { size: 8.6, after: 2, n: 7 });
    card2(slide, B[1], t`外面温度 $T_f$ はニュートン法で解く`, [
      t`- 熱の釣り合い $F(T_f)=0$ は直接解けないので、**曲線を接線と思って解く**をくり返す`,
      t`- 例：$\sqrt2$ は 1 → 1.5 → 1.41667 → 1.414216`,
      t`- $F$ はほぼ直線なので、各時刻3回で十分`,
      "- ==直感==：曲線を直線で近似し、0になる所へ飛ぶ。これを数回くり返す",
    ], COL.grey, { size: 8.6, after: 2 });
    card2(slide, B[2], "このモデルで分かること", [
      "- 乾ききる前に次の噴霧 → 水が積み上がる（9/26）",
      "- 熱流束だけに合わせると、同じくらい合う係数の組が複数ありうる",
      "- 決めるには服の含水量などの測定が要る",
      "- ==直感==：栓を少し開けた湯船に、間をあけて注ぐ。注ぐ間隔が短いと水位が上がっていく",
    ], COL.grey, { size: 8.6, after: 2 });
    band(slide, "ポイント", [
      t`水分モデルは「たまる量（水 $m$）」と「流れ（付く・乾く）」の家計簿`,
      "熱だけの式では表せない、噴霧をくり返したときの水の持ち越しを表せる",
    ]);
  }

  // =====================================================================
  // 10頁：係数の決め方
  // =====================================================================
  function fitting() {
    const { slide, rec } = newSlide({
      title: "係数の決め方：ずれの二乗の合計が最小になる「谷の底」を探す",
      lead: t`図の⑩の解析の式。$\hat h$ は谷の底、$R^2$ は「ばらつきのうち式で説明できた割合」`,
      source: SRC + "。3点の例は説明用。1日抜きの結果は卒論v.2第6章（前側）",
    }, "ミスト実験", "ミスト実験：拡大して読む");
    zoomHead(slide, null, t`測った点から $h$ をどう決め、当てはまりをどう測るのか？（どの層でもない「解析の式」）`);
    const L = { x: X0, y: Y0, w: 5.55, h: 3.3 };
    const inL = card2(slide, L, "3点の例：直線を動かすと、ずれの合計が変わる", null, COL.grey, { n: 10 });
    {
      const p1 = plot(slide, { x: inL.x + 0.45, y: inL.y + 0.32, w: 2.05, h: 1.85 }, [0, 7], [0, 95], { xt: [0, 2, 4, 6], yt: [0, 20, 40, 60, 80], xl: t`温度差 $u$［K］`, yl: t`熱流束 $q$` });
      seg(slide, p1.X(0), p1.Y(0), p1.X(7), p1.Y(92.5), theme.primary, 1.75);
      for (const [u, q] of [[2, 30], [4, 50], [6, 80]]) { seg(slide, p1.X(u), p1.Y(q), p1.X(u), p1.Y(13.214 * u), AMBER, 2.5); dot(slide, p1.X(u), p1.Y(q), theme.ink, 0.075); }
      txt(slide, p1.X(0.3), p1.Y(88), 1.3, 0.18, t`$\hat q=13.2\,u$`, { size: 8, color: theme.primary, bold: true });
      txt(slide, p1.X(2.2), p1.Y(18), 1.0, 0.18, "縦線＝ずれ", { size: 7.5, color: AMBER, bold: true });
      const p2 = plot(slide, { x: inL.x + 3.15, y: inL.y + 0.32, w: 2.05, h: 1.85 }, [10, 16], [0, 650], { xt: [10, 12, 14, 16], yt: [0, 200, 400, 600], xl: t`傾き $h$`, yl: t`ずれの二乗の合計 $J$` });
      poly(slide, p2.curve((h) => 56 * h * h - 1480 * h + 9800, 10, 16, 48), theme.primary, 2);
      dot(slide, p2.X(13.214), p2.Y(21.4), RED, 0.11);
      seg(slide, p2.X(12.2), p2.Y(21.4), p2.X(14.2), p2.Y(21.4), RED, 1.25, { dash: "dash" });
      txt(slide, p2.X(13.2) - 0.5, p2.Y(330), 1.0, 0.32, ["谷の底 13.2", "（傾き0）"], { size: 7.8, color: RED, bold: true, align: "center", after: 0 });
    }
    para(slide, { x: inL.x, y: inL.y + 2.66, w: inL.w, h: 0.24 }, ["左の直線の傾きを変えると、右の谷の上を動く。一番低い所が答え"], { size: 8.4, color: theme.muted, after: 0 });
    const rx = X0 + 5.7, rw = W - 5.7;
    card2(slide, { x: rx, y: Y0, w: rw, h: 1.95 }, "谷の底では傾き（微分）が0", [
      t`$$J(h)=\sum_i\left(q_i-h\,u_i\right)^2,\qquad\frac{dJ}{dh}=-2\sum_iu_i\left(q_i-h\,u_i\right)=0$$`,
      t`$$\hat h=\frac{\sum u_iq_i}{\sum u_i^2}=\frac{740}{56}\approx13.2$$`,
      "- 底の左では傾きが負、右では正。だから傾き0の所が一番低い",
      t`- 計算例：$\sum u_iq_i$＝2×30＋4×50＋6×80＝740、$\sum u_i^2$＝4＋16＋36＝56`,
      "- ==直感==：谷底に置いたボールは、どちらへも転がらない（傾き0）",
    ], COL.grey, { size: 8.8, after: 2 });
    const inR2 = card2(slide, { x: rx, y: Y0 + 2.07, w: rw, h: 1.23 }, t`$R^2$：ばらつきのうち説明できた割合`, null, COL.grey);
    {
      const bx = inR2.x + 0.05, bw = inR2.w - 0.1, y = inR2.y + 0.04;
      rect(slide, bx, y, bw * (1 - 0.017), 0.26, "CFE9E2", null);
      rect(slide, bx + bw * (1 - 0.017), y, bw * 0.017, 0.26, AMBER, null);
      txt(slide, bx, y, bw * 0.9, 0.26, "もとのばらつき 1,266.7 のうち、式で説明できた分（98.3％）", { size: 7.8, align: "center" });
      para(slide, { x: inR2.x, y: y + 0.32, w: inR2.w, h: 0.5 }, [t`残ったずれ 21.4 → $R^2=1-\frac{21.4}{1266.7}=0.983$。**負なら平均値を答えるより悪い**`], { size: 8.5, after: 0 });
    }
    const by = Y0 + 3.42, bh = 6.98 - by;
    card2(slide, { x: X0, y: by, w: 5.55, h: bh }, "係数が複数なら行列の式（同じ谷の底を探す）", [
      t`$$\hat\beta=(X^\top X)^{-1}X^\top y$$`,
      t`- 4頁の当てはめ $q=a+\frac{T_{in}-T_s}{R_{in}}+C\left(-\frac{dT_s}{dt}\right)$ では、係数 $a$・$1/R_{in}$・$C$ を一度に決める`,
      t`- 条件は「残差と各説明変数の積の和が0」。説明変数が $u$ だけなら上の $\hat h$ と同じ`,
      "- ==直感==：係数ごとの坂の傾きを、全部0にする（何次元でも谷の底）",
    ], COL.grey, { size: 8.6, after: 2 });
    const inT = card2(slide, { x: rx, y: by, w: rw, h: bh }, "1日抜きの検証：式づくりに使っていない日を予測（前側）", null, COL.grey);
    C.table(ctx, slide, rec, { x: inT.x, y: inT.y, w: inT.w, h: inT.h }, {
      headers: ["予測のしかた", "RMSE［W/m²］", t`$R^2$`],
      widths: [2.6, 1.25, 0.95], align: ["left", "right", "right"],
      rows: [[t`湿球温度の式 $h(T_s-T_{wb})$`, "46.5", "0.39"], ["位置ごとの平均値（参考）", "65.9", "−0.22"], [t`気温の式 $h(T_s-T_a)$`, "130.1", "−3.77"]],
    }, { range: [8.6, 8] });
    band(slide, "ポイント", [
      t`前側では、湿球温度の式だけが「平均値を答える」より良かった（$R^2$ 0.39）`,
      t`気温の式は $R^2=-3.77$：平均値を答えるよりずっと悪い。熱を押し出すのは気温との差ではない`,
    ]);
  }

  // =====================================================================
  // 12頁：人と装置の違い
  // =====================================================================
  function humanVsDevice() {
    const { slide, rec } = newSlide({
      title: "人と装置の違い：熱源は「発熱」、内側の抵抗は血流で変わる",
      lead: "人体の図の①②⑥。装置は温度が一定の熱源、人は発熱がほぼ一定で体温が動く（人での測定はしていない）",
      source: "出典：式は基礎ノート。人体の値：Gagge らの二層モデル（K＝5.28 W/(m²K)、皮膚血流の基準6.3 L/(m²h)）、ASHRAE Handbook。試算は説明用",
    }, "人体への当てはめ", "人体への当てはめ：拡大して読む");
    zoomHead(slide, [0, 1, 2], "人に当てはめると、装置と何が違うのか？", MAP_H);
    const L = { x: X0, y: Y0, w: 5.75, h: 6.98 - Y0 };
    const inL = card2(slide, L, "熱の回路で比べる", null, COL.grey);
    function chain(y, human) {
      const xs = { src: inL.x + 0.35, n1: inL.x + 1.05, r1: inL.x + 1.75, n2: inL.x + 2.45, r2: inL.x + 3.1, n3: inL.x + 3.75, r3: inL.x + 4.4, n4: inL.x + 5.15 };
      seg(slide, xs.src, y, xs.n4, y, theme.ink, 1.25);
      if (human) {
        oval(slide, xs.src - 0.17, y - 0.17, 0.34, "FFFFFF", { line: RED });
        seg(slide, xs.src - 0.09, y, xs.src + 0.1, y, RED, 1.5, { arrow: true });
        txt(slide, xs.src - 0.4, y - 0.45, 0.8, 0.22, t`発熱 $M$`, { size: 8, color: RED, bold: true, align: "center" });
      } else {
        seg(slide, xs.src - 0.04, y - 0.18, xs.src - 0.04, y + 0.18, "7A3F0C", 1.25);
        seg(slide, xs.src + 0.05, y - 0.1, xs.src + 0.05, y + 0.1, "7A3F0C", 2.5);
        rect(slide, xs.src - 0.03, y - 0.01, 0.07, 0.02, "FFFFFF", null);
        txt(slide, xs.src - 0.45, y - 0.45, 0.9, 0.22, t`温度一定 $T_{in}$`, { size: 8, color: "7A3F0C", bold: true, align: "center" });
      }
      resistor(slide, xs.r1, y, { variable: human });
      resistor(slide, xs.r2, y); resistor(slide, xs.r3, y);
      capacitor(slide, xs.n1, y);
      for (const k of ["n1", "n2", "n3", "n4"]) node(slide, xs[k], y);
      label(slide, xs.r1, y - 0.3, human ? t`$R_t$（可変）` : t`$R_{in}$（一定）`, { w: 1.0 });
      label(slide, xs.r2, y - 0.3, t`$R_{cl}$`); label(slide, xs.r3, y - 0.3, t`$1/h_{wet}$`);
      label(slide, xs.n1 + 0.28, y + 0.05, human ? t`$T_{cr}$` : t`$T_s$`, { w: 0.4 });
      label(slide, xs.n1 - 0.3, y + 0.1, human ? t`$C_b$（大）` : t`$C$（小）`, { w: 0.6, size: 8 });
      label(slide, xs.n2 + 0.05, y + 0.05, human ? t`$T_{sk}$` : t`$T_w$`, { w: 0.4 });
      if (!human) { /* 装置は T_s の後が服 */ }
      label(slide, xs.n4, y + 0.05, t`$T_{wb}$`, { w: 0.45 });
      if (human) {
        const by = y + 0.42;
        seg(slide, xs.n2, y, xs.n2, by, BLUE, 1, { dash: "dash" });
        seg(slide, xs.n2, by, xs.n3 + 0.4, by, BLUE, 1, { dash: "dash", arrow: true });
        txt(slide, xs.n3 + 0.45, by - 0.1, 0.9, 0.2, "汗の蒸気", { size: 7.5, color: BLUE });
      }
    }
    txt(slide, inL.x, inL.y + 0.05, 2.5, 0.22, "**装置**（温水の容器）", { size: 9, color: theme.primaryDark });
    chain(inL.y + 0.85, false);
    para(slide, { x: inL.x, y: inL.y + 1.32, w: inL.w, h: 0.42 }, [t`温度を一定に保つ熱源 → 外の条件で**測れる放熱 $q$ が変わる**。$T_s$ の器は小さい`], { size: 8.5, after: 0 });
    seg(slide, inL.x, inL.y + 1.82, inL.x + inL.w, inL.y + 1.82, theme.rule, 0.75);
    txt(slide, inL.x, inL.y + 1.9, 2.5, 0.22, "**人**", { size: 9, color: RED });
    chain(inL.y + 2.75, true);
    para(slide, { x: inL.x, y: inL.y + 3.42, w: inL.w, h: 0.45 }, [t`発熱がほぼ一定の熱源 → 出口が狭いと**たまる熱（体温）が上がる**。内側の抵抗は血流で変わる`], { size: 8.5, after: 0 });
    rect(slide, inL.x, inL.y + 3.95, inL.w, inL.h - 3.97, "F2F6FB", null, { round: true });
    para(slide, { x: inL.x + 0.1, y: inL.y + 4.0, w: inL.w - 0.2, h: inL.h - 4.05 }, [
      "**たとえ：湯船**　装置は「水位を一定に保ちながら、出ていく湯の量を測る湯船」。人は「一定量の湯を注ぎ続ける湯船」で、出口が詰まると水位（体温）が上がる",
    ], { size: 8.5, after: 0 });

    const rx = X0 + 5.9, rw = W - 5.9;
    const inA = card2(slide, { x: rx, y: Y0, w: rw, h: 2.08 }, t`皮膚血流は可変の抵抗 $R_t$`, null, COL.tissue, { n: 2 });
    para(slide, { x: inA.x, y: inA.y, w: inA.w, h: 0.42 }, [t`$$R_t=\frac{1}{K+c_{bl}\,\dot m_{bl}}$$`], { size: 9, after: 0 });
    C.table(ctx, slide, rec, { x: inA.x, y: inA.y + 0.46, w: inA.w, h: inA.h - 0.48 }, {
      headers: ["皮膚血流", t`$R_t$［m²K/W］`],
      widths: [3.0, 1.85], align: ["left", "right"],
      rows: [["ほぼ0", "0.19"], ["基準 6.3 L/(m²h)", "0.08"], ["基準の10倍", "0.013"]],
    }, { range: [8.4, 8] });
    card2(slide, { x: rx, y: Y0 + 2.2, w: rw, h: 1.5 }, "器の大きさが桁違い（時間の尺度が違う）", [
      t`- $C_b\approx1.4\times10^5$ J/(m²K)：装置の $C$ の30〜70倍`,
      t`- $S$＝100 W/m² が1時間続くと、平均体温は約 2.6 K 上がる`,
      "- 装置は65〜110秒で落ち着くが、人は数十分〜数時間",
      "- ==直感==：装置はコップの湯、人は湯船の湯。同じ熱の出入りでも温度はゆっくり動く",
    ], COL.core, { size: 8.6, after: 2, n: 1 });
    card2(slide, { x: rx, y: Y0 + 3.82, w: rw, h: 6.98 - Y0 - 3.82 }, "体温調節：血管と発汗", [
      t`- 深部が温まる → 皮膚血流が増え $R_t$ が下がる（熱を外へ運ぶ）`,
      t`- ミストで皮膚が冷える → 血流が減り $R_t$ が上がる（熱を深部に保つ）`,
      "- 発汗も、深部温と皮膚温の上がり分で増える",
      t`- 服より外側（$R_{cl}$・濡れた面・空気）は装置と共通。違うのは内側`,
    ], COL.tissue, { size: 8.6, after: 2, n: 6 });
    band(slide, "注意", [
      t`ミストで皮膚が冷えると、血流が減って $R_t$ が上がり、熱の引き出しの一部が打ち消される`,
      "（式からの推論。人では未検証）",
    ]);
  }

  // =====================================================================
  // 13頁：人の熱収支
  // =====================================================================
  function humanBalance() {
    const { slide } = newSlide({
      title: "人の熱収支：濡れた服は、汗の仕事を肩代わりできる",
      lead: t`人体の図の③④⑦。必要な蒸発 $E_{req}$ が汗の上限を超えると、蓄熱 $S$ が増えて体温が上がる`,
      source: "出典：式は基礎ノート、ISO 7933。M−W＝160 W/m²・呼吸10 W/m² は説明用の仮定。試算（約17・約130）は人体の図と同じ条件",
    }, "人体への当てはめ", "人体への当てはめ：拡大して読む");
    zoomHead(slide, [2, 3, 4], "ミストで濡れた服は、人の暑さをどれだけ肩代わりできるのか？", MAP_H);
    const L = { x: X0, y: Y0, w: 6.1, h: 3.05 };
    const inL = card2(slide, L, "熱の出口の内訳（説明用：作業の発熱 M−W＝160 W/m²）", null, COL.core, { n: 7 });
    para(slide, { x: inL.x, y: inL.y, w: inL.w, h: 0.42 }, [t`$$M-W=q_{cl}+E_{sk}+(C_{res}+E_{res})+S$$`], { size: 10, after: 0 });
    {
      const bx = inL.x + 1.45, bw = inL.w - 1.55, sc = bw / 160, bh = 0.42;
      const rows2 = [["乾いた服・気温33 ℃", [[10, "呼吸", "E4E8E6"], [17, "服", "B9D4EA"], [133, "汗で出す必要 133", "F2C6A8"]]], ["ミストで濡れた服", [[10, "呼吸", "E4E8E6"], [130, "服を通る熱 130", "B9D4EA"], [20, "汗 20", "F2C6A8"]]]];
      rows2.forEach(([name, parts], i) => {
        const y = inL.y + 0.55 + i * 0.62;
        txt(slide, inL.x, y, 1.4, bh, name, { size: 8.3, bold: true, align: "right" });
        let x = bx;
        for (const [v, s, c] of parts) { rect(slide, x, y, v * sc, bh, c, "FFFFFF", { lw: 0.75 }); txt(slide, x, y, v * sc, bh, v >= 17 ? s : "", { size: 7.8, align: "center" }); x += v * sc; }
      });
      txt(slide, bx + 10 * sc - 0.15, inL.y + 0.55 + bh, 0.6, 0.18, "呼吸10", { size: 7, color: theme.muted });
      txt(slide, bx + 27 * sc - 0.15, inL.y + 0.55 - 0.18, 1.2, 0.18, "服を通る熱 17", { size: 7, color: theme.muted });
    }
    para(slide, { x: inL.x, y: inL.y + 1.9, w: inL.w, h: inL.h - 1.92 }, [
      t`- 必要な蒸発 $E_{req}=M-W-q_{cl}-(C_{res}+E_{res})$。ぬれ率 $w_{req}=E_{req}/E_{max}$ が1を超えると汗が追いつかず、蓄熱 $S>0$（体温が上がる）`,
      t`- 濡れた服は、汗で出す必要がある熱を **133 → 20 W/m²** に減らす（ファン側が十分に濡れた場合）`,
    ], { size: 8.6, after: 2 });
    const B = { x: X0, y: Y0 + 3.17, w: 6.1, h: 6.98 - Y0 - 3.17 };
    card2(slide, B, "服を通る熱の2つの場合", [
      t`- 乾いた服：$q_{cl}=\dfrac{T_{sk}-T_o}{R_{cl}+1/(h_c+h_r)}$（$T_o$ 作用温度）→ 皮膚35 ℃・気温33 ℃で約 17 W/m²`,
      t`- 濡れた服：$q_{cl}=h\,(T_{sk}-T_{wb})$ → $T_{sk}$＝35 ℃、$T_{wb}$＝25 ℃、$h$＝13 で約 130 W/m²`,
      "- 差を生むのは「気温との差 2 K」と「湿球温度との差 10 K」の違い（7頁）",
      "- ==直感==：乾いた服は「暑い空気との温度差」しか使えない。濡れた服は「湿球温度との差」を使えるので、押す力が5倍になり、通る熱は約8倍",
    ], COL.film, { size: 8.6, after: 2, n: 4 });
    const rx = X0 + 6.25, rw = W - 6.25;
    card2(slide, { x: rx, y: Y0, w: rw, h: 1.72 }, "蒸発の熱はどこから来るか", [
      t`$$LE=q+h_c\,(T_a-T_w)$$`,
      t`- 例：147 W/m² のうち **体から85、空気から62**（気温32 ℃・湿度50％、内側30 ℃）`,
      "- 空気からの熱も、蒸発に使われて外へ出ていく",
      t`- ==直感==：水は体と空気の両方から熱をもらう。体が得するのは $q$ の分だけ`,
    ], COL.film, { size: 8.6, after: 2 });
    card2(slide, { x: rx, y: Y0 + 1.84, w: rw, h: 1.72 }, "汗とミストの違い", [
      t`$$E_{sk}=w_{sk}\frac{p_{sat}(T_{sk})-p_a}{R_{e,cl}+1/(LR\,h_c)}$$`,
      "- 流れ落ちた汗は冷やさない",
      "- 服の外面が濡れると、汗は蒸発しにくくなる（式からの推論）",
      "- ==直感==：汗は皮膚の上、ミストは服の外で蒸発する。ミストは服ごしに体を冷やす",
      t`- 分母の $R_{e,cl}$：服が水蒸気を通しにくいほど、汗は乾きにくい`,
    ], COL.skin, { size: 8.6, after: 2, n: 3 });
    card2(slide, { x: rx, y: Y0 + 3.68, w: rw, h: 6.98 - Y0 - 3.68 }, "暑さ指数 WBGT", [
      t`$$\mathrm{WBGT}=0.7\,T_{nwb}+0.2\,T_g+0.1\,T_a$$`,
      t`- 7割が自然湿球温度 $T_{nwb}$：暑さも湿球温度が中心`,
      "- 「暑熱な場所」：WBGT 28以上か気温31 ℃以上",
      "- ミストで気温が下がっても湿球温度は変わらない（6頁）ので、WBGT はほとんど下がらない",
    ], COL.air, { size: 8.6, after: 2, n: 5 });
    band(slide, "見通し", [
      "ファン側が十分に濡れれば、中程度の作業の発熱の大部分を服から引き出せる見込み",
      "ただし背中側は濡れにくく（装置では前側が後側の約5倍）、血流の打ち消しもある（人では未検証）",
    ]);
  }

  return { overview, conductance, nodeBalance, timeConstant, exchange, wetSurface, series, waterModel, fitting, humanVsDevice, humanBalance };
};
