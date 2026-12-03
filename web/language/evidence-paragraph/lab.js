import { assignments, durationLabel, measures, review, roles } from './model.mjs';

const $ = (id) => document.getElementById(id);
let facts,
  exercises,
  caseId = 'sleep';
const roleNames = Object.fromEntries(roles);
const drafts = {};
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function chartLine(label, value, maximum, later) {
  const row = element('div', undefined, 'chart-row');
  const track = element('div', undefined, 'track');
  const bar = element('div', undefined, later ? 'bar later' : 'bar');
  bar.style.width = (100 * value) / maximum + '%';
  track.append(bar);
  row.append(element('span', label), track);
  return row;
}
function notebook() {
  const m = measures(facts),
    sleep = caseId === 'sleep';
  $('method').textContent = sleep
    ? 'Two spring cohorts of science students at Franklin and Roosevelt wore wrist activity monitors. The 2017 sample was drawn after the bell moved.'
    : 'Franklin and Roosevelt counted first-period tardies for the entire student body in each school year. A student could arrive late more than once.';
  $('scope').textContent = sleep
    ? 'The groups took the same course in the same season. Different students participated in the two years.'
    : 'The authors found a statistically significant fall in tardiness at Franklin. Roosevelt’s smaller change was not statistically significant in their analysis.';
  $('caption').textContent = sleep ? 'School-day measurements' : 'First-period tardies per student';
  const header = element('tr');
  for (const label of [sleep ? 'Measure' : 'School', '2016', '2017']) {
    const th = element('th', label);
    th.scope = 'col';
    header.append(th);
  }
  $('head').replaceChildren(header);
  const [before, after] = facts.cohorts;
  const rows = sleep
    ? [
        ['Start time', before.schoolStart, after.schoolStart],
        ['Sample size', before.students, after.students],
        ['Median sleep', durationLabel(m.sleepBefore), durationLabel(m.sleepAfter)],
        ['Median science grade', before.medianGradePercent + '%', after.medianGradePercent + '%'],
      ]
    : facts.tardies.map((r) => [r.school, r.earlierPerStudent, r.laterPerStudent]);
  $('numbers').replaceChildren(
    ...rows.map(([name, a, b]) => {
      const tr = element('tr'),
        th = element('th', name);
      th.scope = 'row';
      tr.append(th, element('td', a), element('td', b));
      return tr;
    }),
  );
  const series = sleep
    ? [
        chartLine('2016 sleep', m.sleepBefore, 480, false),
        chartLine('2017 sleep', m.sleepAfter, 480, true),
      ]
    : facts.tardies.flatMap((r) => [
        chartLine(r.school + ' 2016', r.earlierPerStudent, 7, false),
        chartLine(r.school + ' 2017', r.laterPerStudent, 7, true),
      ]);
  $('chart').replaceChildren(
    ...series,
    element(
      'p',
      sleep ? 'Scale 0–8 hours of school-day sleep' : 'Scale 0–7 first-period tardies per student',
      'scale',
    ),
  );
}
const state = () => drafts[caseId];
function paragraph() {
  const s = state(),
    assignment = exercises[caseId];
  $('draft').replaceChildren(
    ...roles.flatMap(([key, label]) => {
      const selected = assignment.choices[key].find(([id]) => id === s.picks[key])[1];
      const button = element('button', selected, 'sentence');
      button.type = 'button';
      button.dataset.role = key;
      button.setAttribute('aria-label', 'Edit ' + label.toLowerCase() + '. ' + selected);
      button.setAttribute('aria-pressed', String(s.active === key));
      if (s.issues?.some((issue) => issue.role === key)) button.classList.add('needs-edit');
      button.addEventListener('click', () => {
        s.active = key;
        paragraph();
        $('sentences').querySelector('input:checked').focus({ preventScroll: true });
      });
      return [button, document.createTextNode(' ')];
    }),
  );
  const key = s.active;
  $('role-title').textContent = 'Edit ' + roleNames[key].toLowerCase();
  $('sentences').replaceChildren(
    ...assignment.choices[key].map(([id, text]) => {
      const input = element('input');
      input.name = 'version';
      input.type = 'radio';
      input.checked = s.picks[key] === id;
      input.value = id;
      const label = element('label', undefined, 'option');
      label.append(input, document.createTextNode(text));
      input.addEventListener('change', () => {
        s.picks[key] = id;
        s.issues = null;
        paragraph();
        feedback();
        $('sentences').querySelector('input:checked').focus({ preventScroll: true });
      });
      return label;
    }),
  );
}
function feedback() {
  const s = state();
  $('notes').replaceChildren();
  $('transfer').hidden = true;
  if (!s.issues) {
    $('verdict').textContent = '';
    return;
  }
  if (s.issues.length) {
    $('verdict').textContent =
      s.issues.length === 1
        ? 'One sentence needs another look.'
        : s.issues.length + ' sentences need another look.';
    $('notes').replaceChildren(
      ...s.issues.map(({ role, reason }) => element('li', roleNames[role] + ' — ' + reason)),
    );
  } else {
    $('verdict').textContent =
      'Ready to publish. Your evidence supports the scope of the claim, and your reply addresses the objection.';
    $('transfer').hidden = caseId !== 'sleep';
  }
}
function select(id) {
  caseId = id;
  $('case').value = id;
  drafts[id] ??= { picks: { ...exercises[id].initial }, active: 'claim', issues: null };
  $('brief').textContent = exercises[id].brief;
  notebook();
  paragraph();
  feedback();
}
$('case').addEventListener('change', () => select($('case').value));
$('reset').addEventListener('click', () => {
  delete drafts[caseId];
  select(caseId);
});
$('check').addEventListener('click', () => {
  state().issues = review(exercises[caseId], state().picks);
  paragraph();
  feedback();
});
$('transfer').addEventListener('click', () => {
  select('attendance');
  $('case').focus();
});
async function load() {
  $('retry').hidden = true;
  try {
    const res = await fetch('./source.json', { credentials: 'same-origin', redirect: 'error' });
    if (!res.ok) throw Error('Missing source notes');
    const bytes = await res.arrayBuffer(),
      digest = await crypto.subtle.digest('SHA-256', bytes);
    const hash = Array.from(new Uint8Array(digest), (v) => v.toString(16).padStart(2, '0')).join('');
    if (hash !== '1ace21be615d2906a8a42afbd6c29f3813b64e274dd27f04952fb6d36f52e6b9')
      throw Error('Source notes differ');
    facts = JSON.parse(new TextDecoder().decode(bytes));
    exercises = assignments(facts);
    $('loading').hidden = true;
    $('work').hidden = false;
    select('sleep');
  } catch {
    $('loading').hidden = false;
    $('loading').textContent = 'The source notes could not be verified.';
    $('work').hidden = true;
    $('retry').hidden = false;
  }
}
$('retry').addEventListener('click', load);
load();
