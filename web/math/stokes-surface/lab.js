import { build, fields, fraction, Q, DENOMINATOR, dot, minus } from './model.mjs';
import { drawScene } from './scene.mjs';

const $ = (id) => document.getElementById(id);
const axisOptions = () => ({
  field: $('field').value,
  n: Number($('mesh').value),
  relief: Number($('relief').value),
  tilt: Number($('tilt').value),
  hole: $('hole').checked,
  reverse: $('reverse').checked,
  diagonal: $('diagonal').checked
});
let mesh,
  face = 50,
  edge = 0,
  scene,
  queued = false,
  drag,
  expected;
const point = (p) => '(' + p.map((n) => fraction(n, Q)).join(', ') + ')';
const letters = 'ABC';
function row(table, items) {
  const tr = document.createElement('tr');
  items.forEach((t, i) => {
    const cell = document.createElement(i ? 'td' : 'th');
    if (!i) cell.scope = 'row';
    cell.textContent = t;
    tr.append(cell);
  });
  table.append(tr);
}
function paint() {
  queued = false;
  if (!mesh) return;
  const yaw = $('yaw').valueAsNumber,
    pitch = $('pitch').valueAsNumber;
  $('yawvalue').textContent = yaw + '°';
  $('pitchvalue').textContent = pitch + '°';
  scene = drawScene($('surface'), mesh, { yaw, pitch, face, edge });
  const limit = Number(scene.maximum.toFixed(3)),
    scale = $('scale');
  if (limit) {
    const ramp = document.createElement('i');
    ramp.className = 'ramp';
    ramp.setAttribute('aria-hidden', 'true');
    scale.replaceChildren(String(-limit), ramp, String(limit));
  } else scale.textContent = '0 on every face.';
}
function schedule() {
  if (!queued) {
    queued = true;
    requestAnimationFrame(paint);
  }
}
function showFace() {
  $('face').value = String(face);
  $('edge').value = String(edge);
  const f = mesh.faces[face],
    u = f.uses[edge],
    allUses = mesh.byEdge.get(u.key).uses;
  $('vertices').textContent = f.ids
    .map((id, i) => letters[i] + ' ' + point(mesh.vertices[id]))
    .join(' · ');
  $('area').textContent =
    'Oriented area vector = (' + f.area2.map((n) => fraction(n, 2 * Q * Q)).join(', ') + ').';
  const F = fields[$('field').value];
  const sum = [0, 1, 2].map((k) => f.ids.reduce((total, id) => total + mesh.vertices[id][k], 0));
  const curl = F.rotation(sum, 3 * Q);
  $('curl-at-face').textContent =
    'Mean curl = (' +
    curl.map((v) => fraction(v, 3 * Q)).join(', ') +
    ') at centroid (' +
    sum.map((v) => fraction(v, 3 * Q)).join(', ') +
    ').';
  const start = mesh.vertices[u.a],
    end = mesh.vertices[u.b],
    tangent = minus(end, start);
  $('samples').replaceChildren();
  for (const [n, t] of ['0', '1/2', '1'].entries()) {
    const p = start.map((v, k) => (2 - n) * v + n * end[k]);
    const value = F.value(p, 2 * Q);
    row($('samples'), [
      t,
      '(' + value.map((v) => fraction(v, 4 * Q * Q)).join(', ') + ')',
      fraction(dot(value, tangent), 4 * Q * Q * Q)
    ]);
  }
  $('selected-work').textContent =
    'Weighted sum = ' +
    fraction(u.integral) +
    ' along ' +
    letters[edge] +
    ' → ' +
    letters[(edge + 1) % 3] +
    '.';
  $('edges').replaceChildren();
  f.uses.forEach((use, i) =>
    row($('edges'), [letters[i] + ' → ' + letters[(i + 1) % 3], fraction(use.integral)])
  );
  $('local').textContent =
    'Work around face = ' +
    fraction(f.uses.reduce((s, v) => s + v.integral, 0)) +
    '. Curl flux through face = ' +
    fraction(f.flux) +
    '.';
  const other = allUses.find((v) => v.face !== face);
  $('cross').hidden = !other;
  $('opposite').textContent = other
    ? 'Face ' +
      (other.face + 1) +
      ' traverses this edge in reverse. Its contribution ' +
      fraction(other.integral) +
      ' and this face’s ' +
      fraction(u.integral) +
      ' sum to zero.'
    : 'This edge belongs to the boundary and contributes ' + fraction(u.integral) + ' to its loop.';
  schedule();
}
function rebuild() {
  const config = axisOptions(),
    F = fields[config.field];
  mesh = build(config);
  $('formula').textContent = F.formula + '   ·   ' + F.curl;
  $('boundary').textContent = fraction(mesh.boundary);
  $('flux').textContent = fraction(mesh.flux);
  $('loops').replaceChildren();
  mesh.loops.forEach((loop, i) =>
    row($('loops'), [
      i ? 'Inner' : 'Outer',
      loop.area > 0 ? 'Counterclockwise' : 'Clockwise',
      fraction(loop.total)
    ])
  );
  const interior = mesh.edges.filter((e) => e.uses.length === 2).length;
  $('cancellations').textContent =
    mesh.faces.length +
    ' faces share ' +
    interior +
    ' interior edges. ' +
    (mesh.edges.length - interior) +
    ' boundary edges remain after cancellation.';
  if (face >= mesh.faces.length) face = 0;
  $('face').replaceChildren(...mesh.faces.map((_, i) => new Option(String(i + 1), String(i))));
  $('edge').replaceChildren(
    ...[0, 1, 2].map((i) => new Option(letters[i] + ' → ' + letters[(i + 1) % 3], String(i)))
  );
  $('question').textContent = config.hole
    ? 'Keep the outer loop as shown and traverse the inner loop in the opposite direction. What signed sum would those two loops give?'
    : 'Reverse only the traversal of the displayed boundary. What is its signed circulation then?';
  expected = config.hole ? mesh.loops[0].total - mesh.loops[1].total : -mesh.boundary;
  $('feedback').textContent = '';
  $('guess').value = '';
  showFace();
}
for (const id of ['field', 'mesh', 'relief', 'tilt', 'hole', 'reverse', 'diagonal'])
  $(id).onchange = rebuild;
