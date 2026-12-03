"""Compare the learner's histogram and Lorentz boost with the original CMS rows."""
import csv
import hashlib
import json
import subprocess
import zlib
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'web/physics/cms-dimuon-events'
MEDIA = ROOT / 'web/reference-media/lesson-sources/cms-dimuon-events'
META = json.loads((STUDY / 'source.json').read_text())
CSV = MEDIA / META['events']['file']
JS_SOURCE = """
import fs from 'node:fs';
import {readEvents, spectrum, frameFor} from './web/physics/cms-dimuon-events/model.mjs';
const events = readEvents(fs.readFileSync('web/reference-media/lesson-sources/cms-dimuon-events/MuRun2010B_0.csv','utf8'));
"""


def javascript(code):
    return subprocess.run(['node', '--input-type=module', '--eval', JS_SOURCE + code], cwd=ROOT,
                          capture_output=True, check=True).stdout


@pytest.fixture(scope='module')
def records():
    with CSV.open() as stream:
        reader = csv.DictReader(stream)
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
        return list(reader)


def test_original_release_and_camera_file_are_pinned(records):
    for key in ['events', 'photo']:
        meta = META[key]
        raw = (MEDIA / meta['file']).read_bytes()
        assert len(raw) == meta['bytes']
        assert hashlib.sha256(raw).hexdigest() == meta['sha256']
    assert f'{zlib.adler32(CSV.read_bytes()):08x}' == META['events']['adler32'] == 'fcc5312a'
    assert META['events']['sha256'] in (STUDY / 'lab.js').read_text()
    assert hashlib.sha1((MEDIA / META['photo']['file']).read_bytes()).hexdigest() == META['photo']['sha1']
    assert len(records) == len({(r['Run'], r['Event']) for r in records}) == 10000
    assert sum(r['Q1'] != r['Q2'] for r in records) == 6258
    assert all('G' in (r['Type1'], r['Type2']) for r in records)
    registry = json.loads((ROOT / 'web/activities/registry.json').read_text())
    for lesson in ['phys.4.particles', 'phys.4.relativity']:
        assert any(link['href'] == '/app/physics/cms-dimuon-events/index.html' for link in registry[lesson])


def test_spectrum_against_published_decimal_masses(records):
    actual = json.loads(javascript("""
const out = {};
for (const r of ['low','middle','high','all'])
  for (const charge of ['same','opposite','all'])
    out[[r,charge]] = spectrum(events,r,charge).groups.map(group => group.map(e => e.row));
console.log(JSON.stringify(out));
"""))
    for name, (low, high, count) in {
        'low': (2, 4, 40), 'middle': (8, 12, 40), 'high': (60, 110, 25), 'all': (2, 110, 54),
    }.items():
        for charge in ['same', 'opposite', 'all']:
            bins = [[] for _ in range(count)]
            for number, r in enumerate(records, 1):
                m = Decimal(r['M'])
                if low <= m <= high and (charge == 'all' or (charge == 'same') == (r['Q1'] == r['Q2'])):
                    bins[min(count - 1, int((m - low) * count / (high - low)))].append(number)
            assert bins == actual[f'{name},{charge}']


def test_every_boosted_four_vector_against_parallel_perpendicular_decomposition(records):
    raw = javascript("""
const values = new Float64Array(events.length * 3 * 10);
let index = 0;
for (const e of events) {
  for (const f of [0,.5,1]) {
    const result = frameFor(e.muons, f);
    for (const m of result.muons) {
      for (const value of [m.energy,...m.p]) values[index++] = value;
    }
    values[index++] = result.beta;
    values[index++] = result.pair.mass;
  }
}
process.stdout.write(Buffer.from(values.buffer));
""")
    js = np.frombuffer(raw, dtype=np.float64).reshape(10000, 3, 10)
    muons = np.array([[[float(row[k + str(i)]) for k in ('E', 'px', 'py', 'pz')]
                        for i in (1, 2)] for row in records])
    total = muons.sum(axis=1)
    energy, momenta = total[:, 0], total[:, 1:]
    p = np.linalg.norm(momenta, axis=1)
    masses = np.sqrt(energy**2 - p**2)
    direction = momenta / p[:, None]
    parallel = np.einsum('nik,nk->ni', muons[:, :, 1:], direction)
    transverse = muons[:, :, 1:] - parallel[:, :, None] * direction[:, None, :]
    for i, fraction in enumerate((0, .5, 1)):
        beta = np.tanh(fraction * np.arctanh(p / energy))
        gamma = 1 / np.sqrt(1 - beta**2)
        new_energy = gamma[:, None] * (muons[:, :, 0] - beta[:, None] * parallel)
        new_parallel = gamma[:, None] * (parallel - beta[:, None] * muons[:, :, 0])
        new_momenta = transverse + new_parallel[:, :, None] * direction[:, None, :]
        vectors = js[:, i, :8].reshape(-1, 2, 4)
        np.testing.assert_allclose(vectors[:, :, 0], new_energy, atol=1e-8, rtol=1e-10)
        np.testing.assert_allclose(vectors[:, :, 1:], new_momenta, atol=1e-8, rtol=1e-10)
        np.testing.assert_allclose(js[:, i, 8], beta, atol=1e-12, rtol=1e-12)
        np.testing.assert_allclose(js[:, i, 9], masses, atol=1e-8, rtol=1e-10)
    rest = js[:, 2, :8].reshape(-1, 2, 4)
    np.testing.assert_allclose(rest[:, :, 1:].sum(axis=1), 0, atol=1e-8)
    np.testing.assert_allclose(rest[:, :, 0].sum(axis=1), masses, atol=1e-8)
    delta = abs(masses - np.array([float(row['M']) for row in records]))
    assert np.median(delta) == pytest.approx(.0000523001165, abs=1e-10)
    assert np.argmax(delta) == 318 and delta.max() == pytest.approx(2.29154585, abs=1e-7)
    assert np.sum(delta > .01) == 12
