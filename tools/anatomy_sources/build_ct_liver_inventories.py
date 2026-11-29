"""Typed inventories of the three current CT liver reports; no clinical approval."""

from collections import Counter
from copy import deepcopy
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
EXAMS = ('ct.liver-mass', 'ct.liver-lirads', 'ct.liver-lirads-calculated')
AUTHOR = 'data/radiology/anatomic-additions-20261112.json'
COMPILED = 'data/radiology/descriptor-reporting.json'
FAST = 'data/radiology/report-templates/additions-20261112.json'
OUTPUTS = {exam: 'docs/ct-liver-reporting-requirements/' + exam.replace('.', '-') + '.json' for exam in EXAMS}
KINDS = ('clinical_image', 'schematic', 'model')
SEGMENTS = [
    ('i', '1', 'I'),
    ('ii', '2', 'II'),
    ('iii', '3', 'III'),
    ('iva', '4a', 'IVa'),
    ('ivb', '4b', 'IVb'),
    ('v', '5', 'V'),
    ('vi', '6', 'VI'),
    ('vii', '7', 'VII'),
    ('viii', '8', 'VIII'),
]
CORE = 'https://edge.sitecorecloud.io/americancoldf5f-acrorgf92a-productioncb02-3650/media/ACR/Files/RADS/LI-RADS/LI-RADS-CT-MRI-2018-Core.pdf'
ANATOMY = 'https://edge.sitecorecloud.io/americancoldf5f-acrorgf92a-productioncb02-3650/media/ACR/Files/RADS/LI-RADS/Chapter-3--Liver-anatomy.pdf'
SECTIONS = [
    'liver-background',
    'spleen',
    'hepatic-observation',
    *[f'segment-{x[0]}' for x in SEGMENTS],
    'main-portal-vein',
    'right-portal-vein',
    'left-portal-vein',
    'right-hepatic-vein',
    'middle-hepatic-vein',
    'left-hepatic-vein',
    'ivc',
    'gallbladder-lumen',
    'gallbladder-wall',
    'pericholecystic',
    'common-bile-duct',
    'right-intrahepatic-ducts',
    'left-intrahepatic-ducts',
    'nodes-porta-hepatis',
    'nodes-portacaval',
    'nodes-coeliac',
    'nodes-para-aortic',
    'free-fluid',
    'free-gas',
]
VESSELS = (
    'main-portal-vein',
    'right-portal-vein',
    'left-portal-vein',
    'right-hepatic-vein',
    'middle-hepatic-vein',
    'left-hepatic-vein',
    'ivc',
)
NODAL_REGIONS = ('nodes-porta-hepatis', 'nodes-portacaval', 'nodes-coeliac', 'nodes-para-aortic')
EXPECTED_FIELDS = {
    'liver-background': ['fat', 'contour'],
    'spleen': ['enlarged', 'length', 'lesion', 'measure'],
    **{'segment-' + roman: ['burden'] for roman, _, _ in SEGMENTS},
    **{part: ['thrombus', 'narrow', 'collateral'] for part in VESSELS},
    'gallbladder-lumen': ['stones', 'size', 'sludge', 'distended', 'absent'],
    'gallbladder-wall': ['thick', 'measure', 'defect', 'gas'],
    'pericholecystic': ['fluid', 'fat'],
    'common-bile-duct': ['dilated', 'diameter', 'stone', 'stone-size', 'sludge', 'cutoff'],
    'right-intrahepatic-ducts': ['dilated', 'strictures'],
    'left-intrahepatic-ducts': ['dilated', 'strictures'],
    **{part: ['suspicious', 'size'] for part in NODAL_REGIONS},
    'free-fluid': ['fluid'],
    'free-gas': ['gas', 'retro'],
}
EXPECTED_OBSERVATIONS = {
    'ct.liver-mass': ['lesion', 'measure', 'composition', 'margin', 'ap', 'pv', 'delayed', 'growth'],
    'ct.liver-lirads': [
        'lesion',
        'measure',
        'composition',
        'margin',
        'ap',
        'pv',
        'delayed',
        'growth',
        'lirads',
        'eligible',
        'not-at-risk',
        'treated',
    ],
    'ct.liver-lirads-calculated': [
        'lesion',
        'eligibility',
        'quality',
        'table',
        'benign',
        'probably-benign',
        'lr-m',
        'tiv',
        'size',
        'aphe',
        'washout',
        'capsule',
        'growth',
        'ancillary',
    ],
}
MEASUREMENTS = {
    'spleen': {'length', 'measure'},
    'hepatic-observation': {'measure', 'size'},
    'gallbladder-lumen': {'size'},
    'gallbladder-wall': {'measure'},
    'common-bile-duct': {'diameter', 'stone-size'},
}
OBSERVATION_TYPES = {
    'lesion': 'current_finding',
    'measure': 'measurement',
    'size': 'measurement',
    'composition': 'characterisation',
    'margin': 'characterisation',
    'ap': 'phase_dependent_finding',
    'pv': 'phase_dependent_finding',
    'delayed': 'phase_dependent_finding',
    'growth': 'longitudinal_assessment',
    'lirads': 'classification',
    'eligible': 'classification_scope',
    'not-at-risk': 'classification_scope',
    'treated': 'classification_scope',
    'eligibility': 'classification_scope',
    'quality': 'acquisition_quality',
    'table': 'classification_pathway',
    'benign': 'characterisation',
    'probably-benign': 'characterisation',
    'lr-m': 'characterisation',
    'tiv': 'current_finding',
    'aphe': 'phase_dependent_finding',
    'washout': 'phase_dependent_finding',
    'capsule': 'phase_dependent_finding',
    'ancillary': 'classification_adjustment',
}
EVIDENCE = {
    'current_exam_assessment': ['actual_exam_images_and_assessment_limits'],
    'current_finding': ['actual_patient_images_and_localisation'],
    'measurement': ['actual_patient_calibrated_measurement_and_method'],
    'characterisation': ['actual_patient_appearance_and_clinical_context'],
    'phase_dependent_finding': [
        'actual_acquired_phases_timing_and_technical_adequacy',
        'same_observation_correspondence_between_phases',
    ],
    'longitudinal_assessment': [
        'actual_current_and_prior_images',
        'same_observation_identity',
        'current_and_prior_measurements',
        'comparison_dates_and_measurement_comparability',
    ],
    'classification_scope': [
        'actual_patient_risk_population',
        'observation_treatment_and_pathology_context',
        'reviewed_algorithm_applicability',
    ],
    'classification': ['actual_patient_features', 'reviewed_applicability_and_named_version'],
    'classification_pathway': ['actual_patient_features_and_reviewed_diagnostic_pathway'],
    'classification_adjustment': [
        'actual_patient_ancillary_features',
        'reviewed_adjustment_within_named_algorithm',
    ],
    'acquisition_quality': ['actual_multiphase_images_and_technical_adequacy'],
    'acquisition': [
        'actual_exam_coverage_phases_and_reconstructions',
        'actual_contrast_administration_and_timing',
    ],
    'recommendation': ['actual_patient_context_and_reviewed_management_decision'],
}


