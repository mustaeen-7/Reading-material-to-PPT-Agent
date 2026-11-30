'use strict';
/**
 * Reusable slide components. All coordinates are inches on a 10 x 5.625 slide.
 *
 * Every element is named "role:group:id" (PowerPoint shape name) so the QA stage can tell
 * decorations from content and know which elements are *meant* to sit inside each other.
 * Roles: bg, frame, panel, text, image, icon, connector, code, table.
 */
const path = require('path');
const { textWidth, parseRich, fitParagraphs, measureParagraphs } = require('./text');
const { highlight } = require('./highlight');

const LH = 1.2; // PowerPoint single line height multiple (calibrated)

class Ctx {
  constructor(pptx, slide, theme, slideSpec, deck) {
    this.pptx = pptx;
    this.slide = slide;
    this.theme = theme;
    this.spec = slideSpec;
    this.deck = deck;
    this.elements = [];
    this.warnings = [];
    this.k = 0;
  }
  name(role, group, id) {
    this.k += 1;
    return `${role}:${group || '_'}:${id || this.k}`;
  }
  record(name, box, extra) {
    this.elements.push({ name, x: r3(box.x), y: r3(box.y), w: r3(box.w), h: r3(box.h), ...(extra || {}) });
  }
  warn(type, message, extra) {
    this.warnings.push({ type, message, ...(extra || {}) });
  }
  get c() { return this.theme.colors; }
  tone(t) { return this.theme.tones[t] || this.theme.tones.blue; }
  icon(kind) { return path.join(this.theme.assets.icons_dir, `${kind}.png`); }
}

const r3 = v => Math.round(v * 1000) / 1000;

// ------------------------------------------------------------------ text

/** Convert rich paragraphs to PptxGenJS runs. */
function toRuns(paras, o, theme) {
  const runs = [];
  paras.forEach((p, pi) => {
    const parts = parseRich(p);
    if (!parts.length) parts.push({ text: ' ', bold: false, code: false });
    parts.forEach((r, ri) => {
      const opts = {};
      if (r.code) {
        opts.fontFace = theme.fonts.code;
        opts.color = o.codeColor || o.color || theme.colors.code_text;
        opts.fontSize = Math.max(6, Math.round(o.size * 0.95 * 2) / 2);
        if (r.bold) opts.bold = true;
      } else if (r.bold) {
        opts.bold = true;
        opts.color = o.accent || o.color;
      }
      if (ri === parts.length - 1 && pi < paras.length - 1) opts.breakLine = true;
      runs.push({ text: r.text, options: opts });
    });
  });
  return runs;
}

/**
 * Fitted text box. paras: string | string[] (each a paragraph with inline markup).
 * o: {size, min, face, bold, color, accent, align, valign, paraSpace, group, id, role, italic}
 */
function text(ctx, paras, box, o = {}) {
  const t = ctx.theme;
  const list = (Array.isArray(paras) ? paras : [paras]).filter(p => p !== null && p !== undefined && p !== '');
  if (!list.length) return null;
  const face = o.face || t.fonts.body;
  const max = o.size || t.sizes.body;
  const min = Math.min(o.min || t.sizes.body_min, max);
  let fit = fitParagraphs(list, box.w, box.h, {
    face, codeFace: t.fonts.code, bold: !!o.bold, max, min, paraSpace: o.paraSpace || 0,
  });
  if (!fit.fits && min > 9) {
    // a long identifier (e.g. `navigate_to_pose`) would be broken mid-word: a slightly smaller size is better
    const smaller = fitParagraphs(list, box.w, box.h, {
      face, codeFace: t.fonts.code, bold: !!o.bold, max: min - 0.5, min: Math.max(9, min - 2), paraSpace: o.paraSpace || 0,
    });
    if (smaller.fits) fit = smaller;
  }
  const name = ctx.name(o.role || 'text', o.group, o.id);
  const runs = toRuns(list, { size: fit.size, color: o.color || t.colors.text, accent: o.accent, codeColor: o.codeColor }, t);
  ctx.slide.addText(runs, {
    x: box.x, y: box.y, w: Math.max(0.05, box.w), h: Math.max(0.05, box.h), margin: 0,
    fontFace: face, fontSize: fit.size, color: o.color || t.colors.text, bold: !!o.bold, italic: !!o.italic,
    align: o.align || 'left', valign: o.valign || 'top', paraSpaceBefore: 0,
    paraSpaceAfter: o.paraSpace || 0, objectName: name, fit: 'none',
    ...(o.fill ? { fill: { color: o.fill } } : {}),
  });
  ctx.record(name, box, { font_size: fit.size, predicted_lines: fit.lines, predicted_h: r3(fit.height), fits: fit.fits });
  if (!fit.fits) {
    ctx.warn('overflow_predicted', `Text does not fit at ${min}pt: "${list.join(' ').slice(0, 60)}"`, { element: name });
  }
  return { ...box, size: fit.size, usedH: fit.height, name };
}

