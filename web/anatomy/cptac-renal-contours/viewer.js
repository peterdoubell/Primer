import {
  planes,
  patient,
  indexFromPixel,
  imagePoint,
  sectionImage,
  outlineArea,
  cutContour
} from './geometry.mjs';

const get = (id) => document.getElementById(id);
const hash = async (bytes) =>
  Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (b) =>
    b.toString(16).padStart(2, '0')
  ).join('');
const query = new URLSearchParams(location.search),
  source = query.getAll('from');
if (
  source.length === 1 &&
  ['ra.solid-renal-masses', 'ra.renal-cysts-bosniak', 'mri.renal-mass', 'mri.renal-cyst'].includes(
    source[0]
  )
) {
  get('report-return').href = '/app/#/radiology/' + source[0];
  get('report-return').textContent = 'Return to the referring renal report';
}
async function load() {
  const meta = await fetch('case.json');
  if (!meta.ok) throw Error('Missing source case');
  const raw = await meta.arrayBuffer();
  if ((await hash(raw)) !== '0fa466d3e490f2e067670292133740e5c2d6622f0994af7aaf812e86471894a9')
    throw Error('Original contour metadata differs');
  const data = JSON.parse(new TextDecoder().decode(raw));
  const response = await fetch('ct.gz');
  if (!response.ok) throw Error('Missing CT');
  const bytes = await new Response(
    response.body.pipeThrough(new DecompressionStream('gzip'))
  ).arrayBuffer();
  if ((await hash(bytes)) !== data.ct_sha256) throw Error('CT differs from source');
  const ct = new Int16Array(bytes),
    shape = data.shape;
  if (ct.length !== shape.reduce((a, b) => a * b, 1)) throw Error('CT extent differs');
  const rows = data.contours.map((row) => {
    const values = row.coordinates.map(Number),
      points = [];
    for (let i = 0; i < values.length; i += 3) points.push(values.slice(i, i + 3));
    return { plane: row.plane, points, area: outlineArea(points) };
  });
  const all = rows.flatMap((row) => row.points);
  const low = [0, 1, 2].map((k) => Math.min(...all.map((p) => p[k]))),
    high = [0, 1, 2].map((k) => Math.max(...all.map((p) => p[k])));
  const centre = low.map((v, k) => (v + high[k]) / 2),
    scale = 380 / Math.hypot(...high.map((v, k) => v - low[k]));
  const canvas = get('ct'),
    spatial = get('contours'),
    slider = get('slice');
  const initial = rows[Math.floor(rows.length / 2)].plane;
  const selected = [Math.floor(shape[0] / 2), Math.floor(shape[1] / 2), initial - data.crop_origin[2]];
  function line(ctx, points, project, color, close) {
    ctx.strokeStyle = color;
    ctx.beginPath();
    points.forEach((p, i) => {
      const [x, y] = project(p);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    if (close) ctx.closePath();
    ctx.stroke();
  }
  function marks(ctx, cut, project, size) {
    for (const segment of cut.segments) line(ctx, segment, project, '#6fffff', false);
    ctx.fillStyle = '#6fffff';
    for (const p of cut.hits) {
      const [x, y] = project(p);
      ctx.fillRect(x - size / 2, y - size / 2, size, size);
    }
  }
  function draw() {
    const layout = planes[get('plane').value],
      h = layout.h,
      v = layout.v,
      n = layout.n;
    slider.min = data.crop_origin[n];
    slider.max = data.crop_origin[n] + shape[n] - 1;
    slider.value = selected[n] + data.crop_origin[n];
    canvas.width = shape[h];
    canvas.height = shape[v];
    canvas.style.aspectRatio = shape[h] * data.spacing[h] + ' / ' + shape[v] * data.spacing[v];
    const width = Number(get('window').value),
      winCentre = width === 400 ? 50 : 70;
    const ctx = canvas.getContext('2d');
    ctx.putImageData(
      new ImageData(sectionImage(ct, shape, layout, selected, winCentre, width), shape[h], shape[v]),
      0,
      0
    );
    ctx.lineWidth = 0.55;
    const world = patient(data, selected),
      toPixel = (p) => imagePoint(layout, data, p);
    const active = rows.filter((r) => r.plane === Number(slider.value));
    const cut = { hits: [], segments: [] };
    if (n !== 2)
      for (const row of rows) {
        const part = cutContour(row.points, n, world[n]);
        cut.hits.push(...part.hits);
        cut.segments.push(...part.segments);
      }
    if (get('overlay').checked) {
      if (n === 2) for (const row of active) line(ctx, row.points, toPixel, '#ffb823', true);
      else marks(ctx, cut, toPixel, 1.1);
    }
    const model = spatial.getContext('2d');
    model.fillStyle = '#111a20';
    model.fillRect(0, 0, 640, 480);
    const yaw = (get('rotation').valueAsNumber * Math.PI) / 180,
      pitch = (get('tilt').valueAsNumber * Math.PI) / 180;
    const project = (p) => {
      const [x, y, z] = p.map((a, k) => a - centre[k]),
        back = Math.sin(yaw) * x + Math.cos(yaw) * y;
      return [
        320 + scale * (Math.cos(yaw) * x - Math.sin(yaw) * y),
        240 - scale * (Math.cos(pitch) * z - Math.sin(pitch) * back)
      ];
    };
    model.lineWidth = 1;
    for (const row of rows) line(model, row.points, project, '#a07834', true);
    const marker = get('crosshair'),
      [px, py] = toPixel(world);
    marker.hidden = false;
    marker.style.left = (100 * px) / canvas.width + '%';
    marker.style.top = (100 * py) / canvas.height + '%';
    if (get('locator').checked) {
      const corners = [
        [0, 0],
        [1, 0],
        [1, 1],
        [0, 1]
      ].map(([a, b]) => {
        const p = [...world];
        p[h] = a ? high[h] + 2 : low[h] - 2;
        p[v] = b ? high[v] + 2 : low[v] - 2;
        return p;
      });
      line(model, corners, project, '#8b9cba', true);
    }
    const refScale = 10 * scale;
    model.strokeStyle = '#eef5ff';
    model.beginPath();
    model.moveTo(22, 453);
    model.lineTo(22 + refScale, 453);
    model.stroke();
    model.fillStyle = '#eef5ff';
    model.font = Math.min(23, (13 * 640) / Math.max(1, spatial.clientWidth)) + 'px system-ui';
    model.fillText('10 mm', 22, 446);
    model.lineWidth = 2;
    if (n === 2) for (const row of active) line(model, row.points, project, '#55eeea', true);
    else marks(model, cut, project, 2.5);
    const unit = ['I', 'J', 'K'][n];
    get('orientation').textContent =
      layout.edges[0] +
      ' on the left · ' +
      layout.edges[1] +
      ' at the top. ' +
      data.spacing[h] +
      ' × ' +
      data.spacing[v] +
      ' mm sampling.';
    const annotation =
      n === 2
        ? active.length + ' source outline' + (active.length === 1 ? '' : 's')
        : cut.hits.length + ' original contour intersections';
    get('status').textContent =
      'CT ' +
      unit +
      ' ' +
      slider.value +
      ' · ' +
      annotation +
      ' on this plane · ' +
      rows.length +
      ' outlines in the 3D stack.';
    get('measurement').textContent =
      n === 2 && active.length
        ? 'Area enclosed by the original axial annotation: ' + active[0].area.toFixed(2) + ' mm².'
        : '';
    const hu = ct[selected[0] + shape[0] * (selected[1] + shape[1] * selected[2])];
    get('sample').textContent =
      'Voxel I, J, K = ' +
      selected.map((v, k) => v + data.crop_origin[k]).join(', ') +
      ' · CT ' +
      hu +
      ' HU · source LPS (mm) ' +
      world.map((v) => v.toFixed(3)).join(', ') +
      '.';
  }
  canvas.addEventListener('click', (e) => {
    const rect = canvas.getBoundingClientRect(),
      layout = planes[get('plane').value];
    const x = Math.max(
      0,
      Math.min(canvas.width - 1, Math.floor(((e.clientX - rect.left) * canvas.width) / rect.width))
    );
    const y = Math.max(
      0,
      Math.min(canvas.height - 1, Math.floor(((e.clientY - rect.top) * canvas.height) / rect.height))
    );
    const next = indexFromPixel(layout, shape, selected, x, y);
    selected.splice(0, 3, ...next);
    draw();
  });
  canvas.addEventListener('keydown', (e) => {
    if (!['ArrowRight', 'ArrowLeft'].includes(e.key)) return;
    e.preventDefault();
    const n = planes[get('plane').value].n;
    selected[n] = Math.max(0, Math.min(shape[n] - 1, selected[n] + (e.key === 'ArrowRight' ? 1 : -1)));
    draw();
  });
  slider.addEventListener('input', () => {
    const n = planes[get('plane').value].n;
    selected[n] = slider.valueAsNumber - data.crop_origin[n];
    draw();
  });
  for (const id of ['plane', 'window', 'overlay', 'locator', 'rotation', 'tilt'])
    get(id).addEventListener('input', draw);
  slider.disabled = false;
  draw();
}
load().catch(() => {
  get('status').textContent = 'The source case could not be verified. Reload to retry.';
});
