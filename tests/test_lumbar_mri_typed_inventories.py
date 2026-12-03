from copy import deepcopy
from urllib.parse import parse_qs, urlsplit

import pytest

from tools.anatomy_sources import build_lumbar_mri_inventories as lumbar


@pytest.fixture(scope='module', params=[lumbar.CONTRAST, lumbar.POSTOP])
def inventory(request):
    return lumbar.read(lumbar.ROOT, lumbar.OUTPUTS[request.param])


def test_every_record_traces_to_the_exact_author_compiled_quick_or_dictation_field(inventory):
    exam = inventory['investigation_id']
    authored, compiled, quick = lumbar.reports(exam, lumbar.ROOT)
    assert (len(authored['sections']), len(quick['sections'])) == (
        (53, 14) if exam == lumbar.CONTRAST else (52, 6)
    )
    expected = {f['id']: f for s in compiled['sections'] for f in [s['normal'], *s['findings']] if f}
    records = inventory['evidence_requirements']
    assert {
        r['report_provenance']['compiled_field_id']
        for r in records
        if r['report_provenance']['format'] == 'descriptor'
    } == set(expected)
    for record in records:
        src = record['report_provenance']
        if src['format'] == 'descriptor':
            field = expected[src['compiled_field_id']]
            assert field['text'] == src['statement'] and lumbar.digest(field) == src['compiled_field_sha256']
            assert record['requires_any'] == field.get('requires_any', [])
        else:
            value = quick
            for key in src['pointer'].lstrip('/').split('/'):
                value = value[int(key)] if isinstance(value, list) else value[key]
            if 'line_index' in src:
                value = value.splitlines()[src['line_index']]
            assert value == src['statement']
        assert record['requires_current_patient_evidence'] is True
        assert not record['required_representations'] and record['clinical_approval'] is False
        assert record['evidence_types'][0] == record['requirement_type']
        assert set(record['required_evidence']) <= inventory['evidence_criteria'].keys()
    assert inventory['source_report']['fast_report_sha256'] == lumbar.digest(quick)
    assert len({r['id'] for r in records}) == len(records)


def test_actual_partial_sources_cannot_cover_patient_or_named_lumbar_levels(inventory):
    exam = inventory['investigation_id']
    links = lumbar.references(inventory)
    targets = {r['id']: r for r in inventory['anatomical_requirements']}
    assert all(
        r['status'] == 'partial' and not r['clinical_approval'] and not r['current_patient_registration']
        for r in links
    )
    assert all(targets[r['requirement_id']]['level'] is None for r in links)
    if exam == lumbar.POSTOP:
        assert {r['representation'] for r in links} == {'clinical_image', 'schematic', 'model'}
        assert {r['requirement_id'] for r in links} == {exam + '.anatomy.lumbar-canal'}
        for r in links:
            query = parse_qs(urlsplit(r['href']).query)
            assert query['structure'] == ['100'] and query['from'] == [exam]
            assert ('view' in query) == (r['representation'] == 'model')
            assert r['source_name'] == 'Spinal canal'
    else:
        assert {(targets[r['requirement_id']]['laterality'], r['representation']) for r in links} == {
            (side, kind) for side in ('left', 'right') for kind in ('schematic', 'model')
        }
        assert all(r['source_modality'] == 'CT' and r['source_label'] == 'kidney_' + r['side'] for r in links)
    assert all(not r['representation_credit'] for r in inventory['source_contexts'])
    bad = deepcopy(inventory)
    bad['clinical_approval'] = True
    with pytest.raises(ValueError, match='current report'):
        lumbar.references(bad)


def test_study_specific_level_side_role_contrast_measurements_and_uncertainty(inventory):
    records = inventory['evidence_requirements']
    by_field = {(r['source_section_id'], r.get('source_field_id')): r for r in records}
    exam = inventory['investigation_id']
    targets = {r['id'].split('.anatomy.')[1]: r for r in inventory['anatomical_requirements']}
    if exam == lumbar.CONTRAST:
        for level in lumbar.LEVELS[1:]:
            top, bottom = level.upper().split('-')
            for side in ('left', 'right'):
                assert (
                    by_field[(level + '-' + side + '-recess', 'root')]['root_identity']
                    == bottom + ' traversing'
                )
                assert (
                    by_field[(level + '-' + side + '-foramen', 'root')]['root_identity'] == top + ' exiting'
                )
        assert targets['t12-l1-disc']['source_section_id'] == 'quick:T12-L1'
        assert 'T12 exiting' not in targets['t12-l1-right-exiting-root']['name']
        for field in ('normal', 'lesion', 'size', 'pattern'):
            assert by_field['enhancement', field]['requires_contrast_assessment']
        assert by_field['enhancement', 'size']['requires_any'] == [exam + ':enhancement:lesion']
        ap = [r for r in records if r['report_provenance']['format'] == 'dictation' and r.get('measurement')]
        assert [r['level'] for r in ap] == list(lumbar.LEVELS)
        assert all(
            r['measurement']['units'] == 'mm' and 'anteroposterior' in r['measurement']['axes'] for r in ap
        )
    else:
        for level in lumbar.LEVELS:
            for part in ('disc-operative-bed', 'central-canal'):
                assert 'without contrast' in by_field[level + '-' + part, 'material']['indeterminate_option']
                assert by_field[level + '-' + part, 'enhancement']['requires_contrast_assessment']
            for side in ('left', 'right'):
                assert (
                    'Unspecified' in by_field[level + '-' + side + '-neural-foramen', 'root']['root_identity']
                )
                measurement = by_field[level + '-' + side + '-facet', 'cyst']['measurement']
                assert measurement == {'units': 'mm', 'axes': 'facet-associated cyst dimension'}
        assert by_field['hardware', 'configuration']['requirement_type'] == 'implant_configuration'
        assert by_field['operation', 'assessment']['fusion_union_established'] is False
        (scar,) = [
            r
            for r in records
            if r['report_provenance']['statement'] == 'Enhancing epidural fibrosis without mass effect.'
        ]
        assert '/options/' in scar['report_provenance']['pointer'] and scar['requires_contrast_assessment']
        assert by_field['collection', 'contrast']['requires_contrast_assessment']
        assert 'three orthogonal' in by_field['collection', 'size']['measurement']['axes']
        assert not any(
            'hardware' in t['tissue_class'] or 'fusion' in t['tissue_class'] for t in targets.values()
        )
