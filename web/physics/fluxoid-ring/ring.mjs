const TAU = 2 * Math.PI;
const unit = (x, y, z) => ({ x, y, z });
const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
function torus(a, b) {
  const tube = 0.095,
    radius = 1 + tube * Math.cos(b);
  return unit(radius * Math.cos(a), radius * Math.sin(a), tube * Math.sin(b));
}
// A parametrised torus projected onto the screen. Normals determine illumination;
// sorting polygons and line segments by camera depth preserves the loop's opening.
export function drawRing(canvas, s, view) {
  const rect = canvas.getBoundingClientRect(),
    w = rect.width,
    h = rect.height,
    dpr = devicePixelRatio || 1;
  if (!w || !h) return;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(canvas.width / w, 0, 0, canvas.height / h, 0, 0);
  const yaw = (view.yaw * Math.PI) / 180,
    el = (view.elevation * Math.PI) / 180,
    scale = Math.min(w * 0.37, h * 0.41);
  const cx = w / 2,
    cy = h * 0.5;
  function project(p) {
    const x = p.x * Math.cos(yaw) - p.y * Math.sin(yaw),
      y = p.x * Math.sin(yaw) + p.y * Math.cos(yaw);
    return {
      x: cx + scale * x,
      y: cy - scale * (y * Math.sin(el) + p.z * Math.cos(el)),
      d: -y * Math.cos(el) + p.z * Math.sin(el),
    };
  }
  const pieces = [];
  const line = (nodes, color, width, head = false) => {
    const q = nodes.map(project);
    pieces.push({ q, color, width, head, depth: q.reduce((a, p) => a + p.d, 0) / q.length });
  };
  const segments = 96,
    rings = 14;
  for (let i = 0; i < segments; i++) {
    const a = (i * TAU) / segments,
      aa = ((i + 1) * TAU) / segments,
      ac = (a + aa) / 2;
    for (let j = 0; j < rings; j++) {
      const b = (j * TAU) / rings,
        bb = ((j + 1) * TAU) / rings,
        bc = (b + bb) / 2;
      const q = [torus(a, b), torus(aa, b), torus(aa, bb), torus(a, bb)].map(project);
      const light =
        0.5 +
        0.5 * (0.35 * Math.cos(ac) * Math.cos(bc) - 0.45 * Math.sin(ac) * Math.cos(bc) + 0.82 * Math.sin(bc));
      const hue = ((((s.n * ac * 180) / Math.PI + 188) % 360) + 360) % 360;
      pieces.push({
        q,
        color: 'hsl(' + hue + ' 62% ' + (23 + 34 * light) + '%)',
        depth: q.reduce((t, v) => t + v.d, 0) / 4,
      });
    }
  }
  if (s.applied !== 0) {
    const dir = Math.sign(s.applied),
      height = 0.35 + 0.36 * Math.sqrt(Math.abs(s.applied) / 5);
    for (const x of [-0.34, 0.34])
      for (const y of [-0.2, 0.2]) {
        // Break the shaft at the ring plane for consistent depth ordering.
        line([unit(x, y, -dir * height), unit(x, y, 0)], '#ffa961', 1.7);
        line([unit(x, y, 0), unit(x, y, dir * height)], '#ffa961', 1.7, true);
      }
  }
  if (s.current !== 0) {
    const dir = Math.sign(s.current),
      r = 1.23;
    for (const origin of [-0.58 * Math.PI, 0.42 * Math.PI]) {
      const points = Array.from({ length: 20 }, (_, i) => {
        const a = origin + (dir * 0.68 * i) / 19;
        return unit(r * Math.cos(a), r * Math.sin(a), 0.04);
      });
      line(points, '#a3f1e2', 2.5, true);
    }
  }
  pieces.sort((a, b) => a.depth - b.depth);
  for (const { q, color, width, head } of pieces) {
    ctx.beginPath();
    ctx.moveTo(q[0].x, q[0].y);
    for (const v of q.slice(1)) ctx.lineTo(v.x, v.y);
    if (!width) {
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
      ctx.lineWidth = 0.65;
      ctx.strokeStyle = color;
      ctx.stroke();
      continue;
    }
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.strokeStyle = color;
    ctx.stroke();
    if (head) {
      const p = q.at(-1),
        prev = q.at(-2),
        ang = Math.atan2(p.y - prev.y, p.x - prev.x);
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      for (const offset of [-0.48, 0.48])
        ctx.lineTo(p.x - 8 * Math.cos(ang + offset), p.y - 8 * Math.sin(ang + offset));
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
    }
  }
  canvas.setAttribute(
    'aria-label',
    'Ring at winding ' +
      s.n +
      '. Conventional current ' +
      (s.current > 0 ? 'counterclockwise' : s.current < 0 ? 'clockwise' : 'zero') +
      ' viewed from the positive normal. Camera elevation ' +
      Math.round(view.elevation) +
      ' degrees.'
  );
}
export function orbitControls(canvas, view, draw) {
  let last = null;
  function rotate(dx, dy) {
    view.yaw = (view.yaw + dx + 360) % 360;
    view.elevation = clamp(view.elevation + dy, 12, 82);
    draw();
  }
  canvas.onpointerdown = (e) => {
    last = [e.clientX, e.clientY];
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    if (last) {
      rotate((e.clientX - last[0]) * 0.45, -(e.clientY - last[1]) * 0.35);
      last = [e.clientX, e.clientY];
    }
  };
  canvas.onpointerup = canvas.onpointercancel = () => {
    last = null;
  };
  canvas.onkeydown = (e) => {
    const d = { ArrowRight: [8, 0], ArrowLeft: [-8, 0], ArrowUp: [0, 6], ArrowDown: [0, -6] }[e.key];
    if (d) {
      e.preventDefault();
      rotate(...d);
    }
  };
}