def read(root, path):
    return json.loads((root / path).read_bytes())


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    ).hexdigest()


def reports(exam, root=ROOT):
    if exam not in EXAMS:
        raise ValueError('Unknown exact CT liver examination')
    authored = read(root, AUTHOR)['investigations'][exam]
    (compiled,) = [
        row
        for form in read(root, COMPILED)['forms'].values()
        for row in form['investigations']
        if row['id'] == exam
    ]
    fast = read(root, FAST)['templates'][exam]
    if [s['id'] for s in authored['sections']] != SECTIONS or [
        s['anatomy_id'] for s in compiled['sections']
    ] != SECTIONS:
        raise ValueError('The 31-section report scope changed')
    for expected, actual in zip(authored['sections'], compiled['sections']):
        fields = (
            EXPECTED_OBSERVATIONS[exam]
            if expected['id'] == 'hepatic-observation'
            else EXPECTED_FIELDS[expected['id']]
        )
        if [f['id'] for f in expected['findings']] != fields:
            raise ValueError('Unreviewed liver field disposition')
        if expected['label'] != actual['label'] or [f['text'] for f in expected['findings']] != [
            f['text'] for f in actual['findings']
        ]:
            raise ValueError('Authored and compiled liver findings differ')
        if expected.get('normal') != (actual.get('normal') or {}).get('text'):
            raise ValueError('Normal statement differs')
        for field, result in zip(expected['findings'], actual['findings']):
            dependencies = [exam + ':' + expected['id'] + ':' + key for key in field.get('requires_any', [])]
            if dependencies != result.get('requires_any', []):
                raise ValueError('Report dependency differs')
    return authored, compiled, fast


