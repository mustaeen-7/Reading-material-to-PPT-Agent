'use strict';
/**
 * Text measurement, rich-text parsing and fitting.
 *
 * Widths come from real font advance widths (fonts/metrics.json, generated from the TTFs), so
 * wrapping is predicted before PowerPoint opens the file. The QA stage then measures the real
 * rendered bounds through PowerPoint and corrects any remaining overflow.
 */
const path = require('path');
const METRICS = require(path.join(__dirname, '..', 'fonts', 'metrics.json'));

// Line height as a multiple of font size for "single" spacing in PowerPoint (calibrated via COM).
const LINE_HEIGHT = { Montserrat: 1.2, 'Montserrat SemiBold': 1.2, Consolas: 1.2, Calibri: 1.2 };

function fontKey(face, bold) {
  if (bold && METRICS[`${face}|bold`]) return `${face}|bold`;
  if (METRICS[face]) return face;
  return 'Montserrat';
}

function charWidth(table, ch) {
  const w = table[ch];
  if (w !== undefined) return w;
  return table['n'] || 560; // reasonable average for unknown glyphs
}

/** Width in inches of a string at size pt. */
function textWidth(str, face, sizePt, bold) {
  const table = METRICS[fontKey(face, bold)];
  let units = 0;
  for (const ch of str) units += charWidth(table, ch);
  return (units / 1000) * sizePt / 72;
}

/**
 * Parse inline markup: **bold** (accent colour) and `code` into runs.
 * Returns [{text, bold, code}]
 */
/** Keep numbers together with their units / GPIO numbers (non-breaking space). */
function glue(str) {
  return str
    .replace(/(\d) (V|mV|mA|µA|uA|nA|A|kΩ|Ω|ms|s|Hz|kHz|MHz|%|°C|W)(?![\w])/g, '$1 $2')
    .replace(/\b(GPIO|pin|Pin) (\d+)/g, '$1 $2');
}

function parseRich(s) {
  const runs = [];
  if (s === null || s === undefined) return runs;
  s = glue(String(s));
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let m;
  const str = String(s);
  while ((m = re.exec(str)) !== null) {
    if (m.index > last) runs.push({ text: str.slice(last, m.index), bold: false, code: false });
    const tok = m[0];
    if (tok.startsWith('**')) {
      // code spans inside bold text: keep them as (bold) code runs instead of showing literal backticks
      tok.slice(2, -2).split(/(`[^`]+`)/).filter(x => x).forEach(x => (x.startsWith('`') && x.endsWith('`') && x.length > 2
        ? runs.push({ text: x.slice(1, -1), bold: true, code: true })
        : runs.push({ text: x, bold: true, code: false })));
    }
    else runs.push({ text: tok.slice(1, -1), bold: false, code: true });
    last = m.index + tok.length;
  }
  if (last < str.length) runs.push({ text: str.slice(last), bold: false, code: false });
  // strip stray single asterisks used as emphasis
  return runs.map(r => (r.code ? r : { ...r, text: r.text.replace(/(^|\s)\*(\S[^*]*\S|\S)\*(?=\s|$|[.,;:!?])/g, '$1$2') }));
}

function plainOf(s) {
  return parseRich(s).map(r => r.text).join('');
}

/**
 * Word-wrap rich runs into lines for a given width. Returns number of lines and overlong flag.
 * opts: {face, size, bold, codeFace}
 */
function wrapRuns(runs, widthIn, opts) {
  // tokenise into words carrying their own style; spaces belong to the preceding token
  const tokens = [];
  for (const r of runs) {
    const face = r.code ? opts.codeFace : opts.face;
    const bold = r.code ? false : (opts.bold || r.bold);
    const sizeAdj = r.code ? opts.size * 0.95 : opts.size;
    const parts = r.text.split(/([ \t\n]+)/);
    for (const p of parts) {
      if (p === '') continue;
      if (/^[ \t\n]+$/.test(p)) {
        if (p.includes('\n')) { tokens.push({ br: true }); continue; }
        tokens.push({ space: true, w: textWidth(' ', face, sizeAdj, bold) });
      } else {
        tokens.push({ w: textWidth(p, face, sizeAdj, bold), text: p });
      }
    }
  }
  let lines = 1;
  let cur = 0;
  let overlong = false;
  let maxLine = 0;
  for (let i = 0; i < tokens.length; i++) {
    const t = tokens[i];
    if (t.br) { lines++; cur = 0; continue; }
    if (t.space) { cur += t.w; continue; }
    if (t.w > widthIn) {
      overlong = true; // a single word wider than the box: PowerPoint breaks it mid-word
      const extra = Math.ceil(t.w / widthIn) - 1;
      if (cur > 0) lines++;
      lines += extra;
      cur = t.w - extra * widthIn;
      continue;
    }
    if (cur > 0 && cur + t.w > widthIn) {
      lines++;
      cur = t.w;
    } else {
      cur += t.w;
    }
    maxLine = Math.max(maxLine, cur);
  }
  return { lines, overlong, maxLine };
}

/**
 * Height (inches) of a list of paragraphs (each a rich string) at a font size.
 * opts: {face, codeFace, bold, size, lineSpacing (multiple), paraSpace (pt)}
 */
function measureParagraphs(paras, widthIn, opts) {
  const lh = (LINE_HEIGHT[opts.face] || 1.22) * (opts.lineSpacing || 1.0);
  let h = 0;
  let lines = 0;
  let overlong = false;
  let maxLine = 0;
  paras.forEach((p, i) => {
    const w = wrapRuns(parseRich(p), widthIn, opts);
    lines += w.lines;
    overlong = overlong || w.overlong;
    maxLine = Math.max(maxLine, w.maxLine);
    h += w.lines * opts.size * lh / 72;
    if (i > 0) h += (opts.paraSpace || 0) / 72;
  });
  return { height: h, lines, overlong, maxLine };
}

/**
 * Largest font size in [min, max] (0.5pt steps) at which paragraphs fit the box.
 * Returns {size, fits, height, lines}.
 */
function fitParagraphs(paras, w, h, opts) {
  const max = opts.max;
  const min = opts.min;
  const safety = opts.safety || 0.97;
  let best = null;
  for (let s = max; s >= min - 1e-9; s -= 0.5) {
    const m = measureParagraphs(paras, w * safety, { ...opts, size: s });
    best = { size: s, fits: m.height <= h && !m.overlong, height: m.height, lines: m.lines };
    if (best.fits) return best;
  }
  return best;
}

module.exports = { glue, textWidth, parseRich, plainOf, wrapRuns, measureParagraphs, fitParagraphs, LINE_HEIGHT, METRICS };
