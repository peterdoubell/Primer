"""Verify the complete aortic CTA transport, original paired masks and physical interfaces."""

import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / 'web/radiology/aortic-dissection-cta'
MEDIA = ROOT / 'web/reference-media/lesson-sources/graz-cta17'
REVIEW = ROOT / 'docs/graz-cta17-native-source-review'
CASE = json.loads((READER / 'manifest.json').read_bytes())
ORIGINAL = json.loads((REVIEW / 'paired-lumen-source-review.json').read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decoded(row):
    raw = (MEDIA / row['file']).read_bytes()
    assert len(raw) == row['bytes'] and sha(raw) == row['sha256']
    data = gzip.decompress(raw)
    assert sha(data) == row['decodedSHA256']
    return data


def test_every_sample_and_label_matches_the_source_and_all_axial_counts_and_foci():
    assert sha((READER / 'manifest.json').read_bytes()) in (READER / 'lab.js').read_text()
    assert CASE['shape'] == [512, 512, 460] and len(CASE['bricks']) == 512
    rows = {tuple(b['start']): b for b in CASE['bricks']}
    sizes = CASE['shape']
    ct_hash = hashlib.sha256()
    mask_hashes = [hashlib.sha256(), hashlib.sha256()]
    planes = {}
    for key, packed in CASE['initialSections'].items():
        assert packed['file'] == key
        _, view, fixed = key[:-3].split('-')
        w = sizes[1] if view == 'jk' else sizes[0]
        h = sizes[1] if view == 'ij' else sizes[2]
        planes[(view, int(fixed))] = np.frombuffer(decoded(packed), 'u1').reshape(h, w, 4)
    assert len(planes) == 6
    for k in range(0, sizes[2], 64):
        nz = min(64, sizes[2] - k)
        slab = np.empty((nz, sizes[1], sizes[0], 4), 'u1')
        for j in range(0, sizes[1], 64):
            for i in range(0, sizes[0], 64):
                record = rows.pop((i, j, k))
                assert record['size'] == [64, 64, nz]
                slab[:, j : j + 64, i : i + 64] = np.frombuffer(decoded(record), 'u1').reshape(nz, 64, 64, 4)
        assert not slab[:, :, :, 3].any()
        image = np.ascontiguousarray(slab[:, :, :, :2])
        ct_hash.update(image)
        labels = slab[:, :, :, 2]
        assert labels.max() <= 2
        for row, digest in zip(CASE['labels'], mask_hashes):
            code = row['code']
            member = labels == code
            digest.update((member.astype('u1') * code).tobytes())
            counts = member.sum(axis=(1, 2))
            for index, (section, n) in enumerate(zip(row['axial'][k : k + nz], counts)):
                assert section['count'] == n
                if n:
                    x, y = section['focusIJ']
                    assert member[index, y, x]
                else:
                    assert section['focusIJ'] is None
        for (view, fixed), plane in planes.items():
            if view == 'ij' and k <= fixed < k + nz:
                assert np.array_equal(slab[fixed - k, ::-1, :], plane)
            if view == 'ik':
                assert np.array_equal(slab[:, fixed, :], plane[::-1][k : k + nz])
            if view == 'jk':
                assert np.array_equal(slab[:, :, fixed], plane[::-1][k : k + nz])
    assert not rows
    assert ct_hash.hexdigest() == CASE['ctSampleSHA256'] == ORIGINAL['original_ct_voxel_sha256']
    assert CASE['ctSHA256'] == ORIGINAL['raw_ct_sha256']
    for row, source, digest in zip(CASE['labels'], ORIGINAL['records'], mask_hashes):
        assert digest.hexdigest() == source['source_voxel_sha256'] == row['sourceArraySHA256']
        assert row['voxelCount'] == sum(section['count'] for section in row['axial']) == source['voxel_count']


@pytest.mark.parametrize('index', [0, 1])
def test_surface_retains_every_reviewed_source_vertex_and_triangle_in_ras(index):
    row, source = CASE['labels'][index], ORIGINAL['records'][index]
    mesh = row['mesh']
    raw = decoded(mesh)
    offset = mesh['vertices'] * 12
    positions = np.frombuffer(raw[:offset], '<f4').reshape(-1, 3).astype(float)
    triangles = raw[offset:]
    kind = source['lumen']
    ras = gzip.decompress((REVIEW / (kind + '-positions.f64.gz')).read_bytes())
    faces = gzip.decompress((REVIEW / (kind + '-triangles.u32.gz')).read_bytes())
    assert mesh['vertices'] == source['positions'] and mesh['triangles'] == source['triangles']
    assert sha(ras) == source['positions_sha256'] and triangles == faces
    assert len(faces) == 12 * source['triangles'] and sha(faces) == source['triangles_sha256']
    assert np.allclose(
        positions + np.asarray(CASE['affine'])[:3, 3],
        np.frombuffer(ras, '<f8').reshape(-1, 3),
        rtol=0,
        atol=1e-4,
    )
    assert (
        row['code'] == source['source_label_value'] and row['name'].lower() == source['source_name'].lower()
    )
    assert sha((REVIEW / (kind + 'lumen17.seg.nrrd')).read_bytes()) == row['sourceMaskSHA256']


def test_oblique_reslicing_against_independent_original_nrrd_reference():
    import subprocess

    subprocess.run(['node', '--test', 'tests/graz-oblique.test.mjs'], cwd=ROOT, check=True)
