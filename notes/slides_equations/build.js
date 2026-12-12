#!/usr/bin/env node
// ミスト実験の模式図と数式の対応（2枚）を作る。
// 模式図は図形で描き、数式は TeX で書いて PowerPoint の数式（OMML）に変換する。
// 使い方: node build.js 出力.pptx   （キットは ~/claude_pptx_making の部品を使う）

const path = require("path");
const KIT = process.env.KIT || path.join(process.env.HOME, "claude_pptx_making");
const { createDeck, contentSlide } = require(KIT + "/src/deck");
const { buildRuns, toParagraphs } = require(KIT + "/src/markup");
const { applyThemeXml } = require(KIT + "/src/theme-xml");
const C = require(KIT + "/src/components");
const t = String.raw;

const OUT = process.argv[2] || "mist_equations.pptx";
const ctx = createDeck({ title: "ミスト実験と人体：模式図と数式の対応", theme: "forest", size: "a4", density: "dense" });
const { pres, theme, fonts } = ctx;
const S = pres.shapes;
const X0 = 0.45, W = 10.79;

// ---------- 描画の部品 ----------
function rect(slide, x, y, w, h, fill, line, o = {}) {
  slide.addShape(o.round ? S.ROUNDED_RECTANGLE : S.RECTANGLE, {
    x, y, w, h, rectRadius: o.round ? 0.05 : undefined,
    fill: fill ? { color: fill, transparency: o.transp || 0 } : { type: "none" },
    line: line ? { color: line, width: o.lw || 0.75, dashType: o.dash } : { type: "none" },
    objectName: ctx.nm("shape"),
  });
}
function oval(slide, x, y, d, fill, o = {}) {
  slide.addShape(S.OVAL, { x, y, w: d, h: d, fill: { color: fill, transparency: o.transp || 0 }, line: o.line ? { color: o.line, width: 0.75 } : { type: "none" }, objectName: ctx.nm("dot") });
}
function seg(slide, x1, y1, x2, y2, color, width = 1, o = {}) {
  slide.addShape(S.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1,
    line: { color, width, dashType: o.dash, endArrowType: o.arrow ? "triangle" : undefined },
    objectName: ctx.nm("line"),
  });
}
const { measure } = require(KIT + "/src/textfit");
const OVER = [];
function para(slide, box, lines, o = {}) {
  const paras = toParagraphs(lines);
  const m = measure(paras, box.w, o.size || 8.5, o.after ?? 1.5);
  if (m.height > box.h + 0.03) OVER.push(`${ctx.slideNo}頁: 高さ ${m.height.toFixed(2)} > 枠 ${box.h.toFixed(2)}：${String(lines[0]).slice(0, 40)}`);
  for (const o2 of m.orphans) OVER.push(`${ctx.slideNo}頁: 最終行が1〜2文字：${o2.slice(0, 40)}`);
  const runs = buildRuns(paras, ctx, { fontSize: o.size || 8.5, color: o.color || theme.ink, bold: o.bold, align: o.align, paraAfter: o.after ?? 1.5 });
  slide.addText(runs, { x: box.x, y: box.y, w: box.w, h: box.h, margin: 0, valign: o.valign || "top", align: o.align || "left", isTextBox: true, fit: "none", objectName: ctx.nm("text") });
}
function badge(slide, x, y, n, d = 0.17) {
  if (n >= 10) { x -= 0.015; y -= 0.015; d += 0.03; }
  slide.addText(String(n), { shape: S.OVAL, x, y, w: d, h: d, fill: { color: theme.primaryDark }, line: { type: "none" }, fontFace: fonts.jp, fontSize: n >= 10 ? 6.3 : 7.5, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, objectName: ctx.nm("badge") });
}
const HEAD_H = 0.25;
function cardFrame(slide, box, n, title, head) {
  rect(slide, box.x, box.y, box.w, box.h, "FFFFFF", theme.rule, { round: true });
  rect(slide, box.x, box.y, box.w, HEAD_H, head, null, { round: true });
  rect(slide, box.x, box.y + HEAD_H / 2, box.w, HEAD_H / 2, head, null);
  const tx = n ? 0.27 : 0.08;
  if (n) badge(slide, box.x + 0.06, box.y + (HEAD_H - 0.17) / 2, n);
  para(slide, { x: box.x + tx, y: box.y, w: box.w - tx - 0.04, h: HEAD_H }, [title], { size: 8.8, bold: true, color: theme.primaryDark, valign: "middle" });
  return { x: box.x + 0.08, y: box.y + HEAD_H + 0.05, w: box.w - 0.15, h: box.h - HEAD_H - 0.08 };
}
function card(slide, box, n, title, body, head, o = {}) {
  const inner = cardFrame(slide, box, n, title, head);
  para(slide, inner, body, { size: o.size || 8.3, after: o.after ?? 2.5 });
}
// 横に並べる：widths の合計と隙間で W を埋める
function row(widths, y, h) {
  const gap = (W - widths.reduce((a, b) => a + b, 0)) / (widths.length - 1);
  let x = X0;
  return widths.map((w) => { const b = { x, y, w, h }; x += w + gap; return b; });
}

