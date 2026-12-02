import { changedSound, neighbours, places, rhymes, rounds, shortestTrail, sounds } from './model.mjs';

const ASSETS = '/source-media/reference-media/lesson-sources/sound-steps/';
const DATA_SHA = '848b76f8b8c64c74ad161c692af11bf6f8685e8d323acbf79f39f257820160b1';
const $ = (id) => document.getElementById(id);
const ipa = {
  AA: 'ɑ',
  AE: 'æ',
  AH: 'ʌ',
  B: 'b',
  CH: 'tʃ',
  D: 'd',
  EH: 'ɛ',
  F: 'f',
  IH: 'ɪ',
  K: 'k',
  M: 'm',
  N: 'n',
  P: 'p',
  S: 's',
  SH: 'ʃ',
  T: 't'
};
let words = [],
  byWord = new Map(),
  audioContext,
  playing = null,
  voiceVersion = 0;
let trail = [],
  game = [],
  round = 0,
  score = 0,
  attempted = false,
  complete = false,
  gameStarted = false,
  mode = 'compare';
const bufferCache = new Map(),
  photoCache = new Map();

function el(tag, text) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  return n;
}
function button(label, action) {
  const b = el('button', label);
  b.type = 'button';
  b.onclick = action;
  return b;
}
function selectWords(control, entries, value) {
  control.replaceChildren(...entries.map((r) => new Option(r.word, r.word)));
  control.value = entries.some((r) => r.word === value) ? value : entries[0]?.word || '';
}
async function verified(file, expected) {
  if (!/^[a-z-]+\.(?:json|wav|jpg)$/.test(file)) throw Error('Unknown asset');
  const response = await fetch(ASSETS + file, { credentials: 'same-origin', redirect: 'error' });
  if (!response.ok) throw Error('Missing asset');
  const bytes = await response.arrayBuffer();
  const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (n) =>
    n.toString(16).padStart(2, '0')
  ).join('');
  if (digest !== expected) throw Error('Source checksum differs');
  return bytes;
}
function cached(map, key, load) {
  if (!map.has(key)) {
    const promise = load();
    map.set(key, promise);
    promise.catch(() => map.delete(key));
  }
  return map.get(key);
}
function stopVoice() {
  voiceVersion++;
  if (playing) {
    try {
      playing.stop();
    } catch {}
    playing = null;
  }
}
async function listen(entries, conceal = false) {
  stopVoice();
  const generation = voiceVersion;
  $('audio-status').textContent = 'Loading recording…';
  try {
    audioContext ||= new AudioContext();
    await audioContext.resume();
    for (const [i, r] of entries.entries()) {
      const pcm = await cached(bufferCache, r.word, async () =>
        audioContext.decodeAudioData(await verified(r.audio.file, r.audio.sha256))
      );
      if (generation !== voiceVersion) return;
      $('audio-status').textContent = conceal
        ? 'Playing word ' + (i + 1) + '.'
        : 'Playing “' + r.word + '”.';
      const source = audioContext.createBufferSource();
      source.buffer = pcm;
      source.connect(audioContext.destination);
      playing = source;
      await new Promise((resolve) => {
        source.onended = resolve;
        source.start();
      });
      source.disconnect();
      if (generation !== voiceVersion) return;
      playing = null;
      if (i < entries.length - 1) await new Promise((resolve) => setTimeout(resolve, 280));
      if (generation !== voiceVersion) return;
    }
    $('audio-status').textContent = 'Recording finished.';
  } catch {
    if (generation === voiceVersion)
      $('audio-status').textContent =
        'Audio could not play. Try the recording button again, or use the written words.';
  }
}
function photoFrame(entry, conceal = false) {
  const wrapper = el('span');
  wrapper.className = 'photo-frame';
  const canvas = el('canvas');
  canvas.width = 320;
  canvas.height = 200;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', entry.photo.alt);
  wrapper.append(canvas);
  cached(photoCache, entry.word, async () => {
    const blob = await verified(entry.photo.file, entry.photo.sha256);
    const bitmap = await createImageBitmap(new Blob([blob], { type: 'image/jpeg' }));
    if (bitmap.width !== entry.photo.width || bitmap.height !== entry.photo.height) {
      bitmap.close();
      throw Error('Image dimensions differ');
    }
    return bitmap;
  })
    .then((bitmap) => {
      const scale = Math.min(canvas.width / bitmap.width, canvas.height / bitmap.height);
      canvas
        .getContext('2d')
        .drawImage(
          bitmap,
          (canvas.width - bitmap.width * scale) / 2,
          (canvas.height - bitmap.height * scale) / 2,
          bitmap.width * scale,
          bitmap.height * scale
        );
    })
    .catch(() => {
      wrapper.replaceChildren(
        el('span', conceal ? entry.photo.alt : entry.word + ' · picture unavailable')
      );
    });
  return wrapper;
}
function waveform(entry) {
  const canvas = el('canvas');
  canvas.width = 384;
  canvas.height = 64;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute(
    'aria-label',
    'Whole-word waveform for ' +
      entry.word +
      ', ' +
      (entry.audio.frames / entry.audio.rate).toFixed(2) +
      ' seconds.'
  );
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#f2f5ef';
  ctx.fillRect(0, 0, 384, 64);
  ctx.strokeStyle = '#95a8a1';
  ctx.beginPath();
  ctx.moveTo(0, 32);
  ctx.lineTo(384, 32);
  ctx.stroke();
  ctx.fillStyle = '#246858';
  for (const [i, [low, high]] of entry.audio.peaks.entries())
    ctx.fillRect(6 * i, 32 - (high * 31) / 32768, 5, Math.max(1, ((high - low) * 31) / 32768));
  return canvas;
}
function selectFirst(word, second) {
  stopVoice();
  $('audio-status').textContent = '';
  const first = byWord.get(word);
  $('first').value = word;
  selectWords($('second'), neighbours(words, first), second);
  drawCompare();
}
function drawCompare() {
  const first = byWord.get($('first').value),
    second = byWord.get($('second').value),
    place = changedSound(first, second);
  const cards = $('cards'),
    table = $('sound-table');
  cards.replaceChildren();
  table.replaceChildren();
  for (const r of [first, second]) {
    const article = el('article');
    article.className = 'word-card';
    article.append(
      el('h3', r.word),
      button('Hear ' + r.word, () => listen([r])),
      waveform(r)
    );
    const group = el('div');
    group.className = 'sounds';
    const tr = el('tr'),
      th = el('th', r.word);
    th.scope = 'row';
    tr.append(th);
    for (const [i, phone] of sounds(r).entries()) {
      const tile = el('span', r.graphemes[i]);
      tile.className = 'tile' + (i === place ? ' changed' : '');
      tile.append(el('small', '/' + ipa[phone] + '/'));
      group.append(tile);
      tr.append(el('td', r.graphemes[i] + ' · /' + ipa[phone] + '/'));
    }
    article.append(group);
    cards.append(article);
    table.append(tr);
  }
  $('finding').textContent =
    'The ' +
    places[place] +
    ' sound changes from /' +
    ipa[sounds(first)[place]] +
    '/ to /' +
    ipa[sounds(second)[place]] +
    '/. ' +
    (rhymes(first, second)
      ? 'These words rhyme. Their vowel and ending sounds match.'
      : 'These words have different endings from the vowel onward.');
}
function resetTrail() {
  stopVoice();
  $('audio-status').textContent = '';
  trail = [$('trail-start').value];
  const reachable = words.filter(
    (w) => w.word !== trail[0] && shortestTrail(words, byWord.get(trail[0]), w).length
  );
  selectWords($('trail-goal'), reachable, $('trail-goal').value || 'cap');
  drawTrail();
}
function drawTrail() {
  const current = byWord.get(trail.at(-1)),
    goal = byWord.get($('trail-goal').value);
  const solution = shortestTrail(words, byWord.get(trail[0]), goal),
    win = current.word === goal.word;
  const steps = trail.length - 1,
    min = solution.length - 1;
  $('path').replaceChildren(...trail.map((word) => el('li', word)));
  $('path-hint').textContent = '';
  $('trail-status').textContent = win
    ? 'You reached ' +
      goal.word +
      ' in ' +
      steps +
      (steps === 1 ? ' step.' : ' steps.') +
      ' A shortest trail takes ' +
      min +
      (min === 1 ? ' step.' : ' steps.')
    : 'Now at ' + current.word + '. Choose a neighbour on your way to ' + goal.word + '.';
  $('moves').replaceChildren(
    ...(win
      ? []
      : neighbours(words, current).map((next) => {
          const changed = changedSound(current, next);
          return button(next.word + ' · ' + places[changed], () => {
            trail.push(next.word);
            drawTrail();
            listen([current, next]);
          });
        }))
  );
  $('back').disabled = trail.length === 1;
  $('hint').disabled = win;
}
function newGame() {
  stopVoice();
  $('game-play').disabled = false;
  $('transcript').hidden = false;
  $('audio-status').textContent = '';
  game = rounds(words, $('kind').value);
  round = 0;
  score = 0;
  gameStarted = true;
  drawGame();
}
function drawGame() {
  attempted = false;
  complete = false;
  const q = game[round],
    kind = $('kind').value;
  $('score').textContent =
    'Round ' + (round + 1) + ' of ' + game.length + ' · ' + score + ' right on the first try';
  $('prompt').textContent =
    kind === 'picture'
      ? 'Listen. Which picture matches the word?'
      : kind === 'change'
        ? 'Listen to the two words. Which sound changes?'
        : 'Listen to the two words. Do they rhyme?';
  if (kind === 'spelling')
    $('prompt').textContent = 'Hear the word. Which letters fill the gap in ' + q.pattern + '?';
  $('game-play').textContent = q.words.length === 1 ? 'Hear the word' : 'Hear both words';
  $('game-words').textContent = q.words.join(' → ');
  $('transcript').open = false;
  $('feedback').textContent = '';
  $('choices').className = kind === 'picture' ? 'buttons picture-choices' : 'buttons';
  $('choices').replaceChildren(
    ...q.options.map((option) => {
      const b = button(kind === 'picture' ? '' : option, () => submit(option));
      if (kind === 'picture') {
        b.className = 'picture-tile';
        b.setAttribute('aria-label', byWord.get(option).photo.alt);
        b.append(photoFrame(byWord.get(option), true));
      }
      return b;
    })
  );
  $('next').disabled = true;
  $('next').textContent = round === game.length - 1 ? 'Finish game' : 'Next round';
}
function submit(option) {
  if (complete) return;
  const q = game[round],
    correct = option === q.answer;
  if (correct && !attempted) score++;
  attempted = true;
  if (!correct) {
    $('feedback').textContent = 'Listen again and try another answer.';
    return;
  }
  complete = true;
  $('next').disabled = false;
  $('score').textContent =
    'Round ' + (round + 1) + ' of ' + game.length + ' · ' + score + ' right on the first try';
  $('feedback').textContent =
    q.words.length === 1
      ? 'Yes. The word is ' + q.words[0] + '.'
      : 'Yes. ' + q.words.join(' → ') + ' · ' + q.answer + '.';
  for (const b of $('choices').children) b.disabled = true;
}
function sourceLink(url, label) {
  const a = el('a', label);
  a.href = url;
  a.target = '_blank';
  a.rel = 'noopener';
  return a;
}
function credits() {
  const p = el(
    'p',
    'Recordings are decoded to PCM for playback. Photographs retain the original composition.'
  );
  $('credits').replaceChildren(p);
  for (const r of words) {
    const row = el('p');
    row.className = 'credit';
    row.append(
      sourceLink(r.credit.source, r.word + ' recording'),
      ' · ' + r.credit.creator + ' · ',
      sourceLink(r.credit.licenseURL, r.credit.license)
    );
    if (r.photo)
      row.append(
        ' · ',
        sourceLink(r.photoCredit.source, r.word + ' photograph'),
        ' · ' + r.photoCredit.creator + ' · ',
        sourceLink(r.photoCredit.licenseURL, r.photoCredit.license)
      );
    $('credits').append(row);
  }
}
function switchMode(name) {
  stopVoice();
  mode = name;
  $('audio-status').textContent = '';
  for (const id of ['compare', 'trail', 'game']) $(id).hidden = id !== mode;
  for (const b of $('modes').children) b.setAttribute('aria-pressed', String(b.dataset.mode === mode));
  if (mode === 'game' && !gameStarted) newGame();
}
async function init() {
  $('retry').hidden = true;
  $('load').textContent = 'Loading the word recordings…';
  try {
    const bank = JSON.parse(new TextDecoder().decode(await verified('words.json', DATA_SHA)));
    words = bank.words;
    byWord = new Map(words.map((r) => [r.word, r]));
    if (
      byWord.size !== words.length ||
      words.some(
        (r) =>
          !/^([a-z]+)$/.test(r.word) ||
          r.graphemes.join('') !== r.word ||
          r.phones.length !== 3 ||
          r.phones.some((p) => !ipa[p.replace(/[012]$/, '')]) ||
          r.audio.file !== r.word + '.wav' ||
          (r.photo && r.photo.file !== r.word + '.jpg')
      )
    )
      throw Error('Word data differs');
    $('pictures').replaceChildren(
      ...words
        .filter((r) => r.photo)
        .map((r) => {
          const b = button('', () => {
            selectFirst(r.word);
            listen([r]);
          });
          b.className = 'picture-tile';
          b.append(photoFrame(r), el('strong', r.word));
          return b;
        })
    );
    selectWords($('first'), words, 'cat');
    selectFirst('cat', 'cap');
    selectWords($('trail-start'), words, 'ship');
    resetTrail();
    selectWords(
      $('trail-goal'),
      words.filter((r) => r.word !== 'ship' && shortestTrail(words, byWord.get('ship'), r).length),
      'cap'
    );
    drawTrail();
    credits();
    switchMode('compare');
    $('workspace').inert = false;
    $('load').textContent = '';
  } catch {
    $('load').textContent = 'The word bank could not be verified.';
    $('retry').hidden = false;
  }
}
$('retry').onclick = init;
for (const b of $('modes').children) b.onclick = () => switchMode(b.dataset.mode);
$('first').onchange = () => selectFirst($('first').value);
$('second').onchange = () => {
  stopVoice();
  $('audio-status').textContent = '';
  drawCompare();
};
$('both').onclick = () => listen([byWord.get($('first').value), byWord.get($('second').value)]);
$('trail-start').onchange = $('trail-goal').onchange = $('restart').onclick = resetTrail;
$('hint').onclick = () => {
  $('path-hint').textContent = shortestTrail(
    words,
    byWord.get(trail.at(-1)),
    byWord.get($('trail-goal').value)
  ).join(' → ');
};
$('back').onclick = () => {
  if (trail.length > 1) {
    trail.pop();
    drawTrail();
  }
};
$('kind').onchange = $('new-game').onclick = newGame;
$('game-play').onclick = () =>
  listen(
    game[round].words.map((w) => byWord.get(w)),
    true
  );
$('next').onclick = () => {
  if (!complete) return;
  stopVoice();
  $('audio-status').textContent = '';
  if (++round === game.length) {
    $('score').textContent = 'Finished · ' + score + ' of ' + game.length + ' right on the first try.';
    $('next').disabled = true;
    $('game-play').disabled = true;
    $('choices').replaceChildren();
    $('prompt').textContent = 'Play again or try another game.';
    $('feedback').textContent = '';
    $('transcript').open = false;
    $('transcript').hidden = true;
  } else drawGame();
};
init();
