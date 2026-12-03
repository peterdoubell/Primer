"""Source-scoped cervical rootlet labels and their exact runtime representation."""

from pathlib import Path
import gzip
import hashlib
import json
import subprocess

import nibabel as nib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'web/radiology/cervical-rootlets-mri'
MEDIA = ROOT / 'web/reference-media/lesson-sources/cervical-rootlets-002'
DOC = ROOT / 'docs/cervical-rootlets-002'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def test_original_files_both_memberships_and_native_surface_midpoints():
    manifest = load(APP / 'study.json')
    receipt = load(DOC / 'source-comparison.json')
    members = load(DOC / 'source-members.json')
    assert members['license'] == 'CC0' and members['version'] == '1.1.2'
    assert receipt['gridCells'] == 64 * 384 * 384 and receipt['maxGridCornerDifferenceMm'] < 0.00005
    assert sha((APP / 'study.json').read_bytes()) in (APP / 'reader.js').read_text()
    imgs = {}
    for role, source in manifest['source'].items():
        b = (MEDIA / source['file']).read_bytes()
        assert sha(b) == source['sha256'] and sha(gzip.decompress(b)) == source['decodedSHA256']
        assert any(
            m['path'].endswith('/' + source['file']) and m['sha256'] == source['sha256']
            for m in members['members']
        )
        imgs[role] = nib.load(MEDIA / source['file'])
    assert nib.aff2axcodes(imgs['rootlets'].affine) == ('L', 'A', 'S')
    assert nib.aff2axcodes(imgs['mri'].affine) == ('R', 'A', 'S')
    assert np.array_equal(imgs['mri'].affine, imgs['cord'].affine)
    verify = nib.as_closest_canonical(imgs['rootlets'])
    assert np.allclose(verify.affine, imgs['mri'].affine, rtol=0, atol=0.00001)
    data = np.asarray(imgs['mri'].dataobj)
    roots = np.asarray(verify.dataobj)
    cord = np.asarray(imgs['cord'].dataobj)
    assert np.count_nonzero((roots > 0) & (cord > 0)) == manifest['overlapCells'] == 27
    assert [r['name'] for r in manifest['labels']] == [
        'Spinal cord',
        *[f'C{i} rootlets' for i in range(2, 9)],
        'T1 rootlets',
    ]
    for row, proof in zip(manifest['labels'], receipt['labels']):
        code = row['code']
        mask = cord if code == 1 else (roots == code)
        assert (
            row['voxelCount'] == np.count_nonzero(mask)
            and sha(mask.astype('u1').tobytes(order='F')) == proof['nativeMaskSHA256']
        )
        focus = tuple(row['focus'])
        assert mask[focus] and data[focus] == proof['focusStoredMRI']
        assert np.allclose(nib.affines.apply_affine(imgs['mri'].affine, focus), proof['focusRASmm'])
        mesh = row['mesh']
        blob = (MEDIA / mesh['file']).read_bytes()
        raw = gzip.decompress(blob)
        assert sha(blob) == mesh['sha256'] and sha(raw) == mesh['decodedSHA256']
        v = np.frombuffer(raw, dtype='<f4', count=mesh['vertices'] * 3).reshape(-1, 3)
        f = np.frombuffer(raw, dtype='<u4', offset=v.nbytes).reshape(-1, 3)
        assert len(f) == mesh['triangles'] and f.max() < len(v)
        xyz = np.rint(2 * v / manifest['spacingMm']).astype(int)
        mid = xyz[np.sum(xyz % 2, axis=1) == 1]
        assert len(mid) == proof['transitionVertices'] and np.all(
            mask[tuple((mid // 2).T)] != mask[tuple(((mid + 1) // 2).T)]
        )
        assert bool(proof['openGridEdges']) == (code == 1)


def test_lesson_and_clinical_scope_do_not_assign_side_or_distal_plexus_segments():
    reference = '/app/radiology/cervical-rootlets-mri/index.html'
    registry = load(ROOT / 'web/activities/registry.json')
    editor = (ROOT / 'web/radiology-structured.js').read_text()
    eligible = editor.split('const additionalSourceReports = new Set([', 1)[1].split(']);', 1)[0]
    assert "'msk.mri-brachial-plexus'" in eligible and "'neuro.mri-spine-cervical'" in eligible
    assert any(r['href'] == reference for r in registry['rad.4.spine-imaging'])
    result = subprocess.run(
        [
            'node',
            '--input-type=module',
            '-e',
            """
      import {sourcesFor} from './web/radiology/spine-report-sources.mjs';
      const exams=['msk.mri-brachial-plexus','neuro.mri-spine-cervical','msk.mri-spine-lumbar-postoperative'];
      const keys=['right-c5-root','left-t1-root','right-upper-trunk','left-lateral-cord','neural','l5-s1-right-foramen'];
      console.log(JSON.stringify(exams.flatMap(e=>keys.map(k=>[e,k,sourcesFor(e,k)]))));
    """,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    seen = {}
    for exam, key, value in json.loads(result.stdout):
        if value and reference in value['links'][0]['href']:
            seen[exam, key] = value['links'][0]['href']
    assert len(seen) == 3
    assert seen['msk.mri-brachial-plexus', 'right-c5-root'].endswith('level=C5')
    assert seen['msk.mri-brachial-plexus', 'left-t1-root'].endswith('level=T1')
    assert seen['neuro.mri-spine-cervical', 'neural'].endswith('level=cord')