$('face').onchange = () => {
  face = Number($('face').value);
  showFace();
};
$('edge').onchange = () => {
  edge = Number($('edge').value);
  showFace();
};
$('cross').onclick = () => {
  const key = mesh.faces[face].uses[edge].key,
    other = mesh.byEdge.get(key).uses.find((u) => u.face !== face);
  if (!other) return;
  face = other.face;
  edge = mesh.faces[face].uses.findIndex((u) => u.key === key);
  showFace();
};
function resetView() {
  $('yaw').value = $('yaw').defaultValue;
  $('pitch').value = $('pitch').defaultValue;
  schedule();
}
$('reset').onclick = resetView;
for (const id of ['yaw', 'pitch']) $(id).oninput = schedule;
const canvas = $('surface');
canvas.onpointerdown = (e) => {
  drag = {
    x: e.clientX,
    y: e.clientY,
    yaw: $('yaw').valueAsNumber,
    pitch: $('pitch').valueAsNumber,
    moved: false
  };
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = (e) => {
  if (!drag) return;
  const dx = e.clientX - drag.x,
    dy = e.clientY - drag.y;
  if (Math.hypot(dx, dy) > 3) drag.moved = true;
  if (drag.moved) {
    $('yaw').value = ((drag.yaw + dx * 0.5 + 540) % 360) - 180;
    $('pitch').value = Math.max(-80, Math.min(80, drag.pitch + dy * 0.5));
    schedule();
  }
};
canvas.onpointerup = (e) => {
  if (drag && !drag.moved && scene) {
    const b = canvas.getBoundingClientRect(),
      index = scene.pickAt(
        e.clientX - b.left - canvas.clientLeft,
        e.clientY - b.top - canvas.clientTop
      );
    if (index >= 0) {
      face = index;
      showFace();
    }
  }
  drag = null;
};
canvas.onpointercancel = () => {
  drag = null;
};
canvas.onkeydown = (e) => {
  const axes = {
    ArrowLeft: ['yaw', -5],
    ArrowRight: ['yaw', 5],
    ArrowUp: ['pitch', 5],
    ArrowDown: ['pitch', -5]
  };
  if (e.key === 'Home') {
    e.preventDefault();
    resetView();
    return;
  }
  if (!Object.hasOwn(axes, e.key)) return;
  e.preventDefault();
  const [id, delta] = axes[e.key];
  $(id).value = $(id).valueAsNumber + delta;
  schedule();
};
function check() {
  const entry = $('guess')
    .value.trim()
    .replaceAll('−', '-')
    .match(/^([+-]?\d{1,12})(?:\s*\/\s*(\d{1,12}))?$/);
  if (!entry || BigInt(entry[2] || 1) === 0n) {
    $('feedback').textContent = 'Enter an integer or a fraction with a positive denominator.';
    return;
  }
  const correct =
    BigInt(entry[1]) * BigInt(DENOMINATOR) === BigInt(expected) * BigInt(entry[2] || 1);
  $('feedback').textContent = correct
    ? 'Correct. Reversing a loop changes the sign of every edge contribution.'
    : 'Use the signed circulation in the loop table and negate only the loop named in the question.';
}
$('check').onclick = check;
$('guess').onkeydown = (e) => {
  if (e.key === 'Enter') check();
};
new ResizeObserver(schedule).observe(canvas);
rebuild();
