"""Source-specific partial bindings for the two annotated channels in the Graz CTA case."""
import hashlib
import json
from pathlib import Path

EXAM = 'ra.ct-acute-aortic-syndrome'
VIEWER = Path('web/radiology/aortic-dissection-cta')
MEDIA = Path('web/reference-media/lesson-sources/graz-cta17')
PAIRED = Path('docs/graz-cta17-native-source-review/paired-lumen-source-review.json')
MANIFEST_SHA256 = '2a8770464c58e696745d1bad7020a3d2660ef34b03761ac584f2eee7acf20753'
PAIRED_SHA256 = '8ee6256acd689d1b641471bbc7ff43716609ba127a3e3f0aeaafb6ab68b2bc1a'
VIEWS = {'clinical_image': 'raw', 'schematic': 'map', 'model': 'model'}
EXTENT = ('Only the author-labelled course in this single arterial-phase type B CTA is shown. '
          'Clearly thrombosed sections were excluded, and the authors labelled some dark regions as presumed '
          'late filling. The masks do not establish flow, complete anatomical continuity, thrombus, flap, '
          'tear locations, branch supply or the full channel boundary. Component counts describe voxel '
          'connectivity in the mask.')


def checked_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('Review changed Graz CTA source: ' + str(path))
    return data


def references(root, requirements):
    """Return links only for a delivered viewer and the two exact identity requirements."""
    base = root / VIEWER
    if not base.exists():
        return []
    if not (base / 'index.html').is_file():
        raise ValueError('Graz CTA source viewer is incomplete')
    manifest = json.loads(checked_bytes(base / 'manifest.json', MANIFEST_SHA256))
    paired = json.loads(checked_bytes(root / PAIRED, PAIRED_SHA256))
    if (manifest['ctSHA256'] != paired['raw_ct_sha256']
            or manifest['ctSampleSHA256'] != paired['original_ct_voxel_sha256']):
        raise ValueError('Graz viewer does not use the reviewed CTA')
    for brick in manifest['bricks']:
        checked_bytes(root / MEDIA / brick['file'], brick['sha256'])
    for plane in manifest['initialSections'].values():
        checked_bytes(root / MEDIA / plane['file'], plane['sha256'])
    known = {(r['structure_id'], r['kind']) for r in requirements
             if r['investigation_id'] == EXAM and r['structure_name'] == 'Continuity and identity'}
    links = []
    for label, source in zip(manifest['labels'], paired['records']):
        code = source['source_label_value']
        tissue = source['lumen']
        target = 'aas.' + tissue + '_lumen.continuity_and_identity'
        if (label['tissue'] != tissue or label['code'] != code or label['voxelCount'] != source['voxel_count']
                or label['sourceMaskSHA256'] != source['source_mask_sha256']
                or label['sourceArraySHA256'] != source['source_voxel_sha256']):
            raise ValueError('Mismatch between the delivered channel and reviewed mask: ' + target)
        mesh = label['mesh']
        plane = manifest['initialSections']['plane-ij-' + str(label['focus'][2]) + '.gz']
        checked_bytes(root / MEDIA / mesh['file'], mesh['sha256'])
        if (mesh['vertices'], mesh['triangles']) != (source['positions'], source['triangles']):
            raise ValueError('Mismatch between the delivered surface and reviewed geometry: ' + target)
        for kind, view in VIEWS.items():
            if (target, kind) not in known:
                raise ValueError('No matching aortic requirement for ' + target + '/' + kind)
            url = ('/app/radiology/aortic-dissection-cta/index.html?from=' + EXAM
                   + '&structure=' + str(code) + '&view=' + view)
            if kind == 'model':
                url += '#model'
            link = dict(investigation_id=EXAM, requirement_id=target, representation=kind, status='partial',
                        source_id=manifest['id'], source_case=paired['source_case'], source_modality='CTA',
                        source_doi=paired['source_doi'], source_article_doi=paired['source_article_doi'],
                        source_label=source['source_name'], source_label_code=code,
                        source_phase=paired['source_reported_contrast_phase'], source_voxels=source['voxel_count'],
                        mask_component_voxels=sorted(source['component_voxel_counts'], reverse=True),
                        focus=label['focus'], mask_sha256=source['source_mask_sha256'],
                        ct_sample_sha256=manifest['ctSampleSHA256'], href=url,
                        complete_extent=False, clinical_approval=False, current_patient_registration=False,
                        limitation=EXTENT)
            if kind == 'model':
                link.update(vertices=mesh['vertices'], triangles=mesh['triangles'],
                            surface_sha256=mesh['sha256'], surface_decoded_sha256=mesh['decodedSHA256'],
                            source_geometry='Separate surface derived from the native binary mask at 0.5.')
            else:
                link.update(initial_axial_plane_sha256=plane['sha256'],
                            source_geometry=('Unmarked source CT at the selected mask location.' if kind == 'clinical_image'
                                             else 'Native section label map in the source CT voxel grid.'))
            links.append(link)
    return links