def anatomy(exam, authored, fast):
    targets = []
    prefix = exam + '.anatomy.'
    by_section = {s['id']: s for s in authored['sections']}

    def add(key, name, role, section=None, quick=None, side='not_applicable', torso=None, segment=None):
        source = []
        if section:
            source.append(
                {'path': AUTHOR, 'section_id': section, 'section_sha256': digest(by_section[section])}
            )
        if quick:
            for heading in quick:
                (row,) = [r for r in fast['sections'] if r['heading'] == heading]
                source.append({'path': FAST, 'heading': heading, 'section_sha256': digest(row)})
        if not source:
            raise ValueError('An anatomical target lacks current report provenance')
        targets.append(
            dict(
                id=prefix + key,
                name=name,
                tissue_class=role,
                laterality=side,
                requirement_type='anatomical_landmark',
                required_representations=list(KINDS),
                source_section_id=section or 'quick:' + quick[0],
                report_provenance=source,
                torso_source_label=torso,
                medseg_segment=segment,
                clinical_approval=False,
                complete_extent=False,
            )
        )

    add('liver', 'Liver', 'organ', 'liver-background', torso='liver')
    add('right_hepatic_lobe', 'Right hepatic lobe', 'liver_lobe', 'liver-background', side='right')
    add(
        'left_lateral_section',
        'Left lateral hepatic section',
        'functional_liver_section',
        'liver-background',
        side='left',
    )
    add('spleen', 'Spleen', 'organ', 'spleen', torso='spleen')
    for key, number, roman in SEGMENTS:
        add(
            'segment_' + number,
            'Segment ' + roman,
            'functional_liver_region',
            'segment-' + key,
            segment=number,
        )
    for section in [
        'main-portal-vein',
        'right-portal-vein',
        'left-portal-vein',
        'right-hepatic-vein',
        'middle-hepatic-vein',
        'left-hepatic-vein',
    ]:
        side = next((s for s in ('left', 'right') if section.startswith(s + '-')), 'not_applicable')
        add(section.replace('-', '_'), by_section[section]['label'], 'named_vein', section, side=side)
    add('ivc', 'Inferior vena cava', 'vein', 'ivc', torso='inferior_vena_cava')
    for key, name, role in [
        ('gallbladder-lumen', 'Gallbladder lumen', 'organ_lumen'),
        ('gallbladder-wall', 'Gallbladder wall', 'organ_wall'),
        ('pericholecystic', 'Pericholecystic tissues', 'periorgan_tissues'),
        ('common-bile-duct', 'Common bile duct', 'duct_body'),
    ]:
        add(key.replace('-', '_'), name, role, key)
    gallstone_text = next(
        f['text'] for f in by_section['gallbladder-lumen']['findings'] if f['id'] == 'stones'
    )
    for name, term in [('neck', 'neck'), ('infundibulum', 'infundibul')]:
        if term in gallstone_text:
            add('gallbladder_' + name, 'Gallbladder ' + name, 'organ_region', 'gallbladder-lumen')
    for location in ('proximal', 'mid', 'distal'):
        add(
            location + '_common_bile_duct',
            location.capitalize() + ' common bile duct',
            'duct_region',
            'common-bile-duct',
        )
    add('porta_hepatis', 'Porta hepatis', 'anatomic_region', 'common-bile-duct')
    add('pancreatic_head', 'Pancreatic head', 'organ_region', 'common-bile-duct')
    add('ampulla', 'Ampulla', 'duct_landmark', 'common-bile-duct')
    for side in ['right', 'left']:
        add(
            side + '_intrahepatic_ducts',
            side.title() + ' intrahepatic ducts',
            'biliary_duct_system',
            side + '-intrahepatic-ducts',
            side=side,
        )
    for section in ['nodes-porta-hepatis', 'nodes-portacaval', 'nodes-coeliac', 'nodes-para-aortic']:
        add(
            section.replace('-', '_'), by_section[section]['label'] + ' nodal region', 'nodal_region', section
        )
    add('peritoneal_cavity', 'Peritoneal cavity', 'potential_space', 'free-fluid')
    add('pelvic_peritoneal_space', 'Pelvic peritoneal space', 'peritoneal_region', 'free-fluid')
    for side in ('right', 'left'):
        add(
            side + '_upper_quadrant',
            side.title() + ' upper quadrant peritoneal space',
            'peritoneal_region',
            'free-fluid',
            side=side,
        )
        add(
            side + '_paracolic_gutter',
            side.title() + ' paracolic gutter',
            'peritoneal_region',
            'free-fluid',
            side=side,
        )
    add('retroperitoneum', 'Retroperitoneum', 'anatomic_compartment', 'free-gas')
    add('gallbladder', 'Gallbladder', 'organ', quick=['Gallbladder and bile ducts'], torso='gallbladder')
    add('pancreas', 'Pancreas', 'organ', quick=['Pancreas'], torso='pancreas')
    add('pancreatic_duct', 'Pancreatic duct', 'duct_body', quick=['Pancreas'])
    for side in ['right', 'left']:
        add(
            side + '_adrenal',
            side.title() + ' adrenal gland',
            'gland',
            quick=['Adrenal glands'],
            side=side,
            torso='adrenal_gland_' + side,
        )
        add(
            side + '_kidney',
            side.title() + ' kidney',
            'organ',
            quick=['Kidneys'],
            side=side,
            torso='kidney_' + side,
        )
        add(
            side + '_renal_collecting_system',
            side.title() + ' renal collecting system',
            'collecting_system',
            quick=['Kidneys'],
            side=side,
        )
        add(
            side + '_pleural_space',
            side.title() + ' pleural space',
            'potential_space',
            quick=['Lung bases and bones'],
            side=side,
        )
        add(
            side + '_lung_base',
            side.title() + ' lung base',
            'lung_region',
            quick=['Lung bases and bones'],
            side=side,
        )
    add(
        'visualised_bones',
        'Visualised bones',
        'coverage_dependent_bone_group',
        quick=['Lung bases and bones'],
    )
    add('mesenteric_nodes', 'Mesenteric nodal regions', 'nodal_region', quick=['Lymph nodes'])
    add('retroperitoneal_nodes', 'Retroperitoneal nodal regions', 'nodal_region', quick=['Lymph nodes'])
    bowel = 'Bowel' if any(x['heading'] == 'Bowel' for x in fast['sections']) else 'Bowel and peritoneum'
    add('visualised_bowel', 'Visualised bowel', 'coverage_dependent_bowel_group', quick=[bowel])
    add('bowel_wall', 'Visualised bowel wall', 'organ_wall', quick=[bowel])
    if any(row['heading'] == 'Portal hypertension' for row in fast['sections']):
        add(
            'umbilical_vein',
            'Umbilical vein as named in the report',
            'venous_landmark',
            quick=['Portal hypertension'],
        )
    if bowel == 'Bowel and peritoneum':
        add('peritoneal_surfaces', 'Peritoneal surfaces', 'serosal_membrane', quick=[bowel])
    if exam == 'ct.liver-mass':
        add('hepatic_artery', 'Hepatic artery', 'artery', quick=['Hepatic vessels'])
    groups = {
        'Background liver': ['liver'],
        'Spleen': ['spleen'],
        'Focal lesions': ['segment_' + x[1] for x in SEGMENTS],
        'Observations': ['segment_' + x[1] for x in SEGMENTS],
        'Observation': ['segment_' + x[1] for x in SEGMENTS],
        'Hepatic vessels': [
            'main_portal_vein',
            'right_portal_vein',
            'left_portal_vein',
            'right_hepatic_vein',
            'middle_hepatic_vein',
            'left_hepatic_vein',
        ],
        'Gallbladder and bile ducts': [
            'gallbladder',
            'gallbladder_lumen',
            'gallbladder_wall',
            'common_bile_duct',
            'right_intrahepatic_ducts',
            'left_intrahepatic_ducts',
        ],
        'Portal hypertension': ['spleen', 'peritoneal_cavity'],
        'Lymph nodes': ['nodes_porta_hepatis', 'retroperitoneal_nodes', 'mesenteric_nodes'],
        'Bowel and peritoneum': ['visualised_bowel', 'peritoneal_surfaces', 'peritoneal_cavity'],
        'Bowel': ['visualised_bowel'],
    }
    for row in fast['sections']:
        for target in targets:
            key = target['id'].removeprefix(prefix)
            if key not in groups.get(row['heading'], []):
                continue
            if any(x.get('heading') == row['heading'] for x in target['report_provenance']):
                continue
            target['report_provenance'].append(
                {
                    'path': FAST,
                    'heading': row['heading'],
                    'section_sha256': digest(row),
                    'relation': 'Anatomical relationship between a named quick-report region and its descriptor members.',
                }
            )
    caudate = next(t for t in targets if t['medseg_segment'] == '1')
    caudate['report_provenance'].append(
        {
            'path': AUTHOR,
            'section_id': 'liver-background',
            'section_sha256': digest(by_section['liver-background']),
            'relation': 'The background contour field explicitly names caudate enlargement.',
        }
    )
    return targets


