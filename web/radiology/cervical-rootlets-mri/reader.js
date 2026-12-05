import { fingerprint, planes } from '../../anatomy/segthy-001/native-volume.mjs';
import { meshView } from '../../anatomy/segthy-001/mesh-view.mjs';
import { patientPosition } from '../liver-segment-assembly/geometry.mjs';

const el = (id) => document.getElementById(id);
const studyHash = '2c0ed102a2e5603f5cc11488b39bb82fa5fd689624d656877454b2b9cbdff0ee';
const media = '/source-media/reference-media/lesson-sources/cervical-rootlets-002/';
const volumes = [
  'sub-002_ses-headNormal_T2w.nii.gz',
  'sub-002_ses-headNormal_T2w_label-rootlets_dseg.nii.gz',
  'sub-002_ses-headNormal_T2w_seg-manual.nii.gz',
];
const allowed = new Set([...volumes, ...Array.from({ length: 9 }, (_, i) => 'surface-' + (i + 1) + '.gz')]);
const captions = {
  ij: ['Near axial', 'R', 'A'],
  ik: ['Near coronal', 'R', 'S'],
  jk: ['Near sagittal', 'A', 'S'],
};
const exams = new Map([
  ['msk.mri-brachial-plexus', 'MR brachial plexus report'],
  ['neuro.mri-spine-cervical', 'MRI cervical spine report'],
]);
const ns = 'http://www.w3.org/2000/svg';
const sectionPanels = new Map();
let record,
  image,
  rootlets,
  cord,
  selected,
  position,
  model,
  active = 'ij';

async function read(member, signal) {
  if (!allowed.has(member.file)) throw Error('Unknown study member');
  const response = await fetch(media + member.file, {
    signal,
    credentials: 'same-origin',
    redirect: 'error',
  });
  if (!response.ok) throw Error('Source unavailable');
  const received = await response.arrayBuffer();
  let decoded = received;
  const header = new Uint8Array(received, 0, Math.min(received.byteLength, 2));
  if (header[0] === 31 && header[1] === 139) {
    if (received.byteLength !== member.bytes || (await fingerprint(received)) !== member.sha256)
      throw Error('Source transport differs');
    decoded = await new Response(
      new Blob([received]).stream().pipeThrough(new DecompressionStream('gzip'))
    ).arrayBuffer();
  }
  if ((await fingerprint(decoded)) !== member.decodedSHA256) throw Error('Decoded source differs');
  return decoded;
}

function nifti(data, member, constructor) {
  const v = new DataView(data),
    n = record.shape.reduce((a, b) => a * b, 1);
  if (
    v.getInt32(0, true) !== 348 ||
    v.getInt16(40, true) !== 3 ||
    v.getInt16(70, true) !== member.datatype ||
    v.getFloat32(108, true) !== member.offset ||
    record.shape.some((s, k) => v.getInt16(42 + 2 * k, true) !== s) ||
    data.byteLength !== member.offset + n * constructor.BYTES_PER_ELEMENT
  )
    throw Error('Unexpected NIfTI grid');
  return new constructor(data, member.offset, n);
}
const number = (x, decimals = 2) => x.toLocaleString('en-US', { maximumFractionDigits: decimals });
function grid() {
  return el('field').value === 'full'
    ? [[0, 0, 0], record.shape.map((n) => n - 1)]
    : [
        selected.boundsIndex[0].map((x) => Math.max(0, x - 12)),
        selected.boundsIndex[1].map((x, i) => Math.min(record.shape[i] - 1, x + 12)),
      ];
}
function index(p) {
  return p[0] + record.shape[0] * (p[1] + record.shape[1] * p[2]);
}
function rootAt(i, offset) {
  return rootlets[offset + record.shape[0] - 1 - i];
}
function selectedCode(i, j, k) {
  const base = record.shape[0] * (j + record.shape[1] * k);
  return selected.code === 1 ? cord[base + i] > 0 : rootAt(i, base) === selected.code;
}
function node(tag, text) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  return n;
}

