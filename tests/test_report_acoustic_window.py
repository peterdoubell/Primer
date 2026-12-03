"""Audit the acquisition-limitation choice and the exact change to the shipped catalogue."""
import gzip
import json
from pathlib import Path

from primer.descriptor_reporting import render_descriptors
from primer.report_templates import library, quick_report
from tools.build_descriptor_reporting import digest

RAD = Path(__file__).resolve().parents[1] / 'data/radiology'
PREVIOUS = 'c39062eea9d8f15679663b221c7c0f5d5f0b64d03114f835528117160c1e825a'
WINDOW = 'limited acoustic window'
COMMON = ['motion', 'metal artefact', 'incomplete coverage', 'low signal']
SONOGRAPHIC = {
    'ra.craniosynostosis', 'ra.ultrasound-neonatal-spine', 'ra.ultrasound-neonatal-brain',
    'ra.cervical-lymph-nodes', 'ra.paediatric-neck-masses', 'ra.ultrasound-thyroid',
    'ra.carotid-obstruction',
}
NONSONOGRAPHIC = {
    'template:head-trauma-report', 'ra.ct-traumatic-haemorrhage', 'ra.mri-lumbar-disc',
    'ra.mri-myelopathy', 'ra.acute-stroke', 'ra.tinnitus', 'ra.mri-trigeminal',
    'ra.swallowing', 'ra.ct-mri-eye', 'ra.mri-sinuses', 'ra.ct-temporal-bone',
    'ra.mri-neck-spaces', 'ra.head-neck-malignancy', 'ra.mri-sella',
    'ra.venous-sinus-thrombosis', 'ra.intracranial-hypotension', 'ra.mri-cns-enhancement',
    'ra.mri-dementia', 'ra.mri-epilepsy', 'ra.intracranial-haemorrhage', 'ra.mri-ms',
    'ra.mri-brain-tumours',
}


def limitation(exam):
    section = next(s for s in exam['sections'] if s['anatomy_id'] == 'examination')
    fields = {f['id'].rsplit(':', 1)[-1]: f for f in section['findings']}
    return section, fields['method'], fields['quality']


def test_catalogue_changes_only_the_22_reviewed_limitation_fields_and_their_hashes():
    expected = json.loads(gzip.decompress((RAD / 'descriptor-history' / (PREVIOUS + '.json.gz')).read_bytes()))
    assert expected.pop('schema_hash') == PREVIOUS == digest(expected)
    ids = set()
    for form in expected['forms'].values():
        for exam in form['investigations']:
            ids.add(exam['id'])
            if exam['id'] not in NONSONOGRAPHIC:
                continue
            _, method, quality = limitation(exam)
            assert 'ultrasound' not in method['text'].lower()
            assert quality['text'] == 'Assessment is limited by [' + ' / '.join([*COMMON, WINDOW]) + '].'
            quality['text'] = 'Assessment is limited by [' + ' / '.join(COMMON) + '].'
            quality['source']['statement_sha256'] = digest(quality['text'])
            slot, = quality['slots']
            assert slot['options'].pop() == {'value': WINDOW, 'label': WINDOW}
            slot['source_token'] = '[' + ' / '.join(COMMON) + ']'
            slot['source_span']['end'] -= len(' / ' + WINDOW)
        form.pop('schema_hash')
        form['schema_hash'] = digest(form)
    assert len(ids) == 346 and NONSONOGRAPHIC | SONOGRAPHIC <= ids
    expected['schema_hash'] = digest(expected)
    acoustic_revision = '508030838e516e3f8d4073adae2c0933ebbb07235f231c36ac10b6ed0de62940'
    packed = gzip.decompress((RAD / 'descriptor-history' / (acoustic_revision + '.json.gz')).read_bytes())
    assert expected['schema_hash'] == acoustic_revision
    assert json.loads(packed) == expected


def test_report_choices_and_rendered_limitations_follow_the_acquisition_offered():
    forms = json.loads((RAD / 'descriptor-reporting.json').read_bytes())['forms']
    present = set()
    for form in forms.values():
        for exam in form['investigations']:
            identifier = exam['id']
            contains = WINDOW in json.dumps(exam).lower()
            if contains:
                present.add(identifier)
            if identifier not in NONSONOGRAPHIC | SONOGRAPHIC:
                continue
            section, method, quality = limitation(exam)
            ultrasound = identifier in SONOGRAPHIC
            assert ('ultrasound' in method['text'].lower()) == ultrasound
            assert contains == ultrasound
            allowed = [*COMMON, WINDOW] if ultrasound else COMMON
            slot, = quality['slots']
            assert [option['value'] for option in slot['options']] == allowed
            state = {'investigation_id': identifier, 'selections': {}}
            assert 'Assessment is limited by' not in render_descriptors(form, state)['text']
            for value in [*COMMON, WINDOW]:
                state['selections'] = {section['id']: {'findings': {quality['id']: {slot['id']: value}}}}
                result = render_descriptors(form, state)
                if value in allowed:
                    assert result['valid'] and 'Assessment is limited by ' + value + '.' in result['text']
                else:
                    assert 'invalid_descriptor_choice' in {issue['code'] for issue in result['issues']}
                    assert not result['valid'] and WINDOW not in result['text']
    assert present == SONOGRAPHIC
    templates = library()
    assert len(templates) == 346
    for identifier, template in templates.items():
        assert WINDOW not in json.dumps(template).lower()
        assert WINDOW not in json.dumps(quick_report(identifier)).lower()
