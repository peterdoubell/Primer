import { fingerprint } from '../../anatomy/segthy-001/native-volume.mjs';

const $ = (id) => document.getElementById(id);
const signature = '4584ccef182a213fb7052decdccbae871a06108d56ba4fe954819a568b738b9b';
const base = '/source-media/reference-media/lesson-sources/vertebral-numbering/';
const methods = ['Sacralised L5', 'Lumbarised S1', 'Numerical variant with an ordinary-appearing junction'];
const counts = [
  'One extra mobile vertebra',
  'One fewer mobile vertebra',
  'Usual number with transitional morphology',
];
const cases = [
  {
    question: 'With the paper’s counting convention, how did the authors classify the transitional segment?',
    answers: methods,
    correct: 0,
    guide: 'Count from C2 on the full sagittal view. Inspect the junction on panels b and c.',
    notes: [
      '',
      'Coronal MRI shows the shape of the junction.',
      'The AP lumbar radiograph shows the transitional vertebra and the author’s right-side marker.',
    ],
    hint: 'Compare the position of the transitional segment in the whole-spine count with its shape on the coronal view.',
    conclusion:
      'The transitional segment follows L4 in the authors’ count. They identified a sacralised L5. The coronal MRI and AP radiograph show its transitional morphology.',
  },
  {
    question: 'Which segment did the authors identify as lumbarised after counting from C2?',
    answers: ['L5', 'S1', 'The count was indeterminate on the complete study'],
    correct: 1,
    guide: 'Compare the whole sagittal image with the coronal MRI and the two radiographic views.',
    notes: [
      '',
      'Coronal MRI shows the lumbar-like upper sacral segment.',
      'The whole-spine AP radiograph provides a counting reference.',
      'The enlarged lumbar view shows junctional morphology. Use the whole-spine view for enumeration.',
    ],
    hint: 'Use the whole-spine count to identify the segment immediately below L5.',
    conclusion:
      'The authors counted a transitional segment below L5 and classified it as lumbarised S1. The magnified radiograph helps show morphology.',
  },
  {
    question:
      'After accounting for the fused cervical segments, which numerical variant did the authors report?',
    answers: counts,
    correct: 0,
    guide: 'Inspect the cervical posterior elements before continuing the count caudally.',
    notes: [
      '',
      'Coronal 3D SPACE MRI accompanies the whole-spine sagittal image. The authors reported prior injuries and C4–C6 fusion.',
    ],
    hint: 'The authors used the posterior elements to count through C4–C6. Continue the count through the lower spine.',
    conclusion:
      'The authors reported one extra mobile vertebra with an ordinary-appearing lumbosacral junction. They used the posterior elements to recognise the fused C4–C6 segments.',
  },
  {
    question: 'Under the authors’ convention, how many morphologically lumbar vertebrae are present?',
    answers: ['Four', 'Five', 'Six'],
    correct: 0,
    guide: 'Account for the C3–C4 block vertebra while tracing the full sagittal image.',
    notes: [],
    hint: 'Use the paper’s assumption of seven cervical and twelve thoracic vertebrae, then count the remaining lumbar-type vertebrae.',
    conclusion:
      'The authors reported four morphologically lumbar vertebrae and one fewer mobile vertebra. They described C3–C4 block formation and an ordinary-appearing lumbosacral junction.',
  },
];
const backLinks = {
  'ct.spine-lumbar': 'CT lumbar spine report',
  'mri.spine-lumbar-contrast': 'Contrast lumbar MRI report',
  'ra.mri-lumbar-disc': 'Lumbar disc MRI report',
};
const q = new URLSearchParams(location.search),
  from = q.get('from');
if (q.getAll('from').length === 1 && Object.hasOwn(backLinks, from)) {
  $('back').href = '/app/#/radiology/' + from;
  $('back').textContent = '← ' + backLinks[from];
}
const states = cases.map(() => ({ points: [], choice: null, feedback: '', revealed: false, panel: 1 }));
const cache = new Map();
let index,
  active = 0,
  bitmap,
  generation = 0,
  marking = false,
  cursor = { x: 0, y: 0 },
  controller;
