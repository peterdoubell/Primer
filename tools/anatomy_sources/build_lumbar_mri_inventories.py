"""Inventory the exact two lumbar MRI forms, their rapid reports and their dictation text."""

from collections import Counter
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources.build_ct_liver_inventories import COMPILED, KINDS, digest, read

CONTRAST = 'mri.spine-lumbar-contrast'
POSTOP = 'msk.mri-spine-lumbar-postoperative'
FILES = {
    CONTRAST: (
        'data/radiology/anatomic-additions-20261130.json',
        'data/radiology/report-templates/practice-studies-20261130.json',
    ),
    POSTOP: ('data/radiology/anatomic-additions-20261026.json', 'data/radiology/report-templates/spine.json'),
}
OUTPUTS = {exam: 'docs/lumbar-mri-reporting-requirements/' + exam + '.json' for exam in FILES}
LEVELS = ('t12-l1', 'l1-l2', 'l2-l3', 'l3-l4', 'l4-l5', 'l5-s1')
HEADINGS = ('T12-L1', 'L1-2', 'L2-3', 'L3-4', 'L4-5', 'L5-S1')
SIDES = ('right', 'left')
SPIDER = 'web/radiology/lumbar-source-mri/manifest.json'
PROOF = 'docs/spider-lumbar-011/source-comparison.json'
STUDY_URL = '/app/radiology/lumbar-source-mri/index.html?'
ACR = 'https://acsearch.acr.org/docs/69483/Narrative/'