// 電気回路の記号
function resistor(slide, cx, cy, o = {}) {
  const w = o.w || 0.36, h = o.h || 0.12;
  rect(slide, cx - w / 2, cy - h / 2, w, h, "FFFFFF", o.color || theme.ink, { lw: 1, dash: o.dash });
  if (o.text) para(slide, { x: cx - w / 2, y: cy - h / 2, w, h }, [o.text], { size: 7.5, align: "center", valign: "middle", color: o.color || theme.ink });
  if (o.variable) seg(slide, cx - w / 2 - 0.04, cy + h / 2 + 0.05, cx + w / 2 + 0.05, cy - h / 2 - 0.07, theme.negative, 1, { arrow: true });
}
function node(slide, cx, cy) { oval(slide, cx - 0.035, cy - 0.035, 0.07, theme.ink); }
function capacitor(slide, cx, cy) {
  // cy は配線の高さ。下へコンデンサーと接地
  seg(slide, cx, cy, cx, cy + 0.09, theme.ink, 1);
  seg(slide, cx - 0.09, cy + 0.09, cx + 0.09, cy + 0.09, theme.ink, 1.5);
  seg(slide, cx - 0.09, cy + 0.13, cx + 0.09, cy + 0.13, theme.ink, 1.5);
  seg(slide, cx, cy + 0.13, cx, cy + 0.2, theme.ink, 1);
  seg(slide, cx - 0.07, cy + 0.2, cx + 0.07, cy + 0.2, theme.ink, 1);
  seg(slide, cx - 0.045, cy + 0.225, cx + 0.045, cy + 0.225, theme.ink, 1);
  seg(slide, cx - 0.02, cy + 0.25, cx + 0.02, cy + 0.25, theme.ink, 1);
}
function droplets(slide, x0, x1, y0, y1, n, seed = 7) {
  let s = seed;
  const rnd = () => ((s = (s * 9301 + 49297) % 233280) / 233280);
  for (let i = 0; i < n; i++) {
    const d = 0.035 + rnd() * 0.035;
    oval(slide, x0 + rnd() * (x1 - x0 - d), y0 + rnd() * (y1 - y0 - d), d, "6B8FB3", { transp: 35 });
  }
}

// 層の帯（模式図）。layers: {name, w, fill, border, badges, map, syms, cols}
function strip(slide, y, h, layers) {
  const yL = y + 0.25, hL = h - 0.25;
  let x = X0;
  for (const L of layers) { L.x = x; L.cx = x + L.w / 2; x += L.w; }
  for (const L of layers) rect(slide, L.x, yL, L.w, hL, L.fill, null);
  for (const L of layers) if (L.border) rect(slide, L.x, yL, L.w, hL, null, L.border, { lw: 1.5 });
  layers.forEach((L, i) => { if (i) seg(slide, L.x, yL, L.x, yL + hL, "FFFFFF", 1.25); });
  for (const L of layers) {
    let yy = yL + 0.04;
    para(slide, { x: L.x + 0.05, y: yy, w: L.w - 0.07, h: 0.2 }, [L.name], { size: 8.5, bold: true, color: L.ink || theme.primaryDark });
    yy += 0.21;
    let bx = L.x + 0.05;
    for (const n of L.badges || []) { badge(slide, bx, yy + 0.01, n); bx += 0.19; }
    if (L.map) para(slide, { x: bx + 0.01, y: yy, w: L.x + L.w - bx - 0.03, h: 0.19 }, [L.map], { size: 7.5, color: theme.muted, valign: "middle" });
    yy += 0.22;
    const cols = L.cols || 1, per = Math.ceil(L.syms.length / cols), cw = (L.w - 0.08) / cols;
    for (let c = 0; c < cols; c++) {
      para(slide, { x: L.x + 0.05 + c * cw, y: yy, w: cw - 0.02, h: 0.8 }, L.syms.slice(c * per, (c + 1) * per), { size: 8, after: 0.8 });
    }
  }
  return { yL, hL, wireY: yL + hL - 0.32 };
}
function label(slide, cx, y, text, o = {}) {
  const w = o.w || 0.7;
  para(slide, { x: cx - w / 2, y, w, h: 0.2 }, [text], { size: o.size || 8.5, bold: o.bold !== false, align: "center", color: o.color || theme.ink });
}
// 結論帯
function messageBand(slide, box, chip, lines, o = {}) {
  rect(slide, box.x, box.y, box.w, box.h, theme.accentTint, null, { round: true });
  const cw = o.chipW || 1.05;
  slide.addText(chip, { x: box.x + 0.1, y: box.y + (box.h - 0.42) / 2, w: cw, h: 0.42, fontFace: fonts.jp, fontSize: 9, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, fill: { color: theme.primary }, objectName: ctx.nm("chip") });
  para(slide, { x: box.x + cw + 0.22, y: box.y + 0.03, w: box.w - cw - 0.32, h: box.h - 0.06 }, lines, { size: o.size || 9, after: 1, valign: "middle" });
}

