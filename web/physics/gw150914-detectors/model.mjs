export const sampleRate = 16384;
export const lightSpeed = 299792458;
export const scoreWindows = {
  early: [0.27, 0.33],
  chirp: [0.34, 0.42],
  late: [0.422, 0.447]
};

export function parseTrace(text, source) {
  const rows = text.trim().split(/\r?\n/);
  const heading = rows.shift();
  if (
    !heading.startsWith('# time (seconds)') ||
    !heading.includes('strain * 1.e21') ||
    rows.length !== source.samples
  )
    throw Error('Unrecognised source time series');
  const time = new Float64Array(rows.length),
    strain = new Float64Array(rows.length);
  for (let i = 0; i < rows.length; i++) {
    const fields = rows[i].trim().split(/\s+/).map(Number);
    if (
      fields.length !== 2 ||
      !fields.every(Number.isFinite) ||
      Math.abs(fields[0] - (source.first + i / sampleRate)) > 1e-12
    )
      throw Error('Invalid time grid');
    [time[i], strain[i]] = fields;
  }
  if (time[0] !== source.first || time.at(-1) !== source.last) throw Error('Trace endpoint mismatch');
  return { time, strain };
}

// Interpolate only within the actual trace, including each waveform's fractional time origin.
export function sample(trace, t) {
  if (t < trace.time[0] || t > trace.time.at(-1)) return null;
  const pos = (t - trace.time[0]) * sampleRate,
    i = Math.min(Math.floor(pos), trace.time.length - 1);
  if (i === trace.time.length - 1) return trace.strain[i];
  return trace.strain[i] + (pos - i) * (trace.strain[i + 1] - trace.strain[i]);
}

export function compare(h, l, window, delayMs, invert) {
  let n = 0,
    sx = 0,
    sy = 0,
    xx = 0,
    yy = 0,
    xy = 0,
    squared = 0;
  const sign = invert ? -1 : 1;
  for (let i = 0; i < l.time.length; i++) {
    const t = l.time[i];
    if (t < window[0] || t > window[1]) continue;
    const hValue = sample(h, t + delayMs / 1000);
    if (hValue === null) continue;
    const x = sign * hValue,
      y = l.strain[i];
    n++;
    sx += x;
    sy += y;
    xx += x * x;
    yy += y * y;
    xy += x * y;
    squared += (x - y) ** 2;
  }
  const denominator = Math.sqrt((xx - (sx * sx) / n) * (yy - (sy * sy) / n));
  return {
    count: n,
    r: denominator > 0 ? (xy - (sx * sy) / n) / denominator : null,
    rms: n ? Math.sqrt(squared / n) : null
  };
}

export function lagScan(h, l, window, invert) {
  return Array.from({ length: 201 }, (_, i) => {
    const ms = (i - 100) / 10;
    return { ms, ...compare(h, l, window, ms, invert) };
  });
}

// A local sinusoidal amplitude spectrum. The Hann normalization preserves the
// bin-centred amplitude away from DC; zero padding only samples frequency more finely.
export function timeFrequency(trace, size) {
  if (![256, 512, 1024].includes(size)) throw Error('Unsupported Hann window');
  const frequencies = Array.from({ length: 40 }, (_, i) => (i + 5) * 8);
  const hann = Array.from(
    { length: size },
    (_, j) => 0.5 - 0.5 * Math.cos((2 * Math.PI * j) / (size - 1))
  );
  const weight = hann.reduce((s, w) => s + w, 0);
  const basis = frequencies.map((f) => {
    const cos = new Float64Array(size),
      sin = new Float64Array(size);
    for (let j = 0; j < size; j++) {
      const phase = (2 * Math.PI * j * f) / sampleRate;
      cos[j] = hann[j] * Math.cos(phase);
      sin[j] = hann[j] * Math.sin(phase);
    }
    return { cos, sin };
  });
  const columns = [];
  for (let start = 0; start + size <= trace.strain.length; start += 64) {
    const amplitudes = basis.map(({ cos, sin }) => {
      let re = 0,
        im = 0;
      for (let j = 0; j < size; j++) {
        re += trace.strain[start + j] * cos[j];
        im -= trace.strain[start + j] * sin[j];
      }
      return (2 * Math.hypot(re, im)) / weight;
    });
    columns.push({ time: (trace.time[start] + trace.time[start + size - 1]) / 2, amplitudes });
  }
  return { columns, frequencies, peak: Math.max(...columns.map((c) => Math.max(...c.amplitudes))) };
}

export const dot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);
const cross = (a, b) => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0]
];
export function unit(v) {
  const length = Math.hypot(...v);
  return v.map((x) => x / length);
}
export function baseline(vertices) {
  const delta = vertices.H.map((x, i) => x - vertices.L[i]),
    length = Math.hypot(...delta);
  return { delta, length, ms: (1000 * length) / lightSpeed };
}
export function timingRing(vertices, delayMs, n = 360) {
  const b = baseline(vertices),
    axis = unit(b.delta),
    axial = -delayMs / b.ms;
  if (Math.abs(axial) > 1) return [];
  const v = unit(cross(axis, Math.abs(axis[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])),
    w = cross(axis, v);
  return Array.from({ length: n + 1 }, (_, i) => {
    const a = (2 * Math.PI * i) / n,
      rad = Math.sqrt(Math.max(0, 1 - axial * axial));
    return axis.map((value, j) => axial * value + rad * (Math.cos(a) * v[j] + Math.sin(a) * w[j]));
  });
}
