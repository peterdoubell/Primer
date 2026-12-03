const get = (id) => document.getElementById(id);
const hash = async (b) =>
  Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', b)), (x) =>
    x.toString(16).padStart(2, '0')
  ).join('');
const files = new Map([
  [2, '/source-media/reference-media/lesson-sources/renal-masses/li-2022-fig2.jpg'],
  [3, '/source-media/reference-media/lesson-sources/renal-masses/li-2022-fig3.jpg'],
  [4, '/source-media/reference-media/lesson-sources/renal-masses/li-2022-fig4.jpg']
]);
const query = new URLSearchParams(location.search),
  referral = query.getAll('from');
if (
  referral.length === 1 &&
  ['ra.solid-renal-masses', 'ra.renal-cysts-bosniak', 'mri.renal-mass', 'mri.renal-cyst'].includes(
    referral[0]
  )
) {
  get('back').href = '/app/#/radiology/' + referral[0];
  get('back').textContent = 'Return to the referring renal report';
  get('contour').href += '?' + new URLSearchParams({ from: referral[0] });
}
let packet,
  figure,
  bitmap,
  request,
  version = 0;
function controls(prefer) {
  const first = get('first').value;
  get('second').replaceChildren(
    new Option('Single panel', ''),
    ...figure.panels.filter((p) => p.id !== first).map((p) => new Option(p.id + ' · ' + p.view, p.id))
  );
  get('second').value = figure.panels.some((p) => p.id === prefer && p.id !== first) ? prefer : '';
}
function draw() {
  if (!bitmap) return;
  document.querySelector('main').classList.toggle('native', get('scale').value === 'native');
  for (const [control, id] of [
    ['first', 'left'],
    ['second', 'right']
  ]) {
    const frame = get(id),
      panel = figure.panels.find((p) => p.id === get(control).value);
    frame.hidden = !panel;
    if (!panel) continue;
    const [x, y, w, h] = panel.bounds,
      canvas = frame.querySelector('canvas');
    canvas.width = w;
    canvas.height = h;
    canvas.getContext('2d').drawImage(bitmap, x, y, w, h, 0, 0, w, h);
    frame.querySelector('h2').textContent = panel.id + ' · ' + panel.view;
    frame.querySelector('figcaption').textContent = panel.observation;
    canvas.setAttribute(
      'aria-label',
      'Figure ' + figure.figure + ', panel ' + panel.id + '. ' + panel.observation
    );
  }
  if (get('context').open) {
    const whole = get('whole');
    whole.width = bitmap.width;
    whole.height = bitmap.height;
    whole.getContext('2d').drawImage(bitmap, 0, 0);
  }
}
async function loadFigure() {
  const ticket = ++version;
  request?.abort();
  request = new AbortController();
  bitmap?.close();
  bitmap = null;
  get('left').hidden = get('right').hidden = get('context').hidden = true;
  get('retry').hidden = true;
  get('status').textContent = 'Verifying the original figure…';
  figure = packet.figures.find((r) => r.figure === Number(get('figure').value));
  const row = figure;
  get('first').replaceChildren(...row.panels.map((p) => new Option(p.id + ' · ' + p.view, p.id)));
  if (row.figure === 3) {
    get('first').value = 'B';
    controls('D');
  } else {
    get('first').value = 'A';
    controls('B');
  }
  get('first').disabled = get('second').disabled = true;
  try {
    const res = await fetch(files.get(row.figure), {
      signal: request.signal,
      credentials: 'same-origin',
      redirect: 'error'
    });
    if (!res.ok) throw Error('Missing image');
    const blob = await res.blob();
    if ((await hash(await blob.arrayBuffer())) !== row.sha256) throw Error('Image checksum differs');
    const img = await createImageBitmap(blob);
    if (ticket !== version) {
      img.close();
      return;
    }
    if (img.width !== row.size[0] || img.height !== row.size[1]) {
      img.close();
      throw Error('Image size differs');
    }
    bitmap = img;
    get('context').hidden = false;
    get('first').disabled = get('second').disabled = false;
    get('status').textContent =
      'Verified original figure ' + row.figure + ' · ' + img.width + ' × ' + img.height + ' pixels.';
    get('original').href = 'https://pmc.ncbi.nlm.nih.gov/articles/PMC9623058/#f' + row.figure;
    draw();
  } catch {
    if (ticket !== version) return;
    get('status').textContent = 'The original figure could not be verified.';
    get('retry').hidden = false;
  }
}
async function start() {
  get('retry').hidden = true;
  try {
    const response = await fetch('sources.json', { redirect: 'error' });
    if (!response.ok) throw Error();
    const raw = await response.arrayBuffer();
    if ((await hash(raw)) !== '6a9575d5ed727e472a379584c88678731b5dcba8e78baaa1552c4a2bb0f3ac9a')
      throw Error();
    packet = JSON.parse(new TextDecoder().decode(raw));
    get('figure').replaceChildren(
      ...packet.figures.map((r) => new Option('Fig ' + r.figure + ' · ' + r.title, r.figure))
    );
    get('figure').disabled = false;
    get('credit').textContent =
      'Li and colleagues, 2022. ' + packet.article.title + '. Panel views crop the original figure.';
    await loadFigure();
  } catch {
    get('status').textContent = 'The source index could not be verified.';
    get('retry').hidden = false;
  }
}
get('figure').onchange = loadFigure;
get('first').onchange = () => {
  controls(get('second').value);
  draw();
};
get('second').onchange = get('scale').onchange = get('context').ontoggle = draw;
get('retry').onclick = () => (packet ? loadFigure() : start());
start();
