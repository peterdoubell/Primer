const base = '/source-media/reference-media/lesson-sources/lumbar-pars-ct/';
const films = {
  baseline: {
    file: 'bilateral-baseline.png',
    sha256: '05120e36e92b6d2adcfd4a38c118da88080aa160ebafa3e94aae11118ab56b03',
    width: 1668,
    height: 748,
    split: [466, 949],
    notes: {
      right: 'Panel a · Right parasagittal CT. A black arrow marks the right L5 pars fissure.',
      left: 'Panel b · Left parasagittal CT. A black arrow marks the left L5 pars fissure.',
      axial: 'Panel c · Axial CT. The black arrows mark the bilateral L5 pars defects.',
      all: 'Figure 1 · Right parasagittal, left parasagittal and axial L5 CT at presentation.',
    },
  },
  followup: {
    file: 'bilateral-followup.png',
    sha256: '9db43095dae66e0b4dc4527d0a06e14174d4709ef0be98998293a530a711a1d5',
    width: 1660,
    height: 748,
    split: [465, 945],
    notes: {
      right: 'Panel a · Right parasagittal CT at one year. The authors reported union of the right pars.',
      left: 'Panel b · Left parasagittal CT at one year. The authors reported union of the left pars.',
      axial: 'Panel c · Axial CT at one year. The authors reported bilateral union.',
      all: 'Figure 2 · Corresponding views of the healed L5 pars at one year.',
    },
  },
  fractures: {
    file: 'left-pars-pedicle.jpg',
    sha256: 'ff2b7f78e49530b8aeadac3e207a2772fccc4299d72bb0f4e402252b520c6b97',
    width: 2892,
    height: 3279,
    notes: {
      sagittal:
        'Panel C · Sagittal CT of left L5. Red marks the pars fracture and yellow marks the pedicle fracture.',
      axial:
        'Panel D · Axial CT of L5. Both arrows are on the patient’s left. Yellow marks the pedicle and red marks the pars.',
      all: 'Figure 1 · A and B are radiographs. C and D are sagittal and axial CT, respectively.',
    },
  },
};
const cases = { bilateral: ['baseline', 'followup'], pedicle: ['fractures'] };

function sourceRectangle(film, view) {
  if (view === 'all') return [0, 0, film.width, film.height];
  if (film.split) {
    const index = ['right', 'left', 'axial'].indexOf(view);
    const edges = [0, ...film.split, film.width];
    return [edges[index], 0, edges[index + 1] - edges[index], film.height];
  }
  // The white gutter separates complete labelled panels. C/D occupy the lower row.
  return view === 'sagittal' ? [0, 1768, 1470, 1511] : [1470, 1768, 1422, 1511];
}

function showFilm(id, view, native) {
  const figure = document.getElementById(id);
  const film = films[id];
  const [x, y, w, h] = sourceRectangle(film, view);
  const frame = figure.querySelector('.frame');
  const win = figure.querySelector('.window');
  const img = figure.querySelector('img');
  const state = figure.querySelector('.image-state');
  const retry = figure.querySelector('.retry');
  figure.classList.toggle('native', native);
  win.style.setProperty('--native', w + 'px');
  win.style.setProperty('--fit', 'min(' + w + 'px, ' + (68 * w) / h + 'vh)');
  win.style.setProperty('--aspect', w + '/' + h);
  img.style.width = (100 * film.width) / w + '%';
  img.style.left = (-100 * x) / w + '%';
  img.style.top = (-100 * y) / h + '%';
  img.alt = film.notes[view];
  figure.querySelector('.caption').textContent = film.notes[view];
  frame.scrollTo(0, 0);
  if (img.dataset.started) return;
  img.dataset.started = 'true';

  const failed = () => {
    img.hidden = true;
    state.textContent = 'The publication image could not be verified.';
    retry.hidden = false;
  };
  const load = async () => {
    img.hidden = true;
    retry.hidden = true;
    state.textContent = 'Loading publication image…';
    try {
      const response = await fetch(base + film.file, { credentials: 'same-origin', redirect: 'error' });
      if (!response.ok) throw Error('Source request failed');
      const bytes = await response.arrayBuffer();
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      if (Array.from(hash, (b) => b.toString(16).padStart(2, '0')).join('') !== film.sha256) {
        throw Error('Source fingerprint changed');
      }
      // A data URL displays the verified bytes under the existing same-origin image policy.
      const reader = new FileReader();
      reader.onerror = failed;
      reader.onload = () => {
        img.src = reader.result;
      };
      reader.readAsDataURL(
        new Blob([bytes], { type: film.file.endsWith('.png') ? 'image/png' : 'image/jpeg' })
      );
    } catch {
      failed();
    }
  };
  img.onload = () => {
    if (img.naturalWidth !== film.width || img.naturalHeight !== film.height) {
      failed();
      return;
    }
    img.hidden = false;
    state.textContent = '';
    retry.hidden = true;
  };
  img.onerror = failed;
  retry.onclick = load;
  load();
}

function render() {
  const active = location.hash === '#pedicle' ? 'pedicle' : 'bilateral';
  for (const link of document.querySelectorAll('.cases a')) {
    if (link.hash === '#' + active) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
  for (const [name, ids] of Object.entries(cases)) {
    const section = document.getElementById(name);
    section.hidden = name !== active;
    if (section.hidden) continue;
    const view = section.querySelector('input[type=radio]:checked').value;
    const native = section.querySelector('[data-scale]').checked;
    for (const id of ids) showFilm(id, view, native);
  }
}
document.querySelector('main').addEventListener('change', render);
window.addEventListener('hashchange', render);
render();
