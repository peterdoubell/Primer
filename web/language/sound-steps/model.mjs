export const places = ['beginning', 'middle', 'end'];
const phoneme = (token) => token.replace(/[012]$/, '');

export function sounds(entry) {
  return entry.phones.map(phoneme);
}

export function changedSound(left, right) {
  const a = sounds(left),
    b = sounds(right);
  if (a.length !== b.length) return -1;
  const differences = a.flatMap((sound, i) => (sound === b[i] ? [] : [i]));
  return differences.length === 1 ? differences[0] : -1;
}

export function rhymes(a, b) {
  // These reviewed entries all have exactly one stressed vowel at index 1.
  return a.word !== b.word && a.phones.slice(1).join(' ') === b.phones.slice(1).join(' ');
}

export function neighbours(bank, entry) {
  return bank.filter((candidate) => changedSound(entry, candidate) >= 0);
}

// Each edge costs one sound substitution. Breadth-first search therefore
// returns a shortest trail, even when more than one shortest trail exists.
export function shortestTrail(bank, start, goal) {
  const queue = [start],
    parent = new Map([[start.word, null]]);
  for (let i = 0; i < queue.length; i++) {
    const here = queue[i];
    if (here.word === goal.word) {
      const trail = [];
      for (let word = here.word; word !== null; word = parent.get(word)) trail.push(word);
      return trail.reverse();
    }
    for (const next of neighbours(bank, here)) {
      if (!parent.has(next.word)) {
        parent.set(next.word, here.word);
        queue.push(next);
      }
    }
  }
  return [];
}

export function rounds(bank, kind, random = Math.random) {
  function shuffled(xs) {
    const a = [...xs];
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  }
  if (kind === 'picture') {
    return shuffled(bank.filter((r) => r.photo)).map((target) => ({
      words: [target.word],
      answer: target.word,
      options: shuffled(bank.filter((r) => r.photo).map((r) => r.word))
    }));
  }
  const pairs = bank.flatMap((word, i) =>
    bank.slice(i + 1).flatMap((other) => {
      const position = changedSound(word, other);
      return position < 0
        ? []
        : [{ words: [word.word, other.word], position, rhyme: rhymes(word, other) }];
    })
  );
  const used = new Set();
  return Array.from({ length: 6 }, (_, i) => {
    const candidates = pairs.filter(
      (pair) =>
        !used.has(pair) && (kind === 'rhyme' ? pair.rhyme === (i % 2 === 0) : pair.position === i % 3)
    );
    const pair = shuffled(candidates)[0];
    used.add(pair);
    const words = random() < 0.5 ? [...pair.words].reverse() : [...pair.words];
    if (kind === 'spelling') {
      const target = bank.find((entry) => entry.word === words[0]);
      const place = pair.position;
      const fill = target.graphemes[place];
      const alternatives = neighbours(bank, target)
        .filter((entry) => changedSound(target, entry) === place)
        .map((entry) => entry.graphemes[place]);
      const pattern = target.graphemes.map((letters, i) => (i === place ? '___' : letters)).join('');
      return {
        words: [target.word],
        place,
        pattern,
        answer: fill,
        options: shuffled([...new Set([fill, ...alternatives])])
      };
    }
    return {
      words,
      answer: kind === 'rhyme' ? (pair.rhyme ? 'Rhyme' : 'Different endings') : places[pair.position],
      options: kind === 'rhyme' ? ['Rhyme', 'Different endings'] : [...places]
    };
  });
}