def kind(section, key):
    if key == 'normal':
        return 'current_exam_assessment'
    if section == 'hepatic-observation':
        return OBSERVATION_TYPES[key]
    if key in MEASUREMENTS.get(section, set()) or (section.startswith('nodes-') and key == 'size'):
        return 'measurement'
    return 'current_finding'


def measurement_axis(section, key):
    if section in NODAL_REGIONS and key == 'size':
        return 'short_axis'
    return {
        ('spleen', 'length'): 'craniocaudal',
        ('spleen', 'measure'): 'three_dimensions',
        ('hepatic-observation', 'measure'): 'three_dimensions',
        ('hepatic-observation', 'size'): 'maximum_diameter',
        ('gallbladder-wall', 'measure'): 'wall_thickness',
        ('common-bile-duct', 'diameter'): 'duct_diameter',
    }.get((section, key), 'not_defined_by_this_field')


def quick_evidence(exam, fast):
    records = []

    def add(key, heading, statement, typ, **extra):
        records.append(
            dict(
                id=exam + '.quick.' + key,
                name=heading,
                requirement_type=typ,
                source_section_id='quick:' + heading,
                report_provenance={
                    'format': 'quick_report',
                    'path': FAST,
                    'field': heading,
                    'value': deepcopy(statement),
                    'value_sha256': digest(statement),
                },
                required_evidence=list(EVIDENCE[typ]),
                required_representations=[],
                clinical_approval=False,
                representation_completion_claim=False,
                **extra,
            )
        )

    add('technique', 'technique', fast['technique'], 'acquisition')
    for row in fast['sections']:
        heading = row['heading']
        slug = heading.lower().replace(' ', '_').replace('-', '_')
        add(slug + '.normal', heading, row['normal'], 'current_exam_assessment', source_field='normal')
        for index, text in enumerate(row['options']):
            typ = 'current_finding'
            if heading == 'LI-RADS category' or text.startswith('LR-['):
                typ = 'classification'
            elif text.startswith('Ancillary features'):
                typ = 'classification_adjustment'
            elif ' mm' in text:
                typ = 'measurement'
            elif text.startswith('Features of '):
                typ = 'characterisation'
            extra = {'source_field': 'option', 'option_index': index}
            if typ == 'measurement':
                extra['measurement'] = {
                    'source_units': [unit for unit in ('mm', 'HU') if unit in text],
                    'axis': 'short_axis' if 'short axis' in text else 'not_defined_by_this_template',
                }
                if 'series [ ] image [ ]' in text:
                    extra['required_locator'] = ['actual_patient_series', 'actual_patient_image']
            conditions = []
            for phrase in (
                'arterial hyperenhancement',
                'nonrim APHE',
                'washout',
                'enhancing capsule',
                'peripheral nodular enhancement',
                'threshold growth',
            ):
                if phrase in text:
                    category = (
                        'longitudinal_assessment'
                        if phrase == 'threshold growth'
                        else 'phase_dependent_finding'
                    )
                    conditions.append(
                        {
                            'selected_feature': phrase,
                            'evidence_type': category,
                            'required_evidence': list(EVIDENCE[category]),
                        }
                    )
            if conditions:
                extra['conditional_evidence'] = conditions
            add(slug + '.option_' + str(index + 1), heading, text, typ, **extra)
    for key, typ in [('impression', 'characterisation'), ('recommendation', 'recommendation')]:
        if key in fast:
            add(key, key, fast[key], typ)
    return records


