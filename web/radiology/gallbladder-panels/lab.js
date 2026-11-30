const $ = (id) => document.getElementById(id);
const manifestHash = '160924d9a56646ac55c2de52d9e1ceff696b2cff3d060948e8acd6052b5a9cd2';
const sourceFiles = new Map([
  ['pmc12181115-fig1', '/app/reference-media/radiology-open/gallbladder-pmc12181115-fig1.png'],
  ['pmc12181115-fig4', '/app/reference-media/radiology-open/gallbladder-pmc12181115-fig4.jpg'],
  ['pmc12181115-fig6', '/app/reference-media/radiology-open/gallbladder-pmc12181115-fig6.png'],
  ['pmc5359147-fig3', '/app/reference-media/radiology-open/gallbladder-pmc5359147-fig3.png'],
  ['pmc5359147-fig5', '/app/reference-media/radiology-open/gallbladder-pmc5359147-fig5.png'],
  ['pmc5359147-fig6', '/app/reference-media/radiology-open/gallbladder-pmc5359147-fig6.png'],
  ['pmc5359147-fig7', '/app/reference-media/radiology-open/gallbladder-pmc5359147-fig7.jpg'],
  ['pmc5359147-fig8', '/app/reference-media/radiology-open/gallbladder-pmc5359147-fig8.jpg'],
  ['pmc5359147-fig9', '/app/reference-media/radiology-open/gallbladder-pmc5359147-fig9.png'],
  ['pmc7002643-fig1', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig1.png'],
  ['pmc7002643-fig3', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig3.png'],
  ['pmc7002643-fig4', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig4.png'],
  ['pmc7002643-fig5', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig5.png'],
  ['pmc7002643-fig9', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig9.png'],
  ['pmc7002643-fig10', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig10.png'],
  ['pmc7002643-fig11', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig11.png'],
  ['pmc7002643-fig12', '/source-media/reference-media/lesson-sources/gallstone-imaging/murphy-2020-fig12.png'],
]);
const reports = new Map([
  ['ct.liver-mass', 'CT focal liver lesion report'],
  ['ct.liver-lirads', 'CT liver surveillance report'],
  ['ct.liver-lirads-calculated', 'CT LI-RADS report'],
  ['ct.chest-abdomen-pelvis', 'CT chest, abdomen and pelvis report'],
  ['ra.ultrasound-gallbladder', 'gallbladder ultrasound report'],
  ['ra.liver-masses', 'CT and MRI liver masses report'],
  ['ra.liver-lirads', 'CT and MRI liver LI-RADS report'],
  ['liver.lirads-calculated', 'calculated CT/MRI LI-RADS report'],
  ['ra.ct-pancreatitis', 'CT acute pancreatitis report'],
  ['ra.ct-pancreatic-cancer', 'CT pancreatic cancer staging report'],
  ['ra.pancreatic-cysts', 'CT and MRI pancreatic cyst report']
]);
const areas = new Map([
  [
    'gallbladder-lumen',
    'Inspect the material within the lumen, its relation to the wall, and any corresponding shadow or mural abnormality in the published example.'
  ],
  [
    'gallbladder-wall',
    'Inspect the wall and its interfaces. Use the source markers to locate the feature discussed in the caption.'
  ],
  [
    'pericholecystic',
    'The perforation case pairs an ultrasound wall defect with surrounding inflammatory changes shown on CT. A separate tumour example shows tissue along the gallbladder–liver interface.'
  ]
]);
const preferred = {
  'gallbladder-lumen': {
    CT: ['pmc7002643-fig4', 'whole', ''],
    other: ['pmc7002643-fig1', 'whole', '']
  },
  'gallbladder-wall': {
    CT: ['pmc5359147-fig3', 'b', 'a'],
    other: ['pmc5359147-fig5', 'b', 'd']
  },
  pericholecystic: {
    CT: ['pmc12181115-fig6', 'middle', 'right'],
    other: ['pmc12181115-fig6', 'left', 'middle']
  }
};
let index,
  figure,
  sourceImage,
  loadVersion = 0,
  controller,
  from;

async function sha(bytes) {
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return Array.from(hash, (b) => b.toString(16).padStart(2, '0')).join('');
}

function readContext() {
  const q = new URLSearchParams(location.search);
  const allowed = ['from', 'area', 'figure', 'panel'];
  if (
    [...q.keys()].some((key) => !allowed.includes(key)) ||
    allowed.some((key) => q.getAll(key).length > 1 || q.get(key) === '') ||
    (q.has('from') && !reports.has(q.get('from'))) ||
    (q.has('area') && !areas.has(q.get('area'))) ||
    q.has('figure') !== q.has('panel')
  )
    return null;
  return Object.fromEntries(allowed.map((key) => [key, q.get(key) || '']));
}

function navigation(referrer) {
  const back = $('return');
  back.href = referrer ? '/app/#/radiology/' + referrer : '/app/#/node/rad.5.biliary';
  back.textContent = referrer ? 'Return to ' + reports.get(referrer) : 'Return to Biliary Obstruction';
  const views = [
    ['clinical_image', 'Unmarked CT', 'ct-section'],
    ['schematic', 'Gallbladder section map', 'ct-section'],
    ['model', 'Gallbladder in 3D', 'source-surface']
  ];
  $('native-links').replaceChildren(
    ...views.map(([representation, name, anchor]) => {
      const query = new URLSearchParams({
        exam: 'ct.chest-abdomen-pelvis',
        row: 'gallbladder-pancreas-and-spleen',
        label: 'gallbladder',
        representation
      });
      if (['ct.liver-mass', 'ct.liver-lirads', 'ct.liver-lirads-calculated'].includes(referrer))
        query.set('from', referrer);
      const a = document.createElement('a');
      a.href = '/app/anatomy/ct-torso-s0028/index.html?' + query + '#' + anchor;
      a.textContent = name;
      a.target = '_blank';
      a.rel = 'noopener';
      return a;
    })
  );
}

function panelTitle(p) {
  if (p.id === 'whole') return 'Whole image · ' + p.modality;
  if (figure.panel_identity === 'position_unlettered') {
    return p.id[0].toUpperCase() + p.id.slice(1) + ' image · ' + p.modality;
  }
  return 'Panel ' + p.id + ' · ' + p.modality;
}

function comparisonOptions(wanted) {
  const first = $('primary').value;
  const available = figure.panels.filter((p) => p.id !== first);
  $('comparison').replaceChildren(
    new Option('Single panel', ''),
    ...available.map((p) => new Option(panelTitle(p), p.id))
  );
  $('comparison').value = available.some((p) => p.id === wanted) ? wanted : '';
  $('comparison').disabled = !available.length;
}

function hideImages() {
  $('panels').hidden = true;
  $('original').hidden = true;
}

function paint(id, rect, alt) {
  const canvas = $(id),
    [x, y, w, h] = rect;
  canvas.width = w;
  canvas.height = h;
  canvas.setAttribute('aria-label', alt);
  const ctx = canvas.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(sourceImage, x, y, w, h, 0, 0, w, h);
  const scroller = canvas.parentElement;
  scroller.scrollLeft = 0;
  scroller.scrollTop = 0;
}

function render() {
  if (!sourceImage) return;
  $('workspace').classList.toggle('native-size', $('scale').value === 'native');
  const showWhole = $('context').checked;
  $('original').hidden = !showWhole;
  $('panels').hidden = showWhole;
  const first = figure.panels.find((p) => p.id === $('primary').value);
  const second = figure.panels.find((p) => p.id === $('comparison').value);
  if (showWhole) {
    paint(
      'whole-image',
      [0, 0, figure.width, figure.height],
      figure.title + ' · full published figure'
    );
    $('whole-dimensions').textContent = figure.width + ' × ' + figure.height + ' original pixels.';
  } else {
    $('panels').classList.toggle('single', !second);
    $('right-panel').hidden = !second;
    for (const [side, part] of [
      ['left', first],
      ['right', second]
    ]) {
      if (!part) continue;
      const title = panelTitle(part);
      $(side + '-title').textContent = title;
      $(side + '-note').textContent = part.observation;
      paint(side + '-image', part.bounds, title + '. ' + part.observation);
    }
  }
  $('image-status').textContent =
    'Verified source image · ' +
    figure.article +
    ', figure ' +
    figure.number +
    ' · ' +
    ($('scale').value === 'native' ? 'native pixel scale' : 'fit to available width') +
    '.';
}

async function verifiedImage(requested, signal) {
  const file = sourceFiles.get(requested.id);
  if (!file || file !== requested.src) throw Error('Unknown published file.');
  const response = await fetch(file, {signal, mode: 'same-origin', credentials: 'same-origin'});
  if (!response.ok) throw Error('Published image unavailable.');
  const blob = await response.blob();
  if (await sha(await blob.arrayBuffer()) !== requested.sha256) throw Error('Image fingerprint differs.');
  const bitmap = await createImageBitmap(blob);
  if (bitmap.width !== requested.width || bitmap.height !== requested.height) {
    bitmap.close();
    throw Error('Source image dimensions differ.');
  }
  return bitmap;
}

async function compareStones() {
  const button = $('compare-stones');
  button.disabled = true;
  $('stone-status').textContent = 'Verifying both published CT images…';
  const views = [];
  try {
    for (const [id, target] of [['pmc7002643-fig3','low-stones'], ['pmc7002643-fig4','high-stones']]) {
      const record = index.figures.find(f => f.id === id);
      views.push({target, bitmap: await verifiedImage(record)});
    }
    for (const {target,bitmap} of views) {
      const canvas = $(target);
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      canvas.getContext('2d').drawImage(bitmap, 0, 0);
    }
    $('stones-pair').hidden = false;
    $('stone-status').textContent = 'Both source images verified.';
    button.hidden = true;
  } catch {
    $('stones-pair').hidden = true;
    $('stone-status').textContent = 'The CT comparison could not be verified.';
    button.textContent = 'Retry CT comparison';
  } finally {
    views.forEach(view => view.bitmap.close());
    button.disabled = false;
  }
}

async function loadImage() {
  const generation = ++loadVersion;
  controller?.abort();
  controller = new AbortController();
  const requested = figure;
  sourceImage?.close();
  sourceImage = null;
  hideImages();
  $('image-status').textContent = 'Verifying figure ' + requested.number + '…';
  $('retry-image').hidden = true;
  try {
    const decoded = await verifiedImage(requested, controller.signal);
    if (generation !== loadVersion) {
      decoded.close();
      return;
    }
    sourceImage = decoded;
    render();
  } catch {
    if (generation !== loadVersion) return;
    hideImages();
    $('image-status').textContent =
      'The selected source image could not be verified. Retry to display its panels.';
    $('retry-image').hidden = false;
  }
}

function chooseFigure(id, left, right) {
  figure = index.figures.find((f) => f.id === id);
  $('figure').value = id;
  const p = figure.panels;
  const a = p.find((part) => part.id === left) || p[0];
  $('primary').replaceChildren(...p.map((part) => new Option(panelTitle(part), part.id)));
  $('primary').value = a.id;
  comparisonOptions(right === undefined ? p.find((part) => part.id !== a.id)?.id : right);
  const article = index.articles[figure.article];
  $('caption').textContent = figure.caption;
  $('credit').textContent =
    article.authors.join(', ') +
    '. ' +
    article.title +
    '. ' +
    article.copyright +
    '. Figure ' +
    figure.number +
    '. Panel extraction and labels by Primer.';
  $('article-link').href = article.url + '#Fig' + figure.number;
  $('licence').href = article.license_url;
  $('licence').textContent = article.license;
  loadImage();
}

function filterArea(selection) {
  const area = $('area').value;
  const choices = index.figures.filter((f) => !area || f.areas.includes(area));
  $('figure').replaceChildren(
    ...choices.map((f) => new Option(f.title + ' · ' + f.article + ', fig. ' + f.number, f.id))
  );
  const modality = from && from !== 'ra.ultrasound-gallbladder' ? 'CT' : 'other';
  const [id, a, b] = area
    ? preferred[area][modality]
    : modality === 'CT'
      ? ['pmc5359147-fig3', 'b', 'a']
      : ['pmc5359147-fig3', 'a', 'b'];
  $('area-note').textContent = area ? areas.get(area) : '';
  if (selection?.figure) {
    const exact = choices.find((f) => f.id === selection.figure);
    if (!exact || !exact.panels.some((p) => p.id === selection.panel)) return false;
    chooseFigure(exact.id, selection.panel);
  } else {
    chooseFigure(id, a, b);
  }
  return true;
}

async function start() {
  const selection = readContext();
  $('workspace').hidden = true;
  $('retry-index').hidden = true;
  $('browse-all').hidden = true;
  if (!selection) {
    navigation('');
    $('status').textContent =
      'This link has an unknown or repeated report selector. Browse the index to choose a source.';
    $('browse-all').hidden = false;
    return;
  }
  from = selection.from;
  navigation(from);
  $('status').textContent = 'Verifying the figure index…';
  try {
    const response = await fetch('manifest.json', {
      mode: 'same-origin',
      redirect: 'error',
      credentials: 'same-origin'
    });
    if (!response.ok) throw Error();
    const bytes = await response.arrayBuffer();
    if ((await sha(bytes)) !== manifestHash) throw Error();
    index = JSON.parse(new TextDecoder().decode(bytes));
    $('area').value = selection.area;
    $('workspace').hidden = false;
    $('status').textContent = '';
    if (!filterArea(selection)) {
      $('workspace').hidden = true;
      $('status').textContent =
        'This panel does not belong to the selected figure or report area. Browse the index to choose a source.';
      $('browse-all').hidden = false;
    }
  } catch {
    $('status').textContent = 'The published figure index could not be verified.';
    $('retry-index').hidden = false;
  }
}

function remember(exact) {
  const address = new URL(location.href);
  const area = $('area').value;
  if (area) address.searchParams.set('area', area);
  else address.searchParams.delete('area');
  if (exact) {
    address.searchParams.set('figure', figure.id);
    address.searchParams.set('panel', $('primary').value);
  } else {
    address.searchParams.delete('figure');
    address.searchParams.delete('panel');
  }
  history.replaceState(null, '', address);
}
$('area').addEventListener('change', () => {
  filterArea();
  remember(false);
});
$('figure').addEventListener('change', () => {
  chooseFigure($('figure').value);
  remember(true);
});
$('primary').addEventListener('change', () => {
  const current = $('comparison').value;
  comparisonOptions(
    current === $('primary').value ? figure.panels.find((p) => p.id !== current)?.id : current
  );
  render();
  remember(true);
});
$('comparison').addEventListener('change', render);
$('context').addEventListener('change', render);
$('scale').addEventListener('change', render);
$('retry-index').addEventListener('click', start);
$('retry-image').addEventListener('click', loadImage);
$('browse-all').addEventListener('click', () => {
  history.replaceState(null, '', location.pathname);
  start();
});
start();

$('compare-stones').addEventListener('click', compareStones);
