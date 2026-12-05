// SI throughout. The applied-flux control uses signed multiples of h/(2e).
export const PLANCK = 6.62607015e-34;
export const ELEMENTARY_CHARGE = 1.602176634e-19;
export const PHI0 = PLANCK / (2 * ELEMENTARY_CHARGE);
export const GEOMETRIC = 50e-12;
export const EFFECTIVE_RADIUS = 10e-6;

export function lowestWindings(applied) {
  if (!Number.isFinite(applied)) throw new RangeError('Applied flux must be finite');
  const lower = Math.floor(applied);
  const midpoint = lower + 0.5;
  // The controls use 0.05-quantum increments, including exact half-integers.
  if (applied === midpoint) return [lower, lower + 1];
  return [applied < midpoint ? lower : lower + 1];
}

export function branch(n, applied, kinetic, geometric = GEOMETRIC) {
  if (
    !Number.isSafeInteger(n) ||
    !Number.isFinite(applied) ||
    !Number.isFinite(kinetic) ||
    kinetic < 0 ||
    !Number.isFinite(geometric) ||
    geometric <= 0
  ) {
    throw new RangeError('Use an integer winding and finite inductances with Lg > 0 and Lk ≥ 0');
  }
  const external = applied * PHI0;
  const total = geometric + kinetic;
  const current = ((n - applied) * PHI0) / total;
  const magnetic = external + geometric * current;
  const kineticFlux = kinetic * current;
  const magneticEnergy = (geometric * current * current) / 2;
  const kineticEnergy = (kinetic * current * current) / 2;
  return {
    n,
    applied,
    external,
    kinetic,
    geometric,
    total,
    current,
    magnetic,
    kineticFlux,
    fluxoid: n * PHI0,
    magneticEnergy,
    kineticEnergy,
    energy: magneticEnergy + kineticEnergy,
    field: external / (Math.PI * EFFECTIVE_RADIUS ** 2),
  };
}

export function chartWindow(applied, winding) {
  const min = Math.max(-5, Math.min(2, Math.floor(applied) - 1));
  const max = min + 3;
  const branches = Array.from({ length: max - min + 1 }, (_, i) => min + i);
  if (!branches.includes(winding)) branches.push(winding);
  return { min, max, windings: branches.sort((a, b) => a - b) };
}

export const tasks = [
  {
    name: 'Three trapped quanta',
    prompt:
      'Remove the applied flux. In the ideal Lk = 0 limit, prepare a ring that keeps three positive quanta of magnetic flux.',
    matches: (s) => s.mode === 'hold' && s.applied === 0 && s.kineticPH === 0 && s.n === 3,
    hint: 'Hold winding +3, set applied flux to zero and take Lk to zero.',
    why: 'At zero applied flux and Lk = 0 the circulating current supplies all 3Φ₀ magnetically. With h/(2e) this is 6.204 fWb. The lesson uses 2.07 fWb per quantum and gets 6.21 fWb.',
  },
  {
    name: 'Five trapped quanta',
    prompt:
      'Remove the applied flux and prepare winding +5. Make all five fluxoid quanta appear as magnetic flux through the loop.',
    matches: (s) => s.mode === 'hold' && s.applied === 0 && s.kineticPH === 0 && s.n === 5,
    hint: 'Keep n fixed as you remove the applied field. Which inductance must vanish for magnetic flux to equal the fluxoid?',
    why: 'Five quanta give 10.339 fWb with h/(2e), or 10.35 fWb when the quantum is rounded to 2.07 fWb.',
  },
  {
    name: 'Divide the fluxoid',
    prompt:
      'Hold winding +3 and apply one flux quantum. Adjust the ring so its magnetic flux is exactly 2Φ₀.',
    matches: (s) => s.mode === 'hold' && s.n === 3 && s.applied === 1 && s.kineticPH === 50,
    hint: 'The two inductances carry the same circulating current. Equal inductances divide the remaining two flux quanta equally.',
    why: 'The applied flux supplies 1Φ₀ and the self-field supplies another. The remaining 1Φ₀ is Lk I, bringing the fluxoid to 3Φ₀.',
  },
  {
    name: 'Find a degeneracy',
    prompt:
      'Follow the lowest energy. Find the positive applied flux where windings +2 and +3 tie, then inspect both branches.',
    matches: (s) => s.mode === 'lowest' && s.applied === 2.5 && s.visited.has(2) && s.visited.has(3),
    hint: 'Find the midpoint between two and three applied quanta. Use the tied-branch selector to inspect both currents.',
    why: 'At 2.5Φ₀ the two branches have equal energy and equal-magnitude currents of opposite sign. The minimum energy alone cannot choose a direction.',
  },
];
