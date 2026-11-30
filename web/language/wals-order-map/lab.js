import { FEATURES, colors, scopeRows, crossTable, mapRows, orderClues, roleNames } from './model.mjs';
import { atlasMap } from './atlas.mjs';
const $ = (id) => document.getElementById(id);
const number = (x) => x.toLocaleString('en-US');
const dataPath = '/source-media/reference-media/lesson-sources/wals-order-map/';
const DATA_HASH = '657ee62b7372223517f29c246ec4729953d733f9c8ead643fef8f856a3beca36';
const PHOTO_HASH = 'f55226d46d27e05511f2118dc6aa24f5dbf9b6b2cddc87cc6e0e7dd067c00b11';
let data,
  map,
  scope = [],
  visible = [],
  selected,
  pair = null,
  photoAvailable = false,
  photoPending = false,
  exercise = null,
  answer = [];
const names = { S: 'Subject', O: 'Object', V: 'Verb' };
function options(el, items, first, keep) {
  el.replaceChildren(
    ...(first ? [new Option(first, '')] : []),
    ...items.map(([key, name]) => new Option(name, key))
  );
  if (keep !== undefined && [...el.options].some((o) => o.value === String(keep))) el.value = keep;
}
function node(tag, text, cls) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function safeSource(url, title) {
  const a = node('a', title);
  a.href = url;
  a.target = '_blank';
  a.rel = 'noopener';
  return a;
}
function category(feature, code) {
  return data.features[feature].codes.find((c) => c.number === code)?.name || 'Unrecorded';
}
function figureChips(values) {
  const fig = node('div', undefined, 'diagram');
  for (const t of values) fig.append(node('span', t, 'chip'));
  return fig;
}
async function bytes(path, sha) {
  const response = await fetch(path, { credentials: 'same-origin' });
  if (!response.ok) throw Error('Source file unavailable.');
  const b = await response.arrayBuffer();
  const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', b)), (v) =>
    v.toString(16).padStart(2, '0')
  ).join('');
  if (digest !== sha) throw Error('Source fingerprint changed.');
  return b;
}
function detail() {
  const el = $('detail');
  el.replaceChildren();
  if (!selected) {
    el.append(node('p', 'No matching language record.'));
    return;
  }
  const row = selected;
  const head = node('h3', row.name);
  el.append(
    head,
    node('p', [row.family, row.genus, row.area].filter(Boolean).join(' · ')),
    node(
      'p',
      'WALS ' +
        row.id +
        ' · ' +
        Math.abs(row.lat) +
        '° ' +
        (row.lat < 0 ? 'S' : 'N') +
        ', ' +
        Math.abs(row.lon) +
        '° ' +
        (row.lon < 0 ? 'W' : 'E'),
      'src'
    )
  );
  const dl = node('dl');
  for (const feature of FEATURES) {
    const val = row.values[feature];
    dl.append(node('dt', data.features[feature].name));
    const dd = node('dd');
    dl.append(dd);
    if (!val) {
      dd.textContent = 'No observation in this release.';
      continue;
    }
    const label = category(feature, val.code);
    dd.append(node('strong', label));
    if (feature === '81A' && val.code <= 6) dd.append(figureChips([...label].map((k) => names[k])));
    if (feature === '85A' && val.code <= 3)
      dd.append(
        figureChips(
          val.code === 1
            ? ['Noun phrase', 'Adposition']
            : val.code === 2
              ? ['Adposition', 'Noun phrase']
              : ['Noun phrase begins', 'Adposition', 'Noun phrase continues']
        )
      );
    dd.append(
      safeSource('https://wals.info/valuesets/' + encodeURIComponent(val.id), 'Source record ' + val.id)
    );
    if (val.source) dd.append(node('p', 'References in WALS: ' + val.source, 'src'));
    if (val.comment) dd.append(node('p', val.comment, 'src'));
  }
  el.append(dl);
}
function searchRecords(preferred) {
  const term = $('search').value.trim().toLocaleLowerCase();
  const matches = visible.filter(
    (r) => !term || [r.name, r.id, r.family, r.genus].some((v) => v.toLocaleLowerCase().includes(term))
  );
  options(
    $('record'),
    matches.map((r) => [r.id, r.name + ' (' + r.id + ')']),
    null
  );
  selected = matches.find((r) => r.id === preferred) || matches[0] || null;
  if (selected) $('record').value = selected.id;
  $('matches').textContent =
    number(matches.length) + ' matching ' + (matches.length === 1 ? 'record' : 'records') + '.';
  detail();
  map.draw(visible, $('feature').value, selected?.id);
}
function setCurrent(row, focus = false) {
  if (!row) return;
  $('search').value = '';
  searchRecords(row.id);
  if (focus) map.focus(row);
}
function mapPicked(hits) {
  const control = $('nearby-control');
  control.hidden = hits.length < 2;
  if (!hits.length) return;
  options(
    $('nearby'),
    hits.map((r) => [r.id, r.name + ' (' + r.id + ')']),
    null
  );
  setCurrent(hits[0]);
}
function drawTable(summary) {
  const a = data.features['81A'].codes,
    b = data.features['85A'].codes;
  const h = node('tr');
  h.append(node('th', 'Clause order'));
  for (const c of b) {
    const th = node('th', c.name);
    th.scope = 'col';
    h.append(th);
  }
  h.append(node('th', 'Paired total'));
  $('cross-head').replaceChildren(h);
  const body = $('cross-body');
  body.replaceChildren();
  for (const cat of a) {
    const tr = node('tr'),
      th = node('th', cat.name);
    th.scope = 'row';
    tr.append(th);
    const counts = summary.cells[cat.number - 1];
    for (const col of b) {
      const td = node('td'),
        count = counts[col.number - 1];
      const button = node('button', number(count));
      button.type = 'button';
      button.disabled = !count;
      button.setAttribute('aria-label', cat.name + ', ' + col.name + ', ' + count + ' records');
      button.setAttribute('aria-pressed', String(pair?.[0] === cat.number && pair?.[1] === col.number));
      button.onclick = () => {
        pair = [cat.number, col.number];
        $('category').value = '';
        $('search').value = '';
        redraw();
      };
      td.append(button);
      tr.append(td);
    }
    tr.append(node('td', number(counts.reduce((a, b) => a + b, 0))));
    body.append(tr);
  }
}
function redraw() {
  const feature = $('feature').value,
    group = $('area').value,
    sample = $('sample').value;
  const areas = scopeRows(data.languages, { area: group, sample }),
    families = [...new Set(areas.map((l) => l.family))].filter(Boolean).sort();
  options(
    $('family'),
    families.map((f) => [f, f]),
    'All families',
    $('family').value
  );
  scope = scopeRows(data.languages, { area: group, family: $('family').value, sample });
  const summary = crossTable(scope),
    cats = data.features[feature].codes,
    counts = summary.counts[feature];
  options(
    $('category'),
    cats.map((c) => [c.number, c.name]),
    'All recorded values',
    $('category').value
  );
  const current = Number($('category').value);
  visible = mapRows(scope, feature, current, pair).sort(
    (a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id)
  );
  const coded = counts.reduce((a, b) => a + b, 0);
  $('coverage').textContent =
    number(coded) +
    ' of ' +
    number(scope.length) +
    ' records in scope have this feature. ' +
    number(visible.length) +
    ' match the map filters.';
  $('paired').textContent =
    number(summary.paired) +
    ' records have both features. ' +
    number(scope.length - summary.paired) +
    ' have only one in this release.';
  $('pair-note').textContent = pair
    ? 'Mapped table cell · ' + category('81A', pair[0]) + ' and ' + category('85A', pair[1]) + '.'
    : '';
  $('clear-pair').hidden = !pair;
  $('nearby-control').hidden = true;
  drawTable(summary);
  const legend = $('legend');
  legend.replaceChildren();
  for (const c of cats) {
    const button = node('button');
    button.type = 'button';
    const swatch = node('i', undefined, 'swatch');
    swatch.style.backgroundColor = colors[feature][c.number - 1];
    button.append(swatch, c.name + ' · ' + number(counts[c.number - 1]));
    button.setAttribute('aria-pressed', String(current === c.number));
    button.onclick = () => {
      pair = null;
      $('category').value = current === c.number ? '' : c.number;
      $('search').value = '';
      redraw();
    };
    legend.append(button);
  }
  searchRecords(selected?.id || 'eng');
}
function newExercise() {
  const candidates = scope.filter((r) => r.values['81A']?.code <= 6);
  answer = [];
  $('feedback').textContent = '';
  if (!candidates.length) {
    exercise = null;
    $('clues').textContent = 'This scope has no record with a dominant clause order.';
  } else {
    const other =
      candidates.length > 1 ? candidates.filter((r) => r.id !== exercise?.row.id) : candidates;
    const row = other[Math.floor(Math.random() * other.length)],
      order = category('81A', row.values['81A'].code);
    exercise = { row, order };
    $('clues').textContent =
      row.name + ' · ' + orderClues(order).join(' ') + ' Choose all three roles in sequence.';
  }
  drawAnswer();
}
function drawAnswer() {
  $('answer').textContent = answer.length
    ? answer.map((k) => names[k]).join(' → ')
    : 'No roles chosen.';
  const tiles = $('tiles');
  tiles.replaceChildren();
  for (const k of ['S', 'V', 'O']) {
    const b = node('button', names[k]);
    b.type = 'button';
    b.disabled = !exercise || answer.includes(k);
    b.onclick = () => {
      answer.push(k);
      $('feedback').textContent = '';
      drawAnswer();
    };
    tiles.append(b);
  }
  $('undo').disabled = !answer.length;
  $('check').disabled = answer.length !== 3;
}
async function photo() {
  if (photoAvailable || photoPending) return;
  photoPending = true;
  $('photo-state').hidden = false;
  $('photo-state').textContent = 'Loading NASA’s July 2004 composite…';
  $('photo-retry').hidden = true;
  try {
    const raw = await bytes(dataPath + 'blue-marble-july-2004.jpg', PHOTO_HASH);
    const bitmap = await createImageBitmap(new Blob([raw], { type: 'image/jpeg' }));
    if (bitmap.width !== 5400 || bitmap.height !== 2700) throw Error('Unexpected image dimensions.');
    map.setPhoto(bitmap);
    photoAvailable = true;
    $('photo-state').textContent = 'Blue Marble · July 2004 · NASA Earth Observatory.';
    $('photo-state').hidden = $('base').value !== 'satellite';
  } catch {
    $('photo-state').textContent =
      'The satellite composite could not be verified. Coastlines are displayed.';
    $('photo-retry').hidden = $('base').value !== 'satellite';
  } finally {
    photoPending = false;
  }
}
async function start() {
  $('retry').hidden = true;
  try {
    data = JSON.parse(new TextDecoder().decode(await bytes(dataPath + 'atlas.json', DATA_HASH)));
    if (data.release !== 'v2020.6' || data.languages.length !== 1532) throw Error();
    map = atlasMap($('map'), data, mapPicked, (view) => {
      $('camera').textContent =
        number(view.displayed) +
        ' of ' +
        number(view.total) +
        ' matching locations in view · centre ' +
        view.lat.toFixed(1) +
        '°, ' +
        view.lon.toFixed(1) +
        '°. Drag or use the arrow keys to move.';
    });
    const areas = [...new Set(data.languages.map((r) => r.area))].filter(Boolean).sort();
    options(
      $('area'),
      areas.map((v) => [v, v]),
      'All macroareas'
    );
    $('workspace').inert = false;
    $('status').textContent = '';
    redraw();
    newExercise();
  } catch {
    $('status').textContent = 'The atlas data could not be verified.';
    $('retry').hidden = false;
  }
}
$('retry').onclick = start;
for (const id of ['area', 'family', 'sample'])
  $(id).onchange = () => {
    pair = null;
    $('search').value = '';
    redraw();
    newExercise();
  };
