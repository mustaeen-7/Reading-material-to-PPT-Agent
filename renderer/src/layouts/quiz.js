'use strict';
/**
 * QUIZ TIME slide (spec 13 and 17.5): a sky-blue panel on the left with "Quiz Time!" and the quiz name; on the right,
 * what the quiz covers, ONE objective label per line, and a real Remember sentence. No picture box: the quiz layout is
 * for text. The agent writes only this slide (title, quiz name, covered objectives); it never writes quiz questions.
 */
const C = require('../components');

function quiz(ctx) {
  const t = ctx.theme;
  const c = ctx.spec.content || {};
  const W = t.slide.width, H = t.slide.height;
  C.panel(ctx, { x: 0, y: 0, w: W / 2, h: H }, { fill: t.colors.sky, line: null, shape: 'rect', group: 'quiz', id: 'band' });
  const strip = ctx.name('frame', 'frame', 'strip');
  ctx.slide.addImage({ path: t.assets.bottom_strip, ...t.geometry.bottom_strip, objectName: strip });
  ctx.record(strip, t.geometry.bottom_strip);
  C.text(ctx, ctx.spec.title || 'Quiz Time!', { x: 0.3, y: 1.6, w: 4.4, h: 0.9 }, {
    size: 40, min: 28, bold: true, color: 'FFFFFF', align: 'left', valign: 'middle', face: t.fonts.heading, id: 'title', role: 'title', group: 'quiz',
  });
  C.text(ctx, c.quiz_name || '', { x: 0.3, y: 2.55, w: 4.4, h: 0.5 }, {
    size: 20, min: 14, color: 'FFFFFF', align: 'left', valign: 'middle', id: 'subtitle', group: 'quiz',
  });
  const covers = (c.covers || []).filter(Boolean).slice(0, 6);
  const rx = W / 2 + 0.4, rw = W / 2 - 0.8;
  if (covers.length) {
    C.text(ctx, 'This quiz covers', { x: rx, y: 0.7, w: rw, h: 0.4 }, {
      size: 16, min: 12, bold: true, color: t.colors.primary || '1B6EC2', align: 'left', valign: 'middle', id: 'covers-head', group: 'covers',
    });
    const lh = Math.min(0.55, 2.7 / covers.length);
    covers.forEach((label, i) => {
      C.text(ctx, label, { x: rx, y: 1.2 + i * lh, w: rw, h: lh }, {
        size: 18, min: 12, color: ctx.c.text, align: 'left', valign: 'middle', id: `cover${i}`, group: 'covers',
      });
    });
  }
  const rem = (c.remember || '').trim();
  if (rem) C.callout(ctx, { icon: 'idea', text: rem }, { x: rx, y: H - 1.9, w: rw, h: 0.9 }, { group: 'remember' });
}

module.exports = { quiz };