function dimensions(panel) {
  const { h, v } = panel;
  const ratio = (panel.canvas.width * record.spacingMm[h]) / (panel.canvas.height * record.spacingMm[v]);
  const width = Math.min(panel.frame.clientWidth, panel.frame.clientHeight * ratio);
  panel.box.style.width = width + 'px';
  panel.box.style.height = width / ratio + 'px';
}
function createPanel(key) {
  const a = planes[key],
    section = node('section'),
    heading = node('h3', captions[key][0]),
    frame = node('div'),
    box = node('div'),
    canvas = node('canvas'),
    overlay = document.createElementNS(ns, 'svg'),
    label = node('label'),
    slider = node('input'),
    status = node('small');
  frame.className = 'slice-frame';
  box.className = 'slice-box';
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute(
    'aria-label',
    captions[key][0] + ' MRI section. Select a voxel or use arrow keys to step.'
  );
  overlay.setAttribute('aria-hidden', 'true');
  box.append(canvas, overlay);
  frame.append(box);
  const coordinate = node('span');
  slider.id = 'slice-' + key;
  slider.type = 'range';
  slider.step = 1;
  label.htmlFor = slider.id;
  label.append(coordinate, slider);
  section.append(heading, frame, label, status);
  el('scans').append(section);
  const panel = {
    key,
    h: a.horizontal,
    v: a.vertical,
    n: a.normal,
    canvas,
    overlay,
    box,
    frame,
    slider,
    coordinate,
    status,
  };
  slider.oninput = () => {
    active = key;
    position[a.normal] = slider.valueAsNumber;
    draw();
  };
  canvas.onkeydown = (e) => {
    if (!['ArrowUp', 'ArrowRight', 'ArrowDown', 'ArrowLeft'].includes(e.key)) return;
    e.preventDefault();
    active = key;
    const increment = ['ArrowUp', 'ArrowRight'].includes(e.key) ? 1 : -1;
    position[a.normal] = Math.min(
      Number(slider.max),
      Math.max(Number(slider.min), position[a.normal] + increment)
    );
    draw();
  };
  canvas.onclick = (e) => {
    const bounds = grid(),
      r = canvas.getBoundingClientRect();
    active = key;
    const cell = (coord, start, size, count) =>
      Math.min(count - 1, Math.max(0, Math.floor(((coord - start) * count) / size)));
    position[a.horizontal] = bounds[1][a.horizontal] - cell(e.clientX, r.left, r.width, canvas.width);
    position[a.vertical] = bounds[1][a.vertical] - cell(e.clientY, r.top, r.height, canvas.height);
    draw();
  };
  new ResizeObserver(() => dimensions(panel)).observe(frame);
  return panel;
}