// 層の色
const COL = {
  water: "F6DCCB", wall: "DDE1DB", sensor: "CFE9E2", cloth: "DBE7F3", film: "B5DAF0",
  bl: "E6F0F6", mist: "EFF5FA", air: "F6F5EE", core: "F3CDBD", tissue: "F6DFD6", skin: "F8E9D8", grey: "E4E8E6",
};
const DY = { a: 1.32, ah: 1.7, s: 3.08, sh: 1.92, c: 5.06, ch: 1.98, d: 7.1, dh: 0.65 };

// =====================================================================
// 1枚目：ミスト実験の断面と数式
// =====================================================================
function slide1() {
  const { slide } = contentSlide(ctx, {
    chapter: "ミスト実験：模式図と数式の対応",
    title: t`層ごとの式を直列につないで得る研究の式 $q=h\,(T_s-T_{wb})$`,
    lead: "温水から外気まで、熱が通る層とそこで成り立つ式・記号。①〜⑩は図の場所と枠の対応、緑の記号は測った量（層の厚さは誇張）",
    source: "出典：ミスト服研究_基礎ノート（わかりやすい版／式と物理の詳しい解説）。値は卒論v.2の解析（7日・33回、前側＝ファン側）",
  }, "ミスト実験");

  // 上段の式
  const top = row([2.0, 1.72, 2.72, 1.95, 2.15], DY.a, DY.ah);
  card(slide, top[0], 1, "容器側の熱収支", [
    t`$$C\frac{dT_s}{dt}=\frac{T_{in}-T_s}{R_{in}}-q$$`,
    t`- たまる熱の増え方＝入る−出る`,
    t`- $R_{in}$ 0.02〜0.05 m²K/W、$C$ 1,900〜4,500 J/(m²K)、$\tau=R_{in}C$＝65〜110 s`,
    t`- 経験式 $\Delta q\approx\frac{\theta}{R_{in}}+C\frac{d\theta}{dt}$ はこの式の差の形：装置の性質`,
  ], COL.wall);
  card(slide, top[1], 3, "服の中の伝導", [
    t`- フーリエの法則 $q=-k\frac{dT}{dx}$`,
    t`$$q=\frac{T_s-T_w}{R_{cl}},\quad R_{cl}=\frac{L_{layer}}{k}$$`,
    t`- $R_{cl}$ 0.04〜0.07 m²K/W（静止空気の1〜2 mm分）`,
    t`- 温度は主に服の中で落ちる`,
  ], COL.cloth);
  card(slide, top[2], 4, "濡れた外面の熱収支（すべての出発点）", [
    t`$$q=h_c(T_w-T_a)+\frac{h_cL}{c_p}\left[x_s(T_w)-x_a\right]$$`,
    t`- 第1項＝対流、第2項＝蒸発（湿り気の差が押し出す）`,
    t`- 湿球温度の式（$q=0$）を引くと $T_a$・$x_a$ が消え、飽和曲線を直線とみなすと`,
    t`$$q\approx h_{wet}(T_w-T_{wb}),\quad h_{wet}=h_c\left(1+\frac{\Delta}{\gamma}\right)$$`,
    t`- $\Delta/\gamma$＝1.7〜3.2：蒸発は対流の2〜3倍`,
  ], COL.film, { after: 1.5 });
  card(slide, top[3], 8, "ミストの層：湿球温度は一定", [
    t`$$c_p\,\Delta T_a+L\,\Delta x=0$$`,
    t`- 水滴の蒸発熱を空気自身が出す（エンタルピー一定）`,
    t`- $c_pT_a+Lx_a=c_pT_{wb}+Lx_s(T_{wb})$ なので $T_{wb}$ は変わらない`,
    t`- 実測：気温が6 K以上下がっても湿球温度の差は平均+0.3 K`,
  ], COL.mist);
  card(slide, top[4], 9, "外気の湿り気と湿球温度", [
    t`- $p_{sat}=0.61094\exp\left(\frac{17.625T}{T+243.04}\right)$`,
    t`- $p_v=\varphi\,p_{sat}(T_a)$、$x_a=0.622\frac{p_v}{p-p_v}$`,
    t`$$c_p(T_a-T_{wb})=L\left[x_s(T_{wb})-x_a\right]$$`,
    t`- 湿球温度の定義（実際の計算はStullの近似式）`,
    t`- $\Delta=\frac{dp_{sat}}{dT}$、$\gamma=\frac{c_p\,p}{0.622L}\approx0.067$ kPa/K`,
  ], COL.air);

  // 模式図
  const layers = [
    { name: "温水", w: 0.85, fill: COL.water, ink: "7A3F0C", syms: [t`[[$T_{in}$]]`, "容器側の温度", "約35〜36 ℃", "体の代わり"] },
    { name: "容器壁・シリコン布", w: 1.15, fill: COL.wall, badges: [1], syms: [t`$R_{in}$ 熱抵抗`, t`$C$ 熱容量`, t`$\tau$ 時定数`, t`$q_{in}$ 流れ込む熱`] },
    { name: "センサー面", w: 0.9, fill: COL.sensor, border: theme.primary, badges: [2], syms: [t`[[$T_s$]] 面温度`, t`[[$q$]] 熱流束`, t`$T_{s0}$・$q_0$ 噴霧前`, t`$\theta$ 下がり幅`] },
    { name: "作業服＋空気層", w: 1.2, fill: COL.cloth, badges: [3], syms: [t`$R_{cl}$ 服の熱抵抗`, t`$k$ 熱伝導率`, t`$L_{layer}$ 厚さ`] },
    { name: "濡れた外面", w: 1.0, fill: COL.film, badges: [4, 5, 6], syms: [t`$T_w$ 外面温度`, t`$m$ 水の量`, t`$w$ 濡れた割合`, t`$E$ 蒸発の速さ`] },
    { name: "境界層", w: 1.05, fill: COL.bl, badges: [7], syms: [t`$h_c$ 対流熱伝達率`, t`$h_m$ 物質伝達率`, t`$\delta$ 境界層の厚さ`, t`$h_r$ 放射熱伝達率`] },
    { name: "ミストの層（ファンの風＋水滴）", w: 2.5, fill: COL.mist, badges: [8], syms: [t`$T_a\downarrow$・$x\uparrow$ 蒸発で冷えて湿る`, t`$H$ エンタルピー：一定`, t`$T_{wb}$ 湿球温度：一定`, t`$s(t)$ 噴霧のスイッチ`] },
    { name: "外気", w: 2.14, fill: COL.air, badges: [9], cols: 2, syms: [t`[[$T_a$]] 気温`, t`[[$\varphi$]] 相対湿度`, t`$p_v$ 水蒸気圧`, t`$p_{sat}$ 飽和水蒸気圧`, t`$x_a$ 湿度比`, t`$T_{wb}$ 湿球温度`, t`[[$G$]] 日射`, t`[[$V$]] 風速`] },
  ];
  // 帯の上の矢印
  const yA = DY.s + 0.12;
  para(slide, { x: X0, y: DY.s, w: 2.45, h: 0.24 }, ["熱の流れ $q$（容器側→外へ、を正）"], { size: 8.5, bold: true, color: theme.primary, valign: "middle" });
  seg(slide, X0 + 2.5, yA, X0 + 4.95, yA, theme.primary, 2.25, { arrow: true });
  para(slide, { x: 9.2, y: DY.s, w: 2.04, h: 0.24 }, ["ファンの風とミスト（1.5〜2.5 m）"], { size: 8.5, bold: true, color: "295F8B", valign: "middle" });
  seg(slide, 9.15, yA, 6.65, yA, "295F8B", 2.25, { arrow: true });

  const g = strip(slide, DY.s, DY.sh, layers);
  const L = layers;
  droplets(slide, L[6].x + 1.85, L[6].x + L[6].w - 0.08, g.yL + 0.3, g.yL + 1.0, 20);
  droplets(slide, L[4].x + L[4].w - 0.22, L[4].x + L[4].w - 0.04, g.yL + 0.5, g.yL + 1.0, 4, 3);

  // 熱の回路（電気回路と同じ形）
  const wy = g.wireY;
  const xs = { tin: L[0].cx, ts: L[2].cx, tw: L[4].cx, twb: L[7].x + 0.45 };
  seg(slide, xs.tin, wy, xs.twb, wy, theme.ink, 1.25);
  resistor(slide, L[1].cx, wy);
  resistor(slide, L[3].cx, wy);
  resistor(slide, L[5].cx, wy);
  capacitor(slide, xs.ts, wy);
  for (const k of Object.keys(xs)) node(slide, xs[k], wy);
  label(slide, L[1].cx, wy - 0.27, t`$R_{in}$`);
  label(slide, L[3].cx, wy - 0.27, t`$R_{cl}$`);
  label(slide, L[5].cx, wy - 0.29, t`$1/h_{wet}$`);
  label(slide, xs.tin + 0.05, wy + 0.06, t`$T_{in}$`, { w: 0.4 });
  label(slide, xs.ts + 0.27, wy + 0.06, t`$T_s$`, { w: 0.3 });
  label(slide, xs.ts - 0.22, wy + 0.1, t`$C$`, { w: 0.2 });
  label(slide, xs.tw + 0.05, wy + 0.06, t`$T_w$`, { w: 0.4 });
  label(slide, xs.twb + 0.05, wy + 0.06, t`$T_{wb}$`, { w: 0.45 });
  para(slide, { x: L[6].x + 0.08, y: wy + 0.06, w: 2.4, h: 0.2 }, ["熱の回路：温度差＝電圧、$q$＝電流、$R$＝抵抗"], { size: 7.5, color: theme.muted });
  para(slide, { x: xs.twb + 0.32, y: wy + 0.07, w: L[7].x + L[7].w - xs.twb - 0.35, h: 0.2 }, ["（ミスト層も外気も同じ）"], { size: 7.5, color: theme.muted });

  // 下段の式
  const bot = row([2.05, 2.35, 1.95, 2.0, 2.2], DY.c, DY.ch);
  card(slide, bot[0], 2, "センサー面で測る量", [
    t`- 電圧を感度で割って $q$［W/m²］に直す（1秒ごと）`,
    t`- 増加量 $\Delta q=q-q_0$（$q_0$：噴霧前の基準）`,
    t`- $\theta=T_{s0}-T_s$：前側の中央値2.21 K、後側0.64 K`,
    t`- 噴霧中の $\Delta q$：前側約93、後側約20 W/m²（約5倍）`,
    t`- $T_s$ は服の内側（外面ではない）`,
  ], COL.sensor);
  card(slide, bot[1], 5, "水膜の水の量（水分モデル）", [
    t`$$\frac{dm}{dt}=D\,s(t)-E$$`,
    t`- 濡れた割合 $w=1-e^{-m/m_w}$`,
    t`- 蒸発 $E=w\frac{h_c}{c_p}\left[x_s(T_w)-x_a\right]$`,
    t`- 一部だけ濡れると切片が付く：`,
    t`$$q=h_c\left(1+w\frac{\Delta}{\gamma}\right)(T_w-T_{wb})$$`,
    t`$$-h_c(1-w)(T_a-T_{wb})$$`,
    t`- 9/26は水が積み上がった（推定）`,
  ], COL.film);
  card(slide, bot[2], 6, "放射と日射", [
    t`- $\varepsilon\sigma(T^4-T_r^4)\approx h_r(T-T_r)$`,
    t`- $h_r=4\varepsilon\sigma T_m^3\approx5.5$ W/(m²K)`,
    t`- 日射 $\alpha G$ を外面で吸収すると`,
    t`$$q=h(T_s-T_{wb})-\frac{h}{h_{wet}}\alpha G$$`,
    t`- 後側で $\alpha h/h_{wet}$＝0.043〜0.050：日射の約5％分だけ $q$ が減る`,
  ], COL.film);
  card(slide, bot[3], 7, "境界層：風が運ぶ熱と水蒸気", [
    t`- $h_c\approx\frac{k_{air}}{\delta}$：風が強いほど $\delta$ が薄く、$h_c$ が大きい`,
    t`- $h_m=\frac{h_c}{c_p}$（ルイスの関係、Le≈0.9）`,
    t`- 風とファン：$h_c=a_VV^{0.6}+h_f\,s(t)$`,
    t`- $1/h_c$ は表面〜空気の熱抵抗`,
  ], COL.bl);
  card(slide, bot[4], 10, "解析の式（場所を持たない式）", [
    t`- 傾き：$\hat h=\frac{\sum\omega_iu_iq_i}{\sum\omega_iu_i^2}$、$u_i=T_{s,i}-T_{wb,i}$`,
    t`- 当てはまり：$R^2=1-\frac{\mathrm{SSE}}{\mathrm{SST}}$、RMSE`,
    t`- 比べた式：$q=h_d(T_s-T_a)$`,
    t`- 1日抜き交差検証・日単位ブートストラップ・モンテカルロ5,000回`,
    t`- 定数：$L=2.45\times10^6$ J/kg、$c_p=1006$ J/(kg K)、$p=101.325$ kPa`,
  ], COL.grey);

  messageBand(slide, { x: X0, y: DY.d, w: W, h: DY.dh }, "直列に\nつなぐと", [
    t`$T_s-T_{wb}=q\left(R_{cl}+\frac{1}{h_{wet}}\right)$ より　$q=h\,(T_s-T_{wb})$、$h=\frac{1}{R_{cl}+1/h_{wet}}$　／　容器側もつなぐと $q=\frac{T_{in}-T_{wb}}{R_{in}+1/h}$（噴霧中の $T_s$ を使わない式）`,
    t`前側で $h\approx13$ W/(m²K)、日ごとに10.8〜13.6。$h$ は素材だけでなく、風・濡れ方・$\Delta/\gamma$ も含む「見かけの係数」`,
  ]);
}

