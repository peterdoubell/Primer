// The source CSV has a space in the px1 column name. Preserve every original row.
const header = 'Run,Event,Type1,E1,px1,py1,pz1,pt1,eta1,phi1,Q1,Type2,E2,px2,py2,pz2,pt2,eta2,phi2,Q2,M';

export function readEvents(csv) {
  const [names, ...rows] = csv.trimEnd().split(/\r?\n/);
  if (names.split(',').map(name => name.trim()).join(',') !== header)
    throw Error('Unexpected CMS column names');
  return rows.map((line, i) => {
    const c = line.split(',');
    const muon = start => ({
      type: c[start], energy: Number(c[start + 1]),
      p: c.slice(start + 2, start + 5).map(Number), charge: Number(c[start + 8])
    });
    return {row: i + 1, run: c[0], event: c[1], muons: [muon(2), muon(11)], mass: Number(c[20])};
  });
}

export const regions = {
  low: {low: 2, high: 4, bins: 40}, middle: {low: 8, high: 12, bins: 40},
  high: {low: 60, high: 110, bins: 25}, all: {low: 2, high: 110, bins: 54}
};

export function spectrum(events, region, charge) {
  const {low, high, bins} = regions[region];
  const width = (high - low) / bins;
  const groups = Array.from({length: bins}, () => []);
  for (const event of events) {
    const same = event.muons[0].charge === event.muons[1].charge;
    if ((charge === 'same' && !same) || (charge === 'opposite' && same)) continue;
    if (event.mass < low || event.mass > high) continue;
    const i = Math.min(bins - 1, Math.floor((event.mass - low) * bins / (high - low)));
    groups[i].push(event);
  }
  return {low, high, width, groups};
}

export function pair(muons) {
  const [a, b] = muons;
  const energy = a.energy + b.energy;
  const p = a.p.map((value, i) => value + b.p[i]);
  const length = Math.hypot(...p);
  return {energy, p, length, mass: Math.sqrt((energy - length) * (energy + length))};
}

export function frameFor(muons, fraction) {
  const original = pair(muons);
  if (fraction === 0 || original.length === 0)
    return {muons, pair: original, beta: 0};
  const direction = original.p.map(value => value / original.length);
  const rapidity = fraction * Math.asinh(original.length / original.mass);
  const sinh = Math.sinh(rapidity);
  const gamma = Math.cosh(rapidity);
  const gammaMinusOne = 2 * Math.sinh(rapidity / 2) ** 2;
  const transformed = muons.map(muon => {
    const parallel = muon.p.reduce((sum, value, i) => sum + value * direction[i], 0);
    const shift = gammaMinusOne * parallel - sinh * muon.energy;
    return {...muon, energy: gamma * muon.energy - sinh * parallel,
      p: muon.p.map((value, i) => value + shift * direction[i])};
  });
  return {muons: transformed, pair: pair(transformed), beta: Math.tanh(rapidity)};
}
