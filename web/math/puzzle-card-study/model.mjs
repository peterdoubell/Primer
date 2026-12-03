// A deliberately constructed finite population. Both potential puzzle scores
// are defined here, so assignments and tests can be checked exhaustively.
const baseline = [3, 5, 6, 6, 7, 9, 13, 15, 16, 16, 17, 19];
export const pupils = baseline.map((without, i) => ({
  id: (i < 6 ? 'N' : 'P') + ((i % 6) + 1),
  group: i < 6 ? 'New' : 'Practised',
  without,
  with: without + (i < 6 ? 4 : 2),
}));
export const averageEffect = pupils.reduce((sum, p) => sum + p.with - p.without, 0) / pupils.length;
const lowBits = 63;
export const hasCard = (mask, i) => Boolean(mask & (1 << i));
const fromIndices = (indices) => indices.reduce((mask, i) => mask | (1 << i), 0);
export const selectedByRule = {
  experience: fromIndices([0, 1, 2, 4, 5, 8]),
  baseline: fromIndices([0, 1, 2, 3, 4, 6]),
};
function countBits(mask) {
  let n = 0;
  while (mask) {
    mask &= mask - 1;
    n++;
  }
  return n;
}
const complete = Array.from({ length: 1 << 12 }, (_, i) => i).filter((mask) => countBits(mask) === 6);
const blocked = complete.filter((mask) => countBits(mask & lowBits) === 3);
export function possible(design) {
  if (design === 'complete') return complete;
  if (design === 'blocked') return blocked;
  throw new Error('A randomization design is required');
}
export function observed(mask) {
  if (!Number.isInteger(mask) || mask < 0 || mask >= 4096 || countBits(mask) !== 6)
    throw new RangeError('Exactly six of twelve pupils must receive a card');
  return pupils.map((p, i) => (hasCard(mask, i) ? p.with : p.without));
}
function contrastNumerator(mask, scores) {
  return scores.reduce((sum, value, i) => sum + (hasCard(mask, i) ? value : -value), 0);
}
export function compare(mask) {
  const scores = observed(mask);
  const groups = ['All', 'New', 'Practised'].map((name, groupIndex) => {
    const buckets = [[], []];
    pupils.forEach((p, i) => {
      if (!groupIndex || p.group === name) buckets[Number(hasCard(mask, i))].push(scores[i]);
    });
    const means = buckets.map((values) =>
      values.length ? values.reduce((a, b) => a + b, 0) / values.length : null,
    );
    return {
      name,
      without: buckets[0].length,
      with: buckets[1].length,
      means,
      difference: means.includes(null) ? null : means[1] - means[0],
    };
  });
  const strata = groups.slice(1);
  const standardized = strata.some((g) => g.difference === null)
    ? null
    : strata.reduce((sum, g) => sum + ((g.with + g.without) / pupils.length) * g.difference, 0);
  return { scores, groups, standardized };
}

// A reproducible pseudo-random display sequence. Rejecting the surplus avoids
// modulo bias. The exact inferential distribution enumerates every allocation.
export function draw(state, count) {
  const range = 0xffffffff;
  if (
    !Number.isInteger(state) ||
    state < 1 ||
    state > range ||
    !Number.isInteger(count) ||
    count < 1 ||
    count > range
  )
    throw new RangeError('Invalid draw seed or population');
  const limit = range - (range % count);
  let next = state;
  do {
    next ^= next << 13;
    next ^= next >>> 17;
    next ^= next << 5;
    next >>>= 0;
  } while (next - 1 >= limit);
  return { state: next, index: (next - 1) % count };
}

export function distribution(design, mask, mode) {
  const allocations = possible(design);
  if (!allocations.includes(mask)) throw new Error('Observed assignment is outside this design');
  if (!['effects', 'null'].includes(mode)) throw new Error('Unknown distribution');
  const fixed = observed(mask),
    observedNumerator = contrastNumerator(mask, fixed);
  const counts = new Map();
  let sum = 0,
    squares = 0,
    extreme = 0;
  for (const allocation of allocations) {
    const scores = mode === 'null' ? fixed : observed(allocation);
    const numerator = contrastNumerator(allocation, scores);
    counts.set(numerator, (counts.get(numerator) || 0) + 1);
    sum += numerator;
    squares += numerator * numerator;
    if (Math.abs(numerator) >= Math.abs(observedNumerator)) extreme++;
  }
  const n = allocations.length,
    mean = sum / n / 6;
  return {
    counts,
    n,
    mean,
    sd: Math.sqrt(squares / n / 36 - mean * mean),
    observedNumerator,
    extreme: mode === 'null' ? extreme : null,
    p: mode === 'null' ? extreme / n : null,
  };
}
