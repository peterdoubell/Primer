"""Package or reproduce the original neutral-position ds004507 study and its level-labelled rootlets."""

from argparse import ArgumentParser
import gzip
import hashlib
import json
from pathlib import Path

import nibabel as nib
import numpy as np
from skimage.measure import marching_cubes

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / 'docs/cervical-rootlets-002'
APP = ROOT / 'web/radiology/cervical-rootlets-mri'
MEDIA = ROOT / 'web/reference-media/lesson-sources/cervical-rootlets-002'
PREFIX = 'sub-002_ses-headNormal_T2w'
FILES = {'mri': ('', 4), 'rootlets': ('_label-rootlets_dseg', 512), 'cord': ('_seg-manual', 2)}
COLORS = [
    [199, 207, 214],
    [242, 176, 105],
    [213, 148, 235],
    [130, 211, 233],
    [241, 144, 163],
    [97, 222, 180],
    [229, 217, 123],
    [152, 175, 249],
    [252, 164, 108],
]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def emit(path, value, check):
    if check:
        if path.read_bytes() != value:
            raise ValueError('Released artifact differs: ' + path.name)
    else:
        path.write_bytes(value)


def json_bytes(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode()


def compare_surface(mask, v, f, spacing):
    # Verify every interpolated mask edge, unique indices, cell-centre vertices and acquisition cuts.
    twice = np.rint(v.astype('f8') / spacing * 2).astype('i4')
    assert np.allclose(twice, 2 * v / spacing, rtol=0, atol=2e-4)
    assert len(np.unique(twice, axis=0)) == len(v) and len(np.unique(f)) == len(v)
    assert np.all(f >= 0) and f.max() < len(v) and len(np.unique(np.sort(f, axis=1), axis=0)) == len(f)
    indices = np.asarray(np.nonzero(mask)).T
    low = np.maximum(0, indices.min(0) - 1)
    high = indices.max(0) + 2
    sub = mask[tuple(slice(a, b) for a, b in zip(low, high))].astype('i1')
    candidates = []
    for axis in range(3):
        edge = 2 * (np.transpose(np.nonzero(np.diff(sub, axis=axis))) + low)
        edge[:, axis] += 1
        candidates.append(edge)
    expected = np.concatenate(candidates)
    odd = (twice % 2).sum(1)
    assert np.isin(odd, [1, 3]).all()

    def sorted_points(p):
        return p[np.lexsort((p[:, 2], p[:, 1], p[:, 0]))]

    assert np.array_equal(sorted_points(twice[odd == 1]), sorted_points(expected))
    for at in twice[odd == 3] // 2:
        cell = mask[tuple(slice(i, i + 2) for i in at)]
        assert cell.any() and not cell.all()
    face_points = twice[f]
    assert np.max(face_points.max(1) - face_points.min(1)) <= 2
    p = v[f]
    assert np.all(np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) > 0)
    pairs = np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    edges, counts = np.unique(pairs, axis=0, return_counts=True)
    assert np.isin(counts, [1, 2]).all()
    boundary = twice[edges[counts == 1]]
    if len(boundary):
        assert np.all(
            np.any(
                np.all(boundary == 0, axis=1) | np.all(boundary == 2 * (np.array(mask.shape) - 1), axis=1),
                axis=1,
            )
        )
    return dict(
        transitionVertices=len(expected), mixedCellVertices=int(np.sum(odd == 3)), openGridEdges=len(boundary)
    )