# Every structured field family has a reviewed disposition. A new field fails generation.
FIELDS = {
    'examination': {'method': 'acquisition', 'quality': 'technical_limitation'},
    'numbering': {'convention': 'level_numbering', 'transition': 'level_numbering'},
    'alignment': {'listhesis': 'measurement', 'curve': 'alignment'},
    'conus': {'level': 'neural_localisation', 'signal': 'signal', 'mass': 'morphology'},
    'cauda': {'clumping': 'neural_distribution'},
    'body': {'collapse': 'morphology', 'lesion': 'signal', 'pars': 'morphology'},
    'disc': {
        'degeneration': 'degeneration',
        'bulge': 'disc_morphology',
        'protrusion': 'disc_morphology',
        'extrusion': 'disc_morphology',
        'sequestration': 'disc_morphology',
        'migration': 'measurement',
        'fissure': 'disc_morphology',
        'endplates': 'signal',
    },
    'canal': {'stenosis': 'stenosis', 'cause': 'stenosis_mechanism'},
    'recess': {'stenosis': 'stenosis', 'root': 'neural_compromise'},
    'foramen': {'stenosis': 'stenosis', 'root': 'neural_compromise'},
    'facet': {'arthropathy': 'degeneration', 'effusion': 'fluid', 'cyst': 'morphology'},
    'paraspinal': {'atrophy': 'degeneration', 'collection': 'collection'},
    'enhancement': {'lesion': 'enhancement', 'size': 'measurement', 'pattern': 'enhancement', 'cauda-enhancement': 'enhancement'},
    'operation': {'assessment': 'operative_history_and_site'},
    'hardware': {
        'configuration': 'implant_configuration',
        'artefact': 'technical_limitation',
        'fluid': 'peri_implant_finding',
        'marrow': 'peri_implant_finding',
    },
    'postop_canal_or_bed': {
        'stenosis': 'stenosis',
        'material': 'scar_or_disc_differential',
        'root': 'neural_compromise',
        'enhancement': 'enhancement',
    },
    'postop_facet': {
        'arthropathy': 'degeneration',
        'fluid': 'fluid',
        'cyst': 'measurement',
        'resection': 'operative_change',
    },
    'collection': {
        'present': 'collection',
        'size': 'measurement',
        'effect': 'neural_compromise',
        'contrast': 'enhancement',
    },
    'neural': {'signal': 'signal', 'clumping': 'neural_distribution', 'enhancement': 'enhancement'},
}
# These keys are referenced by records. The words describe requirements, never findings of the teaching case.
EVIDENCE = {
    'acquisition': 'Check performed sequences, planes, coverage, slice thickness, contrast administration and artefact handling against the examination record.',
    'technical_limitation': 'Record the affected level, tissue and degree of motion, metal artefact, low signal or incomplete coverage. Preserve indeterminate assessments.',
    'level_numbering': 'Document the counting reference, lowest well-formed disc and transitional morphology. Record uncertainty if only regional images are available.',
    'neural_localisation': 'Identify the conus tip on the acquired sagittal images using the documented numbering convention.',
    'alignment': 'Review alignment and curvature on the acquired planes. Supine MRI alone cannot establish dynamic instability.',
    'measurement': 'Identify the imaged structure, numbered level, plane, landmarks and calibrated units before recording a value.',
    'signal': 'Compare the relevant patient sequences at the same anatomical location.',
    'morphology': 'Assess shape, margins, extent and location on the acquired images.',
    'disc_morphology': 'Classify the disc contour on sagittal and axial images. Localise side, zone and migration where visible.',
    'degeneration': 'Evaluate the named joint, disc or tissue at its numbered level and side on the acquired scan.',
    'stenosis': 'Grade the specific compartment and side on adequate images. Evaluate the central canal separately from the lateral recess and neural foramen.',
    'stenosis_mechanism': 'Identify the tissue contributing to narrowing at the given level on the acquired images.',
    'neural_compromise': 'Trace the neural structure on the patient scan and distinguish contact, displacement and compression. Record level, zone, laterality and any obscured segment.',
    'neural_distribution': 'Review the actual intrathecal roots in multiple slices. Record distribution, adherence or clumping and diagnostic uncertainty.',
    'enhancement': 'Establish that contrast was administered and usable corresponding precontrast and postcontrast images cover the target. Describe pattern and extent.',
    'infection_assessment': 'Correlate disc, endplate, marrow and epidural findings with timing, treatment history and clinical or microbiological evidence where indicated. Fluid or enhancement alone cannot establish infection.',
    'fusion_assessment': 'Identify the reported procedure. The appearance of an interbody implant or posterolateral instrumentation does not determine osseous union. State when the patient MRI cannot establish fusion.',
    'fluid': 'Localise fluid on fluid-sensitive sequences and document its relation to the named joint and adjacent compartments.',
    'collection': 'Localise a collection, its extent and neural effects. Interpret in light of postoperative timing, contrast when available and clinical information.',
    'peri_implant_finding': 'Relate the fluid or marrow signal to the actual implant and bone; document artefact limiting the interface.',
    'operative_history_and_site': 'Correlate the operative level, side, date and procedure with records and patient imaging. Presence of fusion instrumentation does not establish solid fusion.',
    'implant_configuration': 'Describe the visible implant configuration at the actual operated level. Qualify obscured components and interfaces; MRI alone may leave osseous fusion and hardware integrity indeterminate.',
    'scar_or_disc_differential': 'Assess material at the surgical site on available precontrast and postcontrast series, consider prior imaging and timing, and retain indeterminate scar versus disc when appropriate.',
    'operative_change': 'Verify the extent and side of decompression or resection against the operative history and available images.',
    'adjacent_segment_assessment': 'Establish the operated level and relationship of adjacent segments. Prior or dynamic studies may be needed for interval change or instability.',
    'assessment': 'Verify the entire stated territory on the acquired examination, including coverage, level, laterality and image quality.',
    'impression': 'Synthesize findings supported by the current examination, relevant comparisons and technical limitations.',
}


def reports(exam, root):
    author_path, fast_path = FILES[exam]
    author = read(root, author_path)['investigations'][exam]
    (compiled,) = [
        s for f in read(root, COMPILED)['forms'].values() for s in f['investigations'] if s['id'] == exam
    ]
    fast = read(root, fast_path)['templates'][exam]
    if [s['anatomy_id'] for s in compiled['sections']] != [s['id'] for s in author['sections']]:
        raise ValueError('Authored and compiled lumbar report sections differ')
    return author, compiled, fast


def family(exam, section):
    if section in FIELDS:
        return section
    if section.endswith('-body'):
        return 'body'
    tail = re.sub(r'^(t12-l1|l[1-5]-(l[2-5]|s1))-(right-|left-)?', '', section)
    if tail in ('central-canal', 'disc-operative-bed'):
        return 'postop_canal_or_bed'
    if tail == 'facet' and exam == POSTOP:
        return 'postop_facet'
    return {'lateral-recess': 'recess', 'neural-foramen': 'foramen'}.get(tail, tail)


def location(section):
    level = next((l for l in LEVELS if section.startswith(l + '-')), None)
    side = next((s for s in SIDES if '-' + s + '-' in section), None)
    return {k: v for k, v in [('level', level), ('side', side)] if v}


