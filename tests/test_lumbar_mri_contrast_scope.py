import gzip
import json
from pathlib import Path

import pytest
from primer.descriptor_reporting import render_descriptors
from tools.authoring.lumbar_mri_contrast import DIAGNOSTIC, LIMITED, NO_CONTRAST

RAD = Path(__file__).resolve().parents[1] / 'data/radiology'
PREVIOUS = '7a22ad82beb94d8a742e4e3a6122328dc7ffa67e05ae730ad5587a84daa9ae1c'
GUIDE = 'rad.4.spine-imaging'
EXAMS = ('mri.spine-lumbar-contrast', 'ra.mri-lumbar-disc')


@pytest.fixture(scope='module')
def form():
    return json.loads(gzip.decompress((RAD / 'descriptor-reporting.json.gz').read_bytes()))['forms'][GUIDE]


@pytest.mark.parametrize('exam', EXAMS)
@pytest.mark.parametrize('acquisition', [None, NO_CONTRAST, LIMITED, DIAGNOSTIC])
def test_each_enhancement_control_requires_diagnostic_postcontrast_images(form, exam, acquisition):
    inv = next(e for e in form['investigations'] if e['id'] == exam)
    panel = next(row for row in inv['sections'] if row['anatomy_id'] == 'enhancement')
    selection = ({'anatomy-examination': {'findings': {exam + ':examination:method': {'slot-1': acquisition}}}}
                 if acquisition else {})
    state = {'investigation_id': exam, 'selections': selection,
             'report_fields': {'clinical_history': 'Persistent lumbar pain.'}}
    initial = render_descriptors(form, state)
    assert initial['valid'] and 'Persistent lumbar pain.' in initial['text']
    if exam == EXAMS[0]:
        assert '\nMRI lumbar spine\n' in initial['text'] and 'MRI lumbar spine with contrast' not in initial['text']
    assert 'cauda equina enhancement' not in initial['text']
    assert panel['exclude_from_bulk_normal']
    for choice in ({'normal': True}, {'findings': {exam + ':enhancement:cauda-enhancement': {'slot-1': 'nodular'}}}):
        selection[panel['id']] = choice
        output = render_descriptors(form, state)
        if acquisition == DIAGNOSTIC:
            assert output['valid']
            expected = 'Abnormal lumbar enhancement: none.' if choice.get('normal') else 'nodular cauda equina enhancement'
            assert expected.lower() in output['text'].lower()
        else:
            assert not output['valid'] and output['text'] == ''
            assert 'inactive_descriptor_section' in {i['code'] for i in output['issues']}
    selection.pop(panel['id'])
    assert render_descriptors(form, state)['text'] == initial['text']


def test_previous_root_enhancement_keeps_its_saved_identifier_and_unchanged_exams_match(form):
    old = json.loads(gzip.decompress((RAD / 'descriptor-history' / (PREVIOUS + '.json.gz')).read_bytes()))
    previous = old['forms'][GUIDE]
    original = {e['id']:e for e in previous['investigations']}
    assert {e['id'] for e in form['investigations'] if e != original[e['id']]} == set(EXAMS)
    for exam in EXAMS:
        legacy = {'investigation_id': exam, 'selections': {'anatomy-cauda': {
            'findings': {exam + ':cauda:enhancement': {'slot-1': 'smooth'}}}}}
        assert 'smooth cauda equina enhancement' in render_descriptors(previous, legacy)['text']
        assert not render_descriptors(form, legacy)['valid']


def test_live_builder_does_not_import_gadolinium_from_the_quick_report():
    from fastapi.testclient import TestClient
    from primer.server import app
    with TestClient(app) as client:
        for exam in EXAMS:
            response = client.get('/api/radiology/modules/' + exam)
            response.raise_for_status()
            live = response.json()['radiology_reference']['structured_form']['descriptor_form']
            for acquisition in (None, NO_CONTRAST, LIMITED, DIAGNOSTIC):
                selections = {'anatomy-examination': {'findings': {exam + ':examination:quality': {'slot-1': 'motion'}}}}
                if acquisition:
                    selections['anatomy-examination']['findings'][exam + ':examination:method'] = {'slot-1': acquisition}
                report = render_descriptors(live, {'investigation_id': exam, 'selections': selections})
                assert report['valid'] and 'limited by motion' in report['text']
                assert 'after gadolinium' not in report['text'] and 'fat-sat' not in report['text']
                if acquisition:
                    assert acquisition in report['text']
                else:
                    assert 'postcontrast' not in report['text'] and 'unenhanced' not in report['text']