/** Measure the height text would need at a fixed size for width w. */
function textHeight(ctx, paras, w, size, o = {}) {
  const list = (Array.isArray(paras) ? paras : [paras]).filter(Boolean);
  return measureParagraphs(list, w * 0.97, {
    face: o.face || ctx.theme.fonts.body, codeFace: ctx.theme.fonts.code, size, bold: !!o.bold, paraSpace: o.paraSpace || 0,
  }).height;
}

// ------------------------------------------------------------------ shapes

function panel(ctx, box, o = {}) {
  const name = ctx.name(o.role || 'panel', o.group, o.id);
  const opts = {
    x: box.x, y: box.y, w: Math.max(0.05, box.w), h: Math.max(0.05, box.h), objectName: name,
    fill: { color: o.fill || ctx.c.panel },
    line: o.line === null ? { type: 'none' } : { color: o.line || ctx.c.panel_border, width: o.lineWidth || 1 },
  };
  if (o.dash) opts.line.dashType = o.dash;
  if (o.shadow) opts.shadow = { type: 'outer', blur: 6, offset: 1.5, angle: 90, color: '94A3B8', opacity: 0.25 };
  const shape = o.shape || 'roundRect';
  if (shape === 'roundRect') opts.rectRadius = Math.min(o.radius ?? ctx.theme.geometry.radius, box.h / 2, box.w / 2);
  ctx.slide.addShape(shape, opts);
  ctx.record(name, box);
  return box;
}

/** Fully rounded label. Width grows with text unless w is given. anchor: left|center|right */
function pill(ctx, label, at, o = {}) {
  const size = o.size || 12;
  const h = at.h || 0.34;
  const tw = textWidth(label, ctx.theme.fonts.heading, size, true);
  let w = at.w || Math.min(tw + 0.36, o.maxW || 4);
  let x = at.x;
  if (o.anchor === 'center') x = at.x - w / 2;
  if (o.anchor === 'right') x = at.x - w;
  const tone = ctx.tone(o.tone || 'blue');
  const fill = o.fill || tone.fg;
  const name = ctx.name('panel', o.group, (o.id || 'pill') + '-bg');
  ctx.slide.addShape('roundRect', {
    x, y: at.y, w, h, rectRadius: h / 2, fill: { color: fill }, line: { type: 'none' }, objectName: name,
  });
  ctx.record(name, { x, y: at.y, w, h });
  const tb = { x: x + 0.08, y: at.y, w: w - 0.16, h };
  text(ctx, label, tb, {
    size, min: Math.min(9, size), bold: true, color: o.color || 'FFFFFF', align: 'center', valign: 'middle',
    face: ctx.theme.fonts.heading, group: o.group, id: (o.id || 'pill') + '-text',
  });
  return { x, y: at.y, w, h };
}

/** Coloured circle with a white glyph icon on top. */
function iconCircle(ctx, kind, x, y, d, color, o = {}) {
  const name = ctx.name('icon', o.group, (o.id || kind) + '-circle');
  ctx.slide.addShape('ellipse', { x, y, w: d, h: d, fill: { color }, line: { type: 'none' }, objectName: name });
  ctx.record(name, { x, y, w: d, h: d });
  const s = d * 0.62;
  const iname = ctx.name('icon', o.group, (o.id || kind) + '-glyph');
  ctx.slide.addImage({ path: ctx.icon(kind), x: x + (d - s) / 2, y: y + (d - s) / 2, w: s, h: s, objectName: iname });
  ctx.record(iname, { x: x + (d - s) / 2, y: y + (d - s) / 2, w: s, h: s });
}

