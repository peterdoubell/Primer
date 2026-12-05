"""Clinical scope, report wording and continuity for lumbar CT."""
import gzip
import json
from pathlib import Path

import pytest
from primer.descriptor_reporting import render_descriptors, section_scope_active
from primer.report_templates import quick_report

RAD = Path(__file__).resolve().parents[1] / 'data/radiology'
GUIDE = 'rad.4.spine-imaging'
EXAM = 'ct.spine-lumbar'
BEFORE = '508030838e516e3f8d4073adae2c0933ebbb07235f231c36ac10b6ed0de62940'
INDETERMINATE = 'indeterminate on the available images'


@pytest.fixture(scope='module')
def form():
    return json.loads(gzip.decompress((RAD / 'descriptor-reporting.json.gz').read_bytes()))['forms'][GUIDE]


def numbered(value):
    return {'anatomy-numbering': {'findings': {EXAM + ':numbering:convention': {'slot-1': value}}}}


def test_previous_spine_draft_and_the_two_mri_exams_retain_their_original_wording(form):
    previous = json.loads(gzip.decompress((RAD / 'descriptor-history' / (BEFORE + '.json.gz')).read_bytes()))
    old = {e['id']: e for e in previous['forms'][GUIDE]['investigations']}
    exams = {e['id']: e for e in form['investigations']}
    ct_revision = '7a22ad82beb94d8a742e4e3a6122328dc7ffa67e05ae730ad5587a84daa9ae1c'
    revised = json.loads(gzip.decompress((RAD / 'descriptor-history' / (ct_revision + '.json.gz')).read_bytes()))
    revision_exams = {e['id']: e for e in revised['forms'][GUIDE]['investigations']}
    assert {k for k in revision_exams if revision_exams[k] != old[k]} == {EXAM}
    assert exams[EXAM] == revision_exams[EXAM]
    assert all('cauda equina enhancement' in json.dumps(exams[k]).lower()
               for k in ('ra.mri-lumbar-disc', 'mri.spine-lumbar-contrast'))
    cauda = {'anatomy-cauda': {'findings': {EXAM + ':cauda:enhancement': {'slot-1': 'nodular'}}}}
    state = {'investigation_id': EXAM, 'selections': cauda}
    assert 'nodular cauda equina enhancement' in render_descriptors(previous['forms'][GUIDE], state)['text']
    assert not render_descriptors(form, state)['valid']


@pytest.mark.parametrize(('scheme', 'tail'), [
    ('L4–L5', {'L4–L5'}), ('L4–S1', {'L4–S1'}), ('L5–S1', {'L4–L5', 'L5–S1'}),
    ('L6–S1', {'L4–L5', 'L5–L6', 'L6–S1'}), (INDETERMINATE, set()),
])
def test_only_disc_spaces_for_the_reported_convention_are_available(form, scheme, tail):
    ct = next(e for e in form['investigations'] if e['id'] == EXAM)
    selections = numbered(scheme)
    active = [s for s in ct['sections'] if section_scope_active(s, selections)]
    groups = {s['group'] for s in active if s['anatomy_id'].endswith('-disc')}
    assert groups == ({'L1–L2', 'L2–L3', 'L3–L4'} | tail if tail else set())
    assert any(s['anatomy_id'] == 'l6-body' for s in active) == (scheme == 'L6–S1')
    assert any(s['anatomy_id'] == 'l5-body' for s in active) == (scheme not in (INDETERMINATE, 'L4–S1'))
    assert any(s['anatomy_id'] == 'pars-and-posterior-elements' for s in active)
    selections['anatomy-l5-s1-left-foramen'] = {'normal': True}
    result = render_descriptors(form, {'investigation_id': EXAM, 'selections': selections})
    if scheme == 'L5–S1':
        assert result['valid'] and 'no osseous narrowing of the left L5–S1 neural foramen' in result['text']
        assert 'root compression' not in result['text']
    else:
        assert 'inactive_descriptor_section' in {i['code'] for i in result['issues']}


def test_relative_reporting_does_not_require_an_absolute_level_or_assert_root_visibility(form):
    selections = numbered(INDETERMINATE)
    selections['anatomy-relative-level'] = {'findings': {EXAM + ':relative-level:recess':
                                              {'slot-1': 'left', 'slot-2': 'second-lowest'}}}
    selections['anatomy-cauda'] = {'findings': {EXAM + ':cauda:limit': {}}}
    report = render_descriptors(form, {'investigation_id': EXAM, 'selections': selections})
    assert report['valid'] and 'left lateral recess narrowing at the second-lowest mobile disc space' in report['text']
    assert 'Individual intrathecal roots are poorly delineated' in report['text']
    ct = next(e for e in form['investigations'] if e['id'] == EXAM)
    terms = json.dumps(ct).lower()
    for inappropriate in ('root crowding', 'clumped', 'cauda equina enhancement', 'marrow-replacing lesion'):
        assert inappropriate not in terms
    fast = quick_report(EXAM)
    for draft in (fast['normal'], fast['dictation']['text']):
        assert 'No osseous central canal narrowing.' in draft
        assert 'No disc herniation' not in draft


def test_technique_has_one_source_and_conflicting_sacral_and_disc_normals_are_rejected(form):
    ct = next(e for e in form['investigations'] if e['id'] == EXAM)
    with_contrast = next(s for s in ct['report_protocol']['options'] if 'after IV contrast' in s)
    soft = 'Soft-tissue reconstructions.'
    state = {'investigation_id': EXAM, 'selections': {},
             'report_fields': {'protocol_options': [with_contrast, soft]}}
    rendered = render_descriptors(form, state)
    assert rendered['valid'] and soft in rendered['text'] and with_contrast in rendered['text']
    assert 'Unenhanced' not in rendered['text'] and 'bone reconstruction' not in rendered['text']
    state['selections'] = dict(numbered('L5–S1'), **{'anatomy-s1-body': {
        'findings': {EXAM + ':s1-body:fracture': {'slot-1': 'superior endplate'}}},
        'anatomy-sacrum-and-sacroiliac-joints': {'normal': True}})
    assert 'conflicting_anatomic_normal' in {i['code'] for i in render_descriptors(form, state)['issues']}
    state['selections'] = dict(numbered('L5–S1'), **{'anatomy-s1-body': {'normal': True},
        'anatomy-sacrum-and-sacroiliac-joints': {'findings': {
            EXAM + ':sacrum-and-sacroiliac-joints:fracture': {'slot-1': 'right sacral ala'}}}})
    rendered = render_descriptors(form, state)
    assert rendered['valid'] and 'right sacral ala' in rendered['text'] and 'S1 vertebral body has preserved height' in rendered['text']
    state['selections'] = numbered('L5–S1')
    state['selections']['anatomy-relative-level'] = {'findings': {EXAM + ':relative-level:site':
                                                     {'slot-1': 'lowest', 'slot-2': 'disc height loss'}}}
    assert 'inactive_descriptor_section' in {i['code'] for i in render_descriptors(form, state)['issues']}
    state['selections'] = numbered(INDETERMINATE)
    state['selections']['anatomy-relative-vertebral-body'] = {'findings': {
        EXAM + ':relative-vertebral-body:fracture': {'slot-1': 'burst', 'slot-2': 'second'},
        EXAM + ':relative-vertebral-body:retropulsion': {'slot-1': 3}}}
    rendered = render_descriptors(form, state)
    assert rendered['valid'] and 'burst fracture of the second vertebra cranial to the lowest mobile disc' in rendered['text']
    assert '3 mm into the canal' in rendered['text']