const node = (tag, text) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  return n;
};
function resize() {
  for (const [canvas, box] of [
    ['primary', 'main-box'],
    ['companion', 'comp-box'],
    ['original', 'full-box'],
  ]) {
    const c = $(canvas),
      b = $(box),
      w = b.parentElement.clientWidth;
    if (!w || !c.width) continue;
    const fit = Math.min(w / c.width, (innerHeight * 0.66) / c.height, 1.5);
    const s = $('scale').value === 'fit' ? fit : Number($('scale').value);
    b.style.width = c.width * s + 'px';
    b.style.height = c.height * s + 'px';
  }
}
function paint(id, panel) {
  const f = index[active],
    c = $(id);
  c.width = panel.width;
  c.height = f.height;
  c.getContext('2d').drawImage(bitmap, panel.x, 0, panel.width, f.height, 0, 0, panel.width, f.height);
  c.setAttribute(
    'aria-label',
    'Figure ' + f.figure + ' · ' + panel.name + (id === 'primary' ? ' · whole-spine counting view' : '')
  );
}
function companion() {
  const f = index[active],
    k = states[active].panel;
  if (f.panels.length < 2) return;
  const panel = f.panels[k];
  paint('companion', panel);
  $('panel-note').textContent = cases[active].notes[k];
  resize();
}
function marks() {
  const svg = $('marks'),
    points = states[active].points,
    c = $('primary');
  svg.replaceChildren();
  svg.setAttribute('viewBox', '0 0 ' + c.width + ' ' + c.height);
  const element = (name, attrs) => {
    const n = document.createElementNS('http://www.w3.org/2000/svg', name);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    return n;
  };
  for (const [i, { x, y }] of points.entries()) {
    const t = element('text', { x, y: y + 3, 'text-anchor': 'middle' });
    t.textContent = String(i + 1);
    svg.append(
      element('circle', { cx: x, cy: y, r: 6.5, fill: '#a6ece4', stroke: '#05262f', 'stroke-width': 0.8 }),
      t
    );
  }
  if (marking)
    svg.append(
      element('path', {
        d: 'M ' + (cursor.x - 6) + ' ' + cursor.y + ' h 12 M ' + cursor.x + ' ' + (cursor.y - 6) + ' v 12',
        stroke: '#ffd360',
        'stroke-width': 1.5,
      })
    );
  $('mark-count').textContent = points.length + ' counting mark' + (points.length === 1 ? '' : 's');
  $('mark').setAttribute('aria-pressed', String(marking));
  $('mark-help').hidden = !marking;
  $('undo').disabled = $('clear').disabled = !points.length;
}
function answerForm() {
  const s = states[active],
    item = cases[active];
  $('question').textContent = item.question;
  $('answers').replaceChildren();
  for (const [i, answer] of item.answers.entries()) {
    const label = node('label'),
      radio = node('input');
    radio.type = 'radio';
    radio.name = 'classification';
    radio.value = String(i);
    radio.checked = s.choice === i;
    radio.onchange = () => {
      s.choice = i;
      s.feedback = '';
      s.revealed = false;
      feedback();
    };
    label.append(radio, document.createTextNode(answer));
    $('answers').append(label);
  }
  feedback();
}
function feedback() {
  const s = states[active];
  $('feedback').textContent = s.revealed ? cases[active].conclusion : s.feedback;
  $('check').disabled = s.choice === null;
  $('reveal').textContent = s.revealed ? 'Hide source interpretation' : 'Show source interpretation';
}
function show() {
  const f = index[active],
    s = states[active],
    item = cases[active],
    p = f.panels[0];
  $('workspace').hidden = false;
  $('primary-title').textContent = 'Figure ' + f.figure + (f.panels.length === 1 ? '' : 'a') + ' · ' + p.name;
  $('primary-note').textContent = item.guide;
  paint('primary', p);
  $('secondary').hidden = f.panels.length === 1;
  $('panel').replaceChildren(
    ...f.panels.slice(1).map((v, i) => new Option(v.id + ' · ' + v.name, String(i + 1)))
  );
  if (f.panels.length > 1) {
    $('panel').value = String(s.panel);
    companion();
  }
  paint('original', { x: 0, width: f.width, name: 'complete published figure' });
  cursor = { x: Math.floor(p.width / 2), y: Math.floor(f.height * 0.1) };
  marking = false;
  marks();
  answerForm();
  resize();
}
async function load(n) {
  const run = ++generation;
  controller?.abort();
  controller = new AbortController();
  active = n;
  $('workspace').hidden = true;
  $('retry').hidden = true;
  $('status').textContent = 'Verifying the publication figure…';
  try {
    if (!index) {
      const resp = await fetch('figures.json', { signal: controller.signal, redirect: 'error' });
      if (!resp.ok) throw Error();
      const b = await resp.arrayBuffer();
      if ((await fingerprint(b)) !== signature) throw Error();
      index = JSON.parse(new TextDecoder().decode(b));
      $('controls').disabled = false;
    }
    let img = cache.get(n);
    const f = index[n];
    if (!img) {
      const resp = await fetch(base + f.file, { signal: controller.signal, redirect: 'error' });
      if (!resp.ok) throw Error();
      const b = await resp.arrayBuffer();
      if ((await fingerprint(b)) !== f.sha256) throw Error();
      img = await createImageBitmap(new Blob([b], { type: 'image/jpeg' }));
      if (img.width !== f.width || img.height !== f.height) throw Error();
      cache.set(n, img);
    }
    if (run !== generation) return;
    bitmap = img;
    $('status').textContent = '';
    show();
  } catch {
    if (run !== generation) return;
    $('status').textContent = 'The publication source could not be verified.';
    $('retry').hidden = false;
  }
}
$('case').onchange = () => {
  const n = Number($('case').value) - 1;
  $('full').open = false;
  load(n);
};
$('panel').onchange = () => {
  states[active].panel = Number($('panel').value);
  companion();
};
$('scale').onchange = resize;
$('full').ontoggle = resize;
window.addEventListener('resize', resize);
$('retry').onclick = () => load(active);
$('mark').onclick = () => {
  marking = !marking;
  marks();
  if (marking) $('primary').focus({ preventScroll: true });
};
$('undo').onclick = () => {
  states[active].points.pop();
  marks();
};
$('clear').onclick = () => {
  states[active].points.length = 0;
  marks();
};
const clamp = (x, end) => Math.max(0, Math.min(end - 1, Math.round(x)));
$('primary').onclick = (e) => {
  if (!marking) return;
  const c = $('primary'),
    r = c.getBoundingClientRect();
  cursor = {
    x: clamp(((e.clientX - r.left) * c.width) / r.width, c.width),
    y: clamp(((e.clientY - r.top) * c.height) / r.height, c.height),
  };
  states[active].points.push({ ...cursor });
  marks();
};
$('primary').onkeydown = (e) => {
  if (!marking) return;
  const step = e.shiftKey ? 10 : 1,
    c = $('primary'),
    d = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
  if (d) {
    e.preventDefault();
    cursor = { x: clamp(cursor.x + d[0], c.width), y: clamp(cursor.y + d[1], c.height) };
    marks();
  } else if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    states[active].points.push({ ...cursor });
    marks();
  }
};
$('quiz').onsubmit = (e) => {
  e.preventDefault();
  const s = states[active],
    item = cases[active];
  if (s.choice === null) return;
  s.revealed = s.choice === item.correct;
  s.feedback = s.revealed ? '' : item.hint;
  feedback();
};
$('reveal').onclick = () => {
  states[active].revealed = !states[active].revealed;
  feedback();
};
load(0);
