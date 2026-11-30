import {
  parseTrace,
  sample,
  sampleRate,
  scoreWindows,
  compare,
  lagScan,
  timeFrequency,
  baseline
} from './model.mjs';
import * as plots from './plots.mjs';

const $ = (id) => document.getElementById(id);
const asset = '/source-media/reference-media/lesson-sources/gw150914/';
const kinds = ['observed', 'waveform', 'residual'],
  sites = ['H', 'L'];
const fmt = (x, n = 3) => (x === null ? 'outside source trace' : x.toFixed(n));
const curves = new Map(),
  spectra = new Map();
let source,
  data,
  cursor = 0.39,
  column = 0,
  bin = 0,
  specKey = '',
  tracePlot,
  lagPlot,
  specPlot,
  drag;
async function verified(url, hash) {
  const response = await fetch(url, { credentials: 'same-origin' });
  if (!response.ok) throw Error('Missing source file');
  const raw = await response.arrayBuffer();
  const fingerprint = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', raw)), (b) =>
    b.toString(16).padStart(2, '0')
  ).join('');
  if (fingerprint !== hash) throw Error('Source fingerprint differs');
  return raw;
}
function curve() {
  const kind = $('series').value,
    period = $('window').value,
    invert = $('invert').checked;
  const key = [kind, period, invert].join('/');
  if (!curves.has(key))
    curves.set(key, lagScan(data[kind].H, data[kind].L, scoreWindows[period], invert));
  return curves.get(key);
}
function drawTrace() {
  if (!data) return;
  const { H, L } = data[$('series').value],
    delay = $('delay').valueAsNumber,
    invert = $('invert').checked,
    win = scoreWindows[$('window').value];
  const result = compare(H, L, win, delay, invert);
  $('delay-output').textContent = delay.toFixed(1);
  cursor = Math.max(L.time[0], Math.min(L.time.at(-1), cursor));
  tracePlot = plots.traces($('traces'), H, L, delay, invert, win, cursor);
  const h = sample(H, cursor + delay / 1000);
  $('sample').textContent =
    'At L1 time ' +
    fmt(1000 * cursor, 3) +
    ' ms · L1 ' +
    fmt(sample(L, cursor), 4) +
    ' · adjusted H1 ' +
    fmt(h === null ? null : h * (invert ? -1 : 1), 4) +
    ' (strain × 10²¹).';
  $('score').textContent =
    'Pearson r = ' +
    fmt(result.r, 4) +
    ' · RMS difference ' +
    fmt(result.rms, 4) +
    ' × 10⁻²¹ · ' +
    result.count.toLocaleString('en-US') +
    ' paired L1 samples.';
  lagPlot = plots.correlations($('correlations'), curve(), delay, result.r);
  drawSphere();
}
function drawSphere() {
  if (!source) return;
  const delay = $('delay').valueAsNumber,
    b = baseline(source.verticesMetres);
  plots.globe(
    $('globe'),
    source.verticesMetres,
    delay,
    $('longitude').valueAsNumber,
    $('latitude').valueAsNumber
  );
  $('baseline').textContent =
    'Detector vertex separation ' +
    fmt(b.length / 1000, 1) +
    ' km · light-travel time ' +
    fmt(b.ms, 3) +
    ' ms.';
  $('ring-result').textContent =
    Math.abs(delay) > b.ms
      ? 'No plane-wave source direction can produce this delay on the H1–L1 baseline.'
      : 'Source directions make an angle of ' +
        fmt((Math.acos(-delay / b.ms) * 180) / Math.PI, 2) +
        '° with the Livingston-to-Hanford baseline for this delay. A hollow site marker lies behind the reference sphere.';
}
function drawSpectrum() {
  if (!data) return;
  const site = $('site').value,
    kind = $('series').value,
    size = Number($('hann').value),
    key = [site, kind, size].join('/');
  if (!spectra.has(key)) spectra.set(key, timeFrequency(data[kind][site], size));
  const spec = spectra.get(key);
  if (specKey !== key) {
    specKey = key;
    const time = cursor;
    column = spec.columns.reduce(
      (best, c, i) => (Math.abs(c.time - time) < Math.abs(spec.columns[best].time - time) ? i : best),
      0
    );
    bin = spec.columns[column].amplitudes.indexOf(Math.max(...spec.columns[column].amplitudes));
  }
  specPlot = plots.spectrum($('spectrum'), spec, column, bin);
  const c = spec.columns[column],
    f = spec.frequencies[bin];
  $('freq-result').textContent =
    site +
    '1 at ' +
    fmt(c.time * 1000, 2) +
    ' ms · ' +
    f +
    ' Hz · local amplitude ' +
    fmt(c.amplitudes[bin], 4) +
    ' × 10⁻²¹.';
  $('spectral-grid').textContent =
    'Window ' +
    fmt((1000 * size) / sampleRate, 3) +
    ' ms · native Fourier spacing ' +
    sampleRate / size +
    ' Hz · displayed frequency grid 8 Hz · hop ' +
    fmt(64000 / sampleRate, 3) +
    ' ms. Gold marks the panel maximum. Values at least 30 dB below the maximum use the darkest colour.';
}
function setDelay(value) {
  $('delay').value = Math.max(-10.2, Math.min(10.2, Math.round(value * 10) / 10));
  drawTrace();
}
function canvasPosition(e, plot) {
  const rect = e.currentTarget.getBoundingClientRect(),
    x = e.clientX - rect.left,
    y = e.clientY - rect.top;
  if (!plot || x < plot.left || x > plot.right || y < plot.top || y > plot.bottom) return null;
  return [(x - plot.left) / (plot.right - plot.left), (plot.bottom - y) / (plot.bottom - plot.top)];
}
$('traces').onclick = (e) => {
  const p = canvasPosition(e, tracePlot);
  if (!p) return;
  const l = data[$('series').value].L;
  const i = Math.max(
    0,
    Math.min(l.time.length - 1, Math.round(((250 + p[0] * 210) / 1000 - l.time[0]) * sampleRate))
  );
  cursor = l.time[i];
  drawTrace();
};
$('traces').onkeydown = (e) => {
  if (!data || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  e.preventDefault();
  const l = data[$('series').value].L,
    offset = e.shiftKey ? 16 : 1;
  const i = Math.max(
    0,
    Math.min(
      l.time.length - 1,
      Math.round((cursor - l.time[0]) * sampleRate) + (e.key === 'ArrowLeft' ? -offset : offset)
    )
  );
  cursor = l.time[i];
  drawTrace();
};
$('correlations').onclick = (e) => {
  const p = canvasPosition(e, lagPlot);
  if (p) setDelay(-10.2 + 20.4 * p[0]);
};
$('correlations').onkeydown = (e) => {
  if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
    e.preventDefault();
    setDelay($('delay').valueAsNumber + (e.key === 'ArrowRight' ? 0.1 : -0.1));
  }
};
$('spectrum').onclick = (e) => {
  const p = canvasPosition(e, specPlot);
  if (!p) return;
  const spec = spectra.get(specKey);
  column = Math.min(spec.columns.length - 1, Math.floor(p[0] * spec.columns.length));
  bin = Math.min(spec.frequencies.length - 1, Math.floor(p[1] * spec.frequencies.length));
  drawSpectrum();
};
$('spectrum').onkeydown = (e) => {
  if (!specKey || !['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  e.preventDefault();
  const spec = spectra.get(specKey);
  column = Math.min(
    spec.columns.length - 1,
    Math.max(0, column + (e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0))
  );
  bin = Math.min(
    spec.frequencies.length - 1,
    Math.max(0, bin + (e.key === 'ArrowUp' ? 1 : e.key === 'ArrowDown' ? -1 : 0))
  );
  drawSpectrum();
};
function orbit(lon, lat) {
  $('longitude').value = ((lon + 540) % 360) - 180;
  $('latitude').value = Math.max(-87, Math.min(87, lat));
  drawSphere();
}
const globe = $('globe');
globe.onpointerdown = (e) => {
  drag = [e.clientX, e.clientY, $('longitude').valueAsNumber, $('latitude').valueAsNumber];
  globe.setPointerCapture(e.pointerId);
};
globe.onpointermove = (e) => {
  if (drag) orbit(drag[2] - (e.clientX - drag[0]) * 0.6, drag[3] + (e.clientY - drag[1]) * 0.6);
};
globe.onpointerup = globe.onpointercancel = () => {
  drag = null;
};
globe.onkeydown = (e) => {
  const change = {
    ArrowLeft: [-5, 0],
    ArrowRight: [5, 0],
    ArrowUp: [0, 5],
    ArrowDown: [0, -5],
    Home: [0, 0]
  }[e.key];
  if (!change) return;
  e.preventDefault();
  if (e.key === 'Home') orbit(-101, 26);
  else orbit($('longitude').valueAsNumber + change[0], $('latitude').valueAsNumber + change[1]);
};
$('longitude').oninput = $('latitude').oninput = drawSphere;
$('delay').oninput = $('invert').onchange = $('window').onchange = drawTrace;
$('series').onchange = () => {
  drawTrace();
  drawSpectrum();
};
$('site').onchange = $('hann').onchange = drawSpectrum;
$('zero').onclick = () => setDelay(0);
$('published').onclick = () => {
  $('invert').checked = true;
  setDelay(6.9);
};
$('search').onclick = () => setDelay(curve().reduce((best, p) => (p.r > best.r ? p : best)).ms);
new ResizeObserver(() => {
  drawTrace();
  drawSpectrum();
}).observe($('study'));
let loading = false;
async function load() {
  if (loading) return;
  loading = true;
  $('retry').hidden = true;
  try {
    $('status').textContent = 'Verifying source samples…';
    source = JSON.parse(
      new TextDecoder().decode(
        await verified(
          'source.json',
          'd36334bb4d738e1bf6bb10c12f6d573a43fa8d2ca2e355feb6ab77d5d540b048'
        )
      )
    );
    if (!data) {
      const staged = { observed: {}, waveform: {}, residual: {} };
      await Promise.all(
        kinds.flatMap((kind) =>
          sites.map(async (site) => {
            const record = source.waveforms[kind][site],
              file = 'fig1-' + kind + '-' + site + '.txt';
            const bytes = await verified(asset + file, record.sha256);
            staged[kind][site] = parseTrace(new TextDecoder().decode(bytes), record);
          })
        )
      );
      data = staged;
      $('study').inert = false;
      drawTrace();
      drawSpectrum();
    }
    await Promise.all(
      sites.map(async (site) => {
        const img = $('photo-' + site.toLowerCase()),
          path = asset + site + '.jpg';
        if (img.complete && img.naturalWidth) return;
        await verified(path, source.photos[site].sha256);
        img.src = path;
        await img.decode();
      })
    );
    $('status').textContent = '';
  } catch {
    $('status').textContent = data
      ? 'The site photographs could not be verified. The strain study is available.'
      : 'The source time series could not be verified.';
    $('retry').hidden = false;
  } finally {
    loading = false;
  }
}
$('retry').onclick = load;
load();