def anatomical_targets(exam, author, quick):
    author_path, quick_path = FILES[exam]
    sections = {s['id']: s for s in author['sections']}
    headings = {s['heading']: s for s in quick['sections']}
    targets = []

    def add(key, name, role, section=None, heading=None, side='not_applicable', level=None):
        provenance = []
        if section:
            provenance.append(
                dict(path=author_path, section_id=section, section_sha256=digest(sections[section]))
            )
        if heading:
            provenance.append(
                dict(path=quick_path, heading=heading, section_sha256=digest(headings[heading]))
            )
        if not provenance:
            raise ValueError('Missing anatomy provenance for ' + key)
        targets.append(
            dict(
                id=exam + '.anatomy.' + key,
                name=name,
                tissue_class=role,
                laterality=side,
                level=level,
                source_section_id=section or 'quick:' + heading,
                report_provenance=provenance,
                required_representations=list(KINDS),
                requirement_type='anatomical_landmark',
                complete_extent=False,
                clinical_approval=False,
            )
        )

    def pair(key, name, role, section=None, heading=None, level=None):
        for side in SIDES:
            add(side + '-' + key, side.title() + ' ' + name, role, section, heading, side, level)

    contrast = exam == CONTRAST
    for level, heading in zip(LEVELS, HEADINGS):
        upper, lower = level.split('-')
        label = level.upper().replace('-', '–')
        q = heading if contrast else None
        structured = level != LEVELS[0] or not contrast

        def section(suffix):
            return level + '-' + suffix if structured else None

        add(
            level + '-disc',
            label + ' disc',
            'disc',
            section('disc' if contrast else 'disc-operative-bed'),
            q,
            level=level,
        )
        add(
            level + '-canal',
            label + ' central canal',
            'canal',
            section('canal' if contrast else 'central-canal'),
            q,
            level=level,
        )
        if contrast:
            add(
                level + '-annulus',
                label + ' annulus fibrosus',
                'disc_annulus',
                section('disc'),
                q,
                level=level,
            )
            if structured:
                for vertebra, face in [(upper, 'inferior'), (lower, 'superior')]:
                    add(
                        level + '-' + face + '-endplate',
                        vertebra.upper() + ' ' + face + ' endplate',
                        'endplate',
                        section('disc'),
                        level=level,
                    )
                pair(
                    level + '-ligamentum-flavum',
                    label + ' ligamentum flavum',
                    'ligament',
                    section('canal'),
                    level=level,
                )
                pair(
                    level + '-pedicle',
                    label + ' pedicle region contributing to canal calibre',
                    'pedicle_region',
                    section('canal'),
                    level=level,
                )
                add(
                    level + '-epidural-fat', label + ' epidural fat', 'adipose', section('canal'), level=level
                )
        for side in SIDES:
            for key, postop_key, name, role in [
                ('recess', 'lateral-recess', 'lateral recess', 'lateral_recess'),
                ('foramen', 'neural-foramen', 'neural foramen', 'neural_foramen'),
                ('facet', 'facet', 'facet joint', 'facet_joint'),
            ]:
                if not structured and key == 'facet':
                    continue
                sid = section(side + '-' + (key if contrast else postop_key))
                add(
                    level + '-' + side + '-' + key,
                    side.title() + ' ' + label + ' ' + name,
                    role,
                    sid,
                    q if key != 'facet' else None,
                    side,
                    level,
                )
                if contrast and key in ('recess', 'foramen'):
                    # The quick T12-L1 form names a role and side but does not assert root numbering.
                    root_name = (lower if key == 'recess' else upper).upper() + ' ' if structured else ''
                    role_name = 'traversing' if key == 'recess' else 'exiting'
                    add(
                        level + '-' + side + '-' + role_name + '-root',
                        side.title() + ' ' + root_name + role_name + ' nerve root at ' + label,
                        role_name + '_nerve_root',
                        sid,
                        q,
                        side,
                        level,
                    )
    if contrast:
        for bone in ('l1', 'l2', 'l3', 'l4', 'l5', 's1'):
            desc = bone.upper()
            sec = bone + '-body'
            add(bone + '-body', desc + ' vertebral body', 'vertebral_body', sec, 'Vertebrae', level=bone)
            add(bone + '-marrow', desc + ' vertebral body marrow', 'marrow', sec, 'Vertebrae', level=bone)
            pair(bone + '-pars', desc + ' pars interarticularis', 'pars', sec, 'Vertebrae', bone)
        add('conus', 'Conus medullaris', 'neural_tissue', 'conus', 'Conus and cauda equina')
        add('cauda', 'Cauda equina', 'nerve_roots', 'cauda', 'Conus and cauda equina')
        add('lumbosacral-junction', 'Lumbosacral junction', 'junction', 'numbering', 'Alignment')
        add('sacrum', 'Sacrum', 'bone', heading='Sacrum and sacroiliac joints')
        pair('sacroiliac-joint', 'sacroiliac joint', 'joint', heading='Sacrum and sacroiliac joints')
        pair('psoas', 'psoas muscle', 'muscle', 'paraspinal')
        pair('paraspinal-muscles', 'paraspinal muscles', 'muscle', 'paraspinal', 'Paraspinal soft tissues')
        add('posterior-subcutaneous', 'Posterior subcutaneous tissues', 'soft_tissue', 'paraspinal')
        add('epidural-space', 'Epidural space', 'compartment', 'enhancement', 'Enhancement')
        add('leptomeninges', 'Lumbar leptomeninges', 'meninges', 'enhancement', 'Enhancement')
        pair('kidney', 'kidney within the field of view', 'organ', heading='Retroperitoneum')
        add('abdominal-aorta', 'Visualised abdominal aorta', 'artery', heading='Retroperitoneum')
    else:
        add('lumbar-canal', 'Lumbar central canal', 'canal', heading='Canal and foramina')
        add('conus', 'Conus medullaris', 'neural_tissue', 'neural')
        add('cauda', 'Cauda equina', 'nerve_roots', 'neural', 'Arachnoid and nerve roots')
        add('visualised-cord', 'Visualised spinal cord', 'neural_tissue', 'neural')
        add('thecal-sac', 'Thecal sac', 'compartment', 'collection')
        add('epidural-space', 'Epidural space', 'compartment', 'collection', 'Recurrent disc and scar')
        add('paraspinal-tissues', 'Paraspinal tissues', 'soft_tissue', 'collection')
        add('subcutaneous', 'Subcutaneous tissues at the operative site', 'soft_tissue', 'collection')
        add('arachnoid', 'Arachnoid', 'meninges', heading='Arachnoid and nerve roots')
        add('peri-implant-marrow', 'Marrow adjacent to the implant', 'marrow', 'hardware')
    return targets