def build(exam, root=ROOT):
    authored, compiled, fast = reports(exam, root)
    targets = anatomy(exam, authored, fast)
    records = []
    rows = []
    for section, actual in zip(authored['sections'], compiled['sections']):
        fields = (
            [dict(id='normal', label=section['label'] + ' assessment', text=section['normal'])]
            if section.get('normal')
            else []
        ) + section['findings']
        for field in fields:
            key = field['id']
            typ = kind(section['id'], key)
            result = (
                actual['normal']
                if key == 'normal'
                else next(f for f in actual['findings'] if f['id'].rsplit(':', 1)[-1] == key)
            )
            record = dict(
                id=exam + '.evidence.' + section['id'] + '.' + key,
                name=field.get('label', key),
                requirement_type=typ,
                source_section_id=section['id'],
                source_field_id=key,
                report_provenance={
                    'format': 'descriptor',
                    'path': AUTHOR,
                    'section_id': section['id'],
                    'field_id': key,
                    'statement': field['text'],
                    'statement_sha256': digest(field['text']),
                    'compiled_field_id': result['id'],
                    'compiled_field_sha256': digest(result),
                },
                requires_any=list(result.get('requires_any', [])),
                exclusive_group=field.get('exclusive_group'),
                report=field.get('report', True),
                source_slots=[
                    {k: s[k] for k in ['id', 'kind', 'unit', 'source_token', 'options'] if k in s}
                    for s in result.get('slots', [])
                ],
                required_evidence=list(EVIDENCE[typ]),
                required_representations=[],
                clinical_approval=False,
                current_patient_evidence='Assessment requires the actual patient examination.',
                representation_completion_claim=False,
            )
            if typ == 'measurement':
                record['measurement'] = {
                    'axis': measurement_axis(section['id'], key),
                    'source_units': [
                        s['unit']
                        for s in result.get('slots', [])
                        if s.get('kind') == 'number' and s.get('unit')
                    ],
                }
            if typ == 'longitudinal_assessment':
                record['longitudinal_scope'] = (
                    'reviewed_v2018_threshold_growth'
                    if exam == 'ct.liver-lirads-calculated'
                    else 'reported_interval_change'
                )
            records.append(record)
        rows.append(
            dict(
                id=section['id'],
                label=section['label'],
                section_sha256=digest(section),
                anatomical_requirement_ids=[
                    t['id'] for t in targets if t['source_section_id'] == section['id']
                ],
                typed_record_ids=[r['id'] for r in records if r['source_section_id'] == section['id']],
            )
        )
    quick_records = quick_evidence(exam, fast)
    records.extend(quick_records)
    return dict(
        schema_version=1,
        schema='primer.typed-descriptor-requirements/1',
        investigation_id=exam,
        title=authored['title'],
        guide_id=authored['guide_id'],
        clinical_validation_status='unreviewed',
        clinical_approval=False,
        representation_completion_claim=False,
        structure_coverage_granted=False,
        source_report={
            'author_path': AUTHOR,
            'author_investigation_sha256': digest(authored),
            'compiled_path': COMPILED,
            'compiled_investigation_sha256': digest(compiled),
            'fast_report_path': FAST,
            'fast_report_sha256': digest(fast),
            'source_section_ids': list(SECTIONS),
            'source_section_count': 31,
            'quick_section_headings': [s['heading'] for s in fast['sections']],
        },
        sources=[
            {
                'id': 'current-liver-authoring',
                'kind': 'current_authored_report',
                'path': AUTHOR,
                'clinical_approval': False,
            },
            {
                'id': 'acr-lirads-2018',
                'title': 'ACR LI-RADS CT/MRI v2018 Core',
                'url': CORE,
                'checked_on': '2026-11-29',
                'scope': 'Applicability, acquired phases, observation features, comparison and reporting.',
            },
            {
                'id': 'acr-liver-anatomy',
                'title': 'ACR LI-RADS manual: liver anatomy',
                'url': ANATOMY,
                'checked_on': '2026-11-29',
                'scope': 'Anatomical terminology for the named hepatic regions.',
            },
        ],
        conventions={
            'anatomy': 'Targets trace to the anatomy named in either report format. Primer tracks clinical images, schematics and models for each target.',
            'patient_evidence': 'Assessments, findings, acquisition, measurements, comparisons, eligibility and recommendations require patient evidence. The count describes form statements, some of which document overlapping findings.',
            'segments': 'IVa and IVb have independent CT labels. The separate MRI depicts the combined segment IV.',
            'branches': 'The HVA source groups each venous system into one label. Individual named veins still require delineation.',
            'paired_anatomy': 'The quick format names paired adrenal glands, kidneys and lung bases. Each side has its own anatomical requirement.',
            'coverage': 'The visualised bowel, bones and lung bases depend on acquisition coverage. These subregions require their own evidence.',
        },
        sections=rows,
        quick_report_sections=[
            dict(
                heading=s['heading'],
                section_sha256=digest(s),
                anatomical_requirement_ids=[
                    t['id']
                    for t in targets
                    if any(p.get('heading') == s['heading'] for p in t['report_provenance'])
                ],
            )
            for s in fast['sections']
        ],
        anatomical_requirements=targets,
        evidence_requirements=records,
        report_guidance_gaps=[
            {
                'source_field': 'hepatic-observation:growth',
                'gap': 'Interval and threshold-growth judgements require comparable prior and current images, dates and observation measurements.',
            },
            {
                'source_field': 'quick:technique',
                'gap': 'The acquired images and examination record must establish phases, timing, calibration and technical adequacy.',
            },
        ],
        source_contexts=contexts({'investigation_id': exam, 'anatomical_requirements': targets}, root),
        published_clinical_images=published_gallbladder_links(
            {'investigation_id': exam, 'anatomical_requirements': targets}, root
        ),
        counts={
            'anatomical_requirements': len(targets),
            'representation_obligations': len(targets) * 3,
            'typed_evidence_records': len(records),
            'descriptor_evidence_records': sum(
                r['report_provenance']['format'] == 'descriptor' for r in records
            ),
            'quick_evidence_records': sum(
                r['report_provenance']['format'] == 'quick_report' for r in records
            ),
            'evidence_records_by_type': dict(sorted(Counter(r['requirement_type'] for r in records).items())),
        },
    )


