"""Exact report scopes, distinct patient evidence, and source-specific partial anatomy."""

from collections import Counter
from copy import deepcopy
from urllib.parse import urlsplit, parse_qs

import pytest
from tools.anatomy_sources import build_ct_liver_inventories as liver


@pytest.mark.parametrize(
    'exam,count,records',
    [('ct.liver-mass', 65, 124), ('ct.liver-lirads', 64, 129), ('ct.liver-lirads-calculated', 64, 131)],
)
def test_both_current_report_formats_have_complete_traceability(exam, count, records):
    item = liver.validate(liver.read(liver.ROOT, liver.OUTPUTS[exam]))
    authored, compiled, quick = liver.reports(exam)
    assert item['source_report']['source_section_ids'] == [r['id'] for r in authored['sections']]
    assert len(item['sections']) == 31
    assert [r['heading'] for r in item['quick_report_sections']] == [r['heading'] for r in quick['sections']]
    assert len(item['anatomical_requirements']) == count
    assert len(item['evidence_requirements']) == records
    expected = {
        field['id']
        for section in compiled['sections']
        for field in ([section['normal']] if section.get('normal') else []) + section['findings']
    }
    actual = {
        r['report_provenance']['compiled_field_id']
        for r in item['evidence_requirements']
        if r['report_provenance']['format'] == 'descriptor'
    }
    assert actual == expected
    assert all(not r['required_representations'] for r in item['evidence_requirements'])
    assert all(
        not r['clinical_approval'] and not r['representation_completion_claim']
        for r in item['evidence_requirements']
    )
    keys = {r['id'].rsplit('.anatomy.', 1)[-1] for r in item['anatomical_requirements']}
    assert {
        'pancreas',
        'pancreatic_duct',
        'right_kidney',
        'left_kidney',
        'right_adrenal',
        'left_adrenal',
        'right_lung_base',
        'left_lung_base',
        'visualised_bones',
    } <= keys
    assert {'gallbladder_neck', 'gallbladder_infundibulum'} <= keys
    assert ('hepatic_artery' in keys) == (exam == 'ct.liver-mass')
    assert ('peritoneal_surfaces' in keys) == (exam != 'ct.liver-lirads')
    for quick_row in quick['sections']:
        records_in_row = [
            r
            for r in item['evidence_requirements']
            if r['source_section_id'] == 'quick:' + quick_row['heading']
        ]
        assert [r['report_provenance']['value'] for r in records_in_row] == [
            quick_row['normal'],
            *quick_row['options'],
        ]
    assert {
        'right_pleural_space',
        'left_pleural_space',
        'left_renal_collecting_system',
        'right_renal_collecting_system',
        'pancreatic_head',
        'ampulla',
        'porta_hepatis',
        'right_hepatic_lobe',
        'left_lateral_section',
        'bowel_wall',
        'right_paracolic_gutter',
        'left_paracolic_gutter',
    } <= keys
    assert ('umbilical_vein' in keys) == (exam == 'ct.liver-lirads')
    assert all(
        t['laterality'] == t['source_section_id'].split('-')[0]
        for t in item['anatomical_requirements']
        if t['tissue_class'] == 'named_vein' and t['source_section_id'].startswith(('left-', 'right-'))
    )
    assert not any('diagnosis' in t['requirement_type'] for t in item['anatomical_requirements'])


