import { sectionPlane, createReslicer, rasAt, caliperDistance, texturedPose } from './oblique-plane.mjs';

const el = (id) => document.getElementById('oblique-' + id);
const fmt = (n, digits = 2) => n.toLocaleString('en-US', { maximumFractionDigits: digits });
const xyz = (vector) => vector.map((v) => fmt(v)).join(', ');
const ns = 'http://www.w3.org/2000/svg';

export function obliqueStudy(record, controls, crosshair) {
  const details = document.getElementById('oblique-study'),
    frame = el('frame'),
    canvas = el('ct'),
    markers = el('markers');
  const reslice = createReslicer(record, controls.read),
    colors = record.labels.map((row) => row.color);
  const example = [295, 310].map((k) => [...record.labels[0].axial[k].focusIJ, k]);
  let landmarks = example.map((p) => [...p]),
    plane,
    data,
    request,
    timer,
    cursor,
    calipers = [];
  let serial = 0;
  function resetMeasures() {
    calipers = [];
    cursor = null;
    el('distance').textContent = 'Set the first caliper.';
    el('probe').textContent = '';
    el('locate').disabled = true;
    el('clear').disabled = true;
    markers.replaceChildren();
  }
  function mark(shape, attrs) {
    const item = document.createElementNS(ns, shape);
    for (const [key, value] of Object.entries(attrs)) item.setAttribute(key, value);
    markers.append(item);
  }
  function drawMarks() {
    markers.replaceChildren();
    if (!data || !cursor) return;
    markers.setAttribute('viewBox', '0 0 ' + data.size + ' ' + data.size);
    const [c, r] = cursor,
      x = c + 0.5,
      y = r + 0.5;
    mark('path', {
      d: 'M' + (x - 4) + ' ' + y + 'h3 m2 0h3 M' + x + ' ' + (y - 4) + 'v3 m0 2v3',
      fill: 'none',
      stroke: '#fff',
      'stroke-width': 0.8
    });
    if (calipers.length === 2)
      mark('line', {
        x1: calipers[0][0] + 0.5,
        y1: calipers[0][1] + 0.5,
        x2: calipers[1][0] + 0.5,
        y2: calipers[1][1] + 0.5,
        stroke: '#fddd65',
        'stroke-width': 0.8
      });
    for (const [cx, cy] of calipers)
      mark('circle', {
        cx: cx + 0.5,
        cy: cy + 0.5,
        r: 1.8,
        stroke: '#ffdd62',
        'stroke-width': 0.9,
        fill: 'none'
      });
    const p = r * data.size + c,
      ras = rasAt(plane, c, r),
      valid = !!data.valid[p];
    el('probe').textContent =
      'Cursor RAS (' +
      xyz(ras) +
      ') mm · ' +
      (valid
        ? 'interpolated stored CT ' +
          fmt(data.image[p], 1) +
          ' · ' +
          (record.labels.find((row) => row.code === data.labels[p])?.name || 'no source lumen label') +
          '.'
        : 'outside the acquired grid.');
    el('locate').disabled = !valid;
    el('clear').disabled = !calipers.length;
    el('distance').textContent =
      calipers.length === 2
        ? 'Calipers: ' + fmt(caliperDistance(plane, calipers[0], calipers[1])) + ' mm.'
        : calipers.length
          ? 'First caliper set. Choose the second point.'
          : 'Set the first caliper.';
  }
  function draw() {
    if (!data) return;
    const mode = el('mode').value;
    const lo = document.getElementById('black').valueAsNumber,
      hi = document.getElementById('white').valueAsNumber;
    if (mode !== 'map' && (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo)) {
      controls.setObliqueCut(null);
      el('show-model').disabled = true;
      frame.hidden = true;
      el('status').textContent = 'Set the white display point above black in Source selection.';
      return;
    }
    const n = data.size,
      rgba = new Uint8ClampedArray(n * n * 4);
    for (let p = 0; p < n * n; p++) {
      const dest = 4 * p,
        code = data.labels[p];
      const boundary =
        code &&
        (p < n ||
          p >= n * (n - 1) ||
          p % n === 0 ||
          p % n === n - 1 ||
          data.labels[p - 1] !== code ||
          data.labels[p + 1] !== code ||
          data.labels[p - n] !== code ||
          data.labels[p + n] !== code);
      let rgb;
      if (!data.valid[p]) rgb = [45, 39, 50];
      else if (mode === 'map') rgb = code ? colors[code - 1] : [13, 20, 27];
      else if (mode === 'outline' && boundary) rgb = colors[code - 1];
      else {
        const grey = Math.round((255 * (data.image[p] - lo)) / (hi - lo));
        rgb = [grey, grey, grey];
      }
      rgba[dest] = rgb[0];
      rgba[dest + 1] = rgb[1];
      rgba[dest + 2] = rgb[2];
      rgba[dest + 3] = 255;
    }
    canvas.width = canvas.height = n;
    canvas.getContext('2d').putImageData(new ImageData(rgba, n, n), 0, 0);
    const pose = texturedPose(record, plane);
    controls.setObliqueCut((shown) => {
      const texture = new Uint8Array(rgba);
      for (let p = 0; p < data.labels.length; p++) texture[4 * p + 3] = shown.has(data.labels[p]) ? 255 : 0;
      return { pose, data: { width: n, height: n, texture } };
    });
    el('show-model').disabled = false;
    frame.hidden = false;
    el('status').textContent = 'Double-oblique CTA · ' + n + ' × ' + n + ' samples at ' + plane.step + ' mm.';
    if (data.inside < n * n) el('status').textContent += ' Purple marks positions outside the acquisition.';
    const mm2 = plane.step ** 2;
    el('areas').textContent =
      'Area in view: true lumen ' +
      fmt(data.counts[1] * mm2) +
      ' mm² · false lumen ' +
      fmt(data.counts[2] * mm2) +
      ' mm².' +
      (data.edge.some(Boolean) ? ' A channel reaches the edge of this field.' : '');
    drawMarks();
  }
  function queue(delay = 0) {
    clearTimeout(timer);
    request?.abort();
    const ticket = ++serial;
    controls.setObliqueCut(null);
    el('show-model').disabled = true;
    data = null;
    plane = null;
    frame.hidden = true;
    el('retry').hidden = true;
    el('areas').textContent = '';
    el('geometry').textContent = '';
    resetMeasures();
    el('percent').textContent = el('at').value + '%';
    for (const [index, key] of ['a', 'b'].entries())
      el(key).textContent = 'I, J, K = ' + landmarks[index].join(', ');
    if (!details.open) return;
    try {
      plane = sectionPlane(record, ...landmarks, el('at').valueAsNumber / 100, Number(el('field').value));
    } catch (e) {
      el('status').textContent = e.message;
      return;
    }
    el('geometry').textContent =
      'Plane centre RAS (' +
      xyz(plane.centerRAS) +
      ') mm · axis length ' +
      fmt(plane.separation) +
      ' mm. ' +
      'Left edge direction RAS (' +
      xyz(plane.u) +
      ') · top (' +
      xyz(plane.v) +
      ').';
    el('status').textContent = 'Loading and interpolating verified native CTA samples…';
    timer = setTimeout(async () => {
      const ctrl = new AbortController();
      request = ctrl;
      try {
        const next = await reslice(plane, ctrl.signal);
        if (ticket !== serial) return;
        data = next;
        cursor = [(next.size - 1) / 2, (next.size - 1) / 2];
        draw();
      } catch {
        if (ticket !== serial || ctrl.signal.aborted) return;
        ctrl.abort();
        el('status').textContent = 'Could not verify the source blocks for this plane.';
        el('retry').hidden = false;
      }
    }, delay);
  }
  function place() {
    if (!data || !cursor || !data.valid[cursor[1] * data.size + cursor[0]]) return;
    if (calipers.length === 2) calipers = [];
    calipers.push([...cursor]);
    drawMarks();
  }
  for (const [i, key] of ['a', 'b'].entries()) {
    el('mark-' + key).onclick = () => {
      const source = crosshair();
      if (source) {
        landmarks[i] = [...source];
        queue();
      }
    };
    el('locate-' + key).onclick = () => {
      controls.go(landmarks[i]);
      document.getElementById('planes').scrollIntoView({ block: 'start' });
    };
  }
  el('example').onclick = () => {
    landmarks = example.map((p) => [...p]);
    el('at').value = 50;
    el('field').value = '96';
    queue();
  };
  el('retry').onclick = () => queue();
  el('at').oninput = () => queue(70);
  el('field').onchange = () => queue();
  el('mode').onchange = draw;
  for (const id of ['black', 'white']) document.getElementById(id).addEventListener('input', draw);
  el('clear').onclick = () => {
    calipers = [];
    drawMarks();
  };
  el('locate').onclick = () => {
    if (!data || !cursor) return;
    const ras = rasAt(plane, ...cursor);
    controls.go(ras.map((v, k) => Math.round((v - record.affine[k][3]) / record.spacingMm[k])));
    document.getElementById('planes').scrollIntoView({ block: 'start' });
  };
  canvas.onclick = (event) => {
    if (!data) return;
    const b = canvas.getBoundingClientRect();
    cursor = [(event.clientX - b.left) / b.width, (event.clientY - b.top) / b.height].map((v) =>
      Math.max(0, Math.min(data.size - 1, Math.floor(v * data.size)))
    );
    drawMarks();
    place();
  };
  canvas.onkeydown = (event) => {
    if (!data || !cursor) return;
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      place();
      return;
    }
    const movement = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[
      event.key
    ];
    if (!movement) return;
    event.preventDefault();
    cursor = cursor.map((v, k) =>
      Math.max(0, Math.min(data.size - 1, v + movement[k] * (event.shiftKey ? 10 : 1)))
    );
    drawMarks();
  };
  const sectionControl = document.getElementById('section'),
    cutControl = document.getElementById('cut');
  sectionControl.addEventListener('change', () => {
    const oblique = sectionControl.value === 'oblique';
    cutControl.querySelector('option[value="1"]').textContent = oblique
      ? 'Keep side toward A'
      : 'Keep lower indices';
    cutControl.querySelector('option[value="-1"]').textContent = oblique
      ? 'Keep side toward B'
      : 'Keep higher indices';
    if (oblique) details.open = true;
  });
  el('show-model').onclick = controls.showObliqueCut;
  details.addEventListener('toggle', () => {
    if (!details.open && sectionControl.value === 'oblique') {
      sectionControl.value = 'ij';
      sectionControl.dispatchEvent(new Event('change'));
    }
    queue();
  });
  el('controls').disabled = false;
  if (location.hash === '#oblique-study') details.open = true;
  queue();
}