/** Numbered circle badge. */
function badge(ctx, label, x, y, d, color, o = {}) {
  const name = ctx.name('icon', o.group, (o.id || 'badge') + '-circle');
  ctx.slide.addShape('ellipse', { x, y, w: d, h: d, fill: { color }, line: { type: 'none' }, objectName: name });
  ctx.record(name, { x, y, w: d, h: d });
  const tname = ctx.name('icon', o.group, (o.id || 'badge') + '-label');
  const size = o.size || Math.max(9, Math.round(d * 72 * 0.45));
  ctx.slide.addText(String(label), {
    x, y, w: d, h: d, margin: 0, align: 'center', valign: 'middle', fontFace: ctx.theme.fonts.heading,
    fontSize: size, bold: true, color: o.color || 'FFFFFF', objectName: tname,
  });
  ctx.record(tname, { x, y, w: d, h: d });
}

/** Straight connector with arrow head. */
function arrow(ctx, x1, y1, x2, y2, o = {}) {
  const name = ctx.name('connector', o.group, o.id);
  const line = { color: o.color || ctx.c.faint, width: o.width || 1.75 };
  if (o.head !== false) line.endArrowType = 'triangle';
  if (o.begin) line.beginArrowType = 'triangle';
  if (o.dash) line.dashType = o.dash;
  ctx.slide.addShape('line', {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.max(Math.abs(x2 - x1), 0.0001), h: Math.max(Math.abs(y2 - y1), 0.0001),
    flipH: x2 < x1, flipV: y2 < y1, line, objectName: name,
  });
  ctx.record(name, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1) });
}

/** Chevron-like arrow glyph between cards (a small native right-arrow shape). */
function arrowGlyph(ctx, x, y, w, h, color, o = {}) {
  const name = ctx.name('connector', o.group, o.id || 'arrow');
  ctx.slide.addShape(o.dir === 'down' ? 'downArrow' : 'rightArrow', {
    x, y, w, h, fill: { color }, line: { type: 'none' }, objectName: name,
  });
  ctx.record(name, { x, y, w, h });
}

// ------------------------------------------------------------------ callout

/** Insight bar: pale panel, round icon, divider and one sentence. */
function callout(ctx, co, box, o = {}) {
  if (!co || !co.text) return null;
  const c = ctx.c;
  const g = o.group || 'callout';
  panel(ctx, box, { fill: c.callout_bg, line: c.callout_border, group: g, id: 'panel', radius: 0.12 });
  const d = Math.min(box.h * 0.7, 0.5);
  const iconColor = { warning: 'E5484D', question: ctx.tone('blue').fg, next: ctx.tone('blue').fg, check: ctx.tone('green').fg, action: c.callout_icon }[co.icon] || c.callout_icon;
  iconCircle(ctx, co.icon || 'idea', box.x + 0.2, box.y + (box.h - d) / 2, d, iconColor, { group: g });
  const lx = box.x + 0.2 + d + 0.18;
  const name = ctx.name('frame', g, 'divider');
  ctx.slide.addShape('line', { x: lx, y: box.y + 0.12, w: 0.0001, h: box.h - 0.24, line: { color: c.callout_border, width: 1.25 }, objectName: name });
  text(ctx, co.text, { x: lx + 0.18, y: box.y + 0.06, w: box.x + box.w - lx - 0.38, h: box.h - 0.12 }, {
    size: o.size || ctx.theme.sizes.callout, min: 10, color: c.text, accent: c.primary, valign: 'middle', group: g, id: 'text',
  });
  return box;
}

// ------------------------------------------------------------------ image

/** Image fitted inside box preserving aspect ratio ("contain"). dims = [pxW, pxH] */
function image(ctx, imgPath, box, dims, o = {}) {
  let w = box.w;
  let h = box.h;
  if (dims && dims[0] && dims[1]) {
    const ar = dims[0] / dims[1];
    if (w / h > ar) w = h * ar; else h = w / ar;
  }
  const x = box.x + (box.w - w) / 2 + (o.alignLeft ? -(box.w - w) / 2 : 0);
  const y = box.y + (box.h - h) / 2;
  const name = ctx.name('image', o.group, o.id || 'img');
  const opts = { path: imgPath, x, y, w, h, objectName: name };
  if (o.rounding) opts.rounding = true;
  if (o.altText) opts.altText = o.altText.slice(0, 250);
  ctx.slide.addImage(opts);
  ctx.record(name, { x, y, w, h });
  return { x, y, w, h };
}

/** Placeholder shown when an illustration is unavailable: soft panel with icon + caption. */
function visualPlaceholder(ctx, box, caption, o = {}) {
  panel(ctx, box, { fill: ctx.c.panel, line: ctx.c.panel_border, dash: 'dash', group: o.group || 'ph', id: 'ph' });
  const d = 0.5;
  iconCircle(ctx, 'info', box.x + box.w / 2 - d / 2, box.y + box.h / 2 - 0.55, d, ctx.c.faint, { group: o.group || 'ph' });
  text(ctx, caption, { x: box.x + 0.25, y: box.y + box.h / 2 + 0.05, w: box.w - 0.5, h: Math.min(0.8, box.h / 2 - 0.15) }, {
    size: 11, min: 9, color: ctx.c.subtle, align: 'center', group: o.group || 'ph', id: 'ph-text', italic: true,
  });
}