def test_eligibility_technical_quality_prior_measurements_and_acquisitions_stay_distinct():
    items = {exam: liver.build(exam) for exam in liver.EXAMS}
    fields = {
        exam: {
            r.get('source_field_id'): r
            for r in item['evidence_requirements']
            if r['source_section_id'] == 'hepatic-observation'
        }
        for exam, item in items.items()
    }
    assert not {'eligible', 'eligibility', 'lirads'} & fields['ct.liver-mass'].keys()
    assert fields['ct.liver-lirads']['eligible']['requirement_type'] == 'classification_scope'
    assert fields['ct.liver-lirads']['treated']['exclusive_group'] == 'lirads-applicability'
    assert fields['ct.liver-lirads']['lirads']['requires_any'] == [
        'ct.liver-lirads:hepatic-observation:eligible'
    ]
    calculated = fields['ct.liver-lirads-calculated']
    assert not calculated['eligibility']['report'] and not calculated['quality']['report']
    assert calculated['quality']['requirement_type'] == 'acquisition_quality'
    assert calculated['ancillary']['requirement_type'] == 'classification_adjustment'
    for exam, item in items.items():
        growth = fields[exam]['growth']
        assert {
            'actual_current_and_prior_images',
            'current_and_prior_measurements',
            'comparison_dates_and_measurement_comparability',
        } <= set(growth['required_evidence'])
        assert growth['longitudinal_scope'] == (
            'reviewed_v2018_threshold_growth' if exam.endswith('calculated') else 'reported_interval_change'
        )
        acquisition = next(r for r in item['evidence_requirements'] if r['requirement_type'] == 'acquisition')
        assert acquisition['report_provenance']['value'] == liver.reports(exam)[2]['technique']
        adrenal = next(
            r for r in item['evidence_requirements'] if r['id'].endswith('quick.adrenal_glands.option_1')
        )
        assert adrenal['measurement']['source_units'] == ['mm', 'HU']
        assert not adrenal['required_representations']
        node = next(
            r for r in item['evidence_requirements'] if r['id'].endswith('quick.lymph_nodes.option_1')
        )
        assert node['measurement'] == {'source_units': ['mm'], 'axis': 'short_axis'}
        if exam != 'ct.liver-mass':
            growth_options = [
                cond
                for r in item['evidence_requirements']
                if r['report_provenance']['format'] == 'quick_report'
                for cond in r.get('conditional_evidence', [])
                if cond['selected_feature'] == 'threshold growth'
            ]
            assert (
                len(growth_options) == 1
                and 'current_and_prior_measurements' in growth_options[0]['required_evidence']
            )
    calc = items['ct.liver-lirads-calculated']
    locator = next(r for r in calc['evidence_requirements'] if r['id'].endswith('quick.observation.option_1'))
    assert locator['required_locator'] == ['actual_patient_series', 'actual_patient_image']


@pytest.mark.parametrize('exam', liver.EXAMS)
def test_partial_sources_name_only_displayed_objects_and_never_multiply_coverage(exam):
    item = liver.build(exam)
    links = liver.references(item)
    targets = {r['id']: r for r in item['anatomical_requirements']}
    med = [r for r in links if r['source_id'] == 'medseg-liver-001']
    assert len(med) == 27 and {r['source_segment'] for r in med} == {
        '1',
        '2',
        '3',
        '4a',
        '4b',
        '5',
        '6',
        '7',
        '8',
    }
    assert Counter(r['representation'] for r in med) == {kind: 9 for kind in liver.KINDS}
    for r in links:
        target = targets[r['requirement_id']]
        assert r['side'] == target['laterality'] and r['anatomy_role'] == target['tissue_class']
        assert r['status'] == 'partial' and not any(
            r[k] for k in ['complete_extent', 'clinical_approval', 'current_patient_registration']
        )
        if r['source_id'] == 'medseg-liver-001':
            query = parse_qs(urlsplit(r['href']).query)
            assert query['exam'] == [exam] and query['segment'] == [target['medseg_segment']]
            assert query['display'] == [
                {'clinical_image': 'raw', 'schematic': 'map', 'model': 'outline'}[r['representation']]
            ]
    assert Counter(r['representation'] for r in links) == {'clinical_image': 21, 'schematic': 25, 'model': 26}
    # Two different source studies of a region remain one partial obligation.
    unique = {(r['requirement_id'], r['representation']) for r in links}
    assert Counter(kind for _, kind in unique) == {'clinical_image': 20, 'schematic': 18, 'model': 19}
    branches = {t['id'] for t in targets.values() if t['tissue_class'] == 'named_vein'}
    assert len(branches) == 6 and not branches & {r['requirement_id'] for r in links}
    iv = {targets[k]['id'] for k in targets if k.endswith(('segment_4a', 'segment_4b'))}
    assert not [r for r in links if r['source_id'] == 'liver-regions-mri' and r['requirement_id'] in iv]
    contexts = item['source_contexts']
    assert len([r for r in contexts if r['requirement_id'] in iv]) == 4
    assert all(r['status'] == 'context_only' and not r['coverage_granted'] for r in contexts)
    assert not [
        r
        for r in links
        if r['requirement_id'].endswith(('gallbladder_lumen', 'right_lung_base', 'left_lung_base'))
    ]


