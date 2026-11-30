'use strict';
const C = require('../components');

const hasVisual = ctx => !!(ctx.spec.visual && ctx.spec.visual.path);

// ------------------------------------------------------------------ code demonstration
function code(ctx) {
  const c = ctx.spec.content;
  const src = ctx.spec.code;
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const notes = (c.annotations || []).filter(a => a && a.note).slice(0, 4);
  if (!src) {
    C.visualPlaceholder(ctx, body, 'Code unavailable');
    if (callout) C.callout(ctx, c.insight, callout);
    return;
  }
  const nLines = src.text.split('\n').length;
  if (!notes.length) {
    const w = Math.min(body.w, 7.6);
    C.codeBlock(ctx, src, { x: body.x + (body.w - w) / 2, y: body.y, w, h: body.h }, { group: 'code', size: 15 });
    if (callout) C.callout(ctx, c.insight, callout);
    return;
  }
  const codeW = 5.75;
  const geo = C.codeBlock(ctx, src, { x: body.x, y: body.y, w: codeW, h: body.h }, { group: 'code', size: 15, reserveRight: 0.5 });
  // markers at the right edge of the code panel, aligned with the annotated lines
  const d = Math.min(0.3, Math.max(0.22, geo.lineH * 1.05));
  const markerX = body.x + codeW - d - 0.1;
  const used = [];
  notes.forEach((a, i) => {
    const ln = Math.max(1, Math.min(nLines, a.line | 0));
    let cy = geo.lineCenterY(ln);
    while (used.some(u => Math.abs(u - cy) < d)) cy += d; // avoid stacking markers
    used.push(cy);
    C.badge(ctx, i + 1, markerX, cy - d / 2, d, ctx.tone(ctx.theme.tone_cycle[i]).fg, { group: 'code', id: `marker${i}`, size: 10 });
  });
  // annotation cards on the right
  const rx = body.x + codeW + 0.3;
  const rw = body.x + body.w - rx;
  const gap = 0.14;
  const ch = Math.min(1.0, (body.h - gap * (notes.length - 1)) / notes.length);
  const y0 = body.y + (body.h - (notes.length * ch + (notes.length - 1) * gap)) / 2;
  notes.forEach((a, i) => {
    const toneName = ctx.theme.tone_cycle[i];
    const tone = ctx.tone(toneName);
    const y = y0 + i * (ch + gap);
    const g = `note${i}`;
    C.panel(ctx, { x: rx, y, w: rw, h: ch }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
    C.badge(ctx, i + 1, rx + 0.14, y + (ch - 0.34) / 2, 0.34, tone.fg, { group: g, size: 11 });
    C.text(ctx, a.note, { x: rx + 0.6, y: y + 0.07, w: rw - 0.72, h: ch - 0.14 }, { size: 13, min: 10, valign: 'middle', accent: tone.text, group: g, id: 'text' });
  });
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ terminal / serial monitor
function terminal(ctx) {
  const c = ctx.spec.content;
  if ((c.expectations || []).length || (c.illustrative_output || []).length) return practicalTerminal(ctx);
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const notes = (c.notes || []).slice(0, 3);
  const serial = /serial|monitor|output|console/i.test(c.window_title || '');
  const tw = notes.length ? Math.min(body.w * 0.66, Math.max(5.6, C.terminalMinWidth(ctx.theme, c.lines, 11, '')))
    : Math.min(body.w, 7.6);
  const tx = notes.length ? body.x : body.x + (body.w - tw) / 2;
  C.terminal(ctx, c.lines || [], { x: tx, y: body.y, w: tw, h: body.h }, c.window_title, { prompt: '', size: 16 });
  if (notes.length) {
    const rx = body.x + tw + 0.3;
    const rw = body.x + body.w - rx;
    const gap = 0.16;
    const nh = Math.min(1.05, (body.h - gap * (notes.length - 1)) / notes.length);
    const y0 = body.y + (body.h - (notes.length * nh + (notes.length - 1) * gap)) / 2;
    notes.forEach((nt, i) => {
      const tone = ctx.tone(ctx.theme.tone_cycle[i]);
      const y = y0 + i * (nh + gap);
      const g = `tn${i}`;
      C.panel(ctx, { x: rx, y, w: rw, h: nh }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
      C.badge(ctx, i + 1, rx + 0.14, y + (nh - 0.34) / 2, 0.34, tone.fg, { group: g, size: 11 });
      C.text(ctx, nt, { x: rx + 0.6, y: y + 0.07, w: rw - 0.72, h: nh - 0.14 }, { size: 13, min: 10, valign: 'middle', accent: tone.text, group: g, id: 'text' });
    });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

/** Learner practical: Execute (commands) | Documented expectation - verify locally | Illustrative. */
function practicalTerminal(ctx) {
  const c = ctx.spec.content;
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const exp = (c.expectations || []).slice(0, 4);
  const ill = (c.illustrative_output || []).slice(0, 8);
  const cmds = (c.lines || []).filter(l => l.kind === 'command');
  // widen the command column when a long argument (e.g. a parameter-file path) would otherwise be broken mid-token
  const leftW = Math.min(body.w * 0.66, Math.max(5.0, C.terminalMinWidth(ctx.theme, c.lines, 11)));
  const tagH = 0.3;
  // EXECUTE
  C.pill(ctx, 'EXECUTE', { x: body.x, y: body.y, h: tagH }, { tone: 'green', size: 11, group: 'exec' });
  C.text(ctx, c.window_title || 'Terminal', { x: body.x + 1.25, y: body.y, w: leftW - 1.25, h: tagH },
    { size: 11, min: 10, color: ctx.c.subtle, valign: 'middle', group: 'exec', id: 'win' });
  const nCmd = Math.max(1, cmds.length || (c.lines || []).length);
  // the slide's own notes (setup / prerequisites / what to record) are learner-facing: with expectations on the right
  // they go under the commands (or under the expectations when a sample output takes the left column)
  const notes = exp.length ? (c.notes || []).slice(0, 3) : [];
  // notes go under the commands when, at some readable terminal size (12.5-10.5 pt, measured exactly), both the
  // commands and the notes (at >= 10.5 pt) fit; otherwise after the expectation cards on the right when they fit there;
  // otherwise wherever the notes get more room
  const shown = cmds.length ? cmds : (c.lines || []);
  const colAvail = body.h - tagH - 0.12;
  const rwEst = body.w - leftW - 0.3;
  const notesL = sz => (notes.length ? C.textHeight(ctx, notes, leftW - 0.3, sz, { paraSpace: 4 }) + 0.22 : 0);
  const notesR = sz => (notes.length ? C.textHeight(ctx, notes, rwEst - 0.3, sz, { paraSpace: 4 }) + 0.2 : 0);
  const expNeed = exp.reduce((a, t) => a + Math.max(0.48, C.textHeight(ctx, t, rwEst - 0.66, 10.5) + 0.14), 0) + 0.12 * exp.length;
  let termSize = 14, termFit = null;
  if (notes.length && !ill.length) {
    for (const sz of [12.5, 12, 11.5, 11, 10.5]) {
      const tn = C.terminalNeed(ctx, shown, leftW, sz);
      if (tn + 0.14 + notesL(10.5) <= colAvail) { termSize = sz; termFit = tn; break; }
    }
  }
  const rightFits = notes.length && expNeed + notesR(10.5) <= colAvail;
  const leftRoom = colAvail - C.terminalNeed(ctx, shown, leftW, 10.5) - 0.14 - notesL(10.5);
  const rightRoom = colAvail - expNeed - notesR(10.5);
  const notesLeft = notes.length && !ill.length && (termFit !== null || (!rightFits && leftRoom >= rightRoom));
  if (notesLeft && termFit === null) { termSize = 10.5; termFit = Math.min(C.terminalNeed(ctx, shown, leftW, 10.5), colAvail - 0.74); }
  const termNeed = C.terminalNeed(ctx, shown, leftW, 12);
  const notesH = notesLeft ? Math.max(0.6, colAvail - termFit - 0.14) : 0;
  const termH = ill.length ? Math.min(Math.max(0.66 + nCmd * 0.24, termNeed), body.h * 0.55, body.h - 2 * tagH - 0.3 - 0.9) : notesLeft ? termFit : colAvail;
  const term = C.terminal(ctx, cmds.length ? cmds : (c.lines || []), { x: body.x, y: body.y + tagH + 0.08, w: leftW, h: termH },
    c.window_title || 'Terminal', { prompt: '', size: notesLeft ? termSize : 14, group: 'exec', minH: ill.length || notesLeft ? 0.6 : 1.4, valignTop: !!ill.length || !!notesLeft });
  if (notesLeft) {
    const ny = (term && term.box ? term.box.y + term.box.h : body.y + tagH + 0.08 + termH) + 0.14;
    const nh = body.y + body.h - ny;
    C.panel(ctx, { x: body.x, y: ny, w: leftW, h: nh }, { fill: ctx.c.panel, line: ctx.c.panel_border, group: 'setup', id: 'card' });
    C.text(ctx, notes, { x: body.x + 0.15, y: ny + 0.1, w: leftW - 0.3, h: nh - 0.2 }, { size: 12.5, min: 10, paraSpace: 4, valign: 'middle', group: 'setup', id: 'text' });
  }
  // ILLUSTRATIVE (only when the reading provides a labelled sample)
  if (ill.length) {
    const iy = body.y + tagH + 0.08 + termH + 0.14;
    C.pill(ctx, 'Example output (your result may differ)', { x: body.x, y: iy, h: tagH }, { tone: 'amber', size: 11, group: 'ill', maxW: leftW });
    C.terminal(ctx, ill.map(t => ({ kind: 'output', text: t })), { x: body.x, y: iy + tagH + 0.08, w: leftW, h: body.y + body.h - (iy + tagH + 0.08) },
      'Example output', { prompt: '', size: 12, group: 'ill', minH: 0.8, valignTop: true });
  }
  // DOCUMENTED EXPECTATION - VERIFY LOCALLY
  const rx = body.x + leftW + 0.3;
  const rw = body.x + body.w - rx;
  C.pill(ctx, 'What you should see', { x: rx, y: body.y, h: tagH }, { tone: 'blue', size: 11, group: 'exp', maxW: rw });
  const items = exp.length ? exp : (c.notes || []);
  const rightNotes = notes.length && !notesLeft ? notes : [];
  const top = body.y + tagH + 0.12;
  const gap = 0.12;
  // the slide's notes (setup, target, what to record) sit in one plain panel under the expectation cards
  const rnWant = rightNotes.length ? C.textHeight(ctx, rightNotes, rw - 0.3, 11.5, { paraSpace: 4 }) + 0.22 : 0;
  const colH = body.y + body.h - top;
  const cardsMin = items.length * 0.48 + gap * Math.max(0, items.length - 1);
  const rnH = rightNotes.length ? Math.min(rnWant, Math.max(0.6, colH - cardsMin - gap)) : 0;
  const avail = colH - (rnH ? rnH + gap : 0) - gap * (items.length - 1);
  // each card is as tall as its own text needs (scaled down together when the column is short)
  const want = items.map(t => Math.max(0.48, C.textHeight(ctx, t, rw - 0.66, 11.5) + 0.14));
  const k = Math.min(1, avail / Math.max(0.01, want.reduce((a, b) => a + b, 0)));
  const hs = !rnH && items.length <= 4 && want.every(w => w <= 0.85)
    ? want.map(() => Math.min(0.85, avail / Math.max(items.length, 1))) : want.map(w => Math.min(w * k, 0.85));
  let yy = top;
  items.forEach((t, i) => {
    const ih = hs[i];
    const y = yy;
    yy += ih + gap;
    const g = `exp${i}`;
    const tone = ctx.tone('blue');
    C.panel(ctx, { x: rx, y, w: rw, h: ih }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
    C.iconCircle(ctx, 'check', rx + 0.12, y + (ih - 0.32) / 2, 0.32, tone.fg, { group: g });
    C.text(ctx, t, { x: rx + 0.56, y: y + 0.05, w: rw - 0.66, h: ih - 0.1 }, { size: 12.5, min: 10, valign: 'middle', accent: tone.text, group: g, id: 'text' });
  });
  if (rnH) {
    const nh = Math.min(body.y + body.h - yy, Math.max(rnH, rnWant));
    C.panel(ctx, { x: rx, y: yy, w: rw, h: nh }, { fill: ctx.c.panel, line: ctx.c.panel_border, group: 'setup', id: 'card' });
    C.text(ctx, rightNotes, { x: rx + 0.15, y: yy + 0.08, w: rw - 0.3, h: nh - 0.16 }, { size: 11.5, min: 10, paraSpace: 4, valign: 'middle', group: 'setup', id: 'text' });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ hands-on activity
function activity(ctx) {
  const c = ctx.spec.content;
  const steps = (c.steps || []).slice(0, 6);
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const vis = hasVisual(ctx);
  const leftW = vis ? 5.0 : body.w;
  // header row: tool chip + goal
  const chip = C.pill(ctx, c.tool || 'Practice', { x: body.x, y: body.y, h: 0.38 }, { tone: 'teal', size: 12, group: 'tool', maxW: 3.2 });
  C.text(ctx, c.goal, { x: chip.x + chip.w + 0.18, y: body.y - 0.04, w: leftW - chip.w - 0.18, h: 0.46 }, {
    size: 13.5, min: 10, bold: true, color: ctx.c.text, valign: 'middle', id: 'goal', accent: ctx.c.primary,
  });
  const top = body.y + 0.6;
  const avail = body.y + body.h - top;
  const twoCol = !vis && steps.length > 3;
  const perCol = twoCol ? Math.ceil(steps.length / 2) : steps.length;
  const colW = twoCol ? (leftW - 0.4) / 2 : leftW;
  const d = 0.4;
  // within a column each step is as tall as its text needs (a long command gets more room than a short step),
  // with at least the badge height; equal heights (up to 0.9") when everything fits comfortably
  const tw = colW - d - 0.18;
  const want = steps.map(s => Math.max(0.5, C.textHeight(ctx, s.text, tw, 12.5) + 0.12));
  const rowsY = [], rowsH = [];
  for (let col = 0; col < (twoCol ? 2 : 1); col++) {
    const idx = steps.map((_, i) => i).filter(i => (twoCol ? Math.floor(i / perCol) : 0) === col);
    const eq = Math.min(0.9, avail / perCol);
    const fitsEqual = idx.every(i => want[i] <= eq);
    const total = idx.reduce((a, i) => a + want[i], 0);
    const k = avail / Math.max(total, 0.01);
    let y = top;
    idx.forEach(i => { const h = fitsEqual ? eq : want[i] * Math.min(k, 1.25); rowsY[i] = y; rowsH[i] = h; y += h; });
  }
  steps.forEach((s, i) => {
    const col = twoCol ? Math.floor(i / perCol) : 0;
    const row = twoCol ? i % perCol : i;
    const x = body.x + col * (colW + 0.4);
    const y = rowsY[i];
    const sh = rowsH[i];
    const g = `st${i}`;
    if (row < perCol - 1 && i < steps.length - 1) {
      C.arrow(ctx, x + d / 2, y + (sh + d) / 2, x + d / 2, rowsY[i + 1] + (rowsH[i + 1] - d) / 2, { head: false, color: ctx.c.line, width: 2, group: g });
    }
    C.badge(ctx, i + 1, x, y + (sh - d) / 2, d, ctx.tone('blue').fg, { group: g });
    C.text(ctx, s.text, { x: x + d + 0.18, y: y + 0.03, w: colW - d - 0.18, h: sh - 0.06 }, {
      size: 14, min: 10, valign: 'middle', accent: ctx.c.primary, group: g, id: 'text',
    });
  });
  if (vis) {
    const v = ctx.spec.visual;
    C.image(ctx, v.path, { x: body.x + leftW + 0.3, y: body.y, w: body.w - leftW - 0.3, h: body.h }, v.dims, { group: 'visual', altText: v.alt });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ expected output & verification
function verification(ctx) {
  const c = ctx.spec.content;
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const out = (c.expected_output || []).filter(l => l !== null && l !== undefined).slice(0, 8);
  const checks = (c.checks || []).slice(0, 4);
  let rx = body.x;
  if (out.length) {
    const tw = 3.6;
    C.terminal(ctx, out.map(t => ({ kind: 'output', text: t })), { x: body.x, y: body.y, w: tw, h: body.h }, c.output_label || 'Expected output', { prompt: '', size: 15 });
    rx = body.x + tw + 0.3;
  }
  const rw = body.x + body.w - rx;
  const gap = 0.14;
  const ch = Math.min(1.0, (body.h - gap * (checks.length - 1)) / Math.max(checks.length, 1));
  const y0 = body.y + (body.h - (checks.length * ch + (checks.length - 1) * gap)) / 2;
  checks.forEach((k, i) => {
    const tone = ctx.tone(k.ok ? 'green' : 'red');
    const y = y0 + i * (ch + gap);
    const g = `chk${i}`;
    C.panel(ctx, { x: rx, y, w: rw, h: ch }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
    const d = Math.min(0.42, ch - 0.2);
    C.iconCircle(ctx, k.ok ? 'check' : 'warning', rx + 0.16, y + (ch - d) / 2, d, tone.fg, { group: g });
    const tx = rx + 0.16 + d + 0.16;
    C.text(ctx, [`**${k.observation.replace(/\*\*/g, '')}**`, k.meaning], { x: tx, y: y + 0.06, w: rx + rw - tx - 0.14, h: ch - 0.12 }, {
      size: 13, min: 10, valign: 'middle', accent: tone.text, group: g, id: 'text', paraSpace: 1,
    });
  });
  if (callout) C.callout(ctx, c.insight, callout);
}

// ------------------------------------------------------------------ troubleshooting
function troubleshooting(ctx) {
  const c = ctx.spec.content;
  const checks = (c.checks || []).slice(0, 5);
  const { body, callout } = C.contentArea(ctx, !!c.insight);
  const red = ctx.tone('red');
  const sh = 0.62;
  C.panel(ctx, { x: body.x, y: body.y, w: body.w, h: sh }, { fill: red.bg, line: red.border, group: 'symptom', id: 'panel' });
  C.iconCircle(ctx, 'warning', body.x + 0.16, body.y + 0.1, 0.42, red.fg, { group: 'symptom' });
  C.text(ctx, `**Symptom:** ${c.symptom}`, { x: body.x + 0.74, y: body.y + 0.06, w: body.w - 0.9, h: sh - 0.12 }, {
    size: 15, min: 10, valign: 'middle', accent: red.text, group: 'symptom', id: 'text',
  });
  const top = body.y + sh + 0.22;
  const n = checks.length;
  const arrowW = 0.34;
  const cw = (body.w - arrowW * (n - 1)) / n;
  const ch = body.y + body.h - top;
  checks.forEach((k, i) => {
    const tone = ctx.tone('blue');
    const x = body.x + i * (cw + arrowW);
    const g = `tc${i}`;
    C.panel(ctx, { x, y: top, w: cw, h: ch }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
    C.badge(ctx, i + 1, x + 0.14, top + 0.14, 0.36, tone.fg, { group: g, size: 11 });
    C.text(ctx, k.question, { x: x + 0.58, y: top + 0.1, w: cw - 0.7, h: 0.62 }, {
      size: 12.5, min: 9, bold: true, color: tone.text, valign: 'middle', group: g, id: 'q', face: ctx.theme.fonts.heading,
    });
    C.text(ctx, k.action, { x: x + 0.14, y: top + 0.8, w: cw - 0.28, h: ch - 0.92 }, { size: 12.5, min: 9, accent: ctx.c.primary, group: g, id: 'a' });
    if (i < n - 1) C.arrowGlyph(ctx, x + cw + 0.05, top + ch / 2 - 0.13, arrowW - 0.1, 0.26, ctx.c.sky, { group: `ta${i}` });
  });
  if (callout) C.callout(ctx, c.insight, callout);
}

module.exports = { code, terminal, activity, verification, troubleshooting };