def package(directory, check):
    records = json.loads((DOC / 'source-members.json').read_bytes())
    inputs = {}
    for r in records['members']:
        name = Path(r['path']).name
        path = directory / name
        if sha(path.read_bytes()) != r['sha256']:
            raise ValueError('Changed pinned input: ' + name)
        inputs[name] = path
    roles = {}
    original = {}
    for label, (suffix, dtype) in FILES.items():
        path = inputs[PREFIX + suffix + '.nii.gz']
        raw = gzip.decompress(path.read_bytes())
        im = nib.load(path)
        assert (
            im.dataobj.offset == 352
            and im.header['datatype'] == dtype
            and im.dataobj.slope == 1
            and im.dataobj.inter == 0
        )
        assert im.shape == (64, 384, 384) and im.header.get_xyzt_units()[0] == (
            'unknown' if label == 'cord' else 'mm'
        )
        assert im.header.endianness == '<' and len(raw) == 352 + im.get_data_dtype().itemsize * np.prod(
            im.shape
        )
        roles[label] = dict(
            file=path.name,
            bytes=path.stat().st_size,
            sha256=sha(path.read_bytes()),
            decodedSHA256=sha(raw),
            offset=352,
            datatype=dtype,
            sourceSpatialUnit=im.header.get_xyzt_units()[0],
        )
        original[label] = im
        emit(MEDIA / path.name, path.read_bytes(), check)
    mri = original['mri']
    cord = original['cord']
    roots = original['rootlets']
    assert nib.aff2axcodes(mri.affine) == ('R', 'A', 'S') and nib.aff2axcodes(roots.affine) == ('L', 'A', 'S')
    flip = np.diag([-1, 1, 1, 1])
    flip[0, 3] = mri.shape[0] - 1
    delta = np.max(np.abs(roots.affine @ flip - mri.affine))
    assert delta < 1e-5 and np.allclose(cord.affine, mri.affine, rtol=0, atol=1e-5)
    r = np.asarray(roots.dataobj)[::-1, :, :]
    c = np.asarray(cord.dataobj)
    assert np.array_equal(r, np.asarray(nib.as_closest_canonical(roots).dataobj))
    assert np.array_equal(np.unique(r), [0, *range(2, 10)]) and np.array_equal(np.unique(c), [0, 1])
    spacing = nib.affines.voxel_sizes(mri.affine)
    basis = mri.affine[:3, :3] / spacing
    assert np.allclose(basis.T @ basis, np.eye(3), rtol=0, atol=2e-6)
    samples = np.asarray(mri.dataobj)
    coords = np.asarray(np.nonzero(r)).T
    roi = tuple(slice(max(0, a - 6), b + 7) for a, b in zip(coords.min(0), coords.max(0)))
    series = json.loads(inputs[PREFIX + '.json'].read_bytes())
    metadata = dict(
        id='ds004507-sub-002-neutral',
        shape=list(mri.shape),
        affine=mri.affine.tolist(),
        rootletAffine=roots.affine.tolist(),
        spacingMm=spacing.tolist(),
        source=roles,
        window=np.rint(np.percentile(samples[roi], [1, 99])).astype(int).tolist(),
        labels=[],
        overlapCells=int(np.count_nonzero((r > 0) & (c > 0))),
        series={
            k: series[k]
            for k in (
                'MagneticFieldStrength',
                'RepetitionTime',
                'EchoTime',
                'SliceThickness',
                'SeriesDescription',
            )
        },
    )
    proof = dict(
        gridCells=int(samples.size),
        rootletIndexChange='MRI I = 63 - original rootlet I; J and K unchanged',
        maxAffineCoefficientDifferenceMm=float(delta),
        cordUnits='Unknown in mask header; matched native MRI grid in mm.',
        labels=[],
        clinicalApproval=False,
    )
    # Check world positions at the actual corners, including the oblique acquisition.
    corners = np.asarray(np.meshgrid(*[(0, size - 1) for size in mri.shape])).reshape(3, -1).T
    proof['maxGridCornerDifferenceMm'] = float(
        np.max(
            np.abs(
                nib.affines.apply_affine(roots.affine @ flip, corners)
                - nib.affines.apply_affine(mri.affine, corners)
            )
        )
    )
    assert proof['maxGridCornerDifferenceMm'] < 1e-4
    for code in range(1, 10):
        mask = (c == 1) if code == 1 else (r == code)
        coords = np.asarray(np.nonzero(mask)).T
        lo = coords.min(0)
        hi = coords.max(0)
        focus = coords[np.argmin(((coords - coords.mean(0)) ** 2).sum(1))]
        start = np.maximum(lo - 1, 0)
        end = np.minimum(hi + 2, mask.shape)
        region = mask[tuple(slice(a, b) for a, b in zip(start, end))]
        vertices, faces, _, _ = marching_cubes(region.astype('f4'), 0.5, allow_degenerate=False)
        vertices = ((vertices + start) * spacing).astype('<f4')
        faces = faces.astype('<u4')
        audit = compare_surface(mask, vertices, faces, spacing)
        raw = vertices.tobytes() + faces.tobytes()
        blob = gzip.compress(raw, compresslevel=6, mtime=0)
        name = f'surface-{code}.gz'
        # Source pixels and geometry are pinned. Gzip framing can differ between platforms.
        if check:
            blob = (MEDIA / name).read_bytes()
            assert gzip.decompress(blob) == raw
        else:
            (MEDIA / name).write_bytes(blob)
        row = dict(
            code=code,
            name='Spinal cord' if code == 1 else ('T1' if code == 9 else 'C' + str(code)) + ' rootlets',
            color=COLORS[code - 1],
            focus=focus.tolist(),
            boundsIndex=[lo.tolist(), hi.tolist()],
            voxelCount=len(coords),
            mesh=dict(
                file=name,
                bytes=len(blob),
                sha256=sha(blob),
                decodedSHA256=sha(raw),
                vertices=len(vertices),
                triangles=len(faces),
            ),
        )
        metadata['labels'].append(row)
        proof['labels'].append(
            dict(
                code=code,
                **audit,
                focusStoredMRI=int(samples[tuple(focus)]),
                focusRASmm=nib.affines.apply_affine(mri.affine, focus).tolist(),
                nativeMaskSHA256=sha(mask.astype('u1').tobytes(order='F')),
            )
        )
    emit(APP / 'study.json', json_bytes(metadata), check)
    emit(DOC / 'source-comparison.json', json_bytes(proof), check)
    print(
        'Study SHA-256',
        sha(json_bytes(metadata)),
        '; original MRI, two source masks and nine surfaces checked.',
    )


if __name__ == '__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    package(args.source, not args.write)
