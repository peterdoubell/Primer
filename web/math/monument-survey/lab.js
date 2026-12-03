import { surveyStations, monument, sight } from './model.mjs';
import { scene, section } from './plots.mjs';

const $ = (id) => document.getElementById(id);
let source, stations, corners, station, angle, bounds, drag;
const camera = { yaw: 0, pitch: 0.32 };
const metres = (value, digits = 3) => value.toFixed(digits) + ' m';

function draw() {
  if (!station) return;
  const reading = sight(station, angle, source.peak.reflectorM);
  scene($('scene'), corners, stations, station, reading, camera, $('view').value === 'network');
  section($('section'), station, reading, angle);
  $('angle-value').textContent = angle.toFixed(4) + '°';
  $('angle').setAttribute('aria-valuetext', angle.toFixed(4) + ' degrees above horizontal');
  $('run').textContent = metres(station.horizontal);
  $('rise').textContent = metres(reading.rise);
  $('slope').textContent = metres(reading.slope);
  $('estimate').textContent = metres(reading.peak);
  $('calculation').textContent =
    metres(station.axis, 4) + ' + ' + metres(reading.rise, 4) + ' − ' + metres(source.peak.reflectorM, 4);
  const difference = Math.abs(reading.miss);
  $('miss').textContent =
    difference < 0.00001
      ? 'The ray meets the reflector in the model.'
      : 'The ray passes ' +
        metres(difference) +
        ' ' +
        (reading.miss > 0 ? 'above' : 'below') +
        ' the reflector.';
  $('agreement').textContent =
    difference < 0.00001
      ? 'Exact aim recovers 169.046 m because the model places the reflector using NOAA’s published peak height.'
      : 'NOAA’s published architectural height is 169.046 m. The difference from this sighting is ' +
        metres(difference) +
        '.';
}
function resetCamera() {
  camera.yaw = Math.atan2(station.north, station.east);
  camera.pitch = 0.32;
  draw();
}
function pick() {
  station = stations[$('station').selectedIndex];
  bounds = [Math.floor(station.targetAngle) - 3, Math.ceil(station.targetAngle) + 3];
  $('angle').min = bounds[0];
  $('angle').max = bounds[1];
  angle = Math.round(station.targetAngle) - 1;
  $('angle').value = angle;
  const note =
    station.pid === 'UA0024'
      ? 'The report lists Jefferson Pier as ground control. Its peak sightline here is a classroom construction.'
      : 'NOAA surveyed between this mark and the peak in both directions.';
  $('station-note').textContent = station.name + ' · ' + station.pid + '. ' + note;
  resetCamera();
}
function setAngle(value) {
  angle = Math.min(bounds[1], Math.max(bounds[0], value));
  $('angle').value = angle;
  draw();
}
$('station').addEventListener('change', pick);
$('view').addEventListener('change', draw);
$('angle').addEventListener('input', () => setAngle($('angle').valueAsNumber));
$('align').addEventListener('click', () => setAngle(station.targetAngle));
$('up').addEventListener('click', () => setAngle((Math.round(angle * 100) + 1) / 100));
$('down').addEventListener('click', () => setAngle((Math.round(angle * 100) - 1) / 100));
$('reset').addEventListener('click', resetCamera);
const canvas = $('scene');
function rotate(dx, dy) {
  camera.yaw += dx;
  camera.pitch = Math.min(1.46, Math.max(0.06, camera.pitch + dy));
  draw();
}
canvas.addEventListener('pointerdown', (e) => {
  if (!e.isPrimary || e.button !== 0) return;
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY };
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', (e) => {
  if (e.pointerId !== drag?.id) return;
  rotate((e.clientX - drag.x) * 0.009, (e.clientY - drag.y) * 0.009);
  drag.x = e.clientX;
  drag.y = e.clientY;
});
canvas.addEventListener('lostpointercapture', () => {
  drag = null;
});
canvas.addEventListener('keydown', (e) => {
  const d = { ArrowLeft: [-0.12, 0], ArrowRight: [0.12, 0], ArrowUp: [0, 0.1], ArrowDown: [0, -0.1] }[
    e.key
  ];
  if (d) {
    e.preventDefault();
    rotate(...d);
  }
});
new ResizeObserver(draw).observe($('study'));
async function load() {
  $('retry').hidden = true;
  try {
    const response = await fetch('./survey.json', { credentials: 'same-origin', redirect: 'error' });
    if (!response.ok) throw Error('Missing source');
    const bytes = await response.arrayBuffer();
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    const hash = Array.from(digest, (n) => n.toString(16).padStart(2, '0')).join('');
    if (hash !== '9e0dff461b90449f5506a451c32d6d4fbbd283a150437d0d73239a268b7d7f42')
      throw Error('Source checksum differs');
    source = JSON.parse(new TextDecoder().decode(bytes));
    stations = surveyStations(source);
    corners = monument(source);
    $('station').replaceChildren(...stations.map((s) => new Option(s.name, s.pid)));
    $('station').value = 'AI4421';
    $('marks').replaceChildren(
      ...stations.map((s) => {
        const tr = document.createElement('tr');
        for (const [tag, value] of [
          ['th', s.name],
          ['td', metres(s.markM)],
          ['td', metres(s.instrumentM, 4)],
        ]) {
          const cell = document.createElement(tag);
          cell.textContent = value;
          tr.append(cell);
        }
        return tr;
      }),
    );
    $('study').hidden = false;
    $('status').textContent =
      'Five published marks · 2013–2014 National Geodetic Survey · Angles calculated in a local plane.';
    pick();
  } catch {
    $('study').hidden = true;
    $('status').textContent = 'The survey measurements could not be verified.';
    $('retry').hidden = false;
  }
}
$('retry').addEventListener('click', load);
load();
