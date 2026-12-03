import { obliqueStudy } from './oblique-reader.mjs';
import { openNativeStudy } from '../native-sections/reader.mjs';

const byId = (id) => document.getElementById(id);
const format = (value) => value.toLocaleString('en-US', { maximumFractionDigits: 2 });
const chart = byId('profile'),
  slider = byId('profile-k');
let current, active, scan, jump;
const margin = { left: 60, right: 18, top: 24, bottom: 30 };

function inspect(k) {
  const focus =
    active?.axial[k].focusIJ ||
    scan.labels.map((row) => row.axial[k].focusIJ).find(Boolean) ||
    current.slice(0, 2);
  jump([...focus, k]);
}

function drawProfile() {
  if (!scan || !current) return;
  const w = chart.clientWidth,
    h = chart.clientHeight;
  if (!w || !h) return;
  const scale = window.devicePixelRatio || 1;
  chart.width = Math.round(w * scale);
  chart.height = Math.round(h * scale);
  const ctx = chart.getContext('2d');
  ctx.scale(chart.width / w, chart.height / h);
  const width = w - margin.left - margin.right,
    height = h - margin.top - margin.bottom;
  const mm2 = scan.spacingMm[0] * scan.spacingMm[1];
  const peak = Math.max(...scan.labels.flatMap((row) => row.axial.map((v) => v.count))) * mm2;
  const ceiling = Math.ceil(peak / 250) * 250;
  const x = (k) => margin.left + (k * width) / (scan.shape[2] - 1);
  const y = (area) => margin.top + height * (1 - area / ceiling);
  ctx.font = '12px system-ui';
  ctx.textAlign = 'right';
  for (const a of [0, ceiling / 2, ceiling]) {
    ctx.strokeStyle = '#405160';
    ctx.beginPath();
    ctx.moveTo(margin.left, y(a));
    ctx.lineTo(w - margin.right, y(a));
    ctx.stroke();
    ctx.fillStyle = '#d9e1e8';
    ctx.fillText(format(a), margin.left - 8, y(a) + 4);
  }
  ctx.textAlign = 'left';
  ctx.fillText('mm²', 8, 13);
  for (const row of scan.labels) {
    ctx.lineWidth = 2;
    ctx.strokeStyle = 'rgb(' + row.color.join(',') + ')';
    ctx.beginPath();
    row.axial.forEach((v, k) => {
      if (k) ctx.lineTo(x(k), y(v.count * mm2));
      else ctx.moveTo(x(k), y(v.count * mm2));
    });
    ctx.stroke();
  }
  ctx.strokeStyle = '#f1f3f5';
  ctx.lineWidth = 1;
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ctx.moveTo(x(current[2]), margin.top);
  ctx.lineTo(x(current[2]), h - margin.bottom);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillText('0', margin.left, h - 8);
  ctx.textAlign = 'center';
  ctx.fillText('Axial index K', margin.left + width / 2, h - 8);
  ctx.textAlign = 'right';
  ctx.fillText(String(scan.shape[2] - 1), w - margin.right, h - 8);
}
function setup(record, controls) {
  scan = record;
  obliqueStudy(record, controls, () => current);
  jump = controls.go;
  slider.max = record.shape[2] - 1;
  slider.disabled = false;
  slider.oninput = () => inspect(slider.valueAsNumber);
  chart.onclick = (event) => {
    const rect = chart.getBoundingClientRect();
    const fraction = (event.clientX - rect.left - margin.left) / (rect.width - margin.left - margin.right);
    inspect(Math.round(Math.max(0, Math.min(1, fraction)) * (record.shape[2] - 1)));
  };
  const cellVolume = record.spacingMm.reduce((a, b) => a * b, 1) / 1000;
  const table = byId('volume-table');
  table.replaceChildren();
  for (const row of record.labels) {
    const tr = table.insertRow(),
      name = document.createElement('th');
    name.scope = 'row';
    name.textContent = row.name;
    tr.append(name);
    tr.insertCell().textContent = format(row.voxelCount * cellVolume) + ' mL';
    tr.insertCell().textContent = (row.code === 1 ? '254.1' : '358.2') + ' mL';
  }
  new ResizeObserver(drawProfile).observe(chart);
}
function update(record, point, selected) {
  current = [...point];
  active = selected;
  const k = point[2],
    area = record.spacingMm[0] * record.spacingMm[1];
  const [tl, fl] = record.labels.map((row) => row.axial[k].count);
  slider.value = k;
  byId('profile-value').textContent = k + ' / ' + (record.shape[2] - 1);
  let message = 'True lumen ' + format(tl * area) + ' mm² · False lumen ' + format(fl * area) + ' mm².';
  if (tl + fl)
    message +=
      ' The false lumen occupies ' +
      format((100 * fl) / (tl + fl)) +
      '% of the labelled area on this section.';
  else message += ' This section has no labelled lumen cells.';
  byId('profile-result').textContent = message;
  drawProfile();
}

openNativeStudy({
  modality: 'CTA',
  signature: '2a8770464c58e696745d1bad7020a3d2660ef34b03761ac584f2eee7acf20753',
  codes: [1, 2],
  shape: [512, 512, 460],
  prefix: '/source-media/reference-media/lesson-sources/graz-cta17/',
  initialFiles: [
    'plane-ij-354.gz',
    'plane-ik-352.gz',
    'plane-jk-275.gz',
    'plane-ij-402.gz',
    'plane-ik-235.gz',
    'plane-jk-218.gz'
  ],
  referrers: ['ra.ct-acute-aortic-syndrome', 'ra.thoracic-aorta-measurement'],
  returnLabel: 'Return to the referring aortic report',
  groups: [],
  displayViews: ['raw', 'map'],
  focusModel: true,
  defaultCode: 2,
  onReady: setup,
  onPosition: update,
  describeSample: (_, point, value) => 'Source NRRD index ' + point.join(', ') + ' · stored CT ' + value,
  describeSource: (record) =>
    'Graz cta17 · ' +
    record.shape.join(' × ') +
    ' voxels. In-plane sampling is 0.69140625 mm and the slice increment is 1.5 mm. The published reconstructed slice thickness is 2.0 mm.'
});
