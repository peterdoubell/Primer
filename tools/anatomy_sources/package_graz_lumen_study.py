"""Publish complete native Graz CTA17 data and its two reviewed 0.5-isosurfaces."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import distance_transform_edt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources.review_avt_r6_source import read_nrrd
from tools.anatomy_sources.review_aaa_kinematic_source import grid_transform

REVIEW = ROOT / 'docs/graz-cta17-native-source-review'
MEDIA = ROOT / 'web/reference-media/lesson-sources/graz-cta17'
MANIFEST = ROOT / 'web/radiology/aortic-dissection-cta/manifest.json'
BLOCK = 64


def sha(data):
    return hashlib.sha256(data).hexdigest()


def original(path, digest):
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError('Source differs: ' + path.name)
    return data


def write_asset(name, data):
    packed = gzip.compress(data, compresslevel=6, mtime=0)
    (MEDIA / name).write_bytes(packed)
    return {'file': name, 'bytes': len(packed), 'sha256': sha(packed), 'decodedSHA256': sha(data)}


def cells(ct, labels):
    values = np.ascontiguousarray(ct, dtype='<i2').ravel()
    result = np.zeros((values.size, 4), dtype='u1')
    result[:, :2] = values.view('u1').reshape(-1, 2)
    result[:, 2] = labels.ravel()
    return result.tobytes()


def package(ct_path):
    review = json.loads((REVIEW / 'paired-lumen-source-review.json').read_bytes())
    header, ct = read_nrrd(original(ct_path, review['raw_ct_sha256']))
    basis, origin = grid_transform(header)
    ras = np.diag([-1.0, -1.0, 1.0])
    axes = ras @ basis
    spacing = np.diag(axes)
    if not np.array_equal(axes, np.diag(spacing)) or min(spacing) <= 0:
        raise ValueError('Expected increasing RAS axes')
    if ct.shape != (460, 512, 512) or sha(ct.tobytes()) != review['original_ct_voxel_sha256']:
        raise ValueError('CTA shape or stored samples differ')
    affine = np.eye(4)
    affine[:3, :3], affine[:3, 3] = axes, ras @ origin
    labels = np.zeros_like(ct, dtype='u1')
    MEDIA.mkdir(parents=True, exist_ok=True)
    entries = []
    for source, color in zip(review['records'], ([244, 163, 73], [70, 188, 220])):
        kind, code = source['lumen'], source['source_label_value']
        name = kind + 'lumen17.seg.nrrd'
        mh, mask = read_nrrd(original(REVIEW / name, source['source_mask_sha256']))
        mb, mo = grid_transform(mh)
        if (
            not np.allclose(mb, basis, rtol=0, atol=1e-12)
            or not np.allclose(mo, origin, rtol=0, atol=1e-12)
            or mask.shape != ct.shape
            or sha(mask.tobytes()) != source['source_voxel_sha256']
            or mh['Segment0_Name'] != source['source_name']
            or mh['Segment0_LabelValue'] != str(code)
        ):
            raise ValueError('Label identity or source grid differs')
        selected = mask == code
        if np.any(labels[selected]) or selected.sum() != source['voxel_count']:
            raise ValueError('Overlapping or incomplete lumen label')
        labels[selected] = code
        lo, hi = np.array(source['bbox_zyx'])
        region = tuple(slice(a, b + 1) for a, b in zip(lo, hi))
        distance = distance_transform_edt(np.pad(selected[region], 1), sampling=spacing[::-1])[
            1:-1, 1:-1, 1:-1
        ]
        focus = (np.array(np.unravel_index(distance.argmax(), distance.shape)) + lo)[::-1]
        p = gzip.decompress((REVIEW / (kind + '-positions.f64.gz')).read_bytes())
        t = gzip.decompress((REVIEW / (kind + '-triangles.u32.gz')).read_bytes())
        if sha(p) != source['positions_sha256'] or sha(t) != source['triangles_sha256']:
            raise ValueError('Reviewed surface differs')
        vertices_ras = np.frombuffer(p, '<f8').reshape(-1, 3)
        local = (vertices_ras - affine[:3, 3]).astype('<f4')
        if not np.allclose(local.astype(float) + affine[:3, 3], vertices_ras, rtol=0, atol=0.0001):
            raise ValueError('Mesh coordinates lost precision')
        mesh = write_asset(f'mesh-{code}.gz', local.tobytes() + t)
        mesh.update(vertices=len(local), triangles=source['triangles'])
        profile = []
        for k, section in enumerate(selected):
            j, i = np.nonzero(section)
            near = None
            if len(i):
                closest = np.argmin((i - i.mean()) ** 2 + (j - j.mean()) ** 2)
                near = [int(i[closest]), int(j[closest])]
            profile.append({'count': len(i), 'focusIJ': near})
        entries.append(
            dict(
                code=code,
                name=kind.title() + ' lumen',
                tissue=kind,
                color=color,
                boundsIndex=[lo[::-1].tolist(), hi[::-1].tolist()],
                focus=focus.tolist(),
                voxelCount=source['voxel_count'],
                sourceMaskSHA256=source['source_mask_sha256'],
                sourceArraySHA256=source['source_voxel_sha256'],
                mesh=mesh,
                axial=profile,
            )
        )
        del mask, selected, distance
    bricks = []
    for k in range(0, ct.shape[0], BLOCK):
        for j in range(0, ct.shape[1], BLOCK):
            for i in range(0, ct.shape[2], BLOCK):
                crop = np.s_[k : k + BLOCK, j : j + BLOCK, i : i + BLOCK]
                region = ct[crop]
                row = write_asset(f'brick-{i}-{j}-{k}.gz', cells(region, labels[crop]))
                row.update(start=[i, j, k], size=list(region.shape[::-1]))
                bricks.append(row)
    # Cold-start planes match the common section reader's positive-horizontal,
    # negative-vertical order. Every other position is reconstructed from bricks.
    initial = {}
    for row in entries:
        i, j, k = row['focus']
        for key, fixed, plane, mask in (
            ('ij', k, ct[k, ::-1, :], labels[k, ::-1, :]),
            ('ik', j, ct[::-1, j, :], labels[::-1, j, :]),
            ('jk', i, ct[::-1, :, i], labels[::-1, :, i]),
        ):
            name = f'plane-{key}-{fixed}.gz'
            if name not in initial:
                initial[name] = write_asset(name, cells(plane, mask))
    result = dict(
        id='graz-cta17',
        encoding='int16-le+two-labels',
        shape=list(ct.shape[::-1]),
        spacingMm=spacing.tolist(),
        affine=affine.tolist(),
        brickSize=BLOCK,
        bricks=bricks,
        labels=entries,
        initialSections=initial,
        ctSHA256=review['raw_ct_sha256'],
        ctSampleSHA256=review['original_ct_voxel_sha256'],
        sourceURL=review['source_record_url'],
        license='CC BY 4.0',
    )
    MANIFEST.write_text(json.dumps(result, indent=1, ensure_ascii=False) + '\n')
    print(
        sha(MANIFEST.read_bytes()),
        len(bricks),
        len(initial),
        sum(x['mesh']['triangles'] for x in entries),
        flush=True,
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ct', type=Path, help='Original raw CTs/cta17.nrrd from Figshare v1')
    package(parser.parse_args().ct)
