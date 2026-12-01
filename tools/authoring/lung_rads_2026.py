"""Build the review overlay without rewriting the shipped v2022 catalogue.

Run from the repository root: python3 tools/authoring/lung_rads_2026.py
The overlay pins the current form hash; historical schemas are supplied unchanged.
"""
import copy
import gzip
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.build_descriptor_reporting import compile_statement, digest
from primer.lung_rads import EXAM, GUIDE

SOURCE = {'id': 'acr-lung-rads-2026', 'title': 'ACR Lung-RADS v2026 assessment categories and notes (November 2026)',
          'url': 'https://edge.sitecorecloud.io/americancoldf5f-acrorgf92a-productioncb02-3650/media/ACR/Files/RADS/Lung-RADS/Lung-RADS-2026-Assessment-Categories.pdf'}


def review_exam(old):
    exam = copy.deepcopy(old)
    exam.update(title='Low-dose CT lung screening — Lung-RADS v2026', content_revision='2026-12-01',
                clinical_approval=False, lung_rads_version='2026')
    # Retain the anatomic search pattern, but no incidental-nodule assessment controls.
    exam['sections'] = [row for row in exam['sections'] if row['group'] != 'Interpretation' and row['anatomy_id'] not in
                        {'lung-rads-category', 'lung-rads-s', 'screen-context', 'nodule-management'}]
    for row in exam['sections']:
        row['findings'] = [f for f in row['findings'] if not any(word in f['text'].lower()
                           for word in ('fleischner', 'bts ', 'lung-rads', 'pet/ct'))]
    source = {'source_file': 'tools/authoring/lung_rads_2026.py', 'source_kind': 'curated-anatomic-report',
              'investigation_id': EXAM, 'reviewed_at': '2026-12-01', 'reference_ids': [SOURCE['id']],
              'clinical_approval': False}
    def finding(key, label, text, **extra):
        result = compile_statement(text, kind='finding', label=label, source=source)
        result.update(id=EXAM + ':' + key, requires_context=False, **extra)
        return result
    def row(key, label, choices, group='Screening assessment', repeat=False):
        result = dict(id='anatomy-' + key, anatomy_id=key, label=label, group=group,
                      source_sections=[group], report_section_id='compartment-screening-assessment',
                      report_section_label=group.upper(), normal=None, findings=choices,
                      exclude_from_bulk_normal=True)
        if repeat: result.update(repeatable=True, repeat_label='Measurement')
        return result
    # Existing lesion dimensions gain the same two-axis rounding as the dedicated controls.
    lesion = next(row for row in exam['sections'] if row['anatomy_id'] == 'pulmonary-lesion')
    for f in lesion['findings']:
        if f['id'].endswith((':size', ':prior-size')):
            f['measurement_policy'] = 'lung-rads-2026-axes'
        if f['id'].endswith(':solid-size'):
            replacement = finding('pulmonary-lesion:solid-size', 'Solid component axes',
                                  'Solid component measures __ × __ mm.', measurement_policy='lung-rads-2026-axes')
            replacement['requires_any'] = f['requires_any']; f.clear(); f.update(replacement)
    parent = EXAM + ':pulmonary-lesion:present'
    for key, label, text in [
        ('airway-site', 'Airway level', 'Airway nodule location is [subsegmental / segmental or more proximal].'),
        ('airway-change', 'Airway course', 'Airway finding is [baseline or new / stable subsegmental / growing subsegmental / segmental or proximal persisting at 3 months / air-containing secretions without an underlying soft-tissue nodule / multiple tubular abnormalities without an obstructing nodule].'),
        ('juxtapleural', 'Juxtapleural criteria', 'Juxtapleural nodule has [visceral-pleural contact with smooth oval lentiform or triangular solid morphology and no tenting or tethering / pleural tenting or tethering / other morphology].'),
        ('cyst-type', 'Cyst morphology', 'Cyst morphology is [unilocular uniform wall less than 2 mm / thick wall at least 2 mm / multilocular without solid tissue / multilocular with solid tissue / cavity dominated by wall thickening / cyst with associated nodule].'),
        ('cyst-change', 'Cyst course', 'Cyst course is [stable / growing cystic component / newly multilocular / growing multilocular diameter / new or growing ground-glass component / increasing wall thickness or nodularity / new or increasing solid component].'),
    ]:
        lesion['findings'].append(finding('pulmonary-lesion:' + key, label, text, requires_any=[parent]))
    exam['sections'] += [
        row('screen-context', 'Screening examination', [finding('screen-context:assessment', 'Screening intent',
            'Screening intent: [baseline screening LDCT / annual screening LDCT / short-interval screening follow-up].')]),
        row('screen-measurement', 'Nodule / component measurement', [finding('screen-measurement:axes', 'Measured axes',
            '[Nodule / Solid component / Cystic component] measures __ × __ mm.', measurement_policy='lung-rads-2026-axes')], repeat=True),
        row('screen-growth', 'Interval change', [finding('screen-growth:assessment', 'Reviewed interval change',
            'Clinician-reviewed interval change: [no growth / increase of 1 mm within 12 months / increase of at least 2 mm within 12 months / size-threshold crossing without growth criterion / slow growth over multiple screens without 2 mm in any 12 months].')]),
        row('lung-rads-category', 'Reviewed Lung-RADS category', [finding('lung-rads-category:assessment', 'Reviewed Lung-RADS category',
            'Clinician-reviewed Lung-RADS v2026 category is [0 / 1 / 2 / 3 / 4A / 4B / 4X].')]),
        row('lung-rads-zero-reason', 'Category 0 context', [finding('lung-rads-zero-reason:assessment', 'Category 0 reason',
            'Category 0 context: [awaiting prior CT comparison / lungs incompletely evaluable / segmental or lobar consolidation suspected infectious or inflammatory / solid nodule at least 8 mm highly likely infectious or inflammatory with low malignancy likelihood].')]),
        row('lung-rads-s', 'S modifier', [finding('lung-rads-s:assessment', 'Reviewed S modifier',
            'Clinician-reviewed S modifier is [present for significant non-lung-cancer finding / absent].')]),
    ]
    # Offer only the selected category's management choices, without choosing one.
    plans = [
        ('0', ['0'], ['comparison with prior CT then reassignment', 'additional screening CT to complete evaluation', 'LDCT in 1–3 months then reassignment']),
        ('12', ['1', '2'], ['screening CT in 12 months', 'screening CT in 12 months and referral for suspected chronic nodular disease']),
        ('3', ['3'], ['LDCT in 6 months']),
        ('4A', ['4A'], ['LDCT in 3 months', 'referral for clinical evaluation', 'LDCT in 3 months and referral for clinical evaluation']),
        ('4B', ['4B', '4X'], ['further clinical evaluation for airway nodule', 'diagnostic evaluation with PET/CT if solid nodule or component is at least 8 mm and/or tissue sampling and/or referral', 'multidisciplinary discussion'])
    ]
    for suffix, categories, choices in plans:
        key = 'screen-management-' + suffix
        plan = row(key, 'Clinician-selected management (' + '/'.join(categories) + ')', [finding(key + ':assessment', 'Management',
            'Clinician-selected management: [' + ' / '.join(choices) + '].' if len(choices) > 1 else 'Clinician-selected management: ' + choices[0] + '.')])
        plan['requires_scope'] = {'section_id': 'anatomy-lung-rads-category', 'finding_id': EXAM + ':lung-rads-category:assessment', 'slot_id': 'slot-1', 'values': categories}
        exam['sections'].append(plan)
    exam['sources'] = [SOURCE]
    exam['screening_guidance'] = json.loads((ROOT / 'data/radiology/lung-rads/v2026-guidance.json').read_text())
    return exam


