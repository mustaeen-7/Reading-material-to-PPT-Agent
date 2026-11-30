'use strict';
const C = require('../components');

function bg(ctx, p, id) {
  const name = ctx.name('bg', 'bg', id);
  const box = { x: 0, y: 0, w: ctx.theme.slide.width, h: ctx.theme.slide.height };
  ctx.slide.addImage({ path: p, ...box, objectName: name });
  ctx.record(name, box);
}

function logo(ctx, box) {
  const name = ctx.name('frame', 'frame', 'logo-large');
  ctx.slide.addImage({ path: ctx.theme.assets.logo, ...box, objectName: name });
  ctx.record(name, box);
}

/** WELCOME / THANK YOU style bookend. */
function bookend(ctx, word) {
  bg(ctx, ctx.theme.assets.bookend_bg, 'bookend');
  logo(ctx, { x: 3.64, y: 0.86, w: 3.33, h: 1.6 });
  C.text(ctx, word, { x: 1.0, y: 3.48, w: 8.0, h: 0.85 }, {
    size: 44, min: 28, bold: true, color: 'FFFFFF', align: 'center', valign: 'middle', face: ctx.theme.fonts.heading, id: 'word',
  });
}

function welcome(ctx) {
  bookend(ctx, ctx.spec.content.word || ctx.theme.bookends.welcome || 'WELCOME');
}

function closing(ctx) {
  bookend(ctx, ctx.spec.content.word || 'THANK YOU');
}

function moduleTitle(ctx) {
  const t = ctx.theme;
  bg(ctx, t.assets.title_bg, 'title-bg');
  C.panel(ctx, { x: 1.36, y: 1.75, w: 7.28, h: 2.12 }, { fill: 'FFFFFF', line: null, radius: 0.16, group: 'card', id: 'card' });
  logo(ctx, { x: 2.0, y: 2.44, w: 1.55, h: 0.745 });
  const sub = ctx.spec.content.subtitle;
  C.text(ctx, ctx.spec.title, { x: 4.0, y: 1.95, w: 4.3, h: sub ? 1.3 : 1.72 }, {
    size: 26, min: 16, color: t.colors.primary, align: 'center', valign: 'middle', face: t.fonts.heading, id: 'title', role: 'title', group: 'card',
  });
  if (sub) {
    C.text(ctx, sub, { x: 4.0, y: 3.3, w: 4.3, h: 0.42 }, {
      size: 12, min: 10, color: t.colors.subtle, align: 'center', valign: 'middle', id: 'subtitle', group: 'card',
    });
  }
}

function section(ctx) {
  const t = ctx.theme;
  bg(ctx, t.assets.section_bg, 'section-bg');
  const strip = ctx.name('frame', 'frame', 'strip');
  ctx.slide.addImage({ path: t.assets.bottom_strip, ...t.geometry.bottom_strip, objectName: strip });
  ctx.record(strip, t.geometry.bottom_strip);
  const c = ctx.spec.content || {};
  const hasSub = !!c.subtitle;
  C.text(ctx, ctx.spec.title, { x: 1.2, y: hasSub ? 2.05 : 2.25, w: 7.6, h: 1.1 }, {
    size: t.sizes.section_title, min: 20, color: t.colors.primary, align: 'center', valign: 'middle', face: t.fonts.heading, id: 'title', role: 'title',
  });
  if (hasSub) {
    C.text(ctx, c.subtitle, { x: 1.6, y: 3.2, w: 6.8, h: 0.5 }, { size: 15, min: 11, color: t.colors.subtle, align: 'center', id: 'subtitle' });
  }
}

module.exports = { welcome, closing, module_title: moduleTitle, section };