$('feature').onchange = () => {
  $('category').value = '';
  redraw();
};
$('category').onchange = () => {
  pair = null;
  $('search').value = '';
  redraw();
};
$('search').oninput = () => searchRecords(selected?.id);
$('record').onchange = () => {
  selected = visible.find((r) => r.id === $('record').value);
  detail();
  map.draw(visible, $('feature').value, selected?.id);
};
$('nearby').onchange = () => setCurrent(visible.find((r) => r.id === $('nearby').value));
$('focus-map').onclick = () => map.focus(selected);
$('projection').onchange = () => map.view($('projection').value);
$('base').onchange = () => {
  const v = $('base').value;
  map.setBase(v);
  $('photo-state').hidden = v !== 'satellite';
  $('photo-retry').hidden = true;
  if (v === 'satellite') photo();
};
$('photo-retry').onclick = photo;
$('zoom').oninput = () => map.zoom(Number($('zoom').value));
$('reset-map').onclick = () => {
  $('zoom').value = 1;
  map.reset();
};
$('clear-pair').onclick = () => {
  pair = null;
  redraw();
};
$('clear').onclick = () => {
  pair = null;
  for (const id of ['area', 'family', 'category', 'search']) $(id).value = '';
  $('sample').value = 'all';
  redraw();
  newExercise();
};
$('next').onclick = newExercise;
$('undo').onclick = () => {
  answer.pop();
  $('feedback').textContent = '';
  drawAnswer();
};
$('check').onclick = () => {
  const out = $('feedback');
  out.replaceChildren();
  if (!exercise) return;
  if (answer.join('') === exercise.order) {
    out.append(
      'Correct. ' + exercise.row.name + ' is coded ' + exercise.order + ' in feature 81A. ',
      safeSource(
        'https://wals.info/valuesets/' + encodeURIComponent(exercise.row.values['81A'].id),
        'Inspect the published record'
      )
    );
  } else
    out.textContent = 'Compare each neighbouring pair with the two precedence clues and try again.';
};
start();