def validate(data, root=ROOT):
    if data != build(data['investigation_id'], root):
        raise ValueError('Liver inventory differs from exact report scope and reviewed dispositions')
    return data


def study_link(href, parameter, exam):
    """Set the report return selector without changing the anatomical object or view."""
    url = urlsplit(href)
    query = parse_qs(url.query, strict_parsing=True)
    query[parameter] = [exam]
    return url._replace(query=urlencode(query, doseq=True)).geturl()


def references(inventory, root=ROOT):
    """Map independently verified CAP source selectors to matching named liver targets."""
    from tools.anatomy_sources import build_cap_inventory as cap

    validate(inventory, root)
    exam = inventory['investigation_id']
    targets = inventory['anatomical_requirements']
    organs = {t['torso_source_label']: t for t in targets if t['torso_source_label']}
    segments = {t['medseg_segment']: t for t in targets if t['medseg_segment']}
    links = []
    for source in cap.references(cap.validate(cap.read(root, cap.OUTPUT), root), root):
        source_id = source['source_id']
        if source_id == 'ct-torso-s0028':
            target = organs.get(source['source_label'])
        elif source_id == 'medseg-liver-001':
            target = segments[source['segment']]
        elif source_id == 'liver-regions-mri':
            # Whole segment IV has no IVa/IVb boundary.
            target = segments.get(source['source_label'].removeprefix('liver_segment_'))
        else:
            continue
        if target is None:
            continue
        if target['laterality'] != source['side'] or target['tissue_class'] != source['anatomy_role']:
            raise ValueError('Named source target differs in laterality or tissue class')
        data = dict(
            source,
            investigation_id=exam,
            requirement_id=target['id'],
            href=study_link(source['href'], 'exam' if source_id == 'medseg-liver-001' else 'from', exam),
        )
        if source_id == 'medseg-liver-001':
            data['source_segment'] = source['segment']
            data['target_relation'] = 'same_named_region'
        links.append(data)
    # One explicitly named reviewed duct part is selectable in the atlas. It is
    # an exterior source model, never evidence of lumen calibre or current disease.
    target = next(t for t in targets if t['id'].endswith('.anatomy.common_bile_duct'))
    directory = root / 'web/anatomy/bp3d-biliary-4.3'
    (surface,) = [
        r
        for r in read(directory, 'surfaces.json')
        if r.get('sourcePart', {}).get('structure') == 'common bile duct'
    ]
    original = surface['sourcePart']
    payload = (directory / surface['file']).read_bytes()
    delivery = read(directory, 'delivery.json')['files'][surface['file']]
    if (
        hashlib.sha256(payload).hexdigest() != delivery['sha256']
        or hashlib.sha256(gzip.decompress(payload)).hexdigest() != surface['sha256']
        or original['side'] != 'below'
    ):
        raise ValueError('Reviewed common bile duct source part changed')
    links.append(
        dict(
            investigation_id=exam,
            requirement_id=target['id'],
            representation='model',
            status='partial',
            source_id='bp3d-biliary-4.3',
            source_modality='anatomical_atlas',
            source_name=surface['name'],
            source_object=surface['label'],
            original_source_label=original['sourceLabel'],
            source_part='below_cystic_duct',
            side=target['laterality'],
            anatomy_role=target['tissue_class'],
            payload_sha256=delivery['sha256'],
            surface_decoded_sha256=surface['sha256'],
            triangles=surface['triangles'],
            scope='The source partition depicts the external common bile duct below the cystic duct. Radiologist review of its anatomical extent remains pending.',
            complete_extent=False,
            clinical_approval=False,
            current_patient_registration=False,
            href='/app/anatomy/bp3d-biliary-4.3/index.html?'
            + urlencode({'from': exam, 'group': 'common-bile'})
            + '#surface',
        )
    )
    return links + inventory['published_clinical_images']