# Each reviewed normal and option is indexed independently, including multi-claim findings.
QUICK_TYPES = {
    'Alignment': ['alignment', 'alignment', 'alignment', 'level_numbering'],
    'Vertebrae': ['signal morphology', 'signal', 'morphology signal'],
    'Conus and cauda equina': [
        'neural_localisation neural_distribution',
        'neural_localisation',
        'neural_distribution morphology',
    ],
    **{
        h: [
            'disc_morphology stenosis',
            'disc_morphology',
            'stenosis neural_compromise',
            'stenosis neural_compromise',
            'disc_morphology',
        ]
        for h in HEADINGS
    },
    'Enhancement': [
        'enhancement collection',
        'enhancement collection infection_assessment',
        'enhancement measurement',
    ],
    'Facet joints and ligamentum flavum': ['assessment', 'degeneration fluid morphology'],
    'Sacrum and sacroiliac joints': ['assessment', 'morphology'],
    'Paraspinal soft tissues': ['assessment', 'morphology degeneration collection'],
    'Retroperitoneum': ['assessment', 'morphology'],
    'Operated levels': ['operative_history_and_site', 'operative_history_and_site fusion_assessment'],
    'Recurrent disc and scar': [
        'disc_morphology',
        'disc_morphology neural_compromise',
        'enhancement scar_or_disc_differential',
        'scar_or_disc_differential neural_compromise',
    ],
    'Canal and foramina': ['stenosis', 'stenosis'],
    'Adjacent levels': ['adjacent_segment_assessment', 'adjacent_segment_assessment'],
    'Collections and infection': ['collection infection_assessment', 'collection infection_assessment'],
    'Arachnoid and nerve roots': ['neural_distribution', 'neural_distribution'],
}
DICTATION = {
    CONTRAST: [
        ('Alignment', 'alignment'),
        ('Vertebrae', 'morphology signal'),
        ('Conus and cauda equina', 'neural_localisation signal'),
        ('Conus and cauda equina', 'neural_distribution'),
        *((h, 'measurement disc_morphology stenosis') for h in HEADINGS),
        ('Enhancement', 'enhancement'),
        ('Enhancement', 'collection'),
        ('Facet joints and ligamentum flavum', 'assessment'),
        ('Sacrum and sacroiliac joints', 'assessment'),
        ('Paraspinal soft tissues', 'assessment'),
        ('Retroperitoneum', 'assessment'),
    ],
    POSTOP: [
        (h, QUICK_TYPES[h][0])
        for h in (
            'Operated levels',
            'Recurrent disc and scar',
            'Canal and foramina',
            'Adjacent levels',
            'Collections and infection',
            'Arachnoid and nerve roots',
        )
    ],
}


