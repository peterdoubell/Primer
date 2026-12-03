import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import test from 'node:test';
import {
  caliperDistance,
  createReslicer,
  rasAt,
  sectionPlane,
  texturedPose
} from '../web/radiology/aortic-dissection-cta/oblique-plane.mjs';

const record = JSON.parse(
  await readFile(new URL('../web/radiology/aortic-dissection-cta/manifest.json', import.meta.url))
);
const sources = JSON.parse(
  await readFile(new URL('../docs/graz-cta17-reader/oblique-source-planes.json', import.meta.url))
);
const sourceDir = new URL('../web/reference-media/lesson-sources/graz-cta17/', import.meta.url);
const sha = (data) => createHash('sha256').update(data).digest('hex');
const near = (x, y, tolerance = 1e-8) => assert.ok(Math.abs(x - y) <= tolerance, x + ' != ' + y);
const closeVector = (a, b, tolerance) => a.forEach((x, k) => near(x, b[k], tolerance));

async function verifiedBrick(b) {
  const packed = await readFile(new URL(b.file, sourceDir));
  assert.equal(sha(packed), b.sha256);
  const raw = gunzipSync(packed);
  return raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.byteLength);
}
test('oblique CT values, labels and physical calipers match the independent original scans', async () => {
  assert.equal(record.ctSHA256, sources.sourceCTSHA256);
  assert.deepEqual(
    record.labels.map((row) => row.sourceMaskSHA256),
    sources.sourceMaskSHA256
  );
  const reslice = createReslicer(record, verifiedBrick);
  for (const c of sources.cases) {
    const plane = sectionPlane(record, c.a, c.b, c.at / 100, c.width);
    closeVector(plane.centerRAS, c.center);
    closeVector(plane.normal, c.normal);
    closeVector(plane.u, c.left);
    closeVector(plane.v, c.up);
    near(plane.separation, c.length);
    const output = await reslice(plane, new AbortController().signal);
    assert.equal(output.size, c.n);
    assert.equal(output.inside, c.inside);
    assert.equal(sha(output.labels), c.labelSHA256);
    assert.equal(sha(output.valid), c.validSHA256);
    const grey = Uint8Array.from(output.image, (v, i) =>
      output.valid[i] ? Math.max(0, Math.min(255, Math.round((255 * (v + 100)) / 650))) : 0
    );
    assert.equal(sha(grey), c.greySHA256);
    assert.deepEqual(
      output.counts.slice(1).map((x) => x * plane.step ** 2),
      c.areas
    );
    for (const p of c.probes) near(output.image[p.pixel[1] * c.n + p.pixel[0]], p.interpolatedCT);
    const a = [8, 9],
      b = [14, 17];
    near(caliperDistance(plane, a, b), 5);
    const pose = texturedPose(record, plane);
    for (let i = 0; i < pose.vertices.length; i += 5) {
      const position = Array.from(pose.vertices.slice(i, i + 3)),
        uv = pose.vertices.slice(i + 3, i + 5);
      const world = position.map((x, k) => x + record.affine[k][3]);
      closeVector(world, rasAt(plane, uv[0] * c.n - 0.5, uv[1] * c.n - 0.5), 0.00008);
      near(
        position.reduce((s, x, k) => s + x * pose.normal[k], 0),
        pose.offset,
        0.00008
      );
    }
  }
});
test('coincident and out-of-grid landmarks never produce a measurement plane', () => {
  const a = [0, 0, 0];
  assert.throws(() => sectionPlane(record, a, a, 0.5, 96), /different landmarks/);
  assert.throws(() => sectionPlane(record, a, [-1, 5, 6], 0.5, 96), /within/);
  assert.throws(() => sectionPlane(record, a, [0, 0, 1], 1.5, 96), /position/);
});
