'use strict';
const C = require('../components');

const toneAt = (ctx, i) => ctx.theme.tone_cycle[i % ctx.theme.tone_cycle.length];
const hasVisual = ctx => !!(ctx.spec.visual && ctx.spec.visual.path);

function placeVisual(ctx, box, group = 'visual') {
  const v = ctx.spec.visual;
  return C.image(ctx, v.path, box, v.dims, { group, id: 'visual', altText: v.alt });
}

// ------------------------------------------------------------------ objectives
function objectives(ctx) {
  const c = ctx.spec.content;
  const items = (c.objectives || []).slice(0, 6);
  const { body } = C.contentArea(ctx, false);
  let top = body.y;
  if (c.intro) {
    C.text(ctx, c.intro, { x: body.x, y: top, w: body.w, h: 0.4 }, { size: 15, min: 11, color: ctx.c.subtle, id: 'intro' });
    top += 0.52;
  }
  const cols = items.length > 3 ? 2 : 1;
  const rows = Math.ceil(items.length / cols);
  const gap = 0.18;
  const colW = cols === 2 ? (body.w - gap) / 2 : Math.min(body.w, 7.6);
  const x0 = cols === 2 ? body.x : body.x + (body.w - colW) / 2;
  const availH = body.y + body.h - top;
  const cardH = Math.min(0.92, (availH - gap * (rows - 1)) / rows);
  const startY = top + Math.max(0, (availH - (rows * cardH + (rows - 1) * gap)) / 2);
  items.forEach((it, i) => {
    const col = cols === 2 ? i % 2 : 0;
    const row = cols === 2 ? Math.floor(i / 2) : i;
    const x = x0 + col * (colW + gap);
    const y = startY + row * (cardH + gap);
    const tone = ctx.tone(toneAt(ctx, i));
    const g = `obj${i + 1}`;
    C.panel(ctx, { x, y, w: colW, h: cardH }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
    const d = Math.min(0.48, cardH - 0.24);
    C.badge(ctx, i + 1, x + 0.18, y + (cardH - d) / 2, d, tone.fg, { group: g });
    C.text(ctx, it.text, { x: x + 0.18 + d + 0.18, y: y + 0.1, w: colW - d - 0.54, h: cardH - 0.2 }, {
      size: 14.5, min: 10, color: ctx.c.text, accent: tone.text, valign: 'middle', group: g, id: 'text',
    });
  });
}

// ------------------------------------------------------------------ scenario
function scenario(ctx) {
  const c = ctx.spec.content;
  const { body } = C.contentArea(ctx, false);
  if (hasVisual(ctx)) {
    placeVisual(ctx, { x: body.x, y: body.y, w: 4.6, h: body.h });
    const x = body.x + 4.85;
    const w = body.x + body.w - x;
    C.text(ctx, c.scenario, { x, y: body.y + 0.1, w, h: 2.0 }, { size: 16, min: 11, color: ctx.c.text, accent: ctx.c.primary, valign: 'middle', id: 'scenario' });
    C.callout(ctx, { icon: 'question', text: c.question }, { x, y: body.y + 2.35, w, h: 1.0 }, { group: 'question', size: 15 });
  } else {
    C.iconCircle(ctx, 'question', body.x + body.w / 2 - 0.35, body.y + 0.05, 0.7, ctx.tone('blue').fg, { group: 'hero' });
    C.text(ctx, c.scenario, { x: body.x + 0.6, y: body.y + 0.95, w: body.w - 1.2, h: 1.35 }, { size: 18, min: 12, align: 'center', valign: 'middle', accent: ctx.c.primary, id: 'scenario' });
    C.callout(ctx, { icon: 'idea', text: c.question }, { x: body.x + 0.9, y: body.y + 2.6, w: body.w - 1.8, h: 0.85 }, { group: 'question', size: 15 });
  }
}

// ------------------------------------------------------------------ concept
function concept(ctx) {
  const c = ctx.spec.content;
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const facts = (c.key_facts || []).slice(0, 3);
  const vis = hasVisual(ctx);
  const leftW = vis ? 5.1 : (facts.length ? 5.4 : body.w);
  const x = body.x;
  let y = body.y;
  const bottom = body.y + body.h;
  C.pill(ctx, c.term, { x, y, h: 0.4 }, { tone: 'blue', size: 14, group: 'term', maxW: leftW });
  y += 0.55;
  const noFactsCol = !vis && !facts.length;
  // vertical budget for definition / analogy (+ facts in left column when there is a visual)
  const factsInLeft = vis && facts.length;
  const factsH = factsInLeft ? facts.length * 0.36 + 0.08 : 0;
  const rem = bottom - y - factsH - (c.analogy ? 0.16 : 0);
  const defH = c.analogy ? rem * 0.45 : rem;
  C.text(ctx, c.definition, { x, y, w: leftW, h: defH }, {
    size: noFactsCol ? 20 : 17, min: 11, color: ctx.c.text, accent: ctx.c.primary, valign: 'middle', id: 'definition',
  });
  y += defH + 0.16;
  if (c.analogy) {
    const tone = ctx.tone('amber');
    const ah = rem - defH;
    C.panel(ctx, { x, y, w: leftW, h: ah }, { fill: tone.bg, line: tone.border, group: 'analogy', id: 'panel' });
    C.text(ctx, 'THINK OF IT LIKE', { x: x + 0.2, y: y + 0.1, w: leftW - 0.4, h: 0.24 }, { size: 10, min: 8, bold: true, color: tone.text, group: 'analogy', id: 'label' });
    C.text(ctx, c.analogy, { x: x + 0.2, y: y + 0.36, w: leftW - 0.4, h: ah - 0.46 }, { size: 14, min: 10, color: ctx.c.text, accent: tone.text, valign: 'middle', group: 'analogy', id: 'text' });
    y += ah + 0.08;
  }
  if (factsInLeft) {
    facts.forEach((f, i) => {
      const fy = y + 0.04 + i * 0.36;
      C.iconCircle(ctx, 'check', x, fy + 0.03, 0.26, ctx.tone('green').fg, { group: `fact${i}` });
      C.text(ctx, f, { x: x + 0.36, y: fy, w: leftW - 0.36, h: 0.32 }, { size: 12.5, min: 9, valign: 'middle', accent: ctx.c.primary, group: `fact${i}`, id: 'text' });
    });
  }
  const rx = x + leftW + 0.35;
  const rw = body.x + body.w - rx;
  if (vis) {
    placeVisual(ctx, { x: rx, y: body.y, w: rw, h: body.h });
  } else if (facts.length) {
    const gap = 0.16;
    const fh = (body.h - gap * (facts.length - 1)) / facts.length;
    facts.forEach((f, i) => {
      const tone = ctx.tone(toneAt(ctx, i + 2));
      const fy = body.y + i * (fh + gap);
      const g = `fact${i}`;
      C.panel(ctx, { x: rx, y: fy, w: rw, h: fh }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
      C.iconCircle(ctx, 'check', rx + 0.18, fy + (fh - 0.36) / 2, 0.36, tone.fg, { group: g });
      C.text(ctx, f, { x: rx + 0.68, y: fy + 0.08, w: rw - 0.86, h: fh - 0.16 }, { size: 14, min: 10, valign: 'middle', accent: tone.text, group: g, id: 'text' });
    });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ explanation
function explanation(ctx) {
  const c = ctx.spec.content;
  const pts = (c.points || []).slice(0, 4);
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  if (hasVisual(ctx)) {
    // numbered rows on the left, visual on the right
    const leftW = 5.2;
    const gap = 0.14;
    const rh = Math.min(1.0, (body.h - gap * (pts.length - 1)) / pts.length);
    const y0 = body.y + Math.max(0, (body.h - (pts.length * rh + (pts.length - 1) * gap)) / 2);
    pts.forEach((p, i) => {
      const tone = ctx.tone(toneAt(ctx, i));
      const y = y0 + i * (rh + gap);
      const g = `pt${i}`;
      const d = 0.42;
      C.badge(ctx, i + 1, body.x, y + (rh - d) / 2, d, tone.fg, { group: g });
      C.text(ctx, [`**${p.lead}**`, p.text], { x: body.x + d + 0.18, y, w: leftW - d - 0.18, h: rh }, {
        size: 14, min: 10, accent: tone.text, valign: 'middle', group: g, id: 'text', paraSpace: 2,
      });
    });
    placeVisual(ctx, { x: body.x + leftW + 0.35, y: body.y, w: body.w - leftW - 0.35, h: body.h });
  } else {
    const n = pts.length;
    const cols = n === 4 ? 2 : n;
    const rows = Math.ceil(n / cols);
    const gap = 0.22;
    const cw = (body.w - gap * (cols - 1)) / cols;
    const ch = Math.min(rows === 1 ? 2.6 : 1.45, (body.h - gap * (rows - 1)) / rows);
    const y0 = body.y + Math.max(0, (body.h - (rows * ch + (rows - 1) * gap)) / 2);
    pts.forEach((p, i) => {
      const tone = ctx.tone(toneAt(ctx, i));
      const x = body.x + (i % cols) * (cw + gap);
      const y = y0 + Math.floor(i / cols) * (ch + gap);
      const g = `pt${i}`;
      C.panel(ctx, { x, y, w: cw, h: ch }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
      const pb = C.pill(ctx, p.lead, { x: x + 0.2, y: y + 0.18, h: 0.34 }, { tone: toneAt(ctx, i), size: 12, group: g, maxW: cw - 0.4 });
      C.text(ctx, p.text, { x: x + 0.2, y: pb.y + pb.h + 0.12, w: cw - 0.4, h: y + ch - (pb.y + pb.h + 0.12) - 0.14 }, {
        size: 15, min: 10, accent: tone.text, valign: rows === 1 ? 'middle' : 'top', group: g, id: 'text',
      });
    });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ predict
function predict(ctx) {
  const c = ctx.spec.content;
  const { body } = C.contentArea(ctx, false);
  const code = ctx.spec.code;
  const leftW = code ? 3.3 : (c.context ? 3.9 : body.w);
  const g = 'q';
  const qh = 1.55;
  const qy = body.y + (body.h - qh - (c.hint ? 1.05 : 0)) / 2;
  C.panel(ctx, { x: body.x, y: qy, w: leftW, h: qh }, { fill: ctx.c.callout_bg, line: ctx.c.callout_border, group: g, id: 'panel', radius: 0.14 });
  C.iconCircle(ctx, 'question', body.x + 0.22, qy + (qh - 0.66) / 2, 0.66, ctx.tone('blue').fg, { group: g });
  C.text(ctx, c.question, { x: body.x + 1.06, y: qy + 0.12, w: leftW - 1.24, h: qh - 0.24 }, {
    size: 17, min: 11, bold: true, color: ctx.c.text, accent: ctx.c.primary, valign: 'middle', group: g, id: 'question', face: ctx.theme.fonts.heading,
  });
  if (c.hint) {
    const hy = qy + qh + 0.2;
    C.iconCircle(ctx, 'idea', body.x + 0.1, hy + 0.04, 0.36, ctx.tone('amber').fg, { group: 'hint' });
    C.text(ctx, c.hint, { x: body.x + 0.6, y: hy, w: leftW - 0.6, h: 0.8 }, { size: 12.5, min: 10.5, italic: true, color: ctx.c.subtle, valign: 'middle', group: 'hint', id: 'text' });
  }
  const rx = body.x + leftW + 0.35;
  const rw = body.x + body.w - rx;
  if (code && c.context) {
    // context (e.g. prerequisites) above the code: both must be visible
    const tone = ctx.tone('grey');
    const ch = Math.min(2.1, body.h * 0.45);
    C.panel(ctx, { x: rx, y: body.y, w: rw, h: ch }, { fill: tone.bg, line: tone.border, group: 'ctx', id: 'panel' });
    C.text(ctx, c.context, { x: rx + 0.25, y: body.y + 0.12, w: rw - 0.5, h: ch - 0.24 }, { size: 15, min: 11, valign: 'middle', accent: ctx.c.primary, group: 'ctx', id: 'text' });
    C.codeBlock(ctx, code, { x: rx, y: body.y + ch + 0.25, w: rw, h: body.h - ch - 0.25 }, { group: 'code', size: 16 });
  } else if (code) {
    C.codeBlock(ctx, code, { x: rx, y: body.y, w: rw, h: body.h }, { group: 'code', size: 16 });
  } else if (c.context) {
    const tone = ctx.tone('grey');
    C.panel(ctx, { x: rx, y: body.y + 0.3, w: rw, h: body.h - 0.6 }, { fill: tone.bg, line: tone.border, group: 'ctx', id: 'panel' });
    C.text(ctx, c.context, { x: rx + 0.3, y: body.y + 0.5, w: rw - 0.6, h: body.h - 1.0 }, { size: 16, min: 11, valign: 'middle', accent: ctx.c.primary, group: 'ctx', id: 'text' });
  }
}

// ------------------------------------------------------------------ recap
function recap(ctx) {
  const c = ctx.spec.content;
  const items = (c.items || []).slice(0, 5);
  const hasNext = !!c.next_up;
  const { body, callout } = C.contentArea(ctx, hasNext);
  const n = items.length;
  const gap = 0.2;
  const cw = (body.w - gap * (n - 1)) / n;
  const d = 0.5;
  const ch = Math.min(body.h - d / 2 - 0.05, 2.7);
  const y = body.y + d / 2 + Math.max(0, (body.h - d / 2 - ch) / 2);
  items.forEach((it, i) => {
    const toneName = toneAt(ctx, i);
    const tone = ctx.tone(toneName);
    const x = body.x + i * (cw + gap);
    const g = `rc${i}`;
    C.panel(ctx, { x, y, w: cw, h: ch }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
    C.badge(ctx, i + 1, x + (cw - d) / 2, y - d / 2, d, tone.fg, { group: g });
    C.text(ctx, it.title, { x: x + 0.14, y: y + d / 2 + 0.12, w: cw - 0.28, h: 0.62 }, {
      size: 14, min: 10, bold: true, color: tone.text, align: 'center', valign: 'middle', group: g, id: 'title', face: ctx.theme.fonts.heading,
    });
    C.text(ctx, it.text, { x: x + 0.16, y: y + d / 2 + 0.82, w: cw - 0.32, h: ch - d / 2 - 0.96 }, {
      size: 12.5, min: 9.5, color: ctx.c.text, accent: tone.text, align: 'center', valign: 'top', group: g, id: 'text',
    });
  });
  if (callout) C.callout(ctx, { icon: 'next', text: `**Next:** ${c.next_up}` }, callout);
}

// ------------------------------------------------------------------ knowledge check
function knowledgeCheck(ctx) {
  const c = ctx.spec.content;
  const opts = (c.options || []).slice(0, 4);
  const { body } = C.contentArea(ctx, false);
  const g = 'q';
  const qh = 1.0;
  C.panel(ctx, { x: body.x, y: body.y, w: body.w, h: qh }, { fill: ctx.c.callout_bg, line: ctx.c.callout_border, group: g, id: 'panel', radius: 0.14 });
  C.iconCircle(ctx, 'question', body.x + 0.2, body.y + (qh - 0.58) / 2, 0.58, ctx.tone('blue').fg, { group: g });
  C.text(ctx, c.question, { x: body.x + 0.98, y: body.y + 0.08, w: body.w - 1.18, h: qh - 0.16 }, {
    size: 16, min: 11, bold: true, color: ctx.c.text, accent: ctx.c.primary, valign: 'middle', group: g, id: 'question', face: ctx.theme.fonts.heading,
  });
  const top = body.y + qh + 0.25;
  const avail = body.y + body.h - top;
  const cols = 2;
  const rows = Math.ceil(opts.length / cols);
  const gap = 0.2;
  const ow = (body.w - gap) / 2;
  const oh = Math.min(0.95, (avail - gap * (rows - 1)) / rows);
  const letters = 'ABCD';
  opts.forEach((o, i) => {
    const x = body.x + (i % cols) * (ow + gap);
    const y = top + Math.floor(i / cols) * (oh + gap);
    const go = `opt${i}`;
    const tone = ctx.tone('grey');
    C.panel(ctx, { x, y, w: ow, h: oh }, { fill: 'FFFFFF', line: tone.border, group: go, id: 'card', shadow: true });
    C.badge(ctx, letters[i], x + 0.18, y + (oh - 0.44) / 2, 0.44, ctx.tone(toneAt(ctx, i)).fg, { group: go });
    C.text(ctx, o.text, { x: x + 0.78, y: y + 0.08, w: ow - 0.96, h: oh - 0.16 }, { size: 14, min: 10, valign: 'middle', accent: ctx.c.primary, group: go, id: 'text' });
  });
}

module.exports = { objectives, scenario, concept, explanation, predict, recap, knowledge_check: knowledgeCheck };