def patient_record(exam, key, types, statement, provenance, **fields):
    roles = types.split()
    if not roles or not set(roles) <= EVIDENCE.keys():
        raise ValueError('Unknown patient evidence type at ' + key)
    result = dict(
        id=exam + '.evidence.' + key,
        requirement_type=roles[0],
        evidence_types=roles,
        required_evidence=roles,
        required_representations=[],
        clinical_approval=False,
        requires_current_patient_evidence=True,
        report_provenance=dict(provenance, statement=statement),
        **fields,
    )
    if 'enhancement' in roles:
        result['requires_contrast_assessment'] = True
    return result


def structured_records(exam, author, compiled):
    author_path = FILES[exam][0]
    records = []
    for section, output in zip(author['sections'], compiled['sections']):
        sid = section['id']
        group = family(exam, sid)
        expected = FIELDS[group]
        if (
            [f['id'] for f in section['findings']] != list(expected)
            or len(output['findings']) != len(expected)
            or section['label'] != output['label']
            or section.get('normal') != (output.get('normal') or {}).get('text')
        ):
            raise ValueError('Unreviewed lumbar section or fields: ' + sid)
        items = [(f['id'], f, c) for f, c in zip(section['findings'], output['findings'])]
        if section.get('normal'):
            items.insert(0, ('normal', {'text': section['normal']}, output['normal']))
        for key, field, actual in items:
            typ = expected.get(key, 'assessment')
            if key == 'normal':
                typ = {
                    'enhancement': 'enhancement',
                    'neural': 'signal neural_distribution',
                    'cauda': 'neural_distribution',
                    'conus': 'signal morphology',
                    'body': 'morphology signal',
                    'recess': 'stenosis neural_compromise' if exam == CONTRAST else 'neural_compromise',
                    'foramen': 'stenosis neural_compromise' if exam == CONTRAST else 'neural_compromise',
                    'disc': 'disc_morphology',
                    'canal': 'stenosis',
                    'collection': 'collection',
                }.get(group, 'assessment')
            if group == 'operation':
                typ += ' fusion_assessment'
            if (
                actual['id'] != ':'.join([exam, sid, key])
                or actual['text'] != field['text']
                or actual.get('requires_any', [])
                != [exam + ':' + sid + ':' + k for k in field.get('requires_any', [])]
            ):
                raise ValueError('Compiled lumbar field differs: ' + sid + '.' + key)
            result = patient_record(
                exam,
                sid + '.' + key,
                typ,
                field['text'],
                dict(
                    format='descriptor',
                    path=author_path,
                    section_id=sid,
                    field_id=key,
                    compiled_field_id=actual['id'],
                    compiled_field_sha256=digest(actual),
                ),
                source_section_id=sid,
                source_field_id=key,
                requires_any=actual.get('requires_any', []),
                exclusive_group=actual.get('exclusive_group'),
                requires_context=actual.get('requires_context', False),
                slots=[
                    {k: v for k, v in slot.items() if k in ('id', 'kind', 'unit', 'source_token', 'options')}
                    for slot in actual['slots']
                ],
                **location(sid),
            )
            if group == 'enhancement':
                scope = output['requires_scope']
                if scope['section_id'] != 'anatomy-examination' or scope['finding_id'] != exam + ':examination:method':
                    raise ValueError('Unexpected postcontrast assessment scope')
                result['requires_acquisition'] = scope
            if group == 'postop_canal_or_bed' and key == 'material':
                result['indeterminate_option'] = 'indeterminate scar versus disc without contrast'
            if group in ('operation', 'hardware'):
                result['fusion_union_established'] = False
            if group == 'body':
                result['level'] = sid.split('-')[0]
            if key == 'root':
                if exam == POSTOP:
                    if 'adjacent neural structure' not in field['text']:
                        raise ValueError('Review changed postoperative neural identity: ' + sid)
                    result['root_identity'] = (
                        'Unspecified adjacent neural structure; establish identity on the patient images.'
                    )
                else:
                    top, bottom = result['level'].upper().split('-')
                    root_name, role = (bottom, 'traversing') if group == 'recess' else (top, 'exiting')
                    if not all(word in field['text'] for word in (root_name, role, result['side'])):
                        raise ValueError('Named level, side or root role differs: ' + sid)
                    result['root_identity'] = root_name + ' ' + role
            if typ == 'measurement':
                result['measurement'] = {
                    'units': 'mm',
                    'axes': {
                        'migration': 'cranial or caudal fragment displacement',
                        'listhesis': 'vertebral translation',
                        'cyst': 'facet-associated cyst dimension',
                        'size': 'three orthogonal collection dimensions'
                        if group == 'collection'
                        else 'enhancing lesion dimension',
                    }[key],
                }
                if group == 'enhancement':
                    result['requires_contrast_assessment'] = True
            records.append(result)
    return records


