"""Credit source-labelled channel identity and keep all other acute-aortic obligations intact."""
import hashlib
import json
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from tools.anatomy_sources import graz_aortic_lumen_links as graz
from tools.audit_structure_coverage import live_coverage
from tools.check_msk_fidelity import KINDS, requirements_for

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {'aas.true_lumen.continuity_and_identity', 'aas.false_lumen.continuity_and_identity'}


def obligations():
    data = json.loads((ROOT / 'data/radiology/non-msk-structure-requirements.json').read_bytes())
    exam = next(i for i in data['investigations'] if i['investigation_id'] == graz.EXAM)
    return [{'investigation_id': graz.EXAM, 'structure_id': r['id'], 'structure_name': r['name'], 'kind': kind}
            for r in requirements_for(exam) for kind in KINDS]


def test_missing_or_unreviewed_viewer_cannot_earn_source_links(tmp_path):
    assert graz.references(tmp_path, obligations()) == []
    dest = tmp_path / graz.VIEWER
    dest.mkdir(parents=True)
    with pytest.raises(ValueError, match='incomplete'):
        graz.references(tmp_path, obligations())
    (dest / 'index.html').touch()
    (dest / 'manifest.json').write_text('{"id":"graz-cta17","labels":[]}')
    with pytest.raises(ValueError, match='Review changed Graz'):
        graz.references(tmp_path, obligations())


def test_live_case_only_adds_partial_representations_for_two_channel_identity_leaves():
    live = live_coverage()
    row = next(r for r in live['rows'] if r['investigation_id'] == graz.EXAM)
    links = row['source_links']
    assert row['inventory']['kind'] == 'legacy_structure_inventory'
    assert row['anatomical_representation_complete'] is False and row['clinical_completion_claim'] is False
    expected = 2 if (ROOT / graz.VIEWER).exists() else 0
    for kind in KINDS:
        counts = row['representations'][kind]
        assert counts['required'] == 750 and counts['source_linked'] == counts['partial'] == expected
        # Ledger bindings on leaves (the leaf pass of 2026-12-04) are candidates: partial and unverified, never verified.
        assert counts['explicitly_bound'] == counts['unverified'] == counts['with_partial_candidates']
        assert counts['missing'] == 750 - expected - counts['unverified'] and counts['verified'] == 0
        assert counts['complete_set'] is False
    assert len(links) == expected * 3
    if not expected:
        return
    native_requirements = obligations()
    assert links == graz.references(ROOT, native_requirements)
    redirected = [dict(r, structure_id='aas.false_lumen.each_thrombus_region')
                  if r['structure_id'] == 'aas.false_lumen.continuity_and_identity' else r
                  for r in native_requirements]
    with pytest.raises(ValueError, match='No matching aortic requirement'):
        graz.references(ROOT, redirected)
    assert {(v['requirement_id'], v['representation']) for v in links} == {
        (target, kind) for target in TARGETS for kind in KINDS}
    assert Counter(v['source_label_code'] for v in links) == {1: 3, 2: 3}

    source = json.loads((ROOT / graz.PAIRED).read_bytes())
    for link in links:
        rec = next(r for r in source['records'] if r['source_name'] == link['source_label'])
        tissue = rec['lumen']
        assert link['source_label_code'] == (1 if tissue == 'true' else 2)
        assert link['requirement_id'] == 'aas.' + tissue + '_lumen.continuity_and_identity'
        mask = ROOT / graz.PAIRED.parent / (tissue + 'lumen17.seg.nrrd')
        assert link['mask_sha256'] == hashlib.sha256(mask.read_bytes()).hexdigest()
        assert link['source_voxels'] == {'true': 356048, 'false': 496428}[tissue]
        assert sum(link['mask_component_voxels']) == link['source_voxels']
        assert len(link['mask_component_voxels']) == {'true': 7, 'false': 1}[tissue]
        assert link['ct_sample_sha256'] == source['original_ct_voxel_sha256']
        assert link['source_phase'] == 'arterial' and link['status'] == 'partial'
        assert not any(link[k] for k in ('clinical_approval', 'complete_extent', 'current_patient_registration'))
        url = urlsplit(link['href'])
        kind = link['representation']
        assert url.path == '/app/radiology/aortic-dissection-cta/index.html'
        assert parse_qs(url.query) == {'from': [graz.EXAM], 'structure': [str(rec['source_label_value'])],
                                      'view': [{'clinical_image': 'raw', 'schematic': 'map', 'model': 'model'}[kind]]}
        assert url.fragment == ('model' if kind == 'model' else '')
        if kind == 'model':
            assert (link['vertices'], link['triangles']) == (rec['positions'], rec['triangles'])
            assert link['surface_sha256'] != source['original_delivered_mesh_sha256']
        else:
            assert link['initial_axial_plane_sha256'] and 'surface_sha256' not in link
