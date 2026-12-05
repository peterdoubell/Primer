// Patient-space millimetres, with original CTA indices increasing toward R, A and S.
const dot = (a, b) => a.reduce((s, v, k) => s + v * b[k], 0);
const norm = (a) => Math.hypot(...a);
const unit = (a) => a.map((v) => v / norm(a));
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

export function sectionPlane(record, a, b, fraction, fieldMm) {
  if (![72, 96, 144].includes(fieldMm) || !Number.isFinite(fraction) || fraction < 0 || fraction > 1)
    throw RangeError('Invalid plane position or field of view.');
  for (const p of [a, b]) {
    if (
      !Array.isArray(p) ||
      p.length !== 3 ||
      !p.every((v, k) => Number.isInteger(v) && v >= 0 && v < record.shape[k])
    )
      throw RangeError('Choose two landmarks within the native CTA.');
  }
  const spacing = record.spacingMm;
  if (
    !record.affine
      .slice(0, 3)
      .every((row, i) => row.slice(0, 3).every((v, j) => v === (i === j ? spacing[i] : 0)))
  ) {
    throw RangeError('The original CTA must have increasing RAS axes.');
  }
  const vector = b.map((v, k) => (v - a[k]) * spacing[k]);
  if (norm(vector) < 1e-6) throw RangeError('Choose two different landmarks to define the plane.');
  const normal = unit(vector);
  const reference = Math.abs(normal[0]) > 0.9 ? [0, 1, 0] : [1, 0, 0];
  // Positive u is placed to the left, as in the axial source view.
  const u = unit(reference.map((v, k) => v - normal[k] * dot(normal, reference)));
  const v = cross(normal, u);
  const centerIJK = a.map((t, k) => t + fraction * (b[k] - t));
  const centerRAS = centerIJK.map((t, k) => record.affine[k][3] + t * spacing[k]);
  const step = 0.5;
  return {
    normal,
    u,
    v,
    centerIJK,
    centerRAS,
    step,
    size: fieldMm / step + 1,
    fieldMm,
    separation: norm(vector)
  };
}

export function rasAt(plane, col, row) {
  const middle = (plane.size - 1) / 2;
  return plane.centerRAS.map(
    (value, k) => value + (middle - col) * plane.step * plane.u[k] + (middle - row) * plane.step * plane.v[k]
  );
}

export function caliperDistance(plane, a, b) {
  const first = rasAt(plane, ...a),
    second = rasAt(plane, ...b);
  return Math.hypot(...first.map((v, k) => v - second[k]));
}

