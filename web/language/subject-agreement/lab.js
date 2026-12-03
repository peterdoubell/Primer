import {assemble, makeRounds, mark, scenes} from './model.mjs';

const get = id => document.getElementById(id);
const numbers = ['singular', 'plural'];
const scenePicker = get('scene'), headPicker = get('head-number'), otherPicker = get('other-number');
for (const [i, scene] of scenes.entries()) scenePicker.add(new Option(scene.label, String(i)));

function fillNumbers(picker, words, index) {
  picker.replaceChildren(...words.map((word, n) => new Option(word + ' (' + numbers[n] + ')', String(n))));
  picker.selectedIndex = index;
}

function setScene() {
  const scene = scenes[scenePicker.selectedIndex];
  fillNumbers(headPicker, scene.head, 0);
  fillNumbers(otherPicker, scene.other, 1);
  get('move-control').hidden = !scene.canMove;
  get('move').checked = false;
  drawExample();
}

function drawExample() {
  const scene = scenes[scenePicker.selectedIndex];
  const head = headPicker.selectedIndex, other = otherPicker.selectedIndex;
  const current = assemble(scene, head, other, get('move').checked);
  const subject = document.createElement('strong'), finiteVerb = document.createElement('strong');
  subject.textContent = current.head;
  finiteVerb.textContent = current.verb;
  const sentence = get('example');
  if (current.moved) {
    sentence.replaceChildren(current.start.slice(0, -current.head.length), subject, ' ', finiteVerb, ' ' + scene.ending);
  } else {
    sentence.replaceChildren('The ', subject, ' ' + current.phrase + ' ', finiteVerb, ' ' + scene.ending);
  }
  get('head-word').textContent = current.head;
  get('verb-word').textContent = current.verb;
  get('why').textContent = '“' + current.head + '” is ' + numbers[head] + ', so its verb is “' + current.verb
    + '”. “' + current.other + '” belongs to the phrase “' + current.phrase + '”.';
  get('table-title').textContent = 'Verb forms for ' + scene.label.toLowerCase();
  get('one-other').textContent = scene.other[0] + ' (one)';
  get('many-other').textContent = scene.other[1] + ' (several)';
  const rows = scene.head.map((noun, row) => {
    const tr = document.createElement('tr'), th = document.createElement('th');
    th.scope = 'row';
    th.textContent = noun + (row ? ' (several)' : ' (one)');
    tr.append(th);
    for (const col of [0, 1]) {
      const example = assemble(scene, row, col, get('move').checked);
      const td = document.createElement('td'), button = document.createElement('button');
      button.type = 'button';
      button.textContent = example.verb;
      button.setAttribute('aria-label', noun + ', ' + example.other + ', ' + example.verb);
      button.setAttribute('aria-pressed', String(head === row && other === col));
      button.addEventListener('click', () => {
        headPicker.selectedIndex = row;
        otherPicker.selectedIndex = col;
        drawExample();
        get('matrix').querySelector('button[aria-pressed="true"]').focus({preventScroll: true});
      });
      td.append(button);
      tr.append(td);
    }
    return tr;
  });
  get('matrix').replaceChildren(...rows);
}

scenePicker.addEventListener('change', setScene);
for (const control of [headPicker, otherPicker, get('move')]) control.addEventListener('change', drawExample);
setScene();

let rounds = [], position = 0, score = 0, checked = false;
const form = get('answers');

function picks(name, choices) {
  return choices.map(value => {
    const label = document.createElement('label'), input = document.createElement('input');
    label.className = 'pick';
    input.type = 'radio';
    input.name = name;
    input.value = value;
    label.append(input, value);
    return label;
  });
}

function drawRound() {
  checked = false;
  const {scene, words, nounChoices, verbChoices} = rounds[position];
  get('progress').textContent = 'Sentence ' + (position + 1) + ' of ' + rounds.length + ' · ' + score + ' points';
  get('prompt').textContent = words.start + ' ___ ' + scene.ending;
  get('nouns').replaceChildren(...picks('noun', nounChoices));
  get('verbs').replaceChildren(...picks('verb', verbChoices));
  for (const field of form.querySelectorAll('fieldset')) field.disabled = false;
  form.hidden = false;
  get('feedback').textContent = '';
  get('check').disabled = true;
  get('next').hidden = true;
  get('again').hidden = true;
}

function startGame() {
  rounds = makeRounds();
  position = 0;
  score = 0;
  drawRound();
}

form.addEventListener('change', () => {
  get('check').disabled = checked || !form.elements.noun.value || !form.elements.verb.value;
});

form.addEventListener('submit', event => {
  event.preventDefault();
  if (checked || !form.elements.noun.value || !form.elements.verb.value) return;
  checked = true;
  const round = rounds[position], {words, scene} = round;
  const result = mark(round, form.elements.noun.value, form.elements.verb.value);
  const points = Number(result.headCorrect) + Number(result.verbCorrect);
  score += points;
  get('check').disabled = true;
  for (const field of form.querySelectorAll('fieldset')) field.disabled = true;
  const feedback = points === 2 ? 'Both choices match.'
    : result.headCorrect ? 'You found the head. Check the verb form.'
    : result.verbCorrect ? 'You chose the verb. Look again at the subject head.'
    : 'Look at the head and its verb together.';
  const number = numbers[scene.head.indexOf(words.head)];
  get('feedback').textContent = feedback + ' “' + words.head + '” is ' + number + ' and takes “' + words.verb
    + '”. ' + words.text;
  if (position + 1 === rounds.length) {
    get('progress').textContent = 'Finished · ' + score + ' of ' + (2 * rounds.length) + ' points';
    get('again').hidden = false;
    get('again').focus();
  } else {
    get('progress').textContent = 'Sentence ' + (position + 1) + ' of ' + rounds.length + ' · ' + score + ' points';
    get('next').hidden = false;
    get('next').focus();
  }
});

get('next').addEventListener('click', () => {
  if (!checked || position + 1 >= rounds.length) return;
  position++;
  drawRound();
  form.querySelector('input').focus();
});
get('again').addEventListener('click', () => { startGame(); form.querySelector('input').focus(); });

function mode(play) {
  get('explore').hidden = play;
  get('play').hidden = !play;
  get('explore-mode').setAttribute('aria-pressed', String(!play));
  get('play-mode').setAttribute('aria-pressed', String(play));
  if (play && !rounds.length) startGame();
}
get('explore-mode').addEventListener('click', () => mode(false));
get('play-mode').addEventListener('click', () => mode(true));
