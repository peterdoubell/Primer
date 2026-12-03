"""Derive reference double-oblique planes independently from the Figshare NRRDs using SciPy."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources.review_avt_r6_source import read_nrrd
from tools.anatomy_sources.review_aaa_kinematic_source import grid_transform

REVIEW = ROOT / 'docs/graz-cta17-native-source-review'
FIXTURE = ROOT / 'docs/graz-cta17-reader/oblique-source-planes.json'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path, expected):
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError(f'Unrecognised source file: {path.name}')
    hdr, data = read_nrrd(raw)
    linear, origin = grid_transform(hdr)
    affine = np.eye(4)
    affine[:3, :3], affine[:3, 3] = linear, origin
    affine[:2] *= -1
    return data, affine


def verify(ct_path):
    fixture = json.loads(FIXTURE.read_bytes())
    source, affine = load(ct_path, fixture['sourceCTSHA256'])
    labels = np.zeros(source.shape, 'u1')
    for name, fingerprint in zip(('true', 'false'), fixture['sourceMaskSHA256']):
        mask, other = load(REVIEW / (name + 'lumen17.seg.nrrd'), fingerprint)
        assert np.allclose(affine, other, rtol=0, atol=1e-12) and not np.any((labels != 0) & (mask != 0))
        labels += mask
    inverse = np.linalg.inv(affine[:3, :3])
    for case in fixture['cases']:
        start, end = [affine[:3, :3] @ np.asarray(case[k]) + affine[:3, 3] for k in ('a', 'b')]
        direction = (end - start) / np.linalg.norm(end - start)
        ref = [0.0, 1.0, 0.0] if abs(direction[0]) > 0.9 else [1.0, 0.0, 0.0]
        up = np.cross(direction, ref)
        up /= np.linalg.norm(up)
        left = np.cross(up, direction)
        centre = start + (end - start) * (case['at'] / 100)
        for actual, key in ((centre, 'center'), (up, 'up'), (left, 'left'), (direction, 'normal')):
            assert np.allclose(actual, case[key], rtol=0, atol=1e-10)
        n = case['n']
        y, x = np.indices((n, n))
        step = 0.5
        world = centre[:, None, None] + step * (
            (n // 2 - x) * left[:, None, None] + (n // 2 - y) * up[:, None, None]
        )
        index = np.einsum('ij,jhw->ihw', inverse, world - affine[:3, 3, None, None])
        maximum = (np.asarray(source.shape[::-1]) - 1)[:, None, None]
        valid = np.all((index >= -1e-8) & (index <= maximum + 1e-8), axis=0)
        coordinates = np.clip(index, 0, maximum)[::-1]
        ct = map_coordinates(source, coordinates, output=np.float64, order=1, prefilter=False, mode='nearest')
        regions = map_coordinates(labels, coordinates, order=0, prefilter=False, mode='nearest')
        regions[~valid] = 0
        grey = np.where(valid, np.floor(np.clip(255 * (ct + 100) / 650, 0, 255) + 0.5), 0).astype('u1')
        assert sha(valid.astype('u1').tobytes()) == case['validSHA256']
        assert sha(regions.tobytes()) == case['labelSHA256']
        assert sha(grey.tobytes()) == case['greySHA256']
        assert [np.count_nonzero(regions == v) * step**2 for v in (1, 2)] == case['areas']
        for p in case['probes']:
            i, j = p['pixel']
            assert abs(ct[j, i] - p['interpolatedCT']) < 1e-8
        print(case['id'], 'verified', n * n, 'plane samples')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ct', type=Path, help='Original raw CTs/cta17.nrrd')
    verify(parser.parse_args().ct)