@pytest.mark.parametrize(
    'property,value',
    [('laterality', 'left'), ('tissue_class', 'named_venous_branch'), ('medseg_segment', '4b')],
)
def test_a_stronger_or_different_target_cannot_gain_source_credit(property, value):
    item = deepcopy(liver.build('ct.liver-mass'))
    target = next(r for r in item['anatomical_requirements'] if r['medseg_segment'] == '4a')
    target[property] = value
    with pytest.raises(ValueError, match='inventory differs'):
        liver.references(item)


@pytest.mark.parametrize('exam', liver.EXAMS)
def test_only_three_reviewed_disease_state_CT_panels_gain_partial_image_credit(exam):
    item = liver.build(exam)
    links = liver.published_gallbladder_links(item)
    assert (
        links
        == item['published_clinical_images']
        == liver.read(liver.ROOT, liver.OUTPUTS[exam])['published_clinical_images']
    )
    expected = {
        ('pmc12181115-fig4', 'b'): 'gallbladder_wall',
        ('pmc12181115-fig6', 'middle'): 'pericholecystic',
        ('pmc5359147-fig3', 'b'): 'pericholecystic',
    }
    assert {
        (r['source_figure'], r['source_panel']): r['requirement_id'].split('.anatomy.')[1] for r in links
    } == expected
    assert {r['representation'] for r in links} == {'clinical_image'}
    for r in links:
        params = parse_qs(urlsplit(r['href']).query)
        assert params == {
            'from': [exam],
            'area': [r['requirement_id'].split('.anatomy.')[1].replace('_', '-')],
            'figure': [r['source_figure']],
            'panel': [r['source_panel']],
        }
        assert r['citation']['license'] == 'CC BY 4.0' and r['citation']['authors'] and r['citation']['doi']
        assert r['source_disease_state'] == 'pathological' and r['source_modality'] == 'CT'
        assert r['status'] == 'partial' and not any(
            r[k] for k in ['clinical_approval', 'current_patient_registration', 'complete_extent']
        )
    independent_targets = {r['requirement_id'] for r in links}
    assert len(independent_targets) == 2


@pytest.mark.parametrize('change', ['mixed_modality', 'crop', 'caption', 'attribution'])
def test_different_source_panel_or_attribution_cannot_receive_ct_image_credit(tmp_path, change):
    import json
    import shutil

    source_dir = 'web/radiology/gallbladder-panels'
    path = source_dir + '/manifest.json'
    manifest = liver.read(liver.ROOT, path)
    first = next(f for f in manifest['figures'] if f['id'] == 'pmc12181115-fig4')
    panel = next(p for p in first['panels'] if p['id'] == 'b')
    if change == 'mixed_modality':
        panel['modality'] = 'Ultrasound'
    elif change == 'crop':
        panel['bounds'][0] += 1
    elif change == 'caption':
        first['caption'] = 'Different case'
    else:
        manifest['articles'][first['article']]['license'] = 'CC0'
    (tmp_path / source_dir).mkdir(parents=True)
    (tmp_path / path).write_text(json.dumps(manifest))
    review = 'docs/gallbladder-published-source-review/original-source-review.json'
    (tmp_path / review).parent.mkdir(parents=True)
    shutil.copyfile(liver.ROOT / review, tmp_path / review)
    item = liver.read(liver.ROOT, liver.OUTPUTS['ct.liver-mass'])
    with pytest.raises(ValueError, match='Published figure|Source attribution'):
        liver.published_gallbladder_links(item, tmp_path)
