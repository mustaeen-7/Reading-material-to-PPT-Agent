'use strict';
const C = require('../components');
const { textWidth, measureParagraphs } = require('../text');
// width of an edge label as rendered: `code` spans use the code font (wider than the body font)
const labelWidth = (ctx, label, size) => Math.max(textWidth(label, ctx.theme.fonts.body, size, false),
  measureParagraphs([label], 100, { face: ctx.theme.fonts.body, codeFace: ctx.theme.fonts.code, size }).maxLine);

// ------------------------------------------------------------------ process / workflow
function processFlow(ctx) {
  const c = ctx.spec.content;
  const steps = (c.steps || []).slice(0, 6);
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const n = steps.length;
  const arrowW = n >= 5 ? 0.32 : 0.42;
  const sw = (body.w - arrowW * (n - 1)) / n;
  const pillH = 0.4;
  const loopH = c.loop_back ? 0.42 : 0;
  const cardH = Math.min(1.75, body.h - pillH - 0.12 - loopH);
  const blockH = pillH + 0.12 + cardH + loopH;
  const y0 = body.y + Math.max(0, (body.h - blockH) / 2);
  const cardY = y0 + pillH + 0.12;
  steps.forEach((s, i) => {
    const tone = ctx.tone(s.tone || 'blue');
    const x = body.x + i * (sw + arrowW);
    const g = `step${i}`;
    C.pill(ctx, s.label, { x: x + sw / 2, y: y0, h: pillH }, { tone: s.tone || 'blue', size: n >= 5 ? 11 : 12.5, anchor: 'center', group: g, maxW: sw });
    C.panel(ctx, { x, y: cardY, w: sw, h: cardH }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
    C.text(ctx, s.detail, { x: x + 0.12, y: cardY + 0.12, w: sw - 0.24, h: cardH - 0.24 }, {
      size: n >= 5 ? 12.5 : 14, min: 9, align: 'center', valign: 'middle', accent: tone.text, group: g, id: 'text',
    });
    if (i < n - 1) {
      const ah = 0.3;
      C.arrowGlyph(ctx, x + sw + 0.06, cardY + cardH / 2 - ah / 2, arrowW - 0.12, ah, ctx.c.sky, { group: `arrow${i}` });
    }
  });
  if (c.loop_back && n > 1) {
    const ly = cardY + cardH + 0.3;
    const x1 = body.x + sw / 2;
    const x2 = body.x + (n - 1) * (sw + arrowW) + sw / 2;
    const col = ctx.c.faint;
    C.arrow(ctx, x2, cardY + cardH, x2, ly, { head: false, color: col, dash: 'dash', group: 'loop' });
    C.arrow(ctx, x2, ly, x1, ly, { head: false, color: col, dash: 'dash', group: 'loop' });
    C.arrow(ctx, x1, ly, x1, cardY + cardH + 0.02, { color: col, dash: 'dash', group: 'loop' });
    C.text(ctx, 'repeats', { x: (x1 + x2) / 2 - 0.6, y: ly + 0.04, w: 1.2, h: 0.24 }, { size: 10, min: 8, italic: true, color: ctx.c.subtle, align: 'center', group: 'loop', id: 'label', role: 'frame' });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ architecture / block diagram
function architecture(ctx) {
  const c = ctx.spec.content;
  const nodes = (c.nodes || []).slice(0, 10);
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const tiers = [...new Set(nodes.map(n => Math.max(0, Math.min(5, n.tier | 0))))].sort((a, b) => a - b);
  const tierIndex = new Map(tiers.map((t, i) => [t, i]));
  const nt = tiers.length;
  // horizontal gaps must fit the widest edge label
  const maxLabel = Math.max(0, ...(c.edges || []).filter(e => e.label).map(e => labelWidth(ctx, e.label, 11)));
  const wantGap = Math.max(0.7, maxLabel + 0.3);
  const colGap = nt > 1 ? Math.min(wantGap, (body.w - nt * 1.35) / (nt - 1)) : 0;
  const colW = (body.w - colGap * (nt - 1)) / nt;
  const nodeW = Math.min(colW, 2.5);
  const byTier = tiers.map(t => nodes.filter(n => (Math.max(0, Math.min(5, n.tier | 0))) === t));
  const maxPer = Math.max(...byTier.map(a => a.length));
  const tierOf = new Map(nodes.map(n => [n.id, Math.max(0, Math.min(5, n.tier | 0))]));
  const labelledVertical = (c.edges || []).some(e => e.label && tierOf.has(e.from_id) && tierOf.get(e.from_id) === tierOf.get(e.to_id));
  const vgap = labelledVertical ? 0.62 : 0.28;   // room for the arrow above and below a centred label
  const nodeH = Math.min(1.05, (body.h - vgap * (maxPer - 1)) / maxPer);
  const pos = new Map();
  byTier.forEach((arr, ti) => {
    const cx = body.x + ti * (colW + colGap) + colW / 2;
    const totalH = arr.length * nodeH + (arr.length - 1) * vgap;
    const y0 = body.y + (body.h - totalH) / 2;
    arr.forEach((n, k) => {
      const box = { x: cx - nodeW / 2, y: y0 + k * (nodeH + vgap), w: nodeW, h: nodeH };
      pos.set(n.id, box);
    });
  });
  // edges first (drawn underneath). Attachment points are spread along each node side so
  // fan-in/fan-out arrows do not converge on one point.
  const edges = (c.edges || []).filter(e => pos.get(e.from_id) && pos.get(e.to_id));
  const sideOf = (a, b, isSource) => {
    if (Math.abs(a.x - b.x) < 0.01) return (b.y > a.y) === isSource ? 'bottom' : 'top';
    return (b.x > a.x) === isSource ? 'right' : 'left';
  };
  const slots = new Map(); // key node|side -> list of {edgeIdx, otherCenter}
  edges.forEach((e, i) => {
    const a = pos.get(e.from_id);
    const b = pos.get(e.to_id);
    for (const [node, me, other, isSrc] of [[e.from_id, a, b, true], [e.to_id, b, a, false]]) {
      const key = `${node}|${sideOf(isSrc ? me : other, isSrc ? other : me, isSrc)}`;
      if (!slots.has(key)) slots.set(key, []);
      slots.get(key).push({ i, isSrc, other });
    }
  });
  const attach = new Map(); // `${i}|src|dst` -> {x, y}
  for (const [key, list] of slots) {
    const [node, side] = key.split('|');
    const r = pos.get(node);
    const horizontal = side === 'left' || side === 'right';
    list.sort((p, q) => (horizontal ? p.other.y - q.other.y : p.other.x - q.other.x));
    // arrows leaving one side are spread around its centre; on a left/right side they keep at least 0.36" apart,
    // so a label fits between two parallel arrows (e.g. a request and its reply)
    const L = list.length;
    const span = horizontal ? r.h : r.w;
    const step = L === 1 ? 0 : Math.min(0.8 * span / (L - 1), Math.max(0.6 * span / (L + 1), horizontal ? 0.36 : 0));
    list.forEach((it, k) => {
      const off = (k - (L - 1) / 2) * step;
      const pt = horizontal
        ? { x: side === 'right' ? r.x + r.w : r.x - 0.02, y: r.y + r.h / 2 + off }
        : { x: r.x + r.w / 2 + off, y: side === 'bottom' ? r.y + r.h : r.y - 0.02 };
      attach.set(`${it.i}|${it.isSrc ? 'src' : 'dst'}`, pt);
    });
  }
  const segs = edges.map((e, i) => [attach.get(`${i}|src`), attach.get(`${i}|dst`)]);
  const nodeBoxes = [...pos.values()];
  const placed = [];
  const overlaps = (p, q) => p.x < q.x + q.w && q.x < p.x + p.w && p.y < q.y + q.h && q.y < p.y + p.h;
  const shrink = (b, d) => ({ x: b.x + d, y: b.y + d, w: b.w - 2 * d, h: b.h - 2 * d });
  // does segment a-b pass through rectangle r? (Liang-Barsky clipping)
  const segHitsRect = (a, b, r) => {
    let t0 = 0, t1 = 1;
    const dx = b.x - a.x, dy = b.y - a.y;
    for (const [p, q] of [[-dx, a.x - r.x], [dx, r.x + r.w - a.x], [-dy, a.y - r.y], [dy, r.y + r.h - a.y]]) {
      if (Math.abs(p) < 1e-12) { if (q < 0) return false; continue; }
      const t = q / p;
      if (p < 0) { if (t > t1) return false; if (t > t0) t0 = t; } else { if (t < t0) return false; if (t < t1) t1 = t; }
    }
    return true;
  };
  const pairKey = e => [e.from_id, e.to_id].sort().join('|');
  edges.forEach((e, i) => {
    const [p1, p2] = segs[i];
    C.arrow(ctx, p1.x, p1.y, p2.x, p2.y, { color: ctx.c.sky, width: 2, group: `edge${i}` });
  });
  edges.forEach((e, i) => {
    const [p1, p2] = segs[i];
    if (!e.label) return;
    const vertical = Math.abs(p2.x - p1.x) < 0.01;   // label sits on a vertical arrow: width from the text
    const tw = labelWidth(ctx, e.label, 11) + 0.12;
    const lw = vertical ? tw : Math.min(tw, Math.max(Math.abs(p2.x - p1.x) - 0.1, 0.5));
    // a label narrower than its text wraps: give the box the height of the lines it will actually need
    const lines = Math.max(1, Math.ceil((labelWidth(ctx, e.label, 10) + 0.02) / Math.max(lw - 0.1, 0.3)));
    const lh = 0.22 + 0.17 * (lines - 1);
    const yAt = x => (vertical ? (p1.y + p2.y) / 2 : p1.y + (p2.y - p1.y) * (x - p1.x) / (p2.x - p1.x));
    let box;
    let side = 'above';
    if (vertical) {
      // stacked boxes: label centred on the arrow in the gap, over a slide-coloured background
      box = { x: (p1.x + p2.x) / 2 - lw / 2, y: (p1.y + p2.y) / 2 - lh / 2, w: lw, h: lh };
    } else {
      // preferred side: in a bundle of arrows between the same two boxes the top label goes above and the bottom one
      // below; in a fan, a diagonal's label goes on the side away from the hub's horizontal sibling
      const bundle = edges.map((x, k) => k).filter(k => pairKey(edges[k]) === pairKey(e))
        .sort((a, b) => (segs[a][0].y + segs[a][1].y) - (segs[b][0].y + segs[b][1].y));
      const fanOut = edges.filter(x => x.from_id === e.from_id).length;
      const fanIn = edges.filter(x => x.to_id === e.to_id).length;
      const hubY = fanOut >= fanIn ? p1.y : p2.y;
      const diagonal = Math.abs(p2.y - p1.y) > 0.15;
      let pref = diagonal && Math.max(fanOut, fanIn) > 1 && hubY < (p1.y + p2.y) / 2 ? 'below' : 'above';
      if (bundle.length > 1) pref = bundle[bundle.length - 1] === i ? 'below' : 'above';
      const other = pref === 'above' ? 'below' : 'above';
      // sizes to try: the label on one line (it may extend past the arrow's span when that space is free), then the
      // narrower wrapped box that stays within the span
      const sizes = [{ w: lw, h: lh }];
      if (tw > lw + 0.01) sizes.unshift({ w: tw, h: 0.22 });
      const boxAt = (t, sd, z = sizes[sizes.length - 1]) => {
        const cx = p1.x + t * (p2.x - p1.x);
        const ya = yAt(cx - z.w / 2), yb = yAt(cx + z.w / 2);
        return sd === 'above' ? { x: cx - z.w / 2, y: Math.min(ya, yb) - 0.07 - z.h, w: z.w, h: z.h }
          : { x: cx - z.w / 2, y: Math.max(ya, yb) + 0.05, w: z.w, h: z.h };
      };
      const spots = [[pref, 0.5], [pref, 0.4], [pref, 0.6], [other, 0.5], [pref, 0.3], [pref, 0.7], [other, 0.4], [other, 0.6], [other, 0.3], [other, 0.7], [pref, 0.22], [other, 0.22]];
      const order = sizes.flatMap(z => spots.map(([sd, t]) => [sd, t, z]));
      const clear = b => {
        const s = shrink(b, 0.02);
        return b.x >= body.x - 0.05 && b.x + b.w <= body.x + body.w + 0.05
          && !nodeBoxes.some(n => overlaps(s, n)) && !placed.some(q => overlaps(s, q))
          && !segs.some(([a, c], k) => k !== i && segHitsRect(a, c, s));
      };
      // among the clear spots, prefer the one farthest from every other arrow (a label beside a crossing is
      // ambiguous), with a small preference for the planned side, the middle of the arrow and the one-line size
      const segDist = (px, py, a, c) => {
        const dx = c.x - a.x, dy = c.y - a.y, L2 = dx * dx + dy * dy || 1e-9;
        const t = Math.max(0, Math.min(1, ((px - a.x) * dx + (py - a.y) * dy) / L2));
        return Math.hypot(px - (a.x + t * dx), py - (a.y + t * dy));
      };
      const score = ([sd, t, z]) => {
        const b = boxAt(t, sd, z);
        const cx = b.x + b.w / 2, cy = b.y + b.h / 2;
        const others = segs.filter((_, k) => k !== i).map(([a, c]) => segDist(cx, cy, a, c));
        const clearance = Math.min(0.8, others.length ? Math.min(...others) : 0.8);
        return clearance - (sd === pref ? 0 : 0.05) - Math.abs(t - 0.5) * 0.1 - (z === sizes[0] ? 0 : 0.05);
      };
      const clearSpots = order.filter(([sd, t, z]) => clear(boxAt(t, sd, z)));
      const hit = clearSpots.length ? clearSpots.reduce((best, o) => (score(o) > score(best) + 1e-9 ? o : best)) : undefined;
      [side] = hit || [pref];
      box = hit ? boxAt(hit[1], side, hit[2]) : boxAt(0.5, side);
    }
    placed.push(box);
    C.text(ctx, e.label, box, {
      size: 11, min: 10, color: ctx.c.subtle, align: 'center', valign: vertical ? 'middle' : side === 'below' ? 'top' : 'bottom', group: `edge${i}`, id: 'label', role: 'frame',
      ...(vertical ? { fill: ctx.c.bg || 'FFFFFF' } : {}),
    });
  });
  nodes.forEach((n, i) => {
    const b = pos.get(n.id);
    const tone = ctx.tone(n.tone || 'blue');
    const g = `node${i}`;
    C.panel(ctx, b, { fill: tone.bg, line: tone.fg, lineWidth: 1.5, group: g, id: 'box' });
    // a box too short for two text lines (many nodes in one column) shows "label · sublabel" on one line
    const twoLines = !!n.sublabel && b.h >= 0.72;
    const hasSub = twoLines;
    const mainText = n.sublabel && !twoLines ? `${n.label} · ${n.sublabel}` : n.label;
    C.text(ctx, mainText, { x: b.x + 0.1, y: b.y + 0.06, w: b.w - 0.2, h: hasSub ? b.h * 0.5 - 0.04 : b.h - 0.12 }, {
      size: 14, min: 11, bold: true, color: tone.text, align: 'center', valign: hasSub ? 'bottom' : 'middle', group: g, id: 'label', face: ctx.theme.fonts.heading,
    });
    if (hasSub) {
      C.text(ctx, n.sublabel, { x: b.x + 0.1, y: b.y + b.h * 0.5 + 0.02, w: b.w - 0.2, h: b.h * 0.5 - 0.08 }, {
        size: 11.5, min: 10.5, color: ctx.c.subtle, align: 'center', valign: 'top', group: g, id: 'sub',
      });
    }
  });
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ comparison
function comparison(ctx) {
  const c = ctx.spec.content;
  const cols = (c.columns || []).slice(0, 3);
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const n = cols.length;
  const gap = n === 2 ? 0.7 : 0.25;
  const cw = (body.w - gap * (n - 1)) / n;
  cols.forEach((col, i) => {
    const toneName = col.tone || ['green', 'red', 'blue'][i];
    const tone = ctx.tone(toneName);
    const x = body.x + i * (cw + gap);
    const g = `col${i}`;
    C.panel(ctx, { x, y: body.y, w: cw, h: body.h }, { fill: tone.bg, line: tone.border, group: g, id: 'panel', radius: 0.14 });
    C.pill(ctx, col.heading, { x: x + cw / 2, y: body.y + 0.2, h: 0.44 }, { tone: toneName, size: 15, anchor: 'center', group: g, maxW: cw - 0.4 });
    C.text(ctx, col.tagline, { x: x + 0.2, y: body.y + 0.74, w: cw - 0.4, h: 0.36 }, {
      size: 12.5, min: 9.5, bold: true, color: tone.text, align: 'center', valign: 'middle', group: g, id: 'tagline',
    });
    const pts = (col.points || []).slice(0, 4);
    const top = body.y + 1.22;
    const avail = body.y + body.h - 0.15 - top;
    const tw = cw - 0.72;
    const hs = pts.map(p => Math.max(0.34, C.textHeight(ctx, p, tw, 13.5) + 0.08));
    const gapP = 0.14;
    const scale = Math.min(1, (avail - gapP * (pts.length - 1)) / Math.max(0.01, hs.reduce((a, b) => a + b, 0)));
    let py = top;
    pts.forEach((p, k) => {
      const ph = hs[k] * scale + gapP;
      const d = 0.13;
      const dn = ctx.name('icon', g, `dot${k}`);
      ctx.slide.addShape('ellipse', { x: x + 0.28, y: py + 0.13, w: d, h: d, fill: { color: tone.fg }, line: { type: 'none' }, objectName: dn });
      ctx.record(dn, { x: x + 0.28, y: py + 0.13, w: d, h: d });
      C.text(ctx, p, { x: x + 0.52, y: py, w: tw, h: ph - gapP }, { size: 13.5, min: 10, accent: tone.text, group: g, id: `pt${k}` });
      py += ph;
    });
  });
  if (n === 2) {
    const d = 0.5;
    const cx = body.x + cw + gap / 2;
    const vn = ctx.name('icon', 'vs', 'circle');
    ctx.slide.addShape('ellipse', { x: cx - d / 2, y: body.y + body.h / 2 - d / 2, w: d, h: d, fill: { color: 'FFFFFF' }, line: { color: ctx.c.line, width: 1.25 }, objectName: vn });
    ctx.record(vn, { x: cx - d / 2, y: body.y + body.h / 2 - d / 2, w: d, h: d });
    C.text(ctx, 'vs', { x: cx - d / 2, y: body.y + body.h / 2 - d / 2, w: d, h: d }, { size: 13, min: 10, bold: true, color: ctx.c.subtle, align: 'center', valign: 'middle', group: 'vs', id: 'label', face: ctx.theme.fonts.heading });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ table
function tableLayout(ctx) {
  const c = ctx.spec.content;
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const header = c.header || [];
  const rows = (c.rows || []).slice(0, 8);
  const w = Math.min(body.w, Math.max(5.5, header.length * 2.1));
  C.table(ctx, header, rows, { x: body.x + (body.w - w) / 2, y: body.y, w, h: body.h }, { highlightColumn: c.highlight_column });
  if (callout) C.callout(ctx, c.insight, callout);
}

module.exports = { process: processFlow, architecture, comparison, table: tableLayout };