function drawPanel(p, bounds, black, white) {
  const width = bounds[1][p.h] - bounds[0][p.h] + 1,
    height = bounds[1][p.v] - bounds[0][p.v] + 1;
  const fixed = position[p.n],
    style = el('display').value;
  const ctx = p.canvas.getContext('2d');
  p.canvas.width = width;
  p.canvas.height = height;
  const raster = ctx.createImageData(width, height),
    cell = [...position];
  const steps = [
    [p.h, -1],
    [p.h, 1],
    [p.v, -1],
    [p.v, 1],
  ];
  let count = 0,
    overlap = 0;
  for (let y = 0; y < height; y++) {
    cell[p.v] = bounds[1][p.v] - y;
    for (let x = 0; x < width; x++) {
      cell[p.h] = bounds[1][p.h] - x;
      const [i, j, k] = cell,
        off = index(cell),
        root = rootAt(i, off - i);
      const on = selected.code === 1 ? Boolean(cord[off]) : root === selected.code;
      const dual = Boolean(root && cord[off]);
      if (on) {
        count++;
        if (dual) overlap++;
      }
      const at = 4 * (x + y * width);
      let color = null;
      if (style === 'map') color = on ? (dual ? [255, 255, 255] : selected.color) : [13, 20, 27];
      if (style === 'outline' && on) {
        const edge = steps.some(([axis, s]) => {
          cell[axis] += s;
          const outside = cell[axis] < 0 || cell[axis] >= record.shape[axis] || !selectedCode(...cell);
          cell[axis] -= s;
          return outside;
        });
        if (edge) color = dual ? [255, 255, 255] : selected.color;
      }
      if (color) {
        raster.data[at] = color[0];
        raster.data[at + 1] = color[1];
        raster.data[at + 2] = color[2];
      } else {
        raster.data[at] =
          raster.data[at + 1] =
          raster.data[at + 2] =
            (255 * (image[off] - black)) / (white - black);
      }
      raster.data[at + 3] = 255;
    }
  }
  ctx.putImageData(raster, 0, 0);
  dimensions(p);
  p.overlay.replaceChildren();
  p.overlay.setAttribute('viewBox', '0 0 ' + width + ' ' + height);
  const x = bounds[1][p.h] - position[p.h] + 0.5,
    y = bounds[1][p.v] - position[p.v] + 0.5;
  const cursor = document.createElementNS(ns, 'path');
  cursor.setAttribute('d', 'M ' + (x - 2) + ' ' + y + ' h 4 M ' + x + ' ' + (y - 2) + ' v 4');
  cursor.setAttribute('stroke', '#ffcc6b');
  cursor.setAttribute('stroke-width', '1');
  cursor.setAttribute('vector-effect', 'non-scaling-stroke');
  p.overlay.append(cursor);
  p.slider.min = bounds[0][p.n];
  p.slider.max = bounds[1][p.n];
  p.slider.value = fixed;
  p.coordinate.textContent = 'Section ' + ['I', 'J', 'K'][p.n] + ' = ' + fixed;
  p.status.textContent =
    captions[p.key][1] +
    ' at left · ' +
    captions[p.key][2] +
    ' at top · ' +
    count +
    ' selected cells (' +
    number(count * record.spacingMm[p.h] * record.spacingMm[p.v]) +
    ' mm²)' +
    (overlap ? ' · ' + overlap + ' shared with ' + (selected.code === 1 ? 'rootlets' : 'cord') : '');
}
function draw() {
  if (!image) return;
  const low = el('low').valueAsNumber,
    high = el('high').valueAsNumber,
    valid = Number.isFinite(low) && Number.isFinite(high) && high > low;
  const bounds = grid();
  position = position.map((v, k) => Math.min(bounds[1][k], Math.max(bounds[0][k], v)));
  if (!valid && el('display').value !== 'map') {
    el('status').textContent = 'Set the white point above the black point to display MRI.';
    for (const p of sectionPanels.values()) p.box.hidden = true;
    return;
  }
  el('status').textContent = '';
  for (const p of sectionPanels.values()) {
    p.box.hidden = false;
    drawPanel(p, bounds, low, high);
  }
  const off = index(position),
    root = rootAt(position[0], off - position[0]);
  const memberships = [];
  if (cord[off]) memberships.push('cord (source code 1 in cord mask)');
  if (root) memberships.push(record.labels.find((l) => l.code === root).name + ' (source code ' + root + ')');
  const ras = patientPosition(record.affine, position);
  el('voxel').textContent =
    'MRI IJK ' +
    position.join(', ') +
    ' · source RAS (mm) ' +
    ras.map((x) => number(x, 3)).join(', ') +
    ' · stored MRI ' +
    image[off] +
    ' · ' +
    (memberships.join(' and ') || 'no released label here') +
    '.';
  model.locator({ axes: planes[active], position: [...position], spacing: record.spacingMm });
}
function choose(code) {
  selected = record.labels.find((r) => r.code === code);
  position = [...selected.focus];
  el('object').value = String(code);
  el('selected').textContent =
    selected.name +
    ' · ' +
    number(selected.voxelCount) +
    ' source mask cells · ' +
    number(selected.voxelCount * record.spacingMm.reduce((a, b) => a * b, 1), 1) +
    ' mm³ of labelled occupancy.';
  model.load(record, selected);
  draw();
}
function requested() {
  const q = new URLSearchParams(location.search),
    from = q.get('from'),
    level = q.get('level');
  if (from && exams.has(from)) {
    el('return').href = '/app/#/radiology/' + from;
    el('return').textContent = '← ' + exams.get(from);
  }
  const ids = ['cord', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7', 'C8', 'T1'];
  const valid =
    [...q.keys()].every((k) => ['from', 'level'].includes(k)) &&
    q.getAll('from').length <= 1 &&
    (!q.has('from') || exams.has(from)) &&
    q.getAll('level').length <= 1 &&
    (!q.has('level') || ids.includes(level));
  return { code: valid && level ? ids.indexOf(level) + 1 : 6, valid };
}
async function start() {
  el('retry').hidden = true;
  el('status').textContent = 'Verifying the T2 scan and both original masks…';
  const controller = new AbortController();
  try {
    const response = await fetch('study.json', { redirect: 'error' });
    if (!response.ok) throw Error('Missing study index');
    const bytes = await response.arrayBuffer();
    if ((await fingerprint(bytes)) !== studyHash) throw Error('Changed study index');
    record = JSON.parse(new TextDecoder().decode(bytes));
    const [m, r, c] = await Promise.all(
      ['mri', 'rootlets', 'cord'].map((k) => read(record.source[k], controller.signal))
    );
    image = nifti(m, record.source.mri, Int16Array);
    rootlets = nifti(r, record.source.rootlets, Uint16Array);
    cord = nifti(c, record.source.cord, Uint8Array);
    for (const k of Object.keys(captions)) sectionPanels.set(k, createPanel(k));
    el('object').replaceChildren(...record.labels.map((row) => new Option(row.name, row.code)));
    [el('low').value, el('high').value] = record.window;
    el('geometry').textContent =
      record.shape.join(' × ') +
      ' acquired cells, spaced ' +
      record.spacingMm.map((v) => number(v, 4)).join(' × ') +
      ' mm. TE 120 ms; TR 1500 ms. The two source masks overlap at ' +
      record.overlapCells +
      ' cells.';
    model = meshView(
      el('surface'),
      el('locator'),
      el('mesh-status'),
      {
        yaw: el('yaw'),
        pitch: el('pitch'),
        zoom: el('zoom'),
        yawValue: el('yaw-value'),
        pitchValue: el('pitch-value'),
        reset: el('reset'),
        retry: el('retry-mesh'),
      },
      read
    );
    el('controls').disabled = false;
    const request = requested();
    choose(request.code);
    if (!request.valid)
      el('status').textContent =
        'This link contains an unknown or repeated study selector. Choose the intended structure.';
  } catch {
    controller.abort();
    el('controls').disabled = true;
    el('status').textContent = 'The complete source study could not be verified.';
    el('retry').hidden = false;
  }
}
el('object').onchange = () => choose(Number(el('object').value));
el('focus').onclick = () => {
  position = [...selected.focus];
  draw();
};
for (const key of ['display', 'field', 'low', 'high']) el(key).onchange = draw;
el('retry').onclick = start;
start();