def quick_records(exam, quick):
    fast_path = FILES[exam][1]

    def record(key, types, statement, pointer, heading=None, form='quick_report'):
        r = patient_record(
            exam,
            key,
            types,
            statement,
            dict(format=form, path=fast_path, pointer=pointer, **({'heading': heading} if heading else {})),
            source_section_id='quick:' + (heading or key),
        )
        if heading in HEADINGS:
            r['level'] = LEVELS[HEADINGS.index(heading)]
        return r

    rows = [
        record('quick.technique', 'acquisition', quick['technique']['normal'], '/technique/normal'),
        record('quick.impression', 'impression', quick['impression'], '/impression'),
    ]
    if quick['technique']['options'] or quick['dictation']['technique'] != quick['technique']['normal']:
        raise ValueError('Review changed lumbar technique')
    rows.append(
        record(
            'dictation.technique',
            'acquisition',
            quick['dictation']['technique'],
            '/dictation/technique',
            form='dictation',
        )
    )
    for i, section in enumerate(quick['sections']):
        heading = section['heading']
        texts = [section['normal'], *section['options']]
        types = QUICK_TYPES[heading]
        if len(texts) != len(types):
            raise ValueError('Unreviewed quick option: ' + heading)
        for j, (txt, typ) in enumerate(zip(texts, types)):
            field = 'normal' if j == 0 else 'options/' + str(j - 1)
            r = record(f'quick.{i}.{j}', typ, txt, f'/sections/{i}/{field}', heading)
            if heading == 'Enhancement' and j == 1:
                r.pop('requires_contrast_assessment')
                r['contrast_condition'] = (
                    'Contrast is required to assert leptomeningeal or nerve-root enhancement. Suspected discitis or epidural infection requires its own supporting evidence.'
                )
            if 'measurement' in r['evidence_types']:
                r['measurement'] = dict(units='mm', axes='enhancing lesion dimension')
            rows.append(r)
    texts = [
        (i, n, line)
        for i, block in enumerate(quick['dictation']['findings'])
        for n, line in enumerate(block.splitlines())
        if line.strip() and line not in ('[]', 'Lumbar discs:')
    ]
    if len(texts) != len(DICTATION[exam]):
        raise ValueError('Unreviewed lumbar dictation line')
    for (block, n, line), (heading, typ) in zip(texts, DICTATION[exam]):
        r = record(f'dictation.{block}.{n}', typ, line, f'/dictation/findings/{block}', heading, 'dictation')
        r['report_provenance']['line_index'] = n
        if heading in HEADINGS:
            if not line.startswith(heading + ':') or 'Canal AP diameter = [] mm' not in line:
                raise ValueError('Named-level AP measurement differs')
            r['measurement'] = dict(units='mm', axes='anteroposterior canal diameter at the named level')
        rows.append(r)
    return rows


def source_contexts(exam):
    return [
        dict(
            source_id='spider-lumbar-011',
            group=group,
            href=STUDY_URL + urlencode({'from': exam, 'group': group}),
            representation_credit=False,
            clinical_approval=False,
            limitation=limitation,
        )
        for group, limitation in (
            (
                'disc',
                'Disc labels and grades use source ordinals. Independent anatomical numbering is needed to identify a particular disc.',
            ),
            ('vertebra', 'The source ordinals do not identify a named vertebral level, pars or endplate.'),
            (
                'canal',
                'The canal mask provides gross extent. Specific levels, roots, degree of narrowing and the postoperative bed require separate evidence.',
            ),
        )
    ]


