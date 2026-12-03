import {readEvents, spectrum, frameFor, pair} from './model.mjs';
import {drawSpectrum, drawVectors} from './plots.mjs';

const $ = id => document.getElementById(id);
const csvPath = '/source-media/reference-media/lesson-sources/cms-dimuon-events/MuRun2010B_0.csv';
const fingerprint = '7af9206099dca53393c4ef4696be70f29da3bfecdc881b0d5f5bb48e9d612628';
const yawInitial = .72, pitchInitial = .51;
let events, data, bounds, chartMaximum, bin = 0, eventOffset = 0, frame, drag;
let yaw = yawInitial, pitch = pitchInitial;
const f = (value, digits = 3) => (Math.abs(value) < .5 * 10 ** -digits ? 0 : value).toFixed(digits);
const mass = value => f(value, 5) + ' GeV/c²';
const group = () => data.groups[bin];

function renderFrame() {
  if (!group().length) return;
  const event = group()[eventOffset];
  const lab = pair(event.muons);
  const fraction = $('frame').valueAsNumber / 100;
  frame = frameFor(event.muons, fraction);
  $('frame-label').textContent = fraction === 0 ? 'CMS lab' : fraction === 1 ? 'Pair rest frame' : Math.round(fraction * 100) + '% of rapidity';
  $('velocity').textContent = 'Observer speed relative to CMS: ' + f(frame.beta, 5) + ' c.';
  const rows = [
    ['E (GeV)', ...frame.muons.map(m => m.energy), frame.pair.energy],
    ...['x','y','z'].map((axis, i) => ['p' + axis + ' (GeV/c)', ...frame.muons.map(m => m.p[i]), frame.pair.p[i]]),
    ['|p| (GeV/c)', ...frame.muons.map(m => Math.hypot(...m.p)), frame.pair.length]
  ];
  $('values').replaceChildren(...rows.map(([quantity, ...values]) => {
    const row = document.createElement('tr');
    const label = document.createElement('th');
    label.scope = 'row';
    label.textContent = quantity;
    row.append(label);
    for (const value of values) {
      const cell = document.createElement('td');
      cell.textContent = f(value);
      row.append(cell);
    }
    return row;
  }));
  $('computed').textContent = mass(frame.pair.mass);
  $('original').textContent = mass(lab.mass);
  $('published').textContent = mass(event.mass);
  $('precision').textContent = 'Absolute difference between reconstruction and published mass: ' +
    Math.abs(lab.mass - event.mass).toPrecision(3) + ' GeV/c². The printed components have limited precision.';
  drawVectors($('vectors'), frame, yaw, pitch);
}

function selectEvent(offset) {
  eventOffset = offset;
  const count = group().length;
  $('analysis').hidden = !count;
  $('prev').disabled = offset === 0;
  $('next').disabled = offset >= count - 1;
  if (!count) {
    frame = null;
    $('event').textContent = 'No events in this bin. Choose another bin or charge selection.';
    return;
  }
  const e = group()[offset];
  $('event').textContent = 'Event ' + (offset + 1) + ' of ' + count + ' in bin · Run ' + e.run +
    ' · Event ' + e.event + ' · Source row ' + e.row + ' · Muon charges ' +
    e.muons.map(muon => muon.charge > 0 ? '+1' : '−1').join(', ') + '.';
  renderFrame();
}

function selectBin(index) {
  bin = index;
  $('bin').selectedIndex = index;
  bounds = drawSpectrum($('spectrum'), data, bin, chartMaximum);
  selectEvent(0);
}

function filter(keepBin = false) {
  const region = $('region').value;
  const all = spectrum(events, region, 'all');
  data = $('charge').value === 'all' ? all : spectrum(events, region, $('charge').value);
  chartMaximum = Math.max(...all.groups.map(g => g.length));
  const options = data.groups.map((g, i) => {
    const low = data.low + i * data.width;
    const label = f(low, 2) + '–' + f(low + data.width, 2) + ' · ' + g.length + ' pairs';
    return new Option(label);
  });
  $('bin').replaceChildren(...options);
  const counts = data.groups.map(g => g.length);
  $('sample').textContent = counts.reduce((sum, n) => sum + n, 0).toLocaleString() +
    ' pairs in this interval and charge selection · bin width ' + Number(data.width.toPrecision(3)) + ' GeV/c².';
  selectBin(keepBin ? bin : counts.indexOf(Math.max(...counts)));
}

function rotate(dx, dy) {
  if (!frame) return;
  yaw += dx;
  pitch = Math.max(-1.5, Math.min(1.5, pitch + dy));
  drawVectors($('vectors'), frame, yaw, pitch);
}

$('region').addEventListener('change', () => filter());
$('charge').addEventListener('change', () => filter(true));
$('bin').addEventListener('change', () => selectBin($('bin').selectedIndex));
$('prev').addEventListener('click', () => selectEvent(eventOffset - 1));
$('next').addEventListener('click', () => selectEvent(eventOffset + 1));
$('frame').addEventListener('input', renderFrame);
$('reset').addEventListener('click', () => { yaw = yawInitial; pitch = pitchInitial; rotate(0,0); });
$('spectrum').addEventListener('click', e => {
  const {left, top} = $('spectrum').getBoundingClientRect();
  const x = e.clientX - left, y = e.clientY - top;
  if (x < bounds.left || x >= bounds.right || y < bounds.top || y > bounds.bottom) return;
  selectBin(Math.floor((x - bounds.left) / bounds.binWidth));
});
const vectors = $('vectors');
vectors.addEventListener('pointerdown', e => {
  if (!e.isPrimary || e.button !== 0) return;
  drag = {x:e.clientX, y:e.clientY, id:e.pointerId};
  vectors.setPointerCapture(e.pointerId);
});
vectors.addEventListener('pointermove', e => {
  if (e.pointerId !== drag?.id) return;
  rotate((e.clientX - drag.x) * .009, (e.clientY - drag.y) * .009);
  drag.x = e.clientX; drag.y = e.clientY;
});
vectors.addEventListener('lostpointercapture', () => { drag = null; });
vectors.addEventListener('keydown', e => {
  const delta = {ArrowLeft:[-.12,0], ArrowRight:[.12,0], ArrowUp:[0,-.12], ArrowDown:[0,.12]}[e.key];
  if (delta) { e.preventDefault(); rotate(...delta); }
});
new ResizeObserver(() => {
  if (data) bounds = drawSpectrum($('spectrum'), data, bin, chartMaximum);
  if (frame) drawVectors(vectors, frame, yaw, pitch);
}).observe($('study'));

async function load() {
  $('retry').hidden = true;
  $('status').textContent = 'Loading the CMS event file…';
  try {
    const response = await fetch(csvPath, {credentials:'same-origin', redirect:'error'});
    if (!response.ok) throw Error('Missing event file');
    const raw = await response.arrayBuffer();
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', raw));
    const hex = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
    if (hex !== fingerprint) throw Error('Event file checksum differs');
    events = readEvents(new TextDecoder().decode(raw));
    $('study').hidden = false;
    $('status').textContent = '10,000 verified events · CMS Run2010B · First public partition.';
    filter();
  } catch {
    $('study').hidden = true;
    $('status').textContent = 'The original CMS event file could not be verified.';
    $('retry').hidden = false;
  }
}
$('retry').addEventListener('click', load);
load();