// ------------------------------------------------------------------ code

/**
 * Syntax-highlighted code panel. code: {text, language, first_line}
 * Returns geometry: {lineCenterY(i), size, textBox, panel}
 */
function codeBlock(ctx, code, box, o = {}) {
  const t = ctx.theme;
  const c = t.colors;
  const g = o.group || 'code';
  const dark = !!o.dark;
  const lines = highlight(code.text, code.language);
  const n = lines.length;
  const showNums = o.lineNumbers !== false && n > 1;
  const pad = 0.16;
  const firstNo = code.first_line || 1;
  const numChars = String(firstNo + n - 1).length;
  const charW = textWidth('0', t.fonts.code, 1000, false) / 1000; // inches per pt
  const longest = Math.max(...lines.map(l => l.reduce((a, r) => a + r.text.length, 0)), 1);
  const innerH = box.h - 2 * pad;
  const innerW = box.w - 2 * pad;
  const maxSize = o.size || t.sizes.code;
  const minSize = o.min || t.sizes.code_min;
  let size = maxSize;
  for (; size >= minSize; size -= 0.5) {
    const gutter = showNums ? (numChars + 1.5) * charW * size : 0;
    const needW = longest * charW * size + gutter + (o.reserveRight || 0);
    const needH = n * size * LH / 72;
    if (needW <= innerW * 0.98 && needH <= innerH) break;
  }
  let fits = true;
  if (size < minSize) { size = minSize; fits = false; }
  const gutterW = showNums ? (numChars + 1.5) * charW * size : 0;
  const lineH = size * LH / 72;
  const blockH = n * lineH;
  // panel hugs the code (with a sensible minimum) and is centred in the available box
  let pbox = box;
  if (o.fitPanel !== false) {
    const ph = Math.min(box.h, Math.max(blockH + 2 * pad + 0.1, Math.min(1.4, box.h)));
    pbox = { x: box.x, y: box.y + (box.h - ph) / 2, w: box.w, h: ph };
  }
  panel(ctx, pbox, { fill: dark ? c.term_bg : c.code_bg, line: dark ? c.term_bar : c.code_border, group: g, id: 'panel', radius: 0.1 });
  const top = pbox.y + pad + Math.max(0, (pbox.h - 2 * pad - blockH) / 2);
  const colors = {
    keyword: c.code_keyword, type: c.code_type, function: c.code_function, constant: c.code_constant,
    number: c.code_number, string: c.code_string, comment: c.code_comment, preproc: c.code_preproc,
    plain: dark ? c.term_text : c.code_text,
  };
  if (showNums) {
    const nums = lines.map((_, i) => ({ text: String(firstNo + i), options: { breakLine: i < n - 1 } }));
    const nn = ctx.name('code', g, 'linenos');
    const nb = { x: box.x + pad, y: top, w: gutterW - 0.06, h: blockH + 0.02 };
    ctx.slide.addText(nums, { ...nb, margin: 0, fontFace: t.fonts.code, fontSize: size, color: c.code_lineno, align: 'right', valign: 'top', objectName: nn });
    ctx.record(nn, nb, { font_size: size });
  }
  const runs = [];
  lines.forEach((l, i) => {
    l.forEach((r, j) => {
      const opts = { color: colors[r.kind] || colors.plain };
      if (r.kind === 'comment') opts.italic = true;
      if (j === l.length - 1 && i < n - 1) opts.breakLine = true;
      runs.push({ text: r.text || ' ', options: opts });
    });
  });
  const tn = ctx.name('code', g, 'text');
  const tb = { x: box.x + pad + gutterW, y: top, w: innerW - gutterW, h: blockH + 0.02 };
  ctx.slide.addText(runs, { ...tb, margin: 0, fontFace: t.fonts.code, fontSize: size, color: colors.plain, valign: 'top', objectName: tn, wrap: false });
  ctx.record(tn, tb, { font_size: size, fits, lines: n });
  if (!fits) ctx.warn('code_too_large', `Code block (${n} lines, ${longest} cols) does not fit at ${minSize}pt`, { element: tn });
  return {
    size, fits, lineH, top, textX: tb.x,
    lineCenterY: i => top + (i - 0.5) * lineH,
    lineEndX: i => tb.x + (lines[i - 1] || []).reduce((a, r) => a + r.text.length, 0) * charW * size,
  };
}

