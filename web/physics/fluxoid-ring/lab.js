import { branch, lowestWindings, chartWindow, PHI0, tasks } from './model.mjs';
import { drawRing, orbitControls } from './ring.mjs';
import { graph } from './charts.mjs';

const $ = (id) => document.getElementById(id);
const fmt = (x, decimals = 3) => {
  const rounded = Number(x.toFixed(decimals));
  return (rounded === 0 ? 0 : rounded).toLocaleString('en-US', { maximumFractionDigits: decimals });
};
const signed = (n) => (n > 0 ? '+' + n : String(n === 0 ? 0 : n));
const view = { yaw: -28, elevation: 42 };
let selection,
  previous = 3,
  visited = new Set();
for (let n = -5; n <= 5; n++) $('winding').add(new Option(signed(n), String(n)));
$('winding').value = '3';
tasks.forEach((task, i) => $('task').add(new Option(task.name, String(i))));

function update() {
  const a = Number($('flux').value) / 20,
    kineticPH = Number($('kinetic').value),
    mode = $('policy').value;
  const minima = lowestWindings(a);
  const tie = mode === 'lowest' && minima.length === 2;
  let n = Number($('winding').value);
  if (mode === 'lowest') n = minima.includes(previous) ? previous : minima[0];
  if (tie) {
    const key = minima.join(',');
    if ($('tie').dataset.key !== key) {
      $('tie').replaceChildren(...minima.map((i) => new Option('n = ' + signed(i), String(i))));
      $('tie').dataset.key = key;
    }
    $('tie').value = String(n);
  }
  $('tie-control').hidden = !tie;
  $('winding-control').hidden = mode !== 'hold';
  previous = n;
  if (tie && a === 2.5) visited.add(n);
  else visited.clear();
  selection = branch(n, a, kineticPH * 1e-12);
  const s = selection,
    lowest = branch(minima[0], a, s.kinetic);
  $('flux-value').textContent = fmt(a, 2) + ' Φ₀';
  $('kinetic-value').textContent = fmt(kineticPH) + ' pH';
  $('flux').setAttribute('aria-valuetext', fmt(a) + ' flux quanta');
  $('kinetic').setAttribute('aria-valuetext', fmt(kineticPH) + ' picohenries');
  $('current').textContent = fmt(s.current * 1e6) + ' µA';
  $('magnetic').textContent = fmt(s.magnetic / PHI0, 4) + ' Φ₀';
  $('magnetic-si').textContent = fmt(s.magnetic * 1e15, 4) + ' fWb';
  $('kinetic-flux').textContent = fmt(s.kineticFlux / PHI0, 4) + ' Φ₀';
  $('fluxoid').textContent = fmt(s.fluxoid / PHI0) + ' Φ₀';
  $('fluxoid-si').textContent = fmt(s.fluxoid * 1e15, 4) + ' fWb';
  const dir = s.current > 0 ? 'counterclockwise' : s.current < 0 ? 'clockwise' : 'zero';
  $('direction').textContent =
    'Applied field ' +
    fmt(s.field * 1e6) +
    ' µT. ' +
    (s.current === 0
      ? 'Circulating current is zero.'
      : 'Conventional current runs ' + dir + ' viewed from the positive normal.');
  $('current-key').textContent = (s.current > 0 ? '↺ ' : s.current < 0 ? '↻ ' : '') + 'Circulating current';
  $('field-key').textContent = (s.applied > 0 ? '↑ ' : s.applied < 0 ? '↓ ' : '') + 'Applied field';
  const tieNote =
    minima.length === 2
      ? 'Windings ' + minima.map(signed).join(' and ') + ' share the lowest energy. '
      : 'Lowest energy occurs at n = ' + signed(minima[0]) + '. ';
  $('state-note').textContent =
    tieNote +
    (mode === 'lowest'
      ? 'Showing n = ' + signed(n) + '.'
      : minima.includes(n)
        ? 'The held winding is a minimum.'
        : 'The held winding n = ' +
          signed(n) +
          ' is ' +
          fmt((s.energy - lowest.energy) * 1e21) +
          ' zJ above it. A phase-slip barrier can keep the ring on this branch.');
  $('energy').textContent =
    'Shown energy ' +
    fmt(s.energy * 1e21) +
    ' zJ = ' +
    fmt(s.magneticEnergy * 1e21) +
    ' zJ in the self-field + ' +
    fmt(s.kineticEnergy * 1e21) +
    ' zJ in pair motion. 1 zJ = 10⁻²¹ J.';
  $('branches').replaceChildren(
    ...chartWindow(a, n).windings.map((i) => {
      const row = document.createElement('tr'),
        value = branch(i, a, s.kinetic);
      for (const t of [
        signed(i) + (minima.includes(i) ? ' · minimum' : ''),
        fmt(value.current * 1e6),
        fmt(value.magnetic / PHI0),
        fmt(value.energy * 1e21),
      ]) {
        const cell = row.insertCell();
        cell.textContent = t;
      }
      return row;
    })
  );
  draw();
  $('feedback').textContent = '';
}
function draw() {
  if (!selection) return;
  drawRing($('ring'), selection, view);
  graph($('energy-plot'), 'energy', selection);
  graph($('current-plot'), 'current', selection);
}
function resetView() {
  view.yaw = -28;
  view.elevation = 42;
  drawRing($('ring'), selection, view);
}
function task() {
  return tasks[Number($('task').value)];
}
function setTask() {
  visited.clear();
  if ($('policy').value === 'lowest' && selection?.applied === 2.5) visited.add(selection.n);
  $('prompt').textContent = task().prompt;
  $('feedback').textContent = '';
}
$('flux').oninput = $('kinetic').oninput = $('winding').onchange = update;
$('policy').onchange = () => {
  if ($('policy').value === 'hold') $('winding').value = String(previous);
  update();
};
$('tie').onchange = () => {
  previous = Number($('tie').value);
  update();
};
$('view').onclick = resetView;
orbitControls($('ring'), view, () => drawRing($('ring'), selection, view));
$('task').onchange = setTask;
$('check').onclick = () => {
  const t = task(),
    ok = t.matches({
      mode: $('policy').value,
      applied: selection.applied,
      kineticPH: Number($('kinetic').value),
      n: selection.n,
      visited,
    });
  $('feedback').textContent = ok ? 'Matched. ' + t.why : 'Keep investigating. ' + t.hint;
};
$('hint').onclick = () => {
  $('feedback').textContent = task().hint;
};
new ResizeObserver(draw).observe($('energy-plot'));
update();
setTask();
