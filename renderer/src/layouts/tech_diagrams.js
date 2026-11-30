'use strict';
/**
 * Native technical diagrams (all editable shapes). Geometry is precomputed by the Python
 * diagram engine and passed as ctx.spec.diagram; this file only draws it.
 * Conventions: x forward, y left, angles CCW positive; grid row 0 at the bottom.
 */
const C = require('../components');

const G = 'dg';                       // one group: diagram parts are an intended composition
const COL = {
  unknown: 'C9D2DE', free: 'FFFFFF', occupied: '1E293B', gridLine: 'AEBBCB', beam: '2F7FE0',
  hit: 'E5484D', wall: 'F59E0B', robot: '6D28D9', axis: '475569', ok: '15803D', bad: 'DC2626',
};
const LBL = 11;                       // minimum diagram label size (pt)

function line(ctx, x1, y1, x2, y2, o = {}) {
  C.arrow(ctx, x1, y1, x2, y2, { head: !!o.head, color: o.color || COL.axis, width: o.width || 1.5, dash: o.dash, group: G });
}
function label(ctx, txt, x, y, w, h, o = {}) {
  C.text(ctx, txt, { x, y, w, h }, {
    size: o.size || LBL, min: LBL, bold: !!o.bold, color: o.color || '1E293B', align: o.align || 'center',
    valign: o.valign || 'middle', group: G, id: o.id || 'lbl', face: o.code ? ctx.theme.fonts.code : undefined,
    accent: o.accent, italic: !!o.italic,
  });
}
function rect(ctx, x, y, w, h, fill, o = {}) {
  const name = ctx.name(o.role || 'panel', G, o.id || 'cell');
  const opt = { x, y, w, h, objectName: name, line: o.line === null ? { type: 'none' } : { color: o.line || COL.gridLine, width: o.lw || 0.5 } };
  opt.fill = fill ? { color: fill } : { type: 'none' };
  if (o.dash) opt.line.dashType = o.dash;
  if (o.radius) { opt.rectRadius = o.radius; ctx.slide.addShape('roundRect', opt); } else ctx.slide.addShape('rect', opt);
  ctx.record(name, { x, y, w, h });
}
function dot(ctx, x, y, d, color) {
  const name = ctx.name('icon', G, 'dot');
  ctx.slide.addShape('ellipse', { x: x - d / 2, y: y - d / 2, w: d, h: d, fill: { color }, line: { type: 'none' }, objectName: name });
  ctx.record(name, { x: x - d / 2, y: y - d / 2, w: d, h: d });
}
function robotMarker(ctx, x, y, size, headingDeg) {
  const name = ctx.name('icon', G, 'robot');
  ctx.slide.addShape('triangle', {
    x: x - size / 2, y: y - size / 2, w: size, h: size, rotate: 90 - headingDeg,
    fill: { color: COL.robot }, line: { color: 'FFFFFF', width: 1 }, objectName: name,
  });
  ctx.record(name, { x: x - size / 2, y: y - size / 2, w: size, h: size });
}
function arcLine(ctx, cx, cy, r, a0, a1, color) {          // angles in degrees, CCW, slide y down
  const n = 8;
  for (let i = 0; i < n; i++) {
    const t0 = (a0 + (a1 - a0) * i / n) * Math.PI / 180;
    const t1 = (a0 + (a1 - a0) * (i + 1) / n) * Math.PI / 180;
    line(ctx, cx + r * Math.cos(t0), cy - r * Math.sin(t0), cx + r * Math.cos(t1), cy - r * Math.sin(t1), { color, width: 1.25 });
  }
}
function legend(ctx, x, y, w, obstacleLabel) {
  const items = [['Unknown  -1', COL.unknown], ['Free  0', COL.free], ['Occupied  100', COL.occupied], [obstacleLabel || 'Real obstacle', null]];
  const iw = w / items.length;
  items.forEach(([t, col], i) => {
    const lx = x + i * iw;
    if (col) rect(ctx, lx, y + 0.06, 0.24, 0.24, col, { line: COL.gridLine, lw: 0.75, id: 'legend-swatch' });
    else rect(ctx, lx, y + 0.06, 0.24, 0.24, null, { line: COL.wall, lw: 1.5, dash: 'dash', id: 'legend-swatch' });
    label(ctx, t, lx + 0.3, y, iw - 0.32, 0.36, { align: 'left', id: 'legend' });
  });
}