def build(exam, root=ROOT):
    author, compiled, quick = reports(exam, root)
    a, q = FILES[exam]
    targets = anatomical_targets(exam, author, quick)
    records = structured_records(exam, author, compiled) + quick_records(exam, quick)
    if len({x['id'] for x in targets + records}) != len(targets) + len(records):
        raise ValueError('Duplicate lumbar requirement identity')
    patient_types = Counter(r['requirement_type'] for r in records)
    return dict(
        schema_version=1,
        schema='primer.typed-descriptor-requirements/1',
        investigation_id=exam,
        guide_id=author['guide_id'],
        title=author['title'],
        clinical_validation_status='unreviewed',
        clinical_approval=False,
        representation_completion_claim=False,
        patient_evidence_provided=False,
        source_report=dict(
            author_path=a,
            compiled_path=COMPILED,
            fast_report_path=q,
            author_investigation_sha256=digest(author),
            compiled_investigation_sha256=digest(compiled),
            fast_report_sha256=digest(quick),
            source_section_ids=[s['id'] for s in author['sections']],
            source_section_count=len(author['sections']),
            quick_section_headings=[s['heading'] for s in quick['sections']],
        ),
        sources=[
            dict(id='author', path=a),
            dict(id='compiled', path=COMPILED),
            dict(id='quick', path=q),
            dict(
                id='acr-low-back-pain',
                title='ACR Appropriateness Criteria, Low Back Pain, Variant 5',
                url=ACR,
                scope='Postoperative acquisition and limitations of MRI for osseous fusion and instrumentation.',
            ),
            dict(id='spider-lumbar-011', url='https://doi.org/10.5281/zenodo.10159290', proof=PROOF),
        ],
        conventions=dict(
            numbering='T12–L1 through L5–S1 are distinct. Verify the patient numbering convention and any transitional vertebra.',
            sides='A right or left recess, foramen or facet is a separate target. Root identity follows explicit report wording; an adjacent neural structure remains unspecified.',
            acquisition='The T2 SPACE teaching case depicts gross anatomy. Enhancement requires a suitable precontrast/postcontrast patient acquisition.',
            scope='Quick, dictation and structured records retain their separate statements and options. Counts do not represent unique diseases or an assessment of any patient.',
            operative_evidence='Establish level, side, procedure and timing before interpreting the surgical site. Distinguish operative configuration, artefact, fusion status, enhancing scar, recurrent disc and root compromise.',
        ),
        report_guidance_gaps=(
            [
                dict(
                    source_field='examination:method',
                    gap='The structured enhancement section requires a confirmed diagnostic precontrast/postcontrast acquisition. The quick report still requires the reader to check the performed technique.',
                ),
                dict(
                    source_field='numbering:convention',
                    gap='With regional coverage or a transitional vertebra, state the numbering basis and uncertainty before assigning root identity.',
                ),
                dict(
                    source_field='dictation:lumbar-discs',
                    gap='All six AP canal dimensions need a calibrated measurement on the relevant level. An unfilled placeholder is not a measurement.',
                ),
            ]
            if exam == CONTRAST
            else [
                dict(
                    source_field='operation:assessment',
                    gap='The structured operative-change field names procedure categories. Establish date, side and level from patient history, the operative record and available images.',
                ),
                dict(
                    source_field='hardware:configuration',
                    gap='MR-visible instrumentation describes the procedure. It does not establish bony union, component integrity or construct stability.',
                ),
                dict(
                    source_field='collection:contrast',
                    gap='A fluid signal or rim-enhancement pattern alone cannot establish infection. Correlate with postoperative timing and clinical evidence.',
                ),
                dict(
                    source_field='quick:Recurrent disc and scar',
                    gap='The optional enhancing fibrosis statement needs supportive postcontrast images. Record indeterminate scar versus disc when the available images cannot distinguish them.',
                ),
            ]
        ),
        evidence_criteria={k: EVIDENCE[k] for k in sorted({t for r in records for t in r['evidence_types']})},
        sections=[
            dict(
                id=s['id'],
                label=s['label'],
                section_sha256=digest(s),
                exclude_from_bulk_normal=s.get('exclude_from_bulk_normal', False),
                anatomical_requirement_ids=[t['id'] for t in targets if t['source_section_id'] == s['id']],
                typed_record_ids=[r['id'] for r in records if r['source_section_id'] == s['id']],
            )
            for s in author['sections']
        ],
        quick_report_sections=[
            dict(
                heading=s['heading'],
                section_sha256=digest(s),
                anatomical_requirement_ids=[
                    t['id']
                    for t in targets
                    if any(p.get('heading') == s['heading'] for p in t['report_provenance'])
                ],
                typed_record_ids=[
                    r['id'] for r in records if r['report_provenance'].get('heading') == s['heading']
                ],
            )
            for s in quick['sections']
        ],
        anatomical_requirements=targets,
        evidence_requirements=records,
        source_contexts=source_contexts(exam),
        counts=dict(
            anatomical_requirements=len(targets),
            representation_obligations=3 * len(targets),
            typed_evidence_records=len(records),
            evidence_records_by_type=dict(sorted(patient_types.items())),
            evidence_records_by_format=dict(
                sorted(Counter(r['report_provenance']['format'] for r in records).items())
            ),
        ),
    )