/** Terminal / serial-monitor window. lines: [{kind: command|output|comment, text}] */
// number of visual rows when each row is word-wrapped at `maxChars` (display only; the text stays verbatim)
function wrappedRows(rows, maxChars) {
  let n = 0;
  for (const r of rows) {
    if (r.length <= maxChars) { n += 1; continue; }
    let line = 0;
    let rowsHere = 1;
    for (const w of r.split(' ')) {
      const add = (line ? 1 : 0) + w.length;
      if (line + add > maxChars && line > 0) { rowsHere += 1 + Math.floor(Math.max(0, w.length - 1) / maxChars); line = w.length % maxChars; }
      else line += add;
    }
    n += rowsHere;
  }
  return n;
}

/**
 * Split a long shell command at argument boundaries into bash continuation lines ("arg \" + indented next line),
 * so a file name or `name:=value` argument is never broken mid-token and the text stays copy-paste runnable.
 * A trailing "# comment" is never split (a backslash inside a comment does not continue the line): it goes on its
 * own comment row above the command. Returns [{kind, text, first}].
 */
function splitCommand(text, maxChars, promptLen) {
  let cmd = text, comment = null;
  const m = text.match(/^(.*?\S)\s+(#.*)$/);
  if (m && promptLen + text.length > maxChars) { cmd = m[1]; comment = m[2]; }
  const out = comment ? [{ kind: 'comment', text: comment, first: true }] : [];
  if (promptLen + cmd.length <= maxChars) return out.concat([{ kind: 'command', text: cmd, first: true }]);
  const toks = cmd.match(/(?:\$\([^)]*\)|[^\s"']+|"[^"]*"|'[^']*')+/g) || [cmd];   // $( ... ) stays one token
  const parts = [];
  let cur = '';
  for (const tk of toks) {
    const room = maxChars - (parts.length ? 4 : promptLen) - 2;      // indent / prompt, and the trailing " \"
    const cand = cur ? cur + ' ' + tk : tk;
    if (cur && cand.length > room) { parts.push(cur); cur = tk; } else cur = cand;
  }
  if (cur) parts.push(cur);
  return out.concat(parts.map((s, i) => ({ kind: 'command', text: (i ? '    ' : '') + s + (i < parts.length - 1 ? ' \\' : ''),
                                           first: i === 0 })));
}

/** Panel width (in) a terminal needs so its longest unbreakable command argument fits whole at `sizePt`
 *  (continuation indent, prompt and the trailing " \" included). */
function terminalMinWidth(theme, lines, sizePt, prompt = '$ ') {
  const charW = textWidth('0', theme.fonts.code, 1000, false) / 1000;
  let longest = 0;
  for (const l of lines || []) {
    if (l.kind !== 'command') continue;
    // same tokens as splitCommand: a $( ... ) substitution or a quoted argument is never broken
    const toks = (l.text || '').match(/(?:\$\([^)]*\)|[^\s"']+|"[^"]*"|'[^']*')+/g) || [];
    for (const tok of toks) longest = Math.max(longest, tok.length + Math.max(4, prompt.length) + 2);
  }
  return longest * charW * sizePt / 0.93 + 2 * 0.18 + 0.05;   // charW is inches per point
}

function displayRows(lines, maxChars, prompt) {
  const rows = [];
  for (const l of lines) {
    if (l.kind === 'command') rows.push(...splitCommand(l.text || '', maxChars, prompt.length));
    // output/comment rows: `code` markup is meaningless in a monospace panel (commands keep backticks: substitution)
    else rows.push({ kind: l.kind, text: (l.text || '').replace(/`([^`\n]+)`/g, '$1'), first: true });
  }
  return rows;
}

/** Exact height (in) a terminal window of width w needs for these lines at `size` pt (same rows as terminal()). */
function terminalNeed(ctx, lines, w, size, prompt = '$ ') {
  const charW0 = textWidth('0', ctx.theme.fonts.code, 1000, false) / 1000;
  const mc = Math.max(10, Math.floor(((w - 2 * 0.18) * 0.93) / (charW0 * size)));
  const rowText = r => (r.kind === 'command' && r.first ? prompt : '') + r.text;
  const n = wrappedRows(displayRows(lines, mc, prompt).map(rowText), mc);
  return 0.34 + 2 * 0.18 + n * size * LH / 72 + 0.12;
}

function terminal(ctx, lines, area, title, o = {}) {
  const t = ctx.theme;
  const c = t.colors;
  const g = o.group || 'term';
  const barH = 0.34;
  const pad0 = 0.18;
  const prompt = o.prompt === undefined ? '$ ' : o.prompt;
  const charW0 = textWidth('0', t.fonts.code, 1000, false) / 1000;
  const MIN_READABLE = 10.5;
  const maxCharsAt = (w, sz) => Math.max(10, Math.floor((w * 0.93) / (charW0 * sz)));   // margin for PowerPoint metrics
  const rowText = r => (r.kind === 'command' && r.first ? prompt : '') + r.text;
  // visual rows at a size: commands split at argument boundaries; other long rows word-wrap (display only)
  const vrows = (w, sz) => {
    const mc = maxCharsAt(w, sz);
    return wrappedRows(displayRows(lines, mc, prompt).map(rowText), mc);
  };
  const longestRaw = Math.max(...lines.map(l => (l.kind === 'command' ? prompt.length : 0) + (l.text || '').length), 1);
  // 1st choice: the largest readable size at which every line fits unsplit; 2nd: split commands at argument
  // boundaries at the largest readable size whose rows fit the height
  const pickSize = (w, h, start, floor) => {
    for (let s = start; s >= MIN_READABLE; s -= 0.5) {
      if (longestRaw * charW0 * s <= w * 0.98 && lines.length * s * LH / 72 <= h) return s;
    }
    // split commands must fit whole (no argument or file name broken mid-token by PowerPoint's own wrapping)
    const whole = (s) => {
      const mc = maxCharsAt(w, s);
      return displayRows(lines, mc, prompt).every(r => r.kind !== 'command' || rowText(r).length <= mc);
    };
    for (let s = start; s >= Math.max(floor, MIN_READABLE); s -= 0.5) if (whole(s) && vrows(w, s) * s * LH / 72 <= h) return s;
    let s = start;
    for (; s > floor; s -= 0.5) if (vrows(w, s) * s * LH / 72 <= h) break;
    return s;
  };
  // pick the font size first, then size the window to its content (centred in the area)
  const s0 = pickSize(area.w - 2 * pad0, area.h - barH - 2 * pad0, o.size || 13, MIN_READABLE);
  const n0 = vrows(area.w - 2 * pad0, s0);
  const wantH = barH + 2 * pad0 + n0 * s0 * LH / 72 + 0.12;
  const minH = o.minH === undefined ? 1.8 : o.minH;
  const bh = Math.min(area.h, Math.max(wantH, Math.min(minH, area.h)));
  const top = o.valignTop ? area.y : area.y + (area.h - bh) / 2;
  const box = { x: area.x, y: top, w: area.w, h: bh };
  panel(ctx, box, { fill: c.term_bg, line: c.term_bar, group: g, id: 'window', radius: 0.1 });
  const bn = ctx.name('panel', g, 'titlebar');
  ctx.slide.addShape('rect', { x: box.x + 0.02, y: box.y + 0.02, w: box.w - 0.04, h: barH, fill: { color: c.term_bar }, line: { type: 'none' }, objectName: bn });
  ctx.record(bn, { x: box.x, y: box.y, w: box.w, h: barH });
  ['FF5F57', 'FEBC2E', '28C840'].forEach((col, i) => {
    const dn = ctx.name('icon', g, 'dot' + i);
    ctx.slide.addShape('ellipse', { x: box.x + 0.16 + i * 0.2, y: box.y + 0.1, w: 0.13, h: 0.13, fill: { color: col }, line: { type: 'none' }, objectName: dn });
  });
  text(ctx, title || 'Terminal', { x: box.x + 0.9, y: box.y + 0.04, w: box.w - 1.8, h: barH - 0.06 }, {
    size: 10.5, min: 8, color: 'CBD5E1', align: 'center', valign: 'middle', group: g, id: 'title', bold: true,
  });
  // padding shrinks in small windows so the text keeps its height (at least one 10 pt row per line)
  const pad = Math.max(0.04, Math.min(0.18, (box.h - barH - lines.length * 10 * LH / 72) / 2));
  const charW = charW0;
  const innerH = box.h - barH - 2 * pad;
  const innerW = box.w - 2 * pad;
  let size = pickSize(innerW, innerH, o.size || 13, 8.5);
  let nrows = vrows(innerW, size);
  const fits = nrows * size * LH / 72 <= innerH + 0.01;
  if (!fits) { size = 8.5; nrows = vrows(innerW, size); }
  const disp = displayRows(lines, longestRaw * charW * size <= innerW * 0.98 ? 1e9 : maxCharsAt(innerW, size), prompt);
  const wrapLines = Math.max(...disp.map(r => rowText(r).length), 1) * charW * size > innerW * 0.98;
  const runs = [];
  disp.forEach((l, i) => {
    const br = i < disp.length - 1;
    if (l.kind === 'command') {
      if (prompt && l.first) runs.push({ text: prompt, options: { color: c.term_prompt, bold: true } });
      runs.push({ text: l.text || ' ', options: { color: c.term_text, bold: true, breakLine: br } });
    } else if (l.kind === 'comment') {
      runs.push({ text: l.text || ' ', options: { color: c.term_comment, italic: true, breakLine: br } });
    } else {
      runs.push({ text: l.text || ' ', options: { color: 'A5B4C8', breakLine: br } });
    }
  });
  const tn = ctx.name('code', g, 'text');
  // never a non-positive size: PowerPoint refuses to open a file with a negative extent
  const tb = { x: box.x + pad, y: box.y + barH + pad, w: Math.max(0.05, innerW), h: Math.max(0.05, Math.min(innerH, nrows * size * LH / 72 + 0.02)) };
  ctx.slide.addText(runs, { ...tb, margin: 0, fontFace: t.fonts.code, fontSize: size, valign: 'top', objectName: tn, wrap: wrapLines });
  ctx.record(tn, tb, { font_size: size, fits });
  if (!fits) ctx.warn('code_too_large', 'Terminal content does not fit', { element: tn });
  return { size, box };
}

// ------------------------------------------------------------------ table

function table(ctx, header, rows, box, o = {}) {
  const t = ctx.theme;
  const c = t.colors;
  const ncol = header.length;
  const all = [header, ...rows].map(r => Array.from({ length: ncol }, (_, i) => String(r[i] ?? '')));
  // column widths proportional to longest content (bounded)
  const est = all[0].map((_, ci) => Math.max(...all.map((r, ri) => textWidth(r[ci].replace(/[`*]/g, ''), t.fonts.body, 12, ri === 0))));
  const total = est.reduce((a, b) => a + Math.min(Math.max(b, 0.9), 4.2), 0);
  const base = est.map(e => (Math.min(Math.max(e, 0.9), 4.2) / total) * box.w);
  const cellPadX = 0.1;
  const cellPadY = 0.06;
  // every column is at least as wide as its longest single word at the size used (headers are bold), so no
  // word - typically the header of a column left empty for learners to fill - is broken mid-word
  const words = s => s.replace(/[`*]/g, '').split(/\s+/).filter(Boolean);
  const minWidths = sz => all[0].map((_, ci) => Math.max(0, ...all.map((r, ri) =>
    Math.max(0, ...words(r[ci]).map(w => textWidth(w, t.fonts.body, sz, ri === 0))))) / 0.95 + 2 * cellPadX + 0.04);
  // proportional widths, but a column below its floor is pinned to the floor and the rest share what is left
  const allocate = minW => {
    if (minW.reduce((a, b) => a + b, 0) > box.w + 1e-6) return null;
    const pinned = new Array(ncol).fill(false);
    for (let k = 0; k <= ncol; k++) {
      const fixed = minW.reduce((a, m, i) => a + (pinned[i] ? m : 0), 0);
      const freeBase = base.reduce((a, b, i) => a + (pinned[i] ? 0 : b), 0);
      if (freeBase <= 0) return minW.map(m => m / fixed * box.w);   // every column pinned: scale the floors up
      const w = base.map((b, i) => (pinned[i] ? minW[i] : b / freeBase * (box.w - fixed)));
      const under = w.map((x, i) => !pinned[i] && x < minW[i] - 1e-6);
      if (!under.some(Boolean)) return w;
      under.forEach((u, i) => { if (u) pinned[i] = true; });
    }
    return null;
  };
  let colW = base;
  let size = o.size || 16;
  let rowH = [];
  for (; size >= 9; size -= 0.5) {
    const cw = allocate(minWidths(size));
    if (!cw) continue;
    colW = cw;
    rowH = all.map((r, ri) => Math.max(...r.map((cell, ci) => textHeight(ctx, cell || ' ', colW[ci] - 2 * cellPadX, size, { bold: ri === 0 }))) + 2 * cellPadY + 0.02);
    if (rowH.reduce((a, b) => a + b, 0) <= box.h) break;
  }
  if (!rowH.length) rowH = all.map((r, ri) => Math.max(...r.map((cell, ci) => textHeight(ctx, cell || ' ', colW[ci] - 2 * cellPadX, 9, { bold: ri === 0 }))) + 2 * cellPadY + 0.02);
  const fits = size >= 9;
  if (!fits) size = 9;
  const totalH = rowH.reduce((a, b) => a + b, 0);
  const data = all.map((r, ri) => r.map((cell, ci) => {
    const isHead = ri === 0;
    const hl = o.highlightColumn === ci && !isHead;
    const fill = isHead ? c.table_header : hl ? ctx.tone('amber').bg : (ri % 2 === 0 ? c.table_row_alt : 'FFFFFF');
    const runs = toRuns([cell || ' '], { size, color: isHead ? c.table_header_text : c.text, accent: isHead ? 'FFFFFF' : c.primary }, t);
    return { text: runs, options: { fill: { color: fill }, bold: isHead, color: isHead ? c.table_header_text : c.text, valign: 'middle' } };
  }));
  const name = ctx.name('table', o.group || 'table', 'table');
  const y = box.y + (o.valignTop ? 0 : Math.max(0, (box.h - totalH) / 2));
  ctx.slide.addTable(data, {
    x: box.x, y, w: box.w, colW, rowH, fontFace: t.fonts.body, fontSize: size, margin: [cellPadY * 72, cellPadX * 72, cellPadY * 72, cellPadX * 72].map(v => Math.round(v)),
    border: { type: 'solid', color: c.table_border, pt: 0.75 }, autoPage: false, objectName: name,
  });
  ctx.record(name, { x: box.x, y, w: box.w, h: totalH }, { font_size: size, fits });
  if (!fits) ctx.warn('table_too_large', 'Table does not fit its area', { element: name });
  return { x: box.x, y, w: box.w, h: totalH, size };
}

// ------------------------------------------------------------------ frame

function frame(ctx, label, title) {
  const t = ctx.theme;
  const G = t.geometry;
  const A = t.assets;
  const add = (role, id, p, box) => {
    const name = ctx.name(role, 'frame', id);
    ctx.slide.addImage({ path: p, ...box, objectName: name });
    ctx.record(name, box);
  };
  add('frame', 'accent', A.accent_bar, G.accent_bar);
  if (label) {
    text(ctx, label, G.label, { size: t.sizes.label, min: 9, bold: true, color: t.colors.muted, face: t.fonts.heading, group: 'frame', id: 'label', role: 'frame' });
  }
  const tb = text(ctx, title, G.title, { size: t.sizes.title, min: t.sizes.title_min, bold: true, color: t.colors.primary, face: t.fonts.heading, group: 'frame', id: 'title', role: 'title', valign: 'middle' });
  if (tb && tb.usedH > G.title.h + 0.01) ctx.warn('title_too_long', `Title does not fit on one line: "${title}"`);
  add('frame', 'logo', A.logo, G.logo);
  add('frame', 'strip', A.bottom_strip, G.bottom_strip);
  if (t.footer && t.footer.slide_numbers && ctx.spec.number) {
    const name = ctx.name('frame', 'frame', 'slide-number');
    ctx.slide.addText(String(ctx.spec.number), { ...G.slide_number, margin: 0, fontFace: t.fonts.body, fontSize: t.sizes.slide_number, color: t.colors.subtle, objectName: name });
    ctx.record(name, G.slide_number);
  }
}

/** Standard content region, reserving space for a bottom callout when present. */
function contentArea(ctx, hasCallout) {
  const G = ctx.theme.geometry;
  const x = G.margin_x;
  const w = ctx.theme.slide.width - 2 * G.margin_x;
  const top = G.content_top;
  const bottom = G.content_bottom;
  if (!hasCallout) return { body: { x, y: top, w, h: bottom - top }, callout: null };
  const ch = G.callout_h;
  return {
    body: { x, y: top, w, h: bottom - top - ch - G.gap },
    callout: { x: x + 0.3, y: bottom - ch, w: w - 0.6, h: ch },
  };
}

module.exports = {
  Ctx, text, textHeight, panel, pill, iconCircle, badge, arrow, arrowGlyph, callout, image, visualPlaceholder,
  codeBlock, terminal, terminalMinWidth, terminalNeed, table, frame, contentArea, toRuns, LH,
};
