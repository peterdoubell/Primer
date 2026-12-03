import assert from 'node:assert/strict';
import test from 'node:test';
import {assemble, makeRounds, mark, scenes} from '../web/language/subject-agreement/model.mjs';

const pairs = {
  lantern: ['glows', 'glow'], key: ['is', 'are'], bridge: ['creaks', 'creak'],
  photograph: ['hangs', 'hang'], child: ['waves', 'wave'], goose: ['was', 'were'],
  jar: ['has', 'have'], map: ['shows', 'show'],
};

test('the second noun varies independently of the head across all authored sentences', () => {
  const sentences = new Set();
  for (const scene of scenes) {
    for (const head of [0, 1]) for (const other of [0, 1]) {
      const expected = pairs[scene.head[0]][head];
      for (const front of scene.canMove ? [false, true] : [false]) {
        const answer = assemble(scene, head, other, front);
        assert.equal(answer.verb, expected);
        assert.equal(answer.head, scene.head[head]);
        assert.equal(answer.other, scene.other[other]);
        assert.equal(answer.moved, front);
        assert.equal(answer.text.endsWith(' ' + expected + ' ' + scene.ending), true);
        assert.equal(answer.text.indexOf(answer.head) < answer.text.indexOf(answer.other), !front);
        sentences.add(answer.text);
      }
    }
    if (!scene.canMove) assert.deepEqual(assemble(scene, 1, 0, true), assemble(scene, 1, 0, false));
  }
  assert.equal(sentences.size, 52);
});

test('every shuffle tests all scenes and all four number combinations and scores both choices', () => {
  for (const random of [() => 0, () => .37, () => .999999, Math.random]) {
    const rounds = makeRounds(random);
    assert.equal(new Set(rounds.map(r => r.scene.label)).size, 8);
    const counts = [0, 0, 0, 0];
    assert.equal(rounds.filter(r => r.words.moved).length, 2);
    for (const round of rounds) {
      const {scene, words} = round;
      const head = scene.head.indexOf(words.head), other = scene.other.indexOf(words.other);
      counts[2 * head + other]++;
      assert.deepEqual(new Set(round.nounChoices), new Set([words.head, words.other]));
      assert.deepEqual(new Set(round.verbChoices), new Set(pairs[scene.head[0]]));
      for (const noun of round.nounChoices) for (const verb of round.verbChoices) {
        assert.deepEqual(mark(round, noun, verb),
          {headCorrect: noun === scene.head[head], verbCorrect: verb === pairs[scene.head[0]][head]});
      }
    }
    assert.deepEqual(counts, [2, 2, 2, 2]);
  }
});