// =====================================================================
// 2枚目：人体に当てはめる
// =====================================================================
function slide2() {
  ctx.pres.addSection({ title: "人体への当てはめ" });
  const { slide, rec } = contentSlide(ctx, {
    chapter: "人体への当てはめ",
    title: "人に当てはめた構造と式：皮膚血流と発汗が装置との違い",
    lead: "≒の後は装置で対応する部分。人では発熱量がほぼ決まっていて、体温・皮膚血流・発汗が動く（人での測定はしていない）",
    source: "出典：式は基礎ノート。人体の値：Gagge らの二層モデル（K＝5.28 W/(m²K)、皮膚血流の基準6.3 L/(m²h)）、ASHRAE Handbook、ISO 7933・8996。試算は説明用",
  }, "人体への当てはめ");

  const top = row([2.1, 2.1, 2.25, 2.1, 2.0], DY.a, DY.ah);
  card(slide, top[0], 1, "深部：発熱と蓄熱", [
    t`$$S=C_b\frac{dT_b}{dt},\quad C_b=\frac{m\,c_b}{A_D}$$`,
    t`- 70 kg・1.8 m²、$c_b\approx3.5$ kJ/(kg K) で $C_b\approx1.4\times10^5$ J/(m²K)＝装置の30〜70倍`,
    t`- $S=100$ W/m² が続くと平均体温は1時間に約2.6 K上がる`,
    t`- $M$：中程度の作業で130〜200 W/m²`,
  ], COL.core);
  card(slide, top[1], 2, "皮下組織と皮膚血流", [
    t`$$q_{cr\to sk}=\left(K+c_{bl}\dot m_{bl}\right)(T_{cr}-T_{sk})$$`,
    t`- $R_t=\frac{1}{K+c_{bl}\dot m_{bl}}$、$K=5.28$ W/(m²K)、$c_{bl}\approx4.19$ kJ/(kg K)`,
    t`- $R_t$：血流ほぼ0で0.19、基準6.3 L/(m²h)で0.08、その10倍で0.013 m²K/W`,
    t`- 装置の $R_{in}$（0.02〜0.05）は一定`,
  ], COL.tissue);
  card(slide, top[2], 3, "皮膚表面と汗", [
    t`$$E_{sk}=w_{sk}\frac{p_{sat}(T_{sk})-p_a}{R_{e,cl}+1/(LR\,h_c)}$$`,
    t`- $LR\approx16.5$ K/kPa（ルイスの関係の人体版）`,
    t`- $w_{sk}=1$ で最大 $E_{max}$。流れ落ちた汗は冷やさない`,
    t`- 服の外面が濡れると外面の水蒸気圧が $p_{sat}(T_w)$ に上がり、汗は蒸発しにくい（式からの推論）`,
  ], COL.skin);
  card(slide, top[3], 4, "服と水膜：装置と同じ式", [
    t`- $q=\frac{T_{sk}-T_w}{R_{cl}}$、$q=h_{wet}(T_w-T_{wb})$`,
    t`$$q=h\,(T_{sk}-T_{wb}),\quad h=\frac{1}{R_{cl}+1/h_{wet}}$$`,
    t`- 蒸発熱の出どころ：$LE=q+h_c(T_a-T_w)$`,
    t`- 例：147 W/m² のうち体から85、空気から62（気温32 ℃・湿度50％、内側30 ℃）`,
  ], COL.film);
  card(slide, top[4], 5, "空気側と暑さ指数", [
    t`- 境界層・ミストの層は装置と同じ。$h_c\propto V^{0.6}$ で、歩くと風が増える`,
    t`$$\mathrm{WBGT}=0.7T_{nwb}+0.2T_g+0.1T_a$$`,
    t`- 屋外の暑さ指数。$T_{nwb}$ 自然湿球温度、$T_g$ 黒球温度`,
    t`- 「暑熱な場所」：WBGT 28以上か気温31 ℃以上`,
  ], COL.air);

  const layers = [
    { name: "深部", w: 0.85, fill: COL.core, ink: "7A3F0C", badges: [1], map: "≒温水", syms: [t`$T_{cr}$ 深部体温`, "約37 ℃", t`$M$ 代謝の発熱`, t`$S$ 蓄熱量`] },
    { name: "皮下組織・血流", w: 1.15, fill: COL.tissue, badges: [2], map: "≒容器壁と布", syms: [t`$R_t$ 内側の熱抵抗`, t`$K$ 組織の伝導`, t`$\dot m_{bl}$ 皮膚血流`, t`$c_{bl}$ 血液の比熱`] },
    { name: "皮膚表面", w: 0.8, fill: COL.skin, border: "C8553D", badges: [3], map: "≒センサー", syms: [t`$T_{sk}$ 皮膚温`, t`$E_{sk}$ 汗の蒸発`, t`$w_{sk}$ ぬれ率`, t`$\dot m_{sw}$ 発汗量`] },
    { name: "作業服＋空気層", w: 1.2, fill: COL.cloth, badges: [4], map: "≒作業服素材", syms: [t`$R_{cl}$ 熱抵抗`, t`$R_{e,cl}$ 水蒸気の抵抗`, "（装置と同じ素材）"] },
    { name: "濡れた外面", w: 1.0, fill: COL.film, badges: [4], map: "＝装置と同じ", syms: [t`$T_w$ 外面温度`, t`$m$ 水の量`, t`$w$ 濡れた割合`] },
    { name: "境界層", w: 1.05, fill: COL.bl, badges: [5], map: "＝同じ", syms: [t`$h_c\propto V^{0.6}$ 風で増す`, t`$h_r$ 放射`, t`$h_{wet}$ 濡れた面`, t`$LR$ ルイス比`] },
    { name: "ミストの層（ファンの風＋水滴）", w: 2.6, fill: COL.mist, badges: [5], map: "＝同じ", syms: [t`$T_a\downarrow$ 気温は下がる`, t`$H$・$T_{wb}$ 一定`, "体の前側ほど濡れやすい", "（装置では前側が後側の約5倍）"] },
    { name: "外気・日射", w: 2.14, fill: COL.air, badges: [5], map: "＝同じ＋黒球", cols: 2, syms: [t`$T_a$ 気温`, t`$p_a$ 水蒸気圧`, t`$T_{wb}$ 湿球温度`, t`$V$ 風速`, t`$G$ 日射`, t`$T_g$ 黒球温度`, t`$T_o$ 作用温度`, "WBGT 暑さ指数"] },
  ];
  const yA = DY.s + 0.12;
  para(slide, { x: X0, y: DY.s, w: 2.45, h: 0.24 }, ["熱の流れ（深部→皮膚→服→外へ）"], { size: 8.5, bold: true, color: theme.primary, valign: "middle" });
  seg(slide, X0 + 2.5, yA, X0 + 4.95, yA, theme.primary, 2.25, { arrow: true });
  para(slide, { x: 9.2, y: DY.s, w: 2.04, h: 0.24 }, ["ファンの風とミスト"], { size: 8.5, bold: true, color: "295F8B", valign: "middle" });
  seg(slide, 9.15, yA, 6.65, yA, "295F8B", 2.25, { arrow: true });

  const g = strip(slide, DY.s, DY.sh, layers);
  const L = layers;
  droplets(slide, L[6].x + 1.95, L[6].x + L[6].w - 0.08, g.yL + 0.3, g.yL + 0.75, 14);
  droplets(slide, L[4].x + L[4].w - 0.22, L[4].x + L[4].w - 0.04, g.yL + 0.5, g.yL + 0.95, 4, 3);

  // 熱の回路：深部に発熱 M と熱容量 C_b、皮膚から汗の蒸気の枝
  const wy = g.wireY;
  const xs = { tcr: L[0].cx + 0.1, tsk: L[2].cx, tw: L[4].cx, twb: L[7].x + 0.45 };
  seg(slide, xs.tcr, wy, xs.twb, wy, theme.ink, 1.25);
  resistor(slide, L[1].cx, wy, { variable: true });
  resistor(slide, L[3].cx, wy);
  resistor(slide, L[5].cx, wy);
  capacitor(slide, xs.tcr, wy);
  seg(slide, L[0].x + 0.06, wy, xs.tcr - 0.05, wy, "C8553D", 1.75, { arrow: true });
  label(slide, L[0].x + 0.15, wy - 0.22, t`$M$`, { w: 0.25, color: "C8553D" });
  // 汗の枝（皮膚→服の外へ、水蒸気の抵抗）
  const by = wy + 0.2;
  seg(slide, xs.tsk, wy, xs.tsk, by, "295F8B", 1, { dash: "dash" });
  seg(slide, xs.tsk, by, L[4].x + 0.55, by, "295F8B", 1, { dash: "dash", arrow: true });
  resistor(slide, L[3].cx, by, { dash: "dash", w: 0.52, h: 0.17, text: t`$R_{e,cl}$`, color: "295F8B" });
  for (const k of Object.keys(xs)) node(slide, xs[k], wy);
  label(slide, L[1].cx, wy - 0.27, t`$R_t$`);
  label(slide, L[3].cx, wy - 0.27, t`$R_{cl}$`);
  label(slide, L[5].cx, wy - 0.29, t`$1/h_{wet}$`);
  label(slide, xs.tcr + 0.2, wy - 0.24, t`$T_{cr}$`, { w: 0.35 });
  label(slide, xs.tcr - 0.22, wy + 0.1, t`$C_b$`, { w: 0.3 });
  label(slide, xs.tsk + 0.2, wy - 0.24, t`$T_{sk}$`, { w: 0.35 });
  para(slide, { x: L[4].x + 0.58, y: by - 0.1, w: 0.45, h: 0.2 }, ["汗の蒸気"], { size: 7.5, color: "295F8B", valign: "middle" });
  label(slide, xs.tw + 0.2, wy - 0.24, t`$T_w$`, { w: 0.3 });
  label(slide, xs.twb + 0.05, wy + 0.06, t`$T_{wb}$`, { w: 0.45 });
  para(slide, { x: L[6].x + 0.08, y: wy + 0.04, w: 2.45, h: 0.27 }, ["破線＝汗の蒸気の通り道（湿り気の差で流れる）", "斜めの矢印＝皮膚血流で変わる熱抵抗"], { size: 7.5, color: theme.muted, after: 0 });

  const bot = row([2.75, 3.1, 4.75], DY.c, DY.ch);
  card(slide, bot[0], 6, "体温調節：血管と発汗", [
    t`$$\dot V_{bl}=\frac{6.3+200\left[T_{cr}-T_{cr,0}\right]^{+}}{1+0.5\left[T_{sk,0}-T_{sk}\right]^{+}}$$`,
    t`- 皮膚血流［L/(m²h)］（二層モデル）。$[x]^{+}$ は負なら0、添字0は基準値`,
    t`- 深部が温まる → 血流が増え $R_t$ が下がる（熱を外へ運ぶ）`,
    t`- ミストで皮膚が冷える → 分母が増えて血流が減り、$R_t$ が上がる（熱を深部に保つ）`,
    t`- 発汗も深部温・皮膚温の上がり分で増える`,
  ], COL.tissue);
  card(slide, bot[1], 7, "人の熱収支と必要な汗", [
    t`$$M-W=q_{cl}+E_{sk}+(C_{res}+E_{res})+S$$`,
    t`- $q_{cl}$：皮膚から服を通って出る熱。呼吸 $C_{res}+E_{res}$ は代謝の数％`,
    t`- 乾いた服：$q_{cl}=\frac{T_{sk}-T_o}{R_{cl}+1/(h_c+h_r)}$（$T_o$ 作用温度）`,
    t`- ミストで濡れた服：$q_{cl}=h\,(T_{sk}-T_{wb})$`,
    t`- 必要な蒸発 $E_{req}=M-W-q_{cl}-(C_{res}+E_{res})$、$w_{req}=\frac{E_{req}}{E_{max}}$：1を超えると汗が追いつかず $S>0$`,
  ], COL.core);
  const inner = cardFrame(slide, bot[2], 8, "装置と人の違い", COL.grey);
  C.table(ctx, slide, rec, inner, {
    headers: ["比べる点", "装置（温水の容器）", "人"],
    widths: [0.9, 1.9, 1.95],
    rows: [
      ["熱源", "温度が一定（恒温水槽）", t`発熱 $M$ がほぼ一定で体温が動く`],
      ["内側の熱抵抗", t`$R_{in}$ 0.02〜0.05 で一定`, t`$R_t$ 0.01〜0.19、血流で変わる`],
      ["熱容量", t`$C$ 1,900〜4,500、$\tau$ 65〜110 s`, t`$C_b$ 約 $1.4\times10^5$、数十分〜数時間`],
      ["水", "ミストの水だけ（服の外面）", "汗（皮膚）＋ミスト（服の外面）"],
      [t`$q$ が増えると`, "測れる放熱が増える", t`蓄熱 $S$ が減り、汗が少なくて済む`],
    ],
  }, { range: [8.3, 7.5] });

  messageBand(slide, { x: X0, y: DY.d, w: W, h: DY.dh }, "人での\n見通し", [
    t`ファン側が十分濡れると皮膚から $q=h\,(T_{sk}-T_{wb})$ を引き出せる。試算：$T_{sk}=35$ ℃、$T_{wb}=25$ ℃、$h=13$ で**約130 W/m²**（乾いた服・気温33 ℃なら約17）＝中程度の作業の発熱に近い`,
    "ただし皮膚が冷えると血流が減って一部は打ち消され、背中側は濡れにくい（式からの推論。人では未検証）",
  ]);
}

