// Axes are native CT indices in the source's increasing L, P and S directions.
export const planes = {
  axial: { h: 0, v: 1, n: 2, up: false, edges: ['R', 'A'] },
  coronal: { h: 0, v: 2, n: 1, up: true, edges: ['R', 'S'] },
  sagittal: { h: 1, v: 2, n: 0, up: true, edges: ['A', 'S'] }
};
export function patient(data, index) {
  return data.source_origin.map(
    (origin, k) => origin + (data.crop_origin[k] + index[k]) * data.spacing[k]
  );
}
export function indexFromPixel(layout, shape, selected, x, y) {
  const index = selected.slice();
  index[layout.h] = x;
  index[layout.v] = layout.up ? shape[layout.v] - 1 - y : y;
  return index;
}
export function imagePoint(layout, data, p) {
  const q = p.map(
    (value, k) => (value - data.source_origin[k]) / data.spacing[k] - data.crop_origin[k]
  );
  return [q[layout.h] + 0.5, (layout.up ? data.shape[layout.v] - 1 - q[layout.v] : q[layout.v]) + 0.5];
}
export function sectionImage(samples, shape, layout, selected, centre, width) {
  const columns = shape[layout.h],
    rows = shape[layout.v];
  const pixels = new Uint8ClampedArray(columns * rows * 4);
  const stride = [1, shape[0], shape[0] * shape[1]];
  for (let y = 0; y < rows; y++) {
    const v = layout.up ? rows - 1 - y : y;
    const start = selected[layout.n] * stride[layout.n] + v * stride[layout.v];
    for (let x = 0; x < columns; x++) {
      const out = 4 * (x + columns * y),
        value = samples[start + x * stride[layout.h]];
      pixels[out] = pixels[out + 1] = pixels[out + 2] = 255 * ((value - centre) / width + 0.5);
      pixels[out + 3] = 255;
    }
  }
  return pixels;
}
export function outlineArea(points) {
  // Translate before the shoelace sum to keep coordinates local to this contour.
  const [x, y] = points[0];
  let twice = 0;
  for (let i = 0; i < points.length; i++) {
    const a = points[i],
      b = points[(i + 1) % points.length];
    twice += (a[0] - x) * (b[1] - y) - (b[0] - x) * (a[1] - y);
  }
  return Math.abs(twice) / 2;
}
export function cutContour(points, axis, value) {
  const hits = [],
    segments = [];
  const add = (p) => {
    if (!hits.some((q) => q.every((v, i) => Math.abs(v - p[i]) < 1e-7))) hits.push(p);
  };
  for (let i = 0; i < points.length; i++) {
    const a = points[i],
      b = points[(i + 1) % points.length];
    const da = a[axis] - value,
      db = b[axis] - value;
    const onA = Math.abs(da) < 1e-8,
      onB = Math.abs(db) < 1e-8;
    if (onA) add(a);
    if (onA && onB) segments.push([a, b]);
    else if (!onA && !onB && da * db < 0) add(a.map((v, j) => v + ((b[j] - v) * da) / (da - db)));
  }
  return { hits, segments };
}
