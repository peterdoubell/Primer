import { branch, chartWindow, lowestWindings } from './model.mjs';

const colors = {
  branch: '#738995',
  selected: '#74ded3',
  lowest: '#ffbb76',
  grid: '#364b56',
  text: '#d8e6e7',
};
const number = (x) => Number(x.toPrecision(3)).toString();
export function graph(canvas, quantity, selected) {
  const { min, max, windings } = chartWindow(selected.applied, selected.n);
  const value = (n, x) => {
    const b = branch(n, x, selected.kinetic);
    return quantity === 'current' ? b.current * 1e6 : b.energy * 1e21;
  };
  // Scale around the crossings and the shown state; distant branches can leave the view.
  const offset = Math.max(1.35, Math.abs(selected.n - selected.applied));
  const ymax = 1.12 * Math.abs(value(0, offset));
  const ymin = quantity === 'current' ? -ymax : 0;
  const box = canvas.getBoundingClientRect(),
    w = box.width,
    h = box.height,
    dpr = devicePixelRatio || 1;
  if (!w || !h) return;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(canvas.width / w, 0, 0, canvas.height / h, 0, 0);
  const m = { l: 54, r: 12, t: 15, b: 39 },
    gx = (x) => m.l + ((w - m.l - m.r) * (x - min)) / (max - min),
    gy = (y) => m.t + ((h - m.t - m.b) * (ymax - y)) / (ymax - ymin);
  ctx.font = '12px system-ui';
  ctx.lineWidth = 1;
  ctx.fillStyle = colors.text;
  function line(x1, y1, x2, y2, color) {
    ctx.strokeStyle = color;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }
  ctx.textAlign = 'right';
  for (const y of [ymin, (ymin + ymax) / 2, ymax]) {
    line(m.l, gy(y), w - m.r, gy(y), colors.grid);
    ctx.fillText(number(y), m.l - 6, gy(y) + 4);
  }
  ctx.textAlign = 'center';
  for (let i = min; i <= max; i += 0.5) {
    line(gx(i), m.t, gx(i), h - m.b, colors.grid);
    if (i === Math.round(i) || w > 400) ctx.fillText(String(i), gx(i), h - m.b + 15);
  }
  ctx.fillText('Applied flux  Φa / Φ₀', (w + m.l - m.r) / 2, h - 5);
  function curve(n, a, b, color, width, dash = []) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.beginPath();
    for (let i = 0; i <= 80; i++) {
      const x = a + ((b - a) * i) / 80,
        y = value(n, x);
      if (i === 0) ctx.moveTo(gx(x), gy(y));
      else ctx.lineTo(gx(x), gy(y));
    }
    ctx.stroke();
    ctx.setLineDash([]);
  }
  ctx.save();
  ctx.beginPath();
  ctx.rect(m.l - 2, m.t - 4, w - m.l - m.r + 4, h - m.t - m.b + 8);
  ctx.clip();
  for (const n of windings) curve(n, min, max, colors.branch, 1.1);
  curve(selected.n, min, max, colors.selected, 2.15);
  // End each equilibrium-current segment at its own half-integers; the two endpoints differ.
  for (const n of windings) {
    const a = Math.max(min, n - 0.5),
      b = Math.min(max, n + 0.5);
    if (a < b) curve(n, a, b, colors.lowest, 2.8, [5, 3]);
  }
  ctx.lineWidth = 1;
  ctx.setLineDash([2, 3]);
  line(gx(selected.applied), m.t, gx(selected.applied), h - m.b, '#bdccd2');
  ctx.setLineDash([]);
  if (quantity === 'current') {
    for (const n of lowestWindings(selected.applied)) {
      ctx.fillStyle = colors.lowest;
      ctx.beginPath();
      ctx.arc(gx(selected.applied), gy(value(n, selected.applied)), 5.5, 0, 2 * Math.PI);
      ctx.fill();
    }
  }
  ctx.beginPath();
  ctx.arc(gx(selected.applied), gy(value(selected.n, selected.applied)), 3.3, 0, 2 * Math.PI);
  ctx.fillStyle = colors.selected;
  ctx.fill();
  ctx.restore();
  const axis = quantity === 'current' ? 'current in microamperes' : 'energy in zeptojoules';
  canvas.setAttribute(
    'aria-label',
    'Winding branches versus applied flux from ' +
      min +
      ' to ' +
      max +
      ' quanta; ' +
      axis +
      '. Shown winding ' +
      selected.n +
      ' has value ' +
      number(value(selected.n, selected.applied)) +
      '. The table gives local branch values.'
  );
}
