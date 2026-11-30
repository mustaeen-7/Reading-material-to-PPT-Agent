#!/usr/bin/env node
'use strict';
/**
 * PPTX renderer. Usage: node render.js <render_spec.json> <out.pptx> [manifest.json]
 *
 * The spec is produced by the Python pipeline (content is fully decided before rendering);
 * this program only lays out and draws. It never calls an AI model.
 */
const fs = require('fs');
const path = require('path');
const PptxGenJS = require('pptxgenjs');
const C = require('./src/components');

const LAYOUTS = Object.assign({},
  require('./src/layouts/bookends'),
  require('./src/layouts/teaching'),
  require('./src/layouts/diagrams'),
  require('./src/layouts/technical'),
  require('./src/layouts/tech_diagrams'),
  require('./src/layouts/quiz'));

const FRAMELESS = new Set(['welcome', 'closing', 'module_title', 'section', 'quiz']);

function render(spec) {
  const theme = spec.theme;
  const pptx = new PptxGenJS();
  pptx.defineLayout({ name: 'WIDE', width: theme.slide.width, height: theme.slide.height });
  pptx.layout = 'WIDE';
  pptx.title = spec.meta.title || 'Presentation';
  pptx.subject = spec.meta.subject || '';
  pptx.author = spec.meta.author || 'PPT Generation Agent';
  pptx.company = spec.meta.company || '';
  pptx.theme = { headFontFace: theme.fonts.heading, bodyFontFace: theme.fonts.body };

  const manifest = { slides: [] };
  for (const s of spec.slides) {
    const slide = pptx.addSlide();
    slide.background = { color: theme.colors.background };
    const ctx = new C.Ctx(pptx, slide, theme, s, spec);
    const fn = LAYOUTS[s.layout];
    try {
      if (!fn) throw new Error(`unknown layout '${s.layout}'`);
      if (!FRAMELESS.has(s.layout)) C.frame(ctx, s.label, s.title);
      fn(ctx);
    } catch (err) {
      ctx.warn('render_error', `${err.message}`);
      process.stderr.write(`slide ${s.number} (${s.layout}): ${err.stack}\n`);
    }
    if (s.notes) slide.addNotes(s.notes);
    manifest.slides.push({ number: s.number, layout: s.layout, title: s.title, elements: ctx.elements, warnings: ctx.warnings });
  }
  return { pptx, manifest };
}

async function main() {
  const [specPath, outPath, manifestPath] = process.argv.slice(2);
  if (!specPath || !outPath) {
    process.stderr.write('usage: node render.js <render_spec.json> <out.pptx> [manifest.json]\n');
    process.exit(2);
  }
  const spec = JSON.parse(fs.readFileSync(specPath, 'utf-8'));
  const { pptx, manifest } = render(spec);
  await pptx.writeFile({ fileName: path.resolve(outPath) });
  const mp = manifestPath || outPath.replace(/\.pptx$/i, '.manifest.json');
  fs.writeFileSync(mp, JSON.stringify(manifest, null, 1));
  const nWarn = manifest.slides.reduce((a, s) => a + s.warnings.length, 0);
  process.stdout.write(JSON.stringify({ ok: true, slides: manifest.slides.length, warnings: nWarn, out: outPath }) + '\n');
}

if (require.main === module) {
  main().catch(err => { process.stderr.write(String(err.stack || err) + '\n'); process.exit(1); });
}

module.exports = { render, LAYOUTS };