def references(inventory, root=ROOT):
    exam = inventory['investigation_id']
    if inventory != build(exam, root):
        raise ValueError('Lumbar inventory differs from the current report and reviewed dispositions')
    if exam == CONTRAST:
        # Incidental paired kidneys are named in the quick report. The proven CT-derived
        # maps and meshes can illustrate kidney anatomy. The CT is not a clinical MR image.
        from tools.anatomy_sources import build_cap_inventory as cap

        cap_sources = cap.references(read(root, cap.OUTPUT), root)
        links = []
        for side in SIDES:
            name = 'kidney_' + side
            for src in cap_sources:
                if src.get('source_label') == name and src['representation'] in ('model', 'schematic'):
                    if src['side'] != side or src['anatomy_role'] != 'organ':
                        raise ValueError('Kidney identity differs from source')
                    links.append(
                        dict(
                            src,
                            investigation_id=exam,
                            requirement_id=exam + '.anatomy.' + side + '-kidney',
                            source_modality='CT',
                            limitation='Source CT kidney anatomy shown separately from the field of view and MRI appearance of this patient.',
                        )
                    )
        if len(links) != 4:
            raise ValueError('Paired renal source illustrations changed')
        return links
    manifest = read(root, SPIDER)
    proof = read(root, PROOF)
    (label,) = [r for r in manifest['labels'] if r['code'] == 100]
    (sample,) = [r for r in proof['labels'] if r['code'] == 100]
    if (
        label['name'] != 'Spinal canal'
        or label['ordinal'] is not None
        or sample['tissue'] != 'canal'
        or label['focus'] != sample['focus']
        or label['voxelCount'] != sample['voxelCount']
        or label['mesh']['decodedSHA256'] != sample['mesh']['sha256']
        or not all(proof['transport'][k] for k in ('allMRIValuesMatchSource', 'allLabelCodesMatchSource'))
        or {s['plane'] for s in sample['sections']} != {'ij', 'ik', 'jk'}
        or proof['source']['images-11_t2_SPACE.mha']['originalIJKInt16SHA256']
        != manifest['originalImageSHA256']
        or proof['source']['masks-11_t2_SPACE.mha']['originalIJKInt16SHA256']
        != manifest['originalMaskSHA256']
    ):
        raise ValueError('Spinal canal source record changed')
    href = STUDY_URL + urlencode({'from': exam, 'structure': '100'})
    return [
        dict(
            investigation_id=exam,
            requirement_id=exam + '.anatomy.lumbar-canal',
            representation=k,
            status='partial',
            source_id='spider-lumbar-011',
            source_modality='MRI, 3D T2 SPACE',
            source_label=100,
            source_name=label['name'],
            focus=label['focus'],
            complete_extent=False,
            current_patient_registration=False,
            clinical_approval=False,
            original_image_sha256=manifest['originalImageSHA256'],
            original_mask_sha256=manifest['originalMaskSHA256'],
            surface_sha256=sample['mesh']['sha256'] if k == 'model' else None,
            limitation='Whole source canal only. No level identity, focal stenosis grade, nerve root or postoperative finding.',
            href=href + ('&view=model#model' if k == 'model' else ''),
        )
        for k in KINDS
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    for exam, rel in OUTPUTS.items():
        inventory = build(exam)
        path = ROOT / rel
        if args.check:
            references(read(ROOT, rel))
        else:
            references(inventory)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(inventory, ensure_ascii=False, indent=1) + '\n')
        print(exam, inventory['counts'])


if __name__ == '__main__':
    main()
