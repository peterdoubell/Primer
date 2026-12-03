function surface(canvas) {
  const width = canvas.clientWidth, height = canvas.clientHeight;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.font = '12px system-ui, sans-serif';
  return {width, height, ctx};
}

function line(ctx, start, end, color, weight = 1) {
  ctx.beginPath();
  ctx.moveTo(...start);
  ctx.lineTo(...end);
  ctx.strokeStyle = color;
  ctx.lineWidth = weight;
  ctx.stroke();
}

export function drawSpectrum(canvas, data, selected, maximum) {
  const {ctx, width, height} = surface(canvas);
  const left = 36, right = width - 13, top = 30, bottom = height - 42;
  const binWidth = (right - left) / data.groups.length;
  const max = Math.max(4, maximum);
  const order = 10 ** Math.floor(Math.log10(max / 4));
  const tick = Math.ceil(max / (4 * order)) * order;
  ctx.fillStyle = '#25403c';
  ctx.fillText('Pairs per bin', left, 16);
  for (let i = 0; i <= 4; ++i) {
    const y = bottom - (bottom - top) * i / 4;
    line(ctx, [left, y], [right, y], '#d4ded8');
    ctx.textAlign = 'right';
    ctx.fillText(String(tick * i), left - 5, y + 4);
  }
  for (const [i, group] of data.groups.entries()) {
    const x = left + i * binWidth;
    if (i === selected) {
      ctx.fillStyle = '#fae1ac';
      ctx.fillRect(x, top, binWidth, bottom - top);
    }
    const bar = (bottom - top) * group.length / (4 * tick);
    ctx.fillStyle = i === selected ? '#83531c' : '#287468';
    ctx.fillRect(x + 0.5, bottom - bar, Math.max(1, binWidth - 1), bar);
  }
  ctx.textAlign = 'center';
  ctx.fillStyle = '#25403c';
  for (let i = 0; i <= 4; ++i) {
    const value = data.low + (data.high - data.low) * i / 4;
    ctx.fillText(String(value), left + (right - left) * i / 4, bottom + 16);
  }
  ctx.fillText('Published mass (GeV/c²)', (left + right) / 2, height - 3);
  return {left, right, top, bottom, binWidth};
}

export function drawVectors(canvas, frame, yaw, pitch) {
  const {ctx, width, height} = surface(canvas);
  const origin = [width * .5, height * .47];
  const range = Math.max(...frame.muons.map(muon => Math.hypot(...muon.p)), frame.pair.length);
  const radius = Math.min(width * .38, height * .37);
  const scale = radius / range;
  const project = p => {
    const across = Math.cos(yaw) * p[0] - Math.sin(yaw) * p[1];
    const depth = Math.sin(yaw) * p[0] + Math.cos(yaw) * p[1];
    return [origin[0] + scale * across,
            origin[1] - scale * (Math.cos(pitch) * p[2] + Math.sin(pitch) * depth)];
  };
  function axis(i, length) {
    const p = [0, 0, 0];
    p[i] = length;
    return project(p);
  }
  for (let i = 0; i < 3; i++) {
    line(ctx, axis(i, -.86 * range), axis(i, .86 * range), '#587277');
    const [x, y] = axis(i, .95 * range);
    ctx.fillStyle = '#ccdbd7';
    ctx.textAlign = 'center';
    ctx.fillText(['x', 'y', 'z (beam)'][i], x, y + 4);
  }
  function arrow(p, color, dashed, label) {
    const end = project(p);
    const dx = end[0] - origin[0], dy = end[1] - origin[1];
    const length = Math.hypot(dx, dy);
    if (length < 2) return;
    ctx.setLineDash(dashed ? [5, 4] : []);
    line(ctx, origin, end, color, dashed ? 2 : 3);
    ctx.setLineDash([]);
    const angle = Math.atan2(dy, dx);
    const head = Math.min(9, length * .35);
    for (const side of [-.43, .43])
      line(ctx, end, [end[0] - head * Math.cos(angle + side), end[1] - head * Math.sin(angle + side)], color, 2.5);
    ctx.fillStyle = color;
    ctx.textAlign = 'center';
    ctx.fillText(label, end[0] + 11 * dx / length, end[1] + 11 * dy / length + 3);
  }
  arrow(frame.muons[0].p, '#73ecd5', false, '1');
  arrow(frame.muons[1].p, '#ffb479', false, '2');
  arrow(frame.pair.p, '#dfc3ff', true, 'Σ');
  ctx.fillStyle = '#f7faf5';
  ctx.beginPath();
  ctx.arc(...origin, 3, 0, 2 * Math.PI);
  ctx.fill();
  const order = 10 ** Math.floor(Math.log10(range / 2));
  const unit = Math.floor(range / (2 * order)) * order;
  const y = height - 21;
  line(ctx, [18, y], [18 + scale * unit, y], '#d3e5db', 2);
  for (const x of [18, 18 + scale * unit]) line(ctx, [x, y - 3], [x, y + 3], '#d3e5db', 2);
  ctx.fillStyle = '#d3e5db';
  ctx.textAlign = 'left';
  ctx.fillText(Number(unit.toPrecision(2)) + ' GeV/c', 18, y + 15);
}
