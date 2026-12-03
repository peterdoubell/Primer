import { DENOMINATOR, Q } from './model.mjs';
const bg = [247, 248, 241],
  negative = [120, 75, 153],
  neutral = [224, 230, 219],
  positive = [15, 132, 130];
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const signedColor = (v) => mix(neutral, v < 0 ? negative : positive, Math.min(1, Math.abs(v)));
const length = Math.hypot;

export function drawScene(canvas, mesh, { yaw, pitch, face, edge }) {
  const ctx = canvas.getContext('2d');
  const width = (canvas.width = Math.max(
    1,
    Math.round(canvas.clientWidth * Math.min(devicePixelRatio || 1, 1.5))
  ));
  const height = (canvas.height = Math.max(1, Math.round(width * 0.65)));
  const ui = width / canvas.clientWidth;
  const rad = Math.PI / 180,
    a = yaw * rad,
    b = pitch * rad;
  function camera([x, y, z]) {
    const u = Math.cos(a) * x + Math.sin(a) * y,
      back = -Math.sin(a) * x + Math.cos(a) * y;
    return [u, -(Math.sin(b) * back + Math.cos(b) * z), -Math.cos(b) * back + Math.sin(b) * z];
  }
  const raw = mesh.vertices.map((v) => camera(v.map((k) => k / Q)));
  const x = raw.map((p) => p[0]),
    y = raw.map((p) => p[1]),
    x0 = Math.min(...x),
    x1 = Math.max(...x),
    y0 = Math.min(...y),
    y1 = Math.max(...y);
  const scale = Math.min(
    (width - 65 * ui) / (x1 - x0),
    (height - 54 * ui) / Math.max(y1 - y0, 0.2)
  );
  const screen = ([u, v, d]) => [
    (u - (x0 + x1) / 2) * scale + width / 2,
    (v - (y0 + y1) / 2) * scale + height / 2,
    d
  ];
  const projected = raw.map(screen);
  const pixels = ctx.createImageData(width, height),
    data = pixels.data;
  const depth = new Float32Array(width * height).fill(-Infinity),
    pick = new Int16Array(width * height).fill(-1);
  for (let i = 0; i < data.length; i += 4) {
    data[i] = bg[0];
    data[i + 1] = bg[1];
    data[i + 2] = bg[2];
    data[i + 3] = 255;
  }
  const densities = mesh.faces.map(
    (f) => f.flux / DENOMINATOR / (length(...f.area2) / (2 * Q * Q))
  );
  const maximum = Math.max(...densities.map(Math.abs));
  mesh.faces.forEach((f, id) => {
    const [p, q, r] = f.ids.map((k) => projected[k]);
    const area = (q[1] - r[1]) * (p[0] - r[0]) + (r[0] - q[0]) * (p[1] - r[1]);
    if (Math.abs(area) < 1e-8) return;
    const color = signedColor(maximum ? densities[id] / maximum : 0),
      grid = mix(color, [50, 77, 72], 0.42);
    const side = [
      length(q[0] - r[0], q[1] - r[1]),
      length(p[0] - r[0], p[1] - r[1]),
      length(p[0] - q[0], p[1] - q[1])
    ];
    const xmin = Math.max(0, Math.floor(Math.min(p[0], q[0], r[0]))),
      xmax = Math.min(width - 1, Math.ceil(Math.max(p[0], q[0], r[0])));
    const ymin = Math.max(0, Math.floor(Math.min(p[1], q[1], r[1]))),
      ymax = Math.min(height - 1, Math.ceil(Math.max(p[1], q[1], r[1])));
    for (let j = ymin; j <= ymax; j++)
      for (let i = xmin; i <= xmax; i++) {
        const rx = i + 0.5 - r[0],
          ry = j + 0.5 - r[1];
        const u = ((q[1] - r[1]) * rx + (r[0] - q[0]) * ry) / area;
        const v = ((r[1] - p[1]) * rx + (p[0] - r[0]) * ry) / area,
          w = 1 - u - v;
        if (Math.min(u, v, w) < -1e-8) continue;
        const k = i + j * width,
          d = u * p[2] + v * q[2] + w * r[2];
        if (d < depth[k]) continue;
        depth[k] = d;
        pick[k] = id;
        const dist = Math.abs(area) * Math.min(u / side[0], v / side[1], w / side[2]);
        const col = dist < 0.55 * ui ? grid : color,
          off = 4 * k;
        data[off] = col[0];
        data[off + 1] = col[1];
        data[off + 2] = col[2];
      }
  });
  ctx.putImageData(pixels, 0, 0);
  function segment(p, q, color, weight, arrow = false, overlay = false) {
    const dx = q[0] - p[0],
      dy = q[1] - p[1],
      len = length(dx, dy);
    if (len < 1) return;
    const dz = q[2] - p[2],
      steps = Math.ceil(len / (2 * ui));
    function visible(t) {
      const i = Math.floor(p[0] + dx * t),
        j = Math.floor(p[1] + dy * t);
      return overlay || p[2] + dz * t + 0.06 >= depth[j * width + i];
    }
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = weight * ui;
    ctx.lineCap = 'round';
    ctx.beginPath();
    let pen = false;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps,
        xx = p[0] + dx * t,
        yy = p[1] + dy * t;
      if (!visible(t)) {
        pen = false;
        continue;
      }
      if (pen) ctx.lineTo(xx, yy);
      else ctx.moveTo(xx, yy);
      pen = true;
    }
    ctx.stroke();
    if (!arrow || !visible(0.64)) return;
    const px = p[0] + 0.64 * dx,
      py = p[1] + 0.64 * dy,
      s = Math.min(7 * ui, 0.32 * len),
      ux = dx / len,
      uy = dy / len;
    ctx.beginPath();
    ctx.moveTo(px + s * ux, py + s * uy);
    ctx.lineTo(px - s * ux + s * 0.72 * uy, py - s * uy - s * 0.72 * ux);
    ctx.lineTo(px - s * ux - s * 0.72 * uy, py - s * uy + s * 0.72 * ux);
    ctx.closePath();
    ctx.fill();
  }
  for (const [k, loop] of mesh.loops.entries())
    loop.steps.forEach((u, i) =>
      segment(projected[u.a], projected[u.b], k ? '#593070' : '#075e63', 2.5, i % 2 === 0)
    );
  const f = mesh.faces[face],
    selected = f.uses[edge];
  // Draw a focused face through the surface to keep keyboard-selected hidden faces inspectable.
  for (const u of f.uses) segment(projected[u.a], projected[u.b], '#3a3325', 2, false, true);
  segment(projected[selected.a], projected[selected.b], '#c14b13', 3, true, true);
  const center = [0, 1, 2].map((k) => f.ids.reduce((s, i) => s + mesh.vertices[i][k], 0) / (3 * Q));
  const norm = length(...f.area2),
    tip = center.map((v, k) => v + (0.72 * f.area2[k]) / norm);
  segment(screen(camera(center)), screen(camera(tip)), '#332a70', 2.2, true, true);
  ctx.font = '600 ' + 12 * ui + 'px system-ui';
  ctx.textAlign = 'center';
  const base = [33 * ui, height - 32 * ui, 0];
  for (const [label, vec] of [
    ['x', [1, 0, 0]],
    ['y', [0, 1, 0]],
    ['z', [0, 0, 1]]
  ]) {
    const [u, v] = camera(vec),
      tip = [base[0] + 21 * ui * u, base[1] + 21 * ui * v, 0];
    if (length(u, v) < 0.2) continue;
    segment(base, tip, '#3d514c', 1.4, false, true);
    ctx.fillStyle = '#263c37';
    ctx.fillText(label, base[0] + 28 * ui * u, base[1] + 28 * ui * v + 4 * ui);
  }
  return {
    maximum,
    pickAt(x, y) {
      const i = Math.floor(x * ui),
        j = Math.floor(y * ui);
      return i >= 0 && j >= 0 && i < width && j < height ? pick[j * width + i] : -1;
    }
  };
}