// ------------------------------------------------------------------ occupancy grid
function drawGrid(ctx, g, box, opts = {}) {
  const cell = Math.min(box.w / g.cols, box.h / g.rows);
  const gw = cell * g.cols;
  const gh = cell * g.rows;
  const x0 = box.x + (box.w - gw) / 2;
  const y0 = box.y + (box.h - gh) / 2;
  const P = (x, y) => [x0 + x * cell, y0 + (g.rows - y) * cell];   // grid units -> slide inches
  const walls = new Set(g.walls.map(([c, r]) => `${c},${r}`));
  for (let r = 0; r < g.rows; r++) {
    for (let c = 0; c < g.cols; c++) {
      const v = g.cells[r][c];
      const fill = v === 100 ? COL.occupied : v === 0 ? COL.free : COL.unknown;
      rect(ctx, x0 + c * cell, y0 + (g.rows - 1 - r) * cell, cell, cell, fill);
    }
  }
  if (opts.showTruth) {            // the real obstacle (what the LiDAR can hit), dashed
    for (const key of walls) {
      const [c, r] = key.split(',').map(Number);
      rect(ctx, x0 + c * cell + 0.02, y0 + (g.rows - 1 - r) * cell + 0.02, cell - 0.04, cell - 0.04, null,
        { line: COL.wall, lw: 1.5, dash: 'dash', id: 'truth' });
    }
  }
  for (const b of g.beams) {
    const [a1, b1] = P(b.x0, b.y0);
    const [a2, b2] = P(b.x1, b.y1);
    line(ctx, a1, b1, a2, b2, { color: COL.beam, width: 1.5 });
    if (b.hit) dot(ctx, a2, b2, Math.max(0.09, cell * 0.28), COL.hit);
  }
  const [rx, ry] = P(g.robot.x, g.robot.y);
  robotMarker(ctx, rx, ry, cell * 0.8, g.robot.heading_deg);
  if (opts.behind) {
    for (const [c, r] of g.behind) {
      rect(ctx, x0 + c * cell + 0.03, y0 + (g.rows - 1 - r) * cell + 0.03, cell - 0.06, cell - 0.06, null,
        { line: '64748B', lw: 1.75, id: 'behind' });
      label(ctx, '?', x0 + c * cell, y0 + (g.rows - 1 - r) * cell, cell, cell, { bold: true, color: 'B45309', size: Math.max(LBL, cell * 40), id: 'q' });
    }
  }
  return { x0, y0, cell, gw, gh, P };
}

function gridLayout(ctx, d, area) {
  const legendH = 0.4;
  const g = { ...area, h: area.h - legendH - 0.08 };
  if (d.mode === 'before_after' && d.before) {
    const titleH = 0.34;
    const pw = (g.w - 0.6) / 2;
    const b1 = { x: g.x, y: g.y + titleH, w: pw, h: g.h - titleH };
    const b2 = { x: g.x + pw + 0.6, y: g.y + titleH, w: pw, h: g.h - titleH };
    label(ctx, 'Before the scan', b1.x, g.y, pw, titleH, { bold: true, id: 't1' });
    label(ctx, 'After one scan', b2.x, g.y, pw, titleH, { bold: true, id: 't2' });
    drawGrid(ctx, d.before, b1, { showTruth: true });
    drawGrid(ctx, d.after, b2, { showTruth: true });
    C.arrowGlyph(ctx, g.x + pw + 0.12, g.y + titleH + (g.h - titleH) / 2 - 0.15, 0.36, 0.3, ctx.c.sky, { group: G });
  } else {
    const geo = drawGrid(ctx, d.after, g, { showTruth: d.emphasis !== 'none', behind: d.emphasis === 'behind_wall' });
    if (d.emphasis === 'beam_regions') beamRegionLabels(ctx, d.after, geo, g);
  }
  legend(ctx, area.x + Math.max(0, (area.w - 6.4) / 2), area.y + area.h - legendH, Math.min(6.4, area.w), d.obstacle_label);
}

