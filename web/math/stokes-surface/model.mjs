// Positions are in quarter-units. Edge and face integrals share one integer scale.
export const Q = 4;
export const DENOMINATOR = 24 * Q ** 3;
export const fields = {
  shear: {
    name: 'Linear shear',
    formula: 'F = (0, x, 0)',
    curl: 'curl F = (0, 0, 1)',
    // For p = d·r, return d² F(r) and d curl F(r), respectively.
    value: ([x], d) => [0, x * d, 0],
    rotation: (_, d) => [0, 0, d]
  },
  coupled: {
    name: 'Spatially varying curl',
    formula: 'F = (0, x² + z, xy)',
    curl: 'curl F = (x − 1, −y, 2x)',
    value: ([x, y, z], d) => [0, x * x + z * d, x * y],
    rotation: ([x, y], d) => [x - d, -y, 2 * x]
  },
  sideways: {
    name: 'Horizontal curl',
    formula: 'F = (0, z, 0)',
    curl: 'curl F = (−1, 0, 0)',
    value: ([, , z], d) => [0, z * d, 0],
    rotation: (_, d) => [-d, 0, 0]
  },
  potential: {
    name: 'Gradient of xyz',
    formula: 'F = (yz, xz, xy)',
    curl: 'curl F = (0, 0, 0)',
    value: ([x, y, z]) => [y * z, x * z, x * y],
    rotation: () => [0, 0, 0]
  }
};
export const minus = (a, b) => a.map((v, i) => v - b[i]);
export const dot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);
export const cross = (a, b) => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0]
];

export function fraction(value, denominator = DENOMINATOR) {
  let a = Math.abs(value),
    b = denominator;
  while (b) [a, b] = [b, a % b];
  const n = value / a,
    d = denominator / a;
  return d === 1 ? String(n) : n + '/' + d;
}
export function edgeIntegral(a, b, field) {
  // Simpson's three samples integrate this quadratic (or lower) edge pullback exactly.
  const d = 2 * Q;
  const start = field.value(
    a.map((v) => 2 * v),
    d
  );
  const mid = field.value(
    a.map((v, i) => v + b[i]),
    d
  );
  const end = field.value(
    b.map((v) => 2 * v),
    d
  );
  return dot(
    minus(b, a),
    start.map((v, i) => v + 4 * mid[i] + end[i])
  );
}
export function faceFlux(a, b, c, field) {
  // The centroid integrates affine curl exactly on a triangular face.
  const sum = a.map((v, i) => v + b[i] + c[i]);
  return 4 * dot(cross(minus(b, a), minus(c, a)), field.rotation(sum, 3 * Q));
}
function orderedLoops(edges, vertices) {
  const boundaries = edges.filter((e) => e.uses.length === 1).map((e) => e.uses[0]);
  const next = new Map(boundaries.map((use) => [use.a, use]));
  if (next.size !== boundaries.length) throw Error('Boundary is not a union of simple cycles.');
  const loops = [];
  while (next.size) {
    const first = next.keys().next().value,
      steps = [];
    let id = first,
      area = 0,
      total = 0;
    do {
      const step = next.get(id);
      if (!step) throw Error('Open or branching boundary.');
      next.delete(id);
      steps.push(step);
      const a = vertices[step.a],
        b = vertices[step.b];
      area += a[0] * b[1] - b[0] * a[1];
      total += step.integral;
      id = step.b;
    } while (id !== first);
    loops.push({ steps, total, area: area / (2 * Q * Q) });
  }
  return loops.sort((a, b) => Math.abs(b.area) - Math.abs(a.area));
}
export function build({
  field = 'coupled',
  n = 8,
  hole = false,
  relief = 1,
  tilt = 0,
  reverse = false,
  diagonal = false
} = {}) {
  if (
    !Object.hasOwn(fields, field) ||
    ![8, 16].includes(n) ||
    ![-2, -1, 0, 1, 2].includes(relief) ||
    ![-1, 0, 1].includes(tilt)
  )
    throw Error('Unsupported mesh configuration.');
  const F = fields[field],
    vertices = [],
    faces = [],
    ids = new Map(),
    byEdge = new Map();
  function vertex(i, j) {
    const key = i + ',' + j;
    if (ids.has(key)) return ids.get(key);
    const x = -Q + (4 * Q * i) / n,
      y = -2 * Q + (4 * Q * j) / n;
    let distance = Math.min(x + Q, 3 * Q - x, 2 * Q + y, 2 * Q - y);
    if (hole) distance = Math.min(distance, Math.max(0, -x, x - 2 * Q, -Q - y, y - Q));
    const id = vertices.length;
    ids.set(key, id);
    vertices.push([x, y, tilt * (x - Q) + relief * distance]);
    return id;
  }
  function addFace(ids) {
    if (reverse) [ids[1], ids[2]] = [ids[2], ids[1]];
    const [a, b, c] = ids.map((id) => vertices[id]);
    const index = faces.length,
      uses = [];
    for (let k = 0; k < 3; k++) {
      const first = ids[k],
        last = ids[(k + 1) % 3];
      const key = Math.min(first, last) + ',' + Math.max(first, last);
      if (!byEdge.has(key)) byEdge.set(key, { key, uses: [] });
      const use = {
        a: first,
        b: last,
        face: index,
        key,
        integral: edgeIntegral(vertices[first], vertices[last], F)
      };
      uses.push(use);
      byEdge.get(key).uses.push(use);
    }
    faces.push({ ids, uses, flux: faceFlux(a, b, c, F), area2: cross(minus(b, a), minus(c, a)) });
  }
  for (let j = 0; j < n; j++)
    for (let i = 0; i < n; i++) {
      if (hole && i >= n / 4 && i < (3 * n) / 4 && j >= n / 4 && j < (3 * n) / 4) continue;
      const a = vertex(i, j),
        b = vertex(i + 1, j),
        c = vertex(i + 1, j + 1),
        d = vertex(i, j + 1);
      if (diagonal) {
        addFace([a, b, d]);
        addFace([b, c, d]);
      } else {
        addFace([a, b, c]);
        addFace([a, c, d]);
      }
    }
  const edges = [...byEdge.values()],
    loops = orderedLoops(edges, vertices);
  return {
    vertices,
    faces,
    byEdge,
    edges,
    loops,
    flux: faces.reduce((s, f) => s + f.flux, 0),
    boundary: loops.reduce((s, l) => s + l.total, 0)
  };
}
