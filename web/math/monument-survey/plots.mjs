function surface(canvas) {
  const width = canvas.clientWidth,
    height = canvas.clientHeight;
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext('2d');
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.font = '12px system-ui, sans-serif';
  ctx.lineCap = 'round';
  return { ctx, width, height };
}

function line(ctx, from, to, color, thickness = 1, dash = []) {
  ctx.strokeStyle = color;
  ctx.lineWidth = thickness;
  ctx.setLineDash(dash);
  ctx.beginPath();
  ctx.moveTo(...from);
  ctx.lineTo(...to);
  ctx.stroke();
  ctx.setLineDash([]);
}

function dot(ctx, point, radius, color) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(...point, radius, 0, 2 * Math.PI);
  ctx.fill();
}

function caption(ctx, text, x, y, width, alignment = 'left', color = '#f5faf5') {
  ctx.fillStyle = color;
  ctx.textAlign = alignment;
  const length = ctx.measureText(text).width;
  const minimum = alignment === 'center' ? length / 2 + 3 : 3;
  const maximum = alignment === 'center' ? width - length / 2 - 3 : width - length - 3;
  ctx.fillText(text, Math.max(minimum, Math.min(maximum, x)), y);
}

export function scene(canvas, corners, stations, active, reading, camera, network) {
  const { ctx, width, height } = surface(canvas);
  const { yaw, pitch } = camera;
  function view([east, north, z]) {
    const across = Math.cos(yaw) * east + Math.sin(yaw) * north;
    const deep = -Math.sin(yaw) * east + Math.cos(yaw) * north;
    return [
      across,
      Math.cos(pitch) * z + Math.sin(pitch) * deep,
      Math.sin(pitch) * z - Math.cos(pitch) * deep,
    ];
  }
  const marks = network ? stations : [active];
  const instrument = [active.east, active.north, active.axis];
  const level = [0, 0, active.axis],
    reflection = [0, 0, active.target];
  const extent = [
    ...corners,
    ...marks.map((s) => [s.east, s.north, s.axis]),
    reflection,
    [0, 0, active.target + 42],
    [0, 0, active.target - 42],
  ].map(view);
  const xs = extent.map((p) => p[0]),
    ys = extent.map((p) => p[1]);
  const loX = Math.min(...xs),
    hiX = Math.max(...xs),
    loY = Math.min(...ys),
    hiY = Math.max(...ys);
  const scale = Math.min((width - 74) / Math.max(85, hiX - loX), (height - 65) / Math.max(80, hiY - loY));
  const map = (point) => {
    const [x, y] = view(point);
    return [
      width * 0.5 + scale * (x - (hiX + loX) * 0.5),
      height * 0.48 - scale * (y - (hiY + loY) * 0.5),
    ];
  };
  const grid = network ? 150 : 50;
  const radius = network ? 750 : Math.ceil(active.horizontal / grid + 1) * grid;
  for (let at = -radius; at <= radius; at += grid) {
    line(ctx, map([-radius, at, 0]), map([radius, at, 0]), '#28454a');
    line(ctx, map([at, -radius, 0]), map([at, radius, 0]), '#28454a');
  }
  const faces = [];
  for (let i = 0; i < 4; ++i) {
    const j = (i + 1) % 4;
    faces.push({
      vertices: [i, j, j + 4, i + 4],
      color: ['#c1c4b5', '#e5e3d2', '#a6afa9', '#d6d9cb'][i],
    });
    faces.push({ vertices: [i + 4, j + 4, 8], color: ['#ddd9bf', '#f2eccc', '#bfc7bb', '#e2e5d8'][i] });
  }
  faces.forEach((face) => {
    face.depth = face.vertices.reduce((sum, i) => sum + view(corners[i])[2], 0) / face.vertices.length;
  });
  for (const face of faces.sort((a, b) => a.depth - b.depth)) {
    ctx.beginPath();
    face.vertices
      .map((i) => map(corners[i]))
      .forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    ctx.fillStyle = face.color;
    ctx.fill();
    ctx.strokeStyle = '#77867d';
    ctx.lineWidth = 0.7;
    ctx.stroke();
  }
  line(ctx, map(instrument), map(level), '#80d1bd', 2, [5, 4]);
  line(ctx, map(instrument), map([0, 0, reading.heightAtTower]), '#ffc070', 2.4);
  for (const s of marks) {
    const p = map([s.east, s.north, s.axis]);
    const chosen = s.pid === active.pid;
    dot(ctx, p, chosen ? 4.6 : 3.3, chosen ? '#ffd38c' : '#98bfbd');
    if (network || chosen)
      caption(ctx, chosen && !network ? 'Instrument' : s.pid, p[0] + 6, p[1] + 15, width);
  }
  const target = map(reflection);
  dot(ctx, target, 3.8, '#e5c0ff');
  caption(ctx, 'Reflector', target[0] + 6, Math.max(15, target[1] - 5), width);
  const scaleMetres = network || active.horizontal > 250 ? 100 : 25;
  const x = 15,
    y = height - 20,
    bar = scaleMetres * scale;
  line(ctx, [x, y], [x + bar, y], '#d5e8de', 2);
  caption(ctx, scaleMetres + ' m', x, y - 5, width);
  // Compass directions use the same projected axes as the mark locations.
  const origin = [width - 44, height - 36];
  for (const [name, vector] of [
    ['N', [0, 1, 0]],
    ['E', [1, 0, 0]],
  ]) {
    const [cx, cy] = view(vector);
    const end = [origin[0] + 24 * cx, origin[1] - 24 * cy];
    line(ctx, origin, end, '#bdcfc2', 1.5);
    caption(ctx, name, end[0], end[1] - 3, width, 'center');
  }
}

export function section(canvas, station, reading, angle) {
  const { ctx, width, height } = surface(canvas);
  const totalHeight = station.target - station.axis;
  const scale = Math.min((width - 64) / station.horizontal, (height - 62) / (totalHeight + 30));
  const start = [(width - station.horizontal * scale) / 2, height - 34];
  const foot = [start[0] + station.horizontal * scale, start[1]];
  const end = [foot[0], start[1] - reading.rise * scale],
    target = [foot[0], start[1] - totalHeight * scale];
  line(ctx, start, foot, '#34836f', 2, [5, 4]);
  line(ctx, foot, end, '#668782', 1.6);
  line(ctx, start, end, '#9a520a', 2.5);
  dot(ctx, start, 4, '#263e39');
  dot(ctx, target, 4, '#8b4faa');
  const corner = 8;
  line(ctx, [foot[0] - corner, foot[1]], [foot[0] - corner, foot[1] - corner], '#34554b');
  line(ctx, [foot[0] - corner, foot[1] - corner], [foot[0], foot[1] - corner], '#34554b');
  ctx.beginPath();
  ctx.arc(...start, 24, (-angle * Math.PI) / 180, 0);
  ctx.strokeStyle = '#9a520a';
  ctx.stroke();
  caption(ctx, angle.toFixed(2) + '°', start[0] + 27, start[1] - 6, width, 'left', '#663d18');
  caption(ctx, 'horizontal run', (start[0] + foot[0]) / 2, start[1] + 20, width, 'center', '#245241');
  caption(ctx, 'reflector', target[0] - 3, Math.max(15, target[1] - 8), width, 'center', '#6b3d80');
}