function beamRegionLabels(ctx, g, geo, box) {
  const hits = g.beams.filter(b => b.hit);
  if (!hits.length) return;
  const b = hits.reduce((p, q) => (Math.abs(q.angle_deg) < Math.abs(p.angle_deg) ? q : p));
  const [hx, hy] = geo.P(b.x1, b.y1);
  const [mx, my] = geo.P((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2);
  const right = geo.x0 + geo.gw + 0.12;
  const lw = box.x + box.w - right;
  if (lw < 1.2) return;
  const tags = [['Free: the beam passed through', my, COL.ok], ['Occupied: the beam ended here', hy, COL.hit],
    ['Unknown: hidden behind the hit', Math.min(hy + 0.55, geo.y0 + geo.gh - 0.2), '64748B']];
  tags.forEach(([t, ty, col], i) => {
    const y = Math.max(box.y, Math.min(ty - 0.2 + (i === 2 ? 0.1 : 0), box.y + box.h - 0.42));
    label(ctx, t, right + 0.1, y, lw - 0.1, 0.42, { align: 'left', color: col, bold: true, id: `tag${i}` });
  });
  line(ctx, mx, my, right + 0.08, my, { color: COL.ok, width: 1, dash: 'sysDot' });
  line(ctx, hx, hy, right + 0.08, hy, { color: COL.hit, width: 1, dash: 'sysDot' });
}

// ------------------------------------------------------------------ beam geometry (sensor frame -> map frame)
function axes(ctx, box, xr, yr, opts) {
  const sx = box.w / (xr[1] - xr[0]);
  const sy = box.h / (yr[1] - yr[0]);
  const s = Math.min(sx, sy);
  const ox = box.x + (box.w - s * (xr[1] - xr[0])) / 2 - xr[0] * s;
  const oy = box.y + (box.h + s * (yr[1] - yr[0])) / 2 + yr[0] * s;
  const P = (x, y) => [ox + x * s, oy - y * s];
  const [ax0, ay] = P(xr[0], 0); const [ax1] = P(xr[1], 0);
  const [bx, by0] = P(0, yr[0]); const [, by1] = P(0, yr[1]);
  line(ctx, ax0, ay, ax1, ay, { head: true, color: COL.axis, width: 1.5 });
  line(ctx, bx, by0, bx, by1, { head: true, color: COL.axis, width: 1.5 });
  label(ctx, opts.xLabel, ax1 + 0.04, ay - 0.15, 1.0, 0.3, { align: 'left', color: COL.axis, id: 'xl' });
  label(ctx, opts.yLabel, bx + 0.06, by1 - 0.02, 1.3, 0.3, { align: 'left', color: COL.axis, id: 'yl' });
  (opts.ticks || []).forEach(t => {
    const [tx, ty] = P(t, 0);
    line(ctx, tx, ty - 0.04, tx, ty + 0.04, { width: 1 });
    label(ctx, String(t), tx - 0.2, ty + 0.05, 0.4, 0.26, { color: '64748B', id: 'tick' });
    const [ux, uy] = P(0, t);
    if (t > 0 && t <= yr[1] - 0.2) {
      line(ctx, ux - 0.04, uy, ux + 0.04, uy, { width: 1 });
      label(ctx, String(t), ux - 0.42, uy - 0.13, 0.34, 0.26, { color: '64748B', align: 'right', id: 'tick' });
    }
  });
  return { P, s };
}

function beamLayout(ctx, d, area) {
  const titleH = 0.34;
  const eqH = 0.46;
  const compH = 0.62;                 // stacked component equations under the sensor panel
  const pw = (area.w - 0.4) / 2;
  const top = area.y + titleH;
  const ph = area.h - titleH - eqH - compH - 0.1;
  const [sx, sy] = d.sensor_point;
  const [mx, my] = d.map_point;
  // panel 1: sensor frame
  label(ctx, '1  Sensor frame (LiDAR at the origin)', area.x, area.y, pw, titleH, { bold: true, align: 'left', id: 't1' });
  const A = axes(ctx, { x: area.x + 0.15, y: top, w: pw - 1.2, h: ph }, [-0.3, Math.max(2.3, sx + 0.5)], [-0.3, Math.max(1.4, sy + 0.4)],
    { xLabel: 'x (forward)', yLabel: 'y (left)', ticks: [1, 2] });
  const [o1x, o1y] = A.P(0, 0); const [p1x, p1y] = A.P(sx, sy);
  line(ctx, p1x, p1y, p1x, o1y, { color: COL.axis, dash: 'dash', width: 1 });
  line(ctx, o1x, p1y, p1x, p1y, { color: COL.axis, dash: 'dash', width: 1 });
  line(ctx, o1x, o1y, p1x, p1y, { color: COL.beam, width: 2.25 });
  arcLine(ctx, o1x, o1y, 0.45, 0, d.angle_deg, COL.robot);
  dot(ctx, o1x, o1y, 0.14, COL.robot);
  dot(ctx, p1x, p1y, 0.14, COL.hit);
  const half = (d.angle_deg / 2) * Math.PI / 180;      // place the angle label inside the arc, below the beam
  label(ctx, `${d.angle_deg}°`, o1x + 0.62 * Math.cos(half / 1.6), o1y - 0.62 * Math.sin(half / 1.6) - 0.16, 0.5, 0.26,
    { color: COL.robot, bold: true, align: 'left', id: 'ang' });
  label(ctx, `${d.distance_m.toFixed(1)} m`, (o1x + p1x) / 2 - 0.75, (o1y + p1y) / 2 - 0.36, 0.7, 0.28, { color: COL.beam, bold: true, align: 'right', id: 'dist' });
  label(ctx, `(${sx.toFixed(2)}, ${sy.toFixed(2)})`, p1x - 0.7, p1y - 0.36, 1.4, 0.28, { bold: true, color: COL.hit, id: 'p1' });
  const eqY = top + ph + 0.06;
  label(ctx, `x = ${d.distance_m.toFixed(1)} · cos ${d.angle_deg}° = ${sx.toFixed(2)} m`, area.x + 0.15, eqY, pw - 0.3, 0.28, { code: true, size: 12, align: 'left', id: 'cx' });
  label(ctx, `y = ${d.distance_m.toFixed(1)} · sin ${d.angle_deg}° = ${sy.toFixed(2)} m`, area.x + 0.15, eqY + 0.3, pw - 0.3, 0.28, { code: true, size: 12, align: 'left', id: 'cy' });
  // panel 2: map frame
  const x2 = area.x + pw + 0.4;
  label(ctx, '2  Map frame (robot pose known)', x2, area.y, pw, titleH, { bold: true, align: 'left', id: 't2' });
  const [rx, ry] = d.robot;
  const B = axes(ctx, { x: x2 + 0.15, y: top, w: pw - 1.2, h: ph + compH }, [-0.3, Math.max(3.2, mx + 0.5)], [-0.3, Math.max(2.4, my + 0.4)],
    { xLabel: 'x (map)', yLabel: 'y (map)', ticks: [1, 2, 3] });
  const [r2x, r2y] = B.P(rx, ry); const [p2x, p2y] = B.P(mx, my);
  line(ctx, r2x, r2y, p2x, p2y, { color: COL.beam, width: 2.25 });
  robotMarker(ctx, r2x, r2y, 0.3, d.heading_deg);
  dot(ctx, p2x, p2y, 0.14, COL.hit);
  label(ctx, `robot (${rx.toFixed(1)}, ${ry.toFixed(1)}), heading ${d.heading_deg}°`, r2x - 0.4, r2y + 0.18, 2.6, 0.28, { align: 'left', color: COL.robot, id: 'rob' });
  label(ctx, `(${mx.toFixed(2)}, ${my.toFixed(2)})`, p2x - 0.7, p2y - 0.36, 1.4, 0.28, { bold: true, color: COL.hit, id: 'p2' });
  // equation strip
  const eq = d.simple_addition_valid
    ? `Map point = robot position + sensor-frame point = (${rx.toFixed(1)} + ${sx.toFixed(2)}, ${ry.toFixed(1)} + ${sy.toFixed(2)}) = (${mx.toFixed(2)}, ${my.toFixed(2)})`
    : `Map point: rotate the sensor point by the heading, add the sensor offset and the robot position = (${mx.toFixed(2)}, ${my.toFixed(2)})`;
  rect(ctx, area.x, area.y + area.h - eqH, area.w, eqH - 0.04, ctx.c.callout_bg, { line: ctx.c.callout_border, radius: 0.1, id: 'eqbg' });
  label(ctx, eq, area.x + 0.15, area.y + area.h - eqH, area.w - 0.3, eqH - 0.04, { size: 13, bold: true, color: '1E293B', id: 'eq' });
}

// ------------------------------------------------------------------ frame chain
function chainLayout(ctx, d, area) {
  const frames = [d.links[0].parent, ...d.links.map(l => l.child)];
  const n = frames.length;
  const gapW = Math.min(1.9, (area.w - n * 1.35) / Math.max(1, n - 1));
  const bw = Math.min(1.7, (area.w - gapW * (n - 1)) / n);
  const total = n * bw + (n - 1) * gapW;
  const x0 = area.x + (area.w - total) / 2;
  const bh = 0.7;
  const y = area.y + area.h / 2 - bh / 2;
  const style = {
    dynamic: { color: COL.beam, dash: undefined, note: 'changes as the robot moves' },
    static: { color: '64748B', dash: undefined, note: 'fixed mounting' },
    missing: { color: COL.bad, dash: 'dash', note: 'not published yet' },
  };
  frames.forEach((f, i) => {
    const x = x0 + i * (bw + gapW);
    rect(ctx, x, y, bw, bh, i === 0 ? 'F3EEFE' : 'EAF3FE', { line: i === 0 ? '7C3AED' : '1A73E8', lw: 1.75, radius: 0.12, id: 'frame' });
    label(ctx, f, x, y, bw, bh, { code: true, bold: true, size: 15, id: 'fname' });
  });
  d.links.forEach((l, i) => {
    const st = style[l.state] || style.dynamic;
    const xa = x0 + i * (bw + gapW) + bw + 0.04;
    const xb = x0 + (i + 1) * (bw + gapW) - 0.04;
    const ym = y + bh / 2;
    C.arrow(ctx, xa, ym, xb, ym, { color: st.color, width: 2.25, dash: st.dash, group: G });
    const lw = Math.max(gapW + bw * 0.95, 1.95);
    const lx = (xa + xb) / 2 - lw / 2;
    label(ctx, l.provider, lx, y - 0.5, lw, 0.42, { bold: true, color: st.color, id: 'prov', valign: 'bottom', code: true });
    label(ctx, st.note, lx, y + bh + 0.08, lw, 0.42, { italic: true, color: st.color, id: 'state', valign: 'top' });
  });
}

// ------------------------------------------------------------------ drift and loop closure
function driftPanel(ctx, d, box) {
  const L = box.w - 0.9;
  const sxp = box.x + 0.35;
  const syp = box.y + box.h * 0.62;
  const ang = d.visual_angle_deg * Math.PI / 180;
  const ex = sxp + L * Math.cos(ang);
  const ey = syp - L * Math.sin(ang);
  dot(ctx, sxp, syp, 0.16, COL.robot);
  label(ctx, 'start', sxp - 0.35, syp + 0.1, 0.7, 0.28, { color: COL.robot, id: 'start' });
  C.arrow(ctx, sxp, syp, sxp + L, syp, { color: COL.ok, width: 2.5, group: G });
  label(ctx, `true path: ${d.distance_m} m straight`, sxp, syp + 0.08, L, 0.3, { color: COL.ok, bold: true, id: 'true' });
  C.arrow(ctx, sxp, syp, ex, ey, { color: COL.bad, width: 2.25, dash: 'dash', group: G });
  label(ctx, `odometry estimate: ${d.heading_error_deg}° heading error`, sxp + 0.3, ey - 0.42, L - 0.3, 0.3, { color: COL.bad, bold: true, align: 'left', id: 'est' });
  line(ctx, sxp + L + 0.12, syp, sxp + L + 0.12, ey, { color: COL.axis, width: 1.25, head: true });
  label(ctx, `≈ ${d.lateral_error_m.toFixed(2)} m`, sxp + L + 0.16, (syp + ey) / 2 - 0.15, 0.8, 0.3, { bold: true, color: '1E293B', align: 'left', id: 'err' });
  label(ctx, `${d.distance_m} m × sin ${d.heading_error_deg}° ≈ ${d.lateral_error_m.toFixed(2)} m   (angle exaggerated for visibility)`,
    box.x, box.y + box.h - 0.34, box.w, 0.32, { italic: true, color: '64748B', id: 'calc' });
}

function loopPanel(ctx, box) {
  const w = Math.min(box.w - 0.6, 3.0);
  const h = Math.min(box.h - 1.0, 1.7);
  const x = box.x + (box.w - w) / 2;
  const y = box.y + 0.35;
  const sxp = x; const syp = y + h;
  // true loop returns to the start
  line(ctx, sxp, syp, x + w, syp, { color: COL.ok, width: 2.25 });
  line(ctx, x + w, syp, x + w, y, { color: COL.ok, width: 2.25 });
  line(ctx, x + w, y, x, y, { color: COL.ok, width: 2.25 });
  line(ctx, x, y, sxp, syp - 0.08, { color: COL.ok, width: 2.25, head: true });
  // drifting estimate ends away from the start
  const ex = sxp + 0.55; const ey = syp - 0.42;
  line(ctx, sxp, syp, x + w + 0.12, syp - 0.1, { color: COL.bad, width: 1.75, dash: 'dash' });
  line(ctx, x + w + 0.12, syp - 0.1, x + w + 0.3, y - 0.2, { color: COL.bad, width: 1.75, dash: 'dash' });
  line(ctx, x + w + 0.3, y - 0.2, x + 0.4, y - 0.12, { color: COL.bad, width: 1.75, dash: 'dash' });
  line(ctx, x + 0.4, y - 0.12, ex, ey, { color: COL.bad, width: 1.75, dash: 'dash' });
  dot(ctx, sxp, syp, 0.18, COL.robot);
  dot(ctx, ex, ey, 0.14, COL.bad);
  C.arrow(ctx, ex, ey, sxp + 0.07, syp - 0.07, { color: '1A73E8', width: 2.5, group: G });
  label(ctx, 'known place', sxp - 0.65, syp + 0.08, 1.3, 0.28, { color: COL.robot, bold: true, id: 'known' });
  label(ctx, '→ loop closure: pulled back to the known place', box.x, syp + 0.36, box.w, 0.32,
    { color: '1A73E8', bold: true, id: 'lc' });
  label(ctx, 'true path', x + w / 2 - 0.6, syp + 0.06, 1.2, 0.28, { color: COL.ok, id: 'tp' });
  label(ctx, 'drifting estimate', x + w - 1.1, y - 0.55, 1.9, 0.28, { color: COL.bad, id: 'de' });
}

function loopLayout(ctx, area) {
  const w = Math.min(area.w, 6.0);
  loopPanel(ctx, { x: area.x + (area.w - w) / 2, y: area.y + 0.15, w, h: area.h - 0.15 });
}

function driftLayout(ctx, d, area) {
  if (d.show_loop_closure) {
    const pw = (area.w - 0.4) / 2;
    label(ctx, '1  Drift accumulates', area.x, area.y, pw, 0.34, { bold: true, align: 'left', id: 't1' });
    label(ctx, '2  Revisiting a known place corrects it', area.x + pw + 0.4, area.y, pw, 0.34, { bold: true, align: 'left', id: 't2' });
    driftPanel(ctx, d, { x: area.x, y: area.y + 0.4, w: pw, h: area.h - 0.4 });
    loopPanel(ctx, { x: area.x + pw + 0.4, y: area.y + 0.4, w: pw, h: area.h - 0.4 });
  } else {
    driftPanel(ctx, d, { x: area.x + 0.5, y: area.y, w: Math.min(area.w - 1.0, 6.5), h: area.h });
  }
}

// ------------------------------------------------------------------ same reading, different poses
function poseEffectLayout(ctx, d, area) {
  const n = d.cases.length;
  const gap = 0.22;
  const pw = (area.w - gap * (n - 1)) / n;
  const capH = 0.62;
  const tones = ['blue', 'amber', 'purple'];
  // one shared scale so the panels are comparable
  const xs = d.cases.flatMap(c => [c.x, c.hit[0]]);
  const ys = d.cases.flatMap(c => [c.y, c.hit[1]]);
  const x0 = Math.min(0, ...xs) - 0.5; const x1 = Math.max(...xs) + 0.6;
  const y0 = Math.min(0, ...ys) - 0.5; const y1 = Math.max(...ys) + 0.6;
  d.cases.forEach((c, i) => {
    const px = area.x + i * (pw + gap);
    const tone = ctx.tone(tones[i % tones.length]);
    const g = `pose${i}`;
    rect(ctx, px, area.y, pw, area.h, tone.bg, { line: tone.border, lw: 1, radius: 0.12, id: 'panel' });
    label(ctx, c.label, px + 0.1, area.y + 0.06, pw - 0.2, 0.32, { bold: true, color: tone.text, id: 'ptitle' });
    const box = { x: px + 0.25, y: area.y + 0.42, w: pw - 0.5, h: area.h - 0.42 - capH - 0.06 };
    const s = Math.min(box.w / (x1 - x0), box.h / (y1 - y0));
    const ox = box.x + (box.w - s * (x1 - x0)) / 2 - x0 * s;
    const oy = box.y + (box.h + s * (y1 - y0)) / 2 + y0 * s;
    const P = (x, y) => [ox + x * s, oy - y * s];
    // light floor grid at 1 m spacing
    for (let gx = Math.ceil(x0); gx <= Math.floor(x1); gx++) {
      const [a, b0] = P(gx, y0); const [, b1] = P(gx, y1);
      line(ctx, a, b0, a, b1, { color: 'D5DEE8', width: 0.75 });
    }
    for (let gy = Math.ceil(y0); gy <= Math.floor(y1); gy++) {
      const [a0, b] = P(x0, gy); const [a1] = P(x1, gy);
      line(ctx, a0, b, a1, b, { color: 'D5DEE8', width: 0.75 });
    }
    const [rx, ry] = P(c.x, c.y); const [hx, hy] = P(c.hit[0], c.hit[1]);
    line(ctx, rx, ry, hx, hy, { color: COL.beam, width: 2.25 });
    robotMarker(ctx, rx, ry, 0.34, c.theta_deg);
    // the wall segment where the reading lands (perpendicular to the beam)
    const th = c.theta_deg * Math.PI / 180;
    const wx = -Math.sin(th) * 0.32; const wy = -Math.cos(th) * 0.32;
    line(ctx, hx - wx, hy - wy, hx + wx, hy + wy, { color: COL.occupied, width: 4 });
    dot(ctx, hx, hy, 0.13, COL.hit);
    const thetaTxt = c.theta_deg === 0 ? '0' : `${c.theta_deg}°`;
    label(ctx, `pose (${c.x.toFixed(1)}, ${c.y.toFixed(1)}, ${thetaTxt})`, px + 0.1, area.y + area.h - capH, pw - 0.2, 0.28,
      { code: true, size: 11.5, color: '1E293B', id: 'pose' });
    label(ctx, `wall at (${c.hit[0].toFixed(1)}, ${c.hit[1].toFixed(1)})`, px + 0.1, area.y + area.h - capH + 0.29, pw - 0.2, 0.28,
      { size: 11, color: COL.hit, bold: true, id: 'hit' });
  });
}

// ------------------------------------------------------------------ layout entry
function diagram(ctx) {
  const c = ctx.spec.content;
  const d = ctx.spec.diagram;
  const kind = d && d.kind;
  // the beam calculation needs the full height: its question/insight goes to the speaker notes, and the lead
  // line states the computed assumptions the calculation relies on (never model wording)
  const isBeam = kind === 'beam_geometry';
  const { body, callout } = C.contentArea(ctx, !!c.insight && !isBeam);
  const leadText = isBeam && d.assumptions ? d.assumptions : c.lead;
  // beam geometry needs the full width (its side notes go to the speaker notes); the frame chain puts notes underneath
  const notes = kind === 'beam_geometry' ? [] : (c.notes || []).slice(0, 3);
  const notesBelow = kind === 'frame_chain' && notes.length;
  const dw = notes.length && !notesBelow ? body.w - 2.75 : body.w;
  const area = { x: body.x, y: body.y, w: dw, h: notesBelow ? body.h - 1.0 : body.h };
  if (leadText) {       // one-sentence lead line above the diagram
    const leadH = 0.5;
    C.text(ctx, leadText, { x: body.x, y: body.y - 0.04, w: dw, h: leadH }, {
      size: 15, min: 11, color: '1E293B', accent: ctx.c.primary, valign: 'middle', group: 'lead', id: 'lead',
    });
    area.y += leadH + 0.08; area.h -= leadH + 0.08;
  }
  if (!d) {
    C.visualPlaceholder(ctx, area, 'Diagram unavailable');
  } else if (d.kind === 'occupancy_grid') gridLayout(ctx, d, area);
  else if (d.kind === 'beam_geometry') beamLayout(ctx, d, area);
  else if (d.kind === 'frame_chain') chainLayout(ctx, d, area);
  else if (d.kind === 'drift') driftLayout(ctx, d, area);
  else if (d.kind === 'loop_closure') loopLayout(ctx, area);
  else if (d.kind === 'pose_effect') poseEffectLayout(ctx, d, area);
  if (notesBelow) {
    const gap = 0.2;
    const nw = (body.w - gap * (notes.length - 1)) / notes.length;
    const ny = body.y + body.h - 0.9;
    notes.forEach((t, i) => {
      const tone = ctx.tone(ctx.theme.tone_cycle[i]);
      const x = body.x + i * (nw + gap);
      const g = `dn${i}`;
      C.panel(ctx, { x, y: ny, w: nw, h: 0.9 }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
      C.badge(ctx, i + 1, x + 0.12, ny + 0.29, 0.32, tone.fg, { group: g, size: 11 });
      C.text(ctx, t, { x: x + 0.54, y: ny + 0.06, w: nw - 0.64, h: 0.78 }, { size: 12, min: 10.5, valign: 'middle', accent: tone.text, group: g, id: 'text' });
    });
  } else if (notes.length) {
    const rx = body.x + dw + 0.3;
    const rw = body.x + body.w - rx;
    const gap = 0.14;
    const nh = Math.min(1.05, (body.h - gap * (notes.length - 1)) / notes.length);
    const y0 = body.y + (body.h - (notes.length * nh + (notes.length - 1) * gap)) / 2;
    notes.forEach((t, i) => {
      const tone = ctx.tone(ctx.theme.tone_cycle[i]);
      const y = y0 + i * (nh + gap);
      const g = `dn${i}`;
      C.panel(ctx, { x: rx, y, w: rw, h: nh }, { fill: tone.bg, line: tone.border, group: g, id: 'card' });
      C.badge(ctx, i + 1, rx + 0.12, y + (nh - 0.32) / 2, 0.32, tone.fg, { group: g, size: 11 });
      C.text(ctx, t, { x: rx + 0.54, y: y + 0.06, w: rw - 0.64, h: nh - 0.12 }, { size: 12.5, min: 11, valign: 'middle', accent: tone.text, group: g, id: 'text' });
    });
  }
  if (callout) C.callout(ctx, c.insight, callout);
}

module.exports = { diagram };
