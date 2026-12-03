// Each authored pair is [singular, plural]. The finite verb agrees with the head noun.
export const scenes = [
  {label: 'Lanterns and doors', head: ['lantern', 'lanterns'], other: ['door', 'doors'],
    prep: 'above', verb: ['glows', 'glow'], ending: 'at dusk.', canMove: true},
  {label: 'Keys and cabinets', head: ['key', 'keys'], other: ['cabinet', 'cabinets'],
    prep: 'to', verb: ['is', 'are'], ending: 'missing.'},
  {label: 'Bridges and streams', head: ['bridge', 'bridges'], other: ['stream', 'streams'],
    prep: 'over', verb: ['creaks', 'creak'], ending: 'in the wind.', canMove: true},
  {label: 'Photographs and actors', head: ['photograph', 'photographs'], other: ['actor', 'actors'],
    prep: 'of', verb: ['hangs', 'hang'], ending: 'in the hall.'},
  {label: 'Children and gates', head: ['child', 'children'], other: ['gate', 'gates'],
    prep: 'near', verb: ['waves', 'wave'], ending: 'to us.', canMove: true},
  {label: 'Geese and boats', head: ['goose', 'geese'], other: ['boat', 'boats'],
    prep: 'beside', verb: ['was', 'were'], ending: 'noisy.', canMove: true},
  {label: 'Jars and shelves', head: ['jar', 'jars'], other: ['shelf', 'shelves'],
    prep: 'on', verb: ['has', 'have'], ending: 'survived the move.', canMove: true},
  {label: 'Maps and islands', head: ['map', 'maps'], other: ['island', 'islands'],
    prep: 'of', verb: ['shows', 'show'], ending: 'the coastline.'},
];

export function assemble(scene, headNumber, otherNumber, front = false) {
  const head = scene.head[headNumber], other = scene.other[otherNumber], verb = scene.verb[headNumber];
  const phrase = scene.prep + ' the ' + other;
  const moved = Boolean(scene.canMove && front);
  const start = moved
    ? phrase.charAt(0).toUpperCase() + phrase.slice(1) + ', the ' + head
    : 'The ' + head + ' ' + phrase;
  return {head, other, verb, phrase, moved, start, text: start + ' ' + verb + ' ' + scene.ending};
}

function shuffled(items, random) {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; --i) {
    const j = Math.floor(random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

export function makeRounds(random = Math.random) {
  // Each of the four head/other number combinations appears twice in one game.
  const patterns = shuffled([0, 0, 1, 1, 2, 2, 3, 3], random);
  const movable = shuffled(scenes.filter(scene => scene.canMove), random);
  const fronts = new Set(movable.slice(0, 2));
  return shuffled(scenes, random).map((scene, i) => {
    const words = assemble(scene, Math.floor(patterns[i] / 2), patterns[i] % 2, fronts.has(scene));
    return {scene, words, nounChoices: shuffled([words.head, words.other], random),
      verbChoices: shuffled(scene.verb, random)};
  });
}

export function mark(round, noun, verb) {
  return {headCorrect: noun === round.words.head, verbCorrect: verb === round.words.verb};
}