def build():
    catalogue = json.loads(gzip.decompress((ROOT / 'data/radiology/descriptor-reporting.json.gz').read_bytes()))
    form = copy.deepcopy(catalogue['forms'][GUIDE])
    old = copy.deepcopy(form)
    templates = {}
    for path in (ROOT / 'data/radiology/report-templates').glob('*.json'):
        templates.update(json.loads(path.read_text())['templates'])
    for historical_exam in old['investigations']:
        acquisition = historical_exam.get('report_protocol')
        template = templates.get(historical_exam['id'], {})
        if acquisition and not acquisition.get('confirmed_only') and 'technique' in template:
            acquisition['standard_text'] = template['technique']['normal']

    form = copy.deepcopy(old)
    exam = next(i for i in form['investigations'] if i['id'] == EXAM)
    form['investigations'][form['investigations'].index(exam)] = review_exam(exam)
    form['sources'].append(SOURCE)
    form['schema_hash'] = digest({k: v for k, v in form.items() if k != 'schema_hash'})
    # Historical schemas are outside the hashed current form. No old text or hash is changed.
    form['historical_versions'] = {old['schema_hash']: old}
    path = ROOT / 'data/radiology/lung-rads/v2026-form.json.gz'
    path.write_bytes(gzip.compress((json.dumps(form, ensure_ascii=False, indent=2) + '\n').encode(), mtime=0))
    return form

if __name__ == '__main__':
    print(build()['schema_hash'])
