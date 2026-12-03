import {
  pupils,
  averageEffect,
  hasCard,
  selectedByRule,
  possible,
  compare,
  draw,
  distribution,
} from './model.mjs';

const $ = (id) => document.getElementById(id);
const rules = {
  experience:
    'Five new pupils and one practised pupil receive cards. The two experience groups therefore have different shares in the card and no-card columns.',
  baseline:
    'Again give five cards to new pupils and one to a practised pupil. This time prioritise the pupils with the lowest no-card scores within each group. The selection rule can see those scores in this constructed model.',
  complete:
    'Each group of six pupils is equally likely. The experience mix can differ between the card and no-card arms.',
  blocked:
    'Choose three pupils at random within each experience group. Every allocation satisfying that balance is equally likely.',
};
const fmt = (x) => Number(x.toFixed(3)).toString();
const sign = (x) => (x > 0 ? '+' + fmt(x) : fmt(x));
const part = (tag, text) => {
  const child = document.createElement(tag);
  child.textContent = text;
  return child;
};
let design = 'experience',
  mask = selectedByRule.experience,
  chosen = 0,
  seed = 27,
  state = 27,
  draws = 0,
  dist;
const random = () => design === 'complete' || design === 'blocked';

function showPupil() {
  const p = pupils[chosen],
    card = hasCard(mask, chosen);
  $('individual').textContent = $('truth').checked
    ? p.id +
      ' scores ' +
      p.without +
      ' without a card and ' +
      p.with +
      ' with one. Individual effect: ' +
      sign(p.with - p.without) +
      ' points. Only one score would be observed in an actual assignment.'
    : p.id +
      ' · ' +
      p.group +
      ' · ' +
      (card ? 'Card' : 'No card') +
      ' · Observed score ' +
      (card ? p.with : p.without) +
      ' of 25.';
  $('truth-line').hidden = !$('truth').checked;
  $('truth-line').textContent =
    'In this designed population the card adds 4 points for each new pupil and 2 for each practised pupil. The mean of all twelve individual effects is +' +
    averageEffect +
    ' points.';
  for (const button of $('classroom').querySelectorAll('button'))
    button.setAttribute('aria-pressed', String(Number(button.dataset.pupil) === chosen));
}
function fillClassroom(scores) {
  $('classroom').replaceChildren(
    ...['New', 'Practised'].map((name, g) => {
      const row = document.createElement('div');
      row.className = 'cohort';
      row.append(part('h3', name));
      pupils.forEach((p, i) => {
        if (Math.floor(i / 6) !== g) return;
        const card = hasCard(mask, i),
          b = document.createElement('button');
        b.type = 'button';
        b.className = card ? 'pupil card' : 'pupil';
        b.dataset.pupil = i;
        b.setAttribute(
          'aria-label',
          p.id + ', ' + name + ', ' + (card ? 'card' : 'no card') + ', score ' + scores[i],
        );
        const score = part('span', String(scores[i]));
        score.className = 'score';
        const status = part('span', card ? 'Card' : 'No card');
        status.className = 'treatment';
        b.append(part('span', p.id), score, status);
        b.addEventListener('click', () => {
          chosen = i;
          showPupil();
        });
        row.append(b);
      });
      return row;
    }),
  );
  showPupil();
}
function summaryTable(result) {
  $('groups').replaceChildren(
    ...result.groups.map((g) => {
      const row = document.createElement('tr'),
        label = part('th', g.name);
      label.scope = 'row';
      row.append(label);
      for (const value of [
        g.with,
        g.without,
        g.means[1] === null ? '—' : fmt(g.means[1]),
        g.means[0] === null ? '—' : fmt(g.means[0]),
        g.difference === null ? '—' : sign(g.difference),
      ])
        row.append(part('td', value));
      return row;
    }),
  );
  $('crude').textContent = sign(result.groups[0].difference) + ' points';
  $('adjusted').textContent =
    result.standardized === null ? 'Unavailable' : sign(result.standardized) + ' points';
  $('weighting').textContent =
    result.standardized === null
      ? 'Computing the standardized difference requires both means in each experience group.'
      : 'Weight each experience group by its share of the class: ½ × (' +
        sign(result.groups[1].difference) +
        ') + ½ × (' +
        sign(result.groups[2].difference) +
        ') ≈ ' +
        sign(result.standardized) +
        ' points.';
  const explanations = {
    experience:
      'Within each experience group the pupils with cards scored higher. The pooled difference reverses direction because more card holders are new to the puzzle.',
    baseline:
      'Averaging the two within-experience differences still gives a negative estimate. The lower no-card scores influenced who received cards even within each experience group.',
    complete:
      result.standardized === null
        ? 'One group has only card holders or only pupils without cards. Its within-group difference cannot be estimated from this allocation.'
        : 'Each experience-specific difference compares observed pupils. The standardized estimate weights each group by its six places in the class.',
    blocked:
      'Both arms contain three new and three practised pupils. The two experience groups carry equal weight in the crude and standardized comparisons.',
  };
  $('explanation').textContent = explanations[design];
}
function plot() {
  if (!dist || $('inference').hidden) return;
  const c = $('plot'),
    w = c.clientWidth,
    h = c.clientHeight;
  const dpr = Math.min(2, devicePixelRatio || 1);
  c.width = Math.round(w * dpr);
  c.height = Math.round(h * dpr);
  const ctx = c.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.font = '12px system-ui, sans-serif';
  const left = 39,
    right = w - 10,
    top = 27,
    bottom = h - 39,
    bars = new Map(),
    mode = $('mode').value;
  for (const [v, count] of dist.counts) {
    const key = Math.floor(v / 6),
      bin = bars.get(key) || { n: 0, tail: 0 };
    bin.n += count;
    if (Math.abs(v) >= Math.abs(dist.observedNumerator)) bin.tail += count;
    bars.set(key, bin);
  }
  const lo = Math.min(...bars.keys()),
    hi = Math.max(...bars.keys()) + 1;
  const tall = Math.max(...[...bars.values()].map((b) => b.n));
  const order = 10 ** Math.floor(Math.log10(Math.max(tall / 4, 1))),
    tick = Math.ceil(tall / (4 * order)) * order,
    max = tick * 4;
  const x = (value) => left + ((value - lo) * (right - left)) / (hi - lo);
  const y = (value) => bottom - (value * (bottom - top)) / max;
  ctx.fillStyle = '#294436';
  ctx.fillText('Assignments per 1-point bin', left, 16);
  ctx.textAlign = 'right';
  for (let i = 0; i <= 4; i++) {
    const t = i * tick;
    ctx.strokeStyle = '#d0d9cf';
    ctx.beginPath();
    ctx.moveTo(left, y(t));
    ctx.lineTo(right, y(t));
    ctx.stroke();
    ctx.fillText(t, left - 5, y(t) + 4);
  }
  for (const [key, b] of bars) {
    const width = Math.max(1, x(key + 1) - x(key) - 1);
    ctx.fillStyle = '#3c7966';
    ctx.fillRect(x(key) + 0.5, y(b.n), width, bottom - y(b.n));
    if (mode === 'null' && b.tail) {
      ctx.fillStyle = '#ae5e1b';
      ctx.fillRect(x(key) + 0.5, y(b.n), width, y(b.n - b.tail) - y(b.n));
    }
  }
  const selected = x(dist.observedNumerator / 6);
  ctx.strokeStyle = '#743c70';
  ctx.lineWidth = 2;
  ctx.setLineDash([3, 3]);
  ctx.beginPath();
  ctx.moveTo(selected, top);
  ctx.lineTo(selected, bottom);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = '#294436';
  ctx.textAlign = 'center';
  const interval = Math.max(1, Math.ceil((hi - lo) / 5));
  for (let t = Math.ceil(lo / interval) * interval; t <= hi; t += interval)
    ctx.fillText(t, x(t), bottom + 15);
  ctx.fillText('Card mean minus no-card mean (points)', (left + right) / 2, h - 4);
}
function inference() {
  $('inference').hidden = !random();
  if (!random()) {
    dist = null;
    return;
  }
  const mode = $('mode').value;
  dist = distribution(design, mask, mode);
  const observed = sign(dist.observedNumerator / 6);
  $('experiment').textContent =
    mode === 'effects'
      ? 'Reassign the cards in every allowed way. For each allocation, use the score each pupil would have under that assignment. The dashed line marks the observed difference of ' +
        observed +
        ' points.'
      : 'Suppose the card changes no pupil’s score. Keep all twelve observed scores fixed and reassign the cards in every allowed way. Orange counts differences at least as far from zero as the dashed observed result.';
  $('summary').textContent =
    mode === 'effects'
      ? dist.n +
        ' equally likely allocations · mean difference ' +
        sign(dist.mean) +
        ' points · standard deviation ' +
        fmt(dist.sd) +
        ' points. Each pupil’s two model scores are needed for this calculation.'
      : dist.extreme +
        ' of ' +
        dist.n +
        ' allocations have |difference| ≥ ' +
        fmt(Math.abs(dist.observedNumerator / 6)) +
        ' points. Exact two-sided p = ' +
        (dist.p < 0.001 ? dist.p.toPrecision(3) : dist.p.toFixed(4)) +
        '. This is a tail probability under the stated hypothesis and design.';
  $('bins').replaceChildren(
    ...[...dist.counts]
      .sort((a, b) => a[0] - b[0])
      .map(([v, n]) => {
        const tr = document.createElement('tr');
        tr.append(part('th', v + (v % 3 === 0 ? '/6 = ' : '/6 ≈ ') + sign(v / 6)), part('td', n));
        return tr;
      }),
  );
  plot();
}
function render() {
  const result = compare(mask);
  fillClassroom(result.scores);
  summaryTable(result);
  inference();
}
function openIndex(index, drawn) {
  const all = possible(design);
  mask = all[index];
  $('number').value = index + 1;
  $('draw-info').textContent =
    (drawn ? 'Seed ' + seed + ' · draw ' + draws : 'Opened by number') +
    ' · assignment ' +
    (index + 1) +
    ' of ' +
    all.length +
    '.';
  render();
}
function nextDraw() {
  const sample = draw(state, possible(design).length);
  state = sample.state;
  draws++;
  openIndex(sample.index, true);
}
function activate() {
  design = $('design').value;
  $('rule').textContent = rules[design];
  $('lottery').hidden = !random();
  if (random()) {
    state = seed;
    draws = 0;
    $('seed').value = seed;
    $('number').max = possible(design).length;
    nextDraw();
  } else {
    mask = selectedByRule[design];
    render();
  }
}
$('design').addEventListener('change', activate);
$('truth').addEventListener('change', showPupil);
$('mode').addEventListener('change', inference);
$('next').addEventListener('click', nextDraw);
$('replay').addEventListener('click', () => {
  if (!$('seed').reportValidity() || !Number.isInteger($('seed').valueAsNumber)) {
    $('draw-info').textContent = 'Enter a whole-number seed from 1 to 4294967295.';
    return;
  }
  seed = $('seed').valueAsNumber;
  state = seed;
  draws = 0;
  nextDraw();
});
$('open').addEventListener('click', () => {
  if (!$('number').reportValidity() || !Number.isInteger($('number').valueAsNumber)) {
    $('draw-info').textContent = 'Enter an assignment number from 1 to ' + possible(design).length + '.';
    return;
  }
  openIndex($('number').valueAsNumber - 1, false);
});
new ResizeObserver(plot).observe($('plot'));
activate();
