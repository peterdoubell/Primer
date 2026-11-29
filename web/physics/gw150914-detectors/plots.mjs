import { dot, timingRing } from './model.mjs';

function setup(canvas) {
  const width = Math.max(1, canvas.clientWidth),
    height = Math.max(1, canvas.clientHeight);
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  const w = Math.round(width * ratio),
    h = Math.round(height * ratio);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(w / width, 0, 0, h / height, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.font = '12px system-ui';
  ctx.lineWidth = 1;
  return { ctx, width, height };
}
function chart(canvas, xRange, yRange, xTicks, yTicks, xName, yName) {
  const { ctx, width, height } = setup(canvas),
    left = 49,
    right = width - 12,
    top = 25,
    bottom = height - 39;
  const x = (v) => left + ((v - xRange[0]) * (right - left)) / (xRange[1] - xRange[0]);
  const y = (v) => bottom - ((v - yRange[0]) * (bottom - top)) / (yRange[1] - yRange[0]);
  ctx.fillStyle = '#d6e1ea';
  ctx.textAlign = 'left';
  ctx.fillText(yName, 7, 15);
  ctx.textAlign = 'center';
  ctx.fillText(xName, (left + right) / 2, height - 5);
  for (const v of xTicks) {
    ctx.fillText(v, x(v), bottom + 15);
    ctx.strokeStyle = '#354453';
    ctx.beginPath();
    ctx.moveTo(x(v), top);
    ctx.lineTo(x(v), bottom);
    ctx.stroke();
  }
  ctx.textAlign = 'right';
  for (const v of yTicks) {
    ctx.fillText(v, left - 5, y(v) + 4);
    ctx.strokeStyle = v === 0 ? '#637684' : '#354453';
    ctx.beginPath();
    ctx.moveTo(left, y(v));
    ctx.lineTo(right, y(v));
    ctx.stroke();
  }
  return { ctx, x, y, left, right, top, bottom, xRange, yRange };
}
function line(ctx, points, color, width = 1.4) {
  ctx.beginPath();
  points.forEach(([x, y], i) => {
    if (i) ctx.lineTo(x, y);
    else ctx.moveTo(x, y);
  });
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
}
export function traces(canvas, h, l, delay, invert, window, cursor) {
  const p = chart(
    canvas,
    [250, 460],
    [-1.5, 1.5],
    [250, 300, 350, 400, 450],
    [-1, 0, 1],
    'Time after 09:50:45 UTC (ms)',
    'Strain × 10²¹'
  );
  const g = p.ctx;
  g.save();
  g.beginPath();
  g.rect(p.left, p.top, p.right - p.left, p.bottom - p.top);
  g.clip();
  g.fillStyle = 'rgba(146,185,218,.12)';
  g.fillRect(
    p.x(1000 * window[0]),
    p.top,
    p.x(1000 * window[1]) - p.x(1000 * window[0]),
    p.bottom - p.top
  );
  for (const [trace, offset, sign, color] of [
    [l, 0, 1, '#58dcc9'],
    [h, -delay, invert ? -1 : 1, '#ffb174']
  ]) {
    g.beginPath();
    for (let i = 0; i < trace.time.length; i++) {
      const x = p.x(1000 * trace.time[i] + offset),
        y = p.y(sign * trace.strain[i]);
      if (i) g.lineTo(x, y);
      else g.moveTo(x, y);
    }
    g.strokeStyle = color;
    g.lineWidth = 1.5;
    g.stroke();
  }
  line(
    g,
    [
      [p.x(1000 * cursor), p.top],
      [p.x(1000 * cursor), p.bottom]
    ],
    '#d9e2ec',
    1
  );
  g.restore();
  return p;
}
export function correlations(canvas, data, delay, score) {
  const p = chart(
    canvas,
    [-10.2, 10.2],
    [-1, 1],
    [-10, -5, 0, 5, 10],
    [-1, 0, 1],
    'Trial Hanford delay (ms)',
    'Pearson r'
  );
  line(
    p.ctx,
    data.map((d) => [p.x(d.ms), p.y(d.r)]),
    '#8cbffe',
    2
  );
  p.ctx.fillStyle = '#ffd177';
  p.ctx.beginPath();
  p.ctx.arc(p.x(delay), p.y(score), 4, 0, 2 * Math.PI);
  p.ctx.fill();
  return p;
}
function heatColor(t) {
  const palette = [
    [12, 25, 39],
    [28, 67, 105],
    [28, 130, 145],
    [111, 194, 150],
    [255, 220, 104]
  ];
  const v = Math.min(0.999999, Math.max(0, t)) * 4,
    a = Math.floor(v),
    f = v - a;
  return 'rgb(' + palette[a].map((s, k) => Math.round(s + (palette[a + 1][k] - s) * f)).join(',') + ')';
}
export function spectrum(canvas, spec, column, bin) {
  const dt = spec.columns[1].time - spec.columns[0].time,
    df = spec.frequencies[1] - spec.frequencies[0];
  const lo = (spec.columns[0].time - dt / 2) * 1000,
    hi = (spec.columns.at(-1).time + dt / 2) * 1000;
  const p = chart(
    canvas,
    [lo, hi],
    [spec.frequencies[0] - df / 2, spec.frequencies.at(-1) + df / 2],
    [275, 300, 325, 350, 375, 400, 425, 450].filter(
      (x) => x > lo && x < hi && (canvas.clientWidth >= 450 || x % 50 === 0)
    ),
    [40, 120, 200, 280, 352],
    'Detector time (ms)',
    'Frequency (Hz)'
  );
  spec.columns.forEach((c) =>
    c.amplitudes.forEach((amp, k) => {
      const db = 20 * Math.log10(Math.max(Number.EPSILON, amp / spec.peak));
      p.ctx.fillStyle = heatColor(1 + db / 30);
      const x = p.x((c.time - dt / 2) * 1000),
        y = p.y(spec.frequencies[k] + df / 2);
      p.ctx.fillRect(
        x,
        y,
        p.x((c.time + dt / 2) * 1000) - x + 0.3,
        p.y(spec.frequencies[k] - df / 2) - y + 0.3
      );
    })
  );
  const x = p.x(spec.columns[column].time * 1000),
    y = p.y(spec.frequencies[bin]);
  p.ctx.strokeStyle = '#fff';
  p.ctx.lineWidth = 1.4;
  p.ctx.strokeRect(
    x - (p.right - p.left) / spec.columns.length / 2,
    y - (p.bottom - p.top) / spec.frequencies.length / 2,
    (p.right - p.left) / spec.columns.length,
    (p.bottom - p.top) / spec.frequencies.length
  );
  return p;
}
function lonlat(lon, lat) {
  const c = Math.cos(lat);
  return [c * Math.cos(lon), c * Math.sin(lon), Math.sin(lat)];
}
export function globe(canvas, vertices, delay, longitude, latitude) {
  const { ctx: g, width, height } = setup(canvas),
    cx = width / 2,
    cy = height / 2,
    r = Math.min(width - 40, height - 36) / 2;
  const lon = (longitude * Math.PI) / 180,
    lat = (latitude * Math.PI) / 180;
  const centre = lonlat(lon, lat),
    east = [-Math.sin(lon), Math.cos(lon), 0],
    north = [-Math.sin(lat) * Math.cos(lon), -Math.sin(lat) * Math.sin(lon), Math.cos(lat)];
  const project = (p) => [cx + r * dot(p, east), cy - r * dot(p, north), dot(p, centre)];
  const shade = g.createRadialGradient(cx - r * 0.3, cy - r * 0.35, 2, cx, cy, r);
  shade.addColorStop(0, '#294858');
  shade.addColorStop(1, '#152b39');
  g.fillStyle = shade;
  g.beginPath();
  g.arc(cx, cy, r, 0, 2 * Math.PI);
  g.fill();
  function paths(points, color, far, dash, thickness) {
    const pts = points.map(project);
    g.beginPath();
    let prev = null;
    for (const p of pts) {
      if (p[2] < 0 !== far) {
        prev = null;
        continue;
      }
      if (prev) g.lineTo(p[0], p[1]);
      else g.moveTo(p[0], p[1]);
      prev = p;
    }
    g.strokeStyle = color;
    g.setLineDash(dash);
    g.lineWidth = thickness;
    g.stroke();
    g.setLineDash([]);
  }
  for (let a = -60; a <= 60; a += 30)
    paths(
      Array.from({ length: 181 }, (_, i) => lonlat((i * Math.PI) / 90, (a * Math.PI) / 180)),
      '#486375',
      false,
      [],
      1
    );
  for (let a = -180; a < 180; a += 30)
    paths(
      Array.from({ length: 91 }, (_, i) => lonlat((a * Math.PI) / 180, ((i - 45) * Math.PI) / 90)),
      '#486375',
      false,
      [],
      1
    );
  const ring = timingRing(vertices, delay);
  paths(ring, '#9c8a65', true, [3, 4], 1.4);
  paths(ring, '#ffd177', false, [], 2.5);
  // Scale both vertices by one radius, preserving the orientation of their physical baseline.
  const earthRadius = Math.max(...Object.values(vertices).map((v) => Math.hypot(...v)));
  const sites = Object.fromEntries(
    Object.entries(vertices).map(([id, v]) => [id, project(v.map((c) => c / earthRadius))])
  );
  line(g, [sites.H, sites.L], '#e1e7ed', 1.6);
  for (const [id, color] of [
    ['H', '#ffb174'],
    ['L', '#58dcc9']
  ]) {
    const [x, y, z] = sites[id];
    g.fillStyle = color;
    g.strokeStyle = color;
    g.beginPath();
    g.arc(x, y, 4.5, 0, Math.PI * 2);
    if (z >= 0) g.fill();
    else g.stroke();
    g.fillStyle = '#eef4f7';
    g.textAlign = 'left';
    g.fillText(id + '1', x + 7, y - 6);
  }
  const [x, y, z] = project([0, 0, 1]);
  if (z >= 0) {
    g.fillStyle = '#d8e5ec';
    g.textAlign = 'center';
    g.fillText('N', x, y - 3);
  }
}