# Each entry names one visible anatomical target, source view and verified display rectangle.
# The two CT views in Morgan figure 6 belong to the same case. Only the middle view shows
# the two straight arrows that point to stranding in the pericholecystic fat.
PUBLISHED_CT_PANELS = (
    (
        'PMC12181115',
        4,
        'b',
        'gallbladder_wall',
        'gallbladder-wall',
        (869, 0, 568, 554),
        '056c5f5df7de17fa1bb9de33869c7dd9caa858578149718c52f380374b210820',
        'The CT arrowheads mark focal irregularity and discontinuity of the gallbladder wall in the published gangrenous case.',
    ),
    (
        'PMC12181115',
        6,
        'middle',
        'pericholecystic',
        'pericholecystic',
        (561, 0, 634, 617),
        '8c76876dee5feaed35b6e5849eb363201380e916bd01fa5b909236e35ede8fac',
        'Two yellow arrows on the middle CT view mark stranding in the fat around the gallbladder in the published perforation case.',
    ),
    (
        'PMC5359147',
        3,
        'b',
        'pericholecystic',
        'pericholecystic',
        (655, 0, 647, 650),
        '4b33e46ebdf62312940ec657fd0e74a438a8127af53138bd4e6ef06d76e00e4d',
        'The CT arrows mark low-density tissue between the gallbladder wall and the adjacent liver in a published case of annular adenocarcinoma.',
    ),
)


def published_gallbladder_links(inventory, root=ROOT):
    """Bind the three reviewed CT display rectangles to their visible pathological interfaces."""
    from PIL import Image

    review_path = 'docs/gallbladder-published-source-review/original-source-review.json'
    review = read(root, review_path)
    manifest_path = 'web/radiology/gallbladder-panels/manifest.json'
    reader = read(root, manifest_path)
    exam = inventory['investigation_id']
    targets = {t['id']: t for t in inventory['anatomical_requirements']}
    result = []
    for article_id, number, panel_id, key, area, bounds, pixel_sha, basis in PUBLISHED_CT_PANELS:
        figure_id = f'{article_id.lower()}-fig{number}'
        (original,) = [
            f for f in review['figures'] if f['pmcid'] == article_id and f['figure_number'] == number
        ]
        (article,) = [a for a in review['articles'] if a['pmcid'] == article_id]
        (figure,) = [f for f in reader['figures'] if f['id'] == figure_id]
        (panel,) = [p for p in figure['panels'] if p['id'] == panel_id]
        credit = reader['articles'][article_id]
        if (
            original['source_panel_roles'][panel_id] != 'CT'
            or panel['modality'] != 'CT'
            or figure['article'] != article_id
            or figure['number'] != number
            or area not in figure['areas']
            or figure['caption'] != original['source_caption']
            or list(bounds) != panel['bounds']
            or pixel_sha != panel['pixel_sha256']
        ):
            raise ValueError('Published figure, panel, modality or CT identification differs: ' + figure_id)
        if (
            article['license'] != 'CC BY 4.0'
            or any(credit[k] != article[k] for k in ['doi', 'copyright', 'authors', 'license', 'license_url'])
            or review['separately_credited_figure_excluded'] == {'pmcid': article_id, 'figure': number}
        ):
            raise ValueError('Source attribution or figure rights differ: ' + figure_id)
        # Resolve only these fixed local publisher image filenames.
        ext = 'jpg' if (article_id, number) == ('PMC12181115', 4) else 'png'
        filename = f'gallbladder-{figure_id}.{ext}'
        asset = root / 'web/reference-media/radiology-open' / filename
        if (
            figure['src'] != '/app/reference-media/radiology-open/' + filename
            or hashlib.sha256(asset.read_bytes()).hexdigest() != original['sha256']
            or figure['sha256'] != original['sha256']
        ):
            raise ValueError('Published source bytes differ: ' + figure_id)
        x, y, w, h = bounds
        with Image.open(asset) as im:
            if (
                im.mode != original['pixel_mode']
                or im.size != (original['width'], original['height'])
                or im.mode != figure['mode']
                or im.size != (figure['width'], figure['height'])
                or x < 0
                or y < 0
                or w <= 0
                or h <= 0
                or x + w > im.width
                or y + h > im.height
                or hashlib.sha256(im.crop((x, y, x + w, y + h)).tobytes()).hexdigest() != pixel_sha
            ):
                raise ValueError('Published CT display pixels differ: ' + figure_id)
        target = targets[exam + '.anatomy.' + key]
        if target['source_section_id'] != area:
            raise ValueError('CT panel refers to another report structure')
        query = urlencode({'from': exam, 'area': area, 'figure': figure_id, 'panel': panel_id})
        result.append(
            dict(
                investigation_id=exam,
                requirement_id=target['id'],
                representation='clinical_image',
                status='partial',
                source_id='published-gallbladder-ct',
                source_modality='CT',
                source_disease_state='pathological',
                source_figure=figure_id,
                source_panel=panel_id,
                source_case=figure_id,
                source_image_path=figure['src'],
                source_sha256=original['sha256'],
                source_pixel_mode=original['pixel_mode'],
                source_caption_sha256=hashlib.sha256(original['source_caption'].encode()).hexdigest(),
                source_panel_bounds=list(bounds),
                source_panel_pixel_sha256=pixel_sha,
                citation={
                    'pmcid': article_id,
                    'doi': article['doi'],
                    'authors': article['authors'],
                    'publisher_page': article['source_article_url'],
                    'copyright': article['copyright'],
                    'license': article['license'],
                    'license_url': article['license_url'],
                },
                anatomy_role=target['tissue_class'],
                side=target['laterality'],
                basis=basis,
                clinical_approval=False,
                current_patient_registration=False,
                complete_extent=False,
                href='/app/radiology/gallbladder-panels/index.html?' + query,
            )
        )
    return result