// 数式のフォントを差し替える。分数線の太さは数式フォントで決まり、
// Latin Modern Math（LaTeX の標準）は Cambria Math より約4割細い（0.040 em 対 0.065 em）。
// このフォントが無い環境では PowerPoint が Cambria Math に置き換えて表示する。
const MATH_FONT = process.env.MATH_FONT || "Cambria Math"; // Latin Modern Math は PowerPoint で添字・かっこが別の字に化けるため使わない
async function setMathFont(file, face) {
  if (!face || face === "Cambria Math") return;
  const fs = require("fs");
  const JSZip = require(KIT + "/node_modules/jszip");
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  for (const n of Object.keys(zip.files).filter((n) => /^ppt\/slides\/slide\d+\.xml$/.test(n))) {
    const xml = await zip.file(n).async("string");
    zip.file(n, xml.replace(/typeface="Cambria Math"/g, `typeface="${face}"`), { createFolders: false });
  }
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

const more = require("./more_slides.js")({ ctx, theme, fonts, S, X0, W, COL, rect, oval, seg, para, badge, resistor, node, capacitor, droplets, label, messageBand, row, contentSlide, C });

(async () => {
  ctx.pres.addSection({ title: "ミスト実験" });
  more.overview();
  slide1();
  more.conductance();
  more.nodeBalance();
  more.timeConstant();
  more.exchange();
  more.wetSurface();
  more.series();
  more.waterModel();
  more.fitting();
  slide2();
  more.humanVsDevice();
  more.humanBalance();
  await pres.writeFile({ fileName: OUT });
  await applyThemeXml(OUT, theme, fonts, ctx);
  await setMathFont(OUT, MATH_FONT);
  // 負の大きさの図形があると PowerPoint が開くときに「修復」し、中身を落とすことがある
  {
    const JSZip = require(KIT + "/node_modules/jszip");
    const zip = await JSZip.loadAsync(require("fs").readFileSync(OUT));
    for (const n of Object.keys(zip.files).filter((n) => /^ppt\/slides\/slide\d+\.xml$/.test(n))) {
      if (/c[xy]="-\d+"/.test(await zip.file(n).async("string"))) { console.error("大きさが負の図形：" + n); process.exitCode = 1; }
    }
  }
  for (const r of ctx.report) {
    console.log(`${r.no}: ${r.title}`);
    for (const w of r.warn) console.log("  ⚠ " + w);
  }
  if (OVER.length) { console.log("--- 文字のはみ出し・最終行の見積もり ---"); for (const w of OVER) console.log("  ⚠ " + w); }
  console.log("書き出し:", OUT);
})();