export function createReslicer(record, read) {
  const [nx, ny, nz] = record.shape,
    block = record.brickSize;
  const bx = Math.ceil(nx / block),
    by = Math.ceil(ny / block);
  const id = (x, y, z) => Math.floor(x / block) + bx * (Math.floor(y / block) + by * Math.floor(z / block));
  const all = new Map(record.bricks.map((b) => [id(...b.start), b]));
  const cache = new Map();
  let used = 0;
  async function load(key, signal) {
    let tile = cache.get(key);
    if (tile) {
      cache.delete(key);
      cache.set(key, tile);
      return tile;
    }
    const b = all.get(key),
      bytes = await read(b, signal);
    signal.throwIfAborted();
    if (bytes.byteLength !== 4 * b.size.reduce((a, v) => a * v, 1))
      throw Error('Native block length differs.');
    tile = { start: b.start, size: b.size, samples: new DataView(bytes) };
    cache.set(key, tile);
    used += bytes.byteLength;
    while (used > 32 * 1024 * 1024 && cache.size > 1) {
      const first = cache.keys().next().value;
      used -= cache.get(first).samples.byteLength;
      cache.delete(first);
    }
    return tile;
  }
  return async function reslice(plane, signal) {
    const n = plane.size,
      max = [nx - 1, ny - 1, nz - 1],
      middle = (n - 1) / 2;
    const positions = new Float64Array(n * n * 3);
    const valid = new Uint8Array(n * n),
      keys = new Set();
    const du = plane.u.map((v, k) => (v * plane.step) / record.spacingMm[k]);
    const dv = plane.v.map((v, k) => (v * plane.step) / record.spacingMm[k]);
    let inside = 0;
    for (let row = 0; row < n; row++)
      for (let col = 0; col < n; col++) {
        const p = row * n + col;
        let ok = true;
        for (let k = 0; k < 3; k++) {
          const value = plane.centerIJK[k] + (middle - col) * du[k] + (middle - row) * dv[k];
          if (value < -1e-8 || value > max[k] + 1e-8) ok = false;
          positions[3 * p + k] = Math.max(0, Math.min(max[k], value));
        }
        if (!ok) continue;
        valid[p] = 1;
        inside++;
        const x = positions[3 * p],
          y = positions[3 * p + 1],
          z = positions[3 * p + 2];
        const x0 = Math.floor(x),
          y0 = Math.floor(y),
          z0 = Math.floor(z);
        const first = id(x0, y0, z0),
          last = id(Math.ceil(x), Math.ceil(y), Math.ceil(z));
        keys.add(first);
        if (first !== last) {
          for (const i of [x0, Math.ceil(x)])
            for (const j of [y0, Math.ceil(y)]) for (const k of [z0, Math.ceil(z)]) keys.add(id(i, j, k));
        }
      }
    const required = [...keys],
      tiles = new Map();
    let next = 0;
    async function worker() {
      while (next < required.length) {
        signal.throwIfAborted();
        const key = required[next++];
        tiles.set(key, await load(key, signal));
      }
    }
    await Promise.all([worker(), worker(), worker()]);
    signal.throwIfAborted();
    function sample(x, y, z, label = false) {
      const t = tiles.get(id(x, y, z));
      const offset = 4 * (x - t.start[0] + t.size[0] * (y - t.start[1] + t.size[1] * (z - t.start[2])));
      return label ? t.samples.getUint8(offset + 2) : t.samples.getInt16(offset, true);
    }
    const image = new Float64Array(n * n),
      labels = new Uint8Array(n * n),
      counts = [0, 0, 0],
      edge = [false, false, false];
    for (let p = 0; p < n * n; p++) {
      if (!valid[p]) continue;
      const x = positions[3 * p],
        y = positions[3 * p + 1],
        z = positions[3 * p + 2];
      const x0 = Math.floor(x),
        y0 = Math.floor(y),
        z0 = Math.floor(z),
        x1 = Math.ceil(x),
        y1 = Math.ceil(y),
        z1 = Math.ceil(z);
      const fx = x - x0,
        fy = y - y0,
        fz = z - z0,
        lerp = (a, b, t) => a + t * (b - a);
      const near = lerp(
        lerp(sample(x0, y0, z0), sample(x1, y0, z0), fx),
        lerp(sample(x0, y1, z0), sample(x1, y1, z0), fx),
        fy
      );
      const far = lerp(
        lerp(sample(x0, y0, z1), sample(x1, y0, z1), fx),
        lerp(sample(x0, y1, z1), sample(x1, y1, z1), fx),
        fy
      );
      image[p] = lerp(near, far, fz);
      const label = sample(Math.round(x), Math.round(y), Math.round(z), true);
      labels[p] = label;
      counts[label]++;
      if (label && (p < n || p >= n * (n - 1) || p % n === 0 || p % n === n - 1)) edge[label] = true;
    }
    return { size: n, image, labels, counts, edge, inside, valid };
  };
}

// UV (0,0) is the top-left texel of the displayed plane. Vertices span the
// *edges* of those square pixels in the same local-mm frame as the two meshes.
export function texturedPose(record, plane) {
  const origin = record.affine.slice(0, 3).map((row) => row[3]);
  const vertices = [];
  for (const [u, v] of [
    [0, 0],
    [1, 0],
    [0, 1],
    [0, 1],
    [1, 0],
    [1, 1]
  ]) {
    const ras = rasAt(plane, u * plane.size - 0.5, v * plane.size - 0.5);
    vertices.push(...ras.map((value, k) => value - origin[k]), u, v);
  }
  const center = plane.centerRAS.map((v, k) => v - origin[k]);
  return { vertices: new Float32Array(vertices), normal: plane.normal, offset: dot(plane.normal, center) };
}