def contexts(inventory, root=ROOT):
    """Discoverable context remains outside every partial-representation counter."""
    from tools.anatomy_sources import build_cap_inventory as cap

    exam = inventory['investigation_id']
    out = []
    targets = {t['id'].rsplit('.anatomy.', 1)[-1]: t for t in inventory['anatomical_requirements']}
    for old in cap.liver_segment_links(cap.read(root, cap.OUTPUT), root):
        if old['source_label'] != 'liver_segment_4':
            continue
        for segment in ['4a', '4b']:
            out.append(
                dict(
                    requirement_id=targets['segment_' + segment]['id'],
                    source_id='liver-regions-mri',
                    status='context_only',
                    source_label='liver_segment_4',
                    representation=old['representation'],
                    coverage_granted=False,
                    reason='The source MRI contains a single segment IV label. IVa and IVb require separate boundaries.',
                    href=study_link(old['href'], 'from', exam),
                )
            )
    for key in [
        'main_portal_vein',
        'right_portal_vein',
        'left_portal_vein',
        'right_hepatic_vein',
        'middle_hepatic_vein',
        'left_hepatic_vein',
    ]:
        system = 'portal' if 'portal' in key else 'hepatic'
        for anchor in ['image-region', 'surface']:
            out.append(
                dict(
                    requirement_id=targets[key]['id'],
                    source_id='hva-ct-318',
                    status='context_only',
                    coverage_granted=False,
                    reason='The source annotation groups this venous system into one class. This named vein requires an independent boundary.',
                    href='/app/anatomy/hva-ct-318/index.html?'
                    + urlencode({'from': exam, 'system': system})
                    + '#'
                    + anchor,
                )
            )
    # Existing duct-tree navigation is context. No source-defined aggregate intrahepatic boundary is inferred.
    for side in ['right', 'left']:
        out.append(
            dict(
                requirement_id=targets[side + '_intrahepatic_ducts']['id'],
                source_id='bp3d-biliary-4.3',
                status='context_only',
                coverage_granted=False,
                reason='The atlas displays individual named duct objects and tributaries. An assessment of the full intrahepatic duct system or its lumen requires additional evidence.',
                href='/app/anatomy/bp3d-biliary-4.3/index.html?'
                + urlencode({'from': exam, 'group': side + '-tree'})
                + '#surface',
            )
        )
    for row in out:
        row.update(clinical_approval=False, current_patient_registration=False, complete_extent=False)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    for exam in EXAMS:
        data = build(exam)
        links = references(data)
        path = ROOT / OUTPUTS[exam]
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
        elif read(ROOT, OUTPUTS[exam]) != data:
            raise SystemExit('Regenerate ' + str(path))
        print(exam, json.dumps(data['counts']), dict(Counter(x['representation'] for x in links)))


if __name__ == '__main__':
    main()
