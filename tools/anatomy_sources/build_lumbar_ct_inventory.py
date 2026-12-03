"""Typed anatomy and patient evidence for the current routine lumbar CT reporting identity."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources.build_ct_liver_inventories import COMPILED, KINDS, digest, read
from tools.anatomy_sources.build_cap_inventory import ATLAS, VERIFIED

EXAM = 'ct.spine-lumbar'
AUTHOR = 'data/radiology/anatomic-additions-20261130.json'
QUICK = 'data/radiology/report-templates/practice-studies-20261130.json'
OUTPUTS = {EXAM: 'docs/lumbar-ct-reporting-requirements/ct.spine-lumbar.json'}
FIGURES = 'docs/lumbar-pars-ct/source-comparison.json'
CT_PROOF = 'docs/lumbar-ct-report/s0028-source-comparison.json'
CASE_PAGE = '/app/radiology/lumbar-pars-ct/index.html'
SCHEMES = ['L4–L5', 'L4–S1', 'L5–S1', 'L6–S1']
UNKNOWN = 'indeterminate on the available images'
BODIES = ['l1', 'l2', 'l3', 'l4', 'l5', 'l6', 's1']
INTERSPACES = {
    'l1-l2': SCHEMES,
    'l2-l3': SCHEMES,
    'l3-l4': SCHEMES,
    'l4-l5': ['L4–L5', 'L5–S1', 'L6–S1'],
    'l4-s1': ['L4–S1'],
    'l5-s1': ['L5–S1'],
    'l5-l6': ['L6–S1'],
    'l6-s1': ['L6–S1'],
}
SIDES = ('right', 'left')
CRITERIA = {
    'acquisition': 'Confirm actual scan coverage, reconstruction, contrast administration and image quality.',
    'limitation': 'Identify the tissue, level and reconstruction that limit assessment on this examination.',
    'numbering': 'Establish the chosen numbering basis and lowest mobile disc on appropriate current or correlated imaging.',
    'localisation': 'Record the actual level or stated ordinal relative to the lowest mobile disc, and laterality when applicable.',
    'alignment': 'Assess translation, direction, curvature and alignment on the patient reconstructions.',
    'measurement': 'Measure the stated quantity in its specified units, at the affected site in this examination.',
    'fracture': 'Demonstrate a fracture line or disruption at the reported bony landmark using appropriate CT planes.',
    'bone_morphology': 'Inspect cortical continuity, trabecular morphology, margins and the named bony region.',
    'comparison': 'Compare the same defect in corresponding planes on dated prior and current CT.',
    'disc': 'Assess this disc’s height, gas, displacement or endplate appearance as specified.',
    'narrowing': 'Assess the extent and severity of narrowing in the named compartment and side.',
    'cause': 'Show the structure responsible for narrowing on the current reconstruction.',
    'joint': 'Inspect the appropriate articular surfaces, alignment, and joint space on CT.',
    'soft_tissue': 'Assess the location and morphology on the acquired soft-tissue reconstruction.',
    'neural': 'Assess visible thecal sac contour and separately document limits of individual root delineation.',
    'incidental': 'Assess only the portion of the named extraspinal organ included on this scan.',
    'impression': 'Synthesize the findings and documented limitations from the actual examination.',
}
TYPES = {
    'examination': {'quality': 'limitation acquisition'},
    'numbering': {'convention': 'numbering', 'basis': 'numbering', 'transition': 'numbering joint'},
    'alignment': {
        'normal': 'alignment',
        'listhesis': 'alignment measurement localisation',
        'curve': 'alignment',
    },
    'cauda': {'limit': 'limitation neural', 'sac': 'neural localisation', 'obscured': 'limitation neural'},
    'relative-level': {
        'site': 'localisation disc narrowing alignment',
        'recess': 'narrowing localisation',
        'foramen': 'narrowing localisation',
    },
    'relative-vertebral-body': {
        'fracture': 'fracture localisation',
        'height': 'measurement localisation',
        'retropulsion': 'measurement fracture',
        'lesion': 'bone_morphology localisation',
    },
    'body': {
        'normal': 'bone_morphology fracture',
        'fracture': 'fracture',
        'height': 'measurement',
        'retropulsion': 'measurement fracture',
        'lesion': 'bone_morphology',
    },
    'disc': {
        'normal': 'disc',
        'height': 'disc',
        'vacuum': 'disc',
        'endplates': 'bone_morphology disc',
        'disc': 'disc localisation',
    },
    'canal': {'normal': 'narrowing', 'stenosis': 'narrowing', 'cause': 'cause narrowing'},
    'recess': {'normal': 'narrowing', 'stenosis': 'narrowing', 'cause': 'cause narrowing'},
    'foramen': {'normal': 'narrowing', 'stenosis': 'narrowing', 'cause': 'cause narrowing'},
    'facet': {'normal': 'joint', 'arthropathy': 'joint', 'change': 'joint'},
    'pars-and-posterior-elements': {
        'normal': 'bone_morphology fracture',
        'pars': 'fracture localisation',
        'margins': 'bone_morphology fracture',
        'union': 'comparison fracture',
        'fracture': 'fracture localisation',
    },
    'paraspinal': {
        'normal': 'soft_tissue',
        'atrophy': 'soft_tissue localisation',
        'collection': 'soft_tissue localisation',
    },
    'sacrum-and-sacroiliac-joints': {
        'normal': 'fracture joint',
        'fracture': 'fracture localisation',
        'joint': 'joint localisation',
    },
}
QUICK_TYPES = {
    'Alignment': [
        'alignment',
        'alignment localisation',
        'alignment',
        'numbering',
        'numbering limitation',
        'localisation',
    ],
    'Vertebrae': ['bone_morphology fracture', 'fracture measurement', 'bone_morphology'],
    'Pars and posterior elements': [
        'bone_morphology fracture',
        'fracture localisation',
        'fracture localisation',
    ],
    'Discs and canal': ['disc narrowing', 'disc narrowing', 'disc', 'limitation neural'],
    'Foramina and facets': ['narrowing joint', 'narrowing localisation', 'joint'],
    'Sacrum and sacroiliac joints': ['joint fracture', 'fracture joint'],
    'Paraspinal soft tissues': ['soft_tissue', 'soft_tissue'],
    'Retroperitoneum': ['incidental', 'incidental'],
}
DICTATION = (
    ('Normal lumbar alignment and lordosis.', 'alignment'),
    ('Normal vertebral heights.', 'bone_morphology'),
    ('No fracture.', 'fracture'),
    ('Intact pars interarticularis and posterior elements.', 'bone_morphology fracture'),
    ('Preserved disc heights.', 'disc'),
    ('No osseous central canal narrowing.', 'narrowing'),
    ('Patent neural foramina.', 'narrowing'),
    ('Normal facet joints.', 'joint'),
    ('Normal sacrum and sacroiliac joints.', 'bone_morphology joint'),
    ('Normal paraspinal soft tissues.', 'soft_tissue'),
    ('Normal visualised kidneys and aorta.', 'incidental'),
)
# Distinguish a genuine multi-claim statement from a choice among alternative observations.
ALTERNATIVE_TYPES = {
    'disc height loss': 'disc',
    'disc vacuum phenomenon': 'disc',
    'central canal narrowing': 'narrowing',
    'spondylolisthesis': 'alignment',
    'sacral fracture': 'fracture',
    'sacroiliitis': 'joint',
    'sacroiliac degenerative change': 'joint',
    'renal calculus': 'incidental',
    'hydronephrosis': 'incidental',
    'aortic aneurysm': 'incidental',
}


def reports(root):
    author = read(root, AUTHOR)['investigations'][EXAM]
    (compiled,) = [
        s for f in read(root, COMPILED)['forms'].values() for s in f['investigations'] if s['id'] == EXAM
    ]
    fast = read(root, QUICK)['templates'][EXAM]
    a = [s['id'] for s in author['sections']]
    c = [s['anatomy_id'] for s in compiled['sections']]
    if len(set(a)) != 80 or sorted(a) != sorted(c) or len(a) != 80:
        raise ValueError('The published and compiled 80-section lumbar CT forms must match by anatomy ID')
    return author, compiled, fast


def scope_for(sid):
    """Independently specify the named or relative scope permitted by the report."""
    if sid in ('relative-level', 'relative-vertebral-body'):
        return [UNKNOWN]
    if sid.endswith('-body'):
        level = sid.split('-')[0]
        if level == 'l5':
            return ['L4–L5', 'L5–S1', 'L6–S1']
        return ['L6–S1'] if level == 'l6' else SCHEMES
    return next((values for pair, values in INTERSPACES.items() if sid.startswith(pair + '-')), None)


def location(sid):
    if sid in TYPES:
        return sid, None, None
    if sid.endswith('-body') and sid.split('-')[0] in BODIES:
        return 'body', sid.split('-')[0], None
    for level in INTERSPACES:
        if sid.startswith(level + '-'):
            suffix = sid[len(level) + 1 :].split('-')
            if len(suffix) == 1 and suffix[0] in ('disc', 'canal'):
                return suffix[0], level, None
            if len(suffix) == 2 and suffix[0] in SIDES and suffix[1] in ('recess', 'foramen', 'facet'):
                return suffix[1], level, suffix[0]
    raise ValueError('Unreviewed section: ' + sid)


def record(key, types, statement, provenance, **extra):
    roles = types.split()
    if not set(roles) <= CRITERIA.keys():
        raise ValueError('Unknown lumbar CT patient evidence type')
    return dict(
        id=EXAM + '.evidence.' + key,
        requirement_type=roles[0],
        evidence_types=roles,
        required_evidence=roles,
        requires_current_patient_evidence=True,
        required_representations=[],
        clinical_approval=False,
        report_provenance={**provenance, 'statement': statement},
        **extra,
    )


def structured(author, compiled):
    output = {s['anatomy_id']: s for s in compiled['sections']}
    sections, records = [], []
    for s in author['sections']:
        sid = s['id']
        c = output[sid]
        family, level, side = location(sid)
        allowed = scope_for(sid)
        expected_scope = (
            {'section_id': 'numbering', 'finding_id': 'convention', 'slot_id': 'slot-1', 'values': allowed}
            if allowed
            else None
        )
        compiled_scope = (
            {
                **expected_scope,
                'section_id': 'anatomy-numbering',
                'finding_id': EXAM + ':numbering:convention',
            }
            if allowed
            else None
        )
        if (
            s.get('requires_scope') != expected_scope
            or c.get('requires_scope') != compiled_scope
            or s['label'] != c['label']
            or s['group'] != c['group']
            or s.get('repeat_label') != c.get('repeat_label')
            or any(s.get(k, False) != c.get(k, False) for k in ('repeatable', 'exclude_from_bulk_normal'))
            or (c.get('normal') or {}).get('text') != s.get('normal')
        ):
            raise ValueError('Lumbar scope, identity or compiled instructions differ at ' + sid)
        typed = TYPES[family]
        if len(s['findings']) != len(c['findings']):
            raise ValueError('Compiled lumbar CT field count differs: ' + sid)
        fields = [(f['id'], f, cf) for f, cf in zip(s['findings'], c['findings'])]
        if s.get('normal'):
            fields.insert(0, ('normal', {'text': s['normal']}, c['normal']))
        if [key for key, _, _ in fields] != list(typed):
            raise ValueError('Unreviewed lumbar CT field list: ' + sid)
        identifiers = []
        for key, field, actual in fields:
            cid = EXAM + ':' + sid + ':' + key
            if (
                actual['id'] != cid
                or field['text'] != actual['text']
                or actual.get('requires_any', [])
                != [EXAM + ':' + sid + ':' + k for k in field.get('requires_any', [])]
                or actual.get('invalidates_normal', [])
                != ['anatomy-' + k for k in field.get('invalidates_normal', [])]
            ):
                raise ValueError('Incorrect authored/compiled lumbar CT field at ' + cid)
            slots = [
                {k: slot[k] for k in ('id', 'kind', 'unit', 'source_token', 'options') if k in slot}
                for slot in actual['slots']
            ]
            data = record(
                sid + '.' + key,
                typed[key],
                field['text'],
                dict(
                    format='descriptor',
                    path=AUTHOR,
                    section_id=sid,
                    field_id=key,
                    compiled_field_id=cid,
                    compiled_field_sha256=digest(actual),
                ),
                source_section_id=sid,
                level=level,
                laterality=side,
                slots=slots,
                requires_any=actual.get('requires_any', []),
                invalidates_normal=actual.get('invalidates_normal', []),
            )
            if family == 'relative-vertebral-body' and key == 'retropulsion':
                data['localisation_basis'] = (
                    'The fracture selection in this occurrence of the repeatable relative vertebral body row.'
                )
            if family == 'relative-level' and key == 'site':
                choices = slots[1]['options']
                data['alternative_evidence'] = {o['value']: ALTERNATIVE_TYPES[o['value']] for o in choices}
            records.append(data)
            identifiers.append(data['id'])
        sections.append(
            dict(
                id=sid,
                compiled_id=c['id'],
                authored_index=len(sections),
                compiled_index=compiled['sections'].index(c),
                label=s['label'],
                group=s['group'],
                section_sha256=digest(s),
                compiled_section_sha256=digest(c),
                source_ids=s['source_ids'],
                numbering_scope=compiled_scope,
                repeatable=c.get('repeatable', False),
                repeat_label=c.get('repeat_label'),
                exclude_from_bulk_normal=c.get('exclude_from_bulk_normal', False),
                typed_record_ids=identifiers,
            )
        )
    return sections, records


def quick_records(q):
    records, sections = [], []

    def add(key, types, text, pointer, fmt='quick', **extra):
        records.append(record(key, types, text, dict(format=fmt, path=QUICK, pointer=pointer, **extra)))
        return records[-1]

    original = q['technique']['normal']
    if q['dictation']['technique'] != original or len(q['technique']['options']) != 1:
        raise ValueError('Review lumbar acquisition options')
    add('quick.technique.normal', 'acquisition', original, '/technique/normal')
    add('quick.technique.0', 'acquisition', q['technique']['options'][0], '/technique/options/0')
    add('quick.impression', 'impression', q['impression'], '/impression')
    add('dictation.technique', 'acquisition', original, '/dictation/technique', 'dictation')
    if list(QUICK_TYPES) != [row['heading'] for row in q['sections']]:
        raise ValueError('Review lumbar rapid report headings')
    for i, row in enumerate(q['sections']):
        heading = row['heading']
        entries = []
        if len(row['options']) + 1 != len(QUICK_TYPES[heading]):
            raise ValueError('Unreviewed lumbar CT quick option: ' + heading)
        for j, (statement, roles) in enumerate(zip([row['normal'], *row['options']], QUICK_TYPES[heading])):
            field = 'normal' if not j else 'options/' + str(j - 1)
            r = add(f'quick.{i}.{j}', roles, statement, f'/sections/{i}/{field}', heading=heading)
            r['choices'] = [
                token[1:-1].split(' / ') for token in re.findall(r'\[[^\]]+\]', statement) if '/' in token
            ]
            if heading in ('Sacrum and sacroiliac joints', 'Retroperitoneum') and j:
                r['alternative_evidence'] = {
                    value: ALTERNATIVE_TYPES[value.lower()] for value in r['choices'][0]
                }
            entries.append(r['id'])
        sections.append(dict(heading=heading, section_sha256=digest(row), typed_record_ids=entries))
    (block,) = q['dictation']['findings']
    lines = block.splitlines()
    if lines != [text for text, _ in DICTATION] + ['[]']:
        raise ValueError('Review changed lumbar dictation lines or free-text marker')
    for i, (statement, roles) in enumerate(DICTATION):
        add('dictation.line.' + str(i), roles, statement, '/dictation/findings/0', 'dictation', line_index=i)
    return sections, records


def anatomy(author, quick):
    rows = {s['id']: s for s in author['sections']}
    headings = {s['heading']: s for s in quick['sections']}
    result = []

    def add(key, name, role, sid=None, heading=None, level=None, side='not_applicable', relative=None):
        provenance = []
        if sid:
            provenance.append(dict(path=AUTHOR, section_id=sid, section_sha256=digest(rows[sid])))
        if heading:
            provenance.append(dict(path=QUICK, heading=heading, section_sha256=digest(headings[heading])))
        if not provenance:
            raise ValueError('Missing CT anatomy provenance for ' + key)
        result.append(
            dict(
                id=EXAM + '.anatomy.' + key,
                name=name,
                tissue_class=role,
                laterality=side,
                level=level,
                relative_location=relative,
                numbering_values=scope_for(sid) if sid else None,
                source_section_id=sid or 'quick:' + heading,
                report_provenance=provenance,
                required_representations=list(KINDS),
                requirement_type='anatomical_landmark',
                complete_extent=False,
                clinical_approval=False,
            )
        )

    def paired(key, name, role, sid, heading=None, relative=None):
        for side in SIDES:
            add(side + '-' + key, side.title() + ' ' + name, role, sid, heading, side=side, relative=relative)

    add('lumbosacral-junction', 'Lumbosacral junction', 'junction', 'numbering', 'Alignment')
    add(
        'transitional-articulations',
        'Lumbosacral transitional articulations',
        'joint',
        'numbering',
        'Alignment',
    )
    add('lumbar-column', 'Lumbar column and alignment', 'spinal_region', 'alignment', 'Alignment')
    add('thecal-sac', 'Thecal sac', 'compartment', 'cauda', 'Discs and canal')
    add('intrathecal-roots', 'Intrathecal nerve roots', 'nerve_roots', 'cauda', 'Discs and canal')
    for level in BODIES:
        sid = level + '-body'
        # The labeled parent and its individual report landmarks carry different obligations.
        if level != 's1':
            add(level + '-vertebra', level.upper() + ' whole vertebra', 'whole_bone', sid, 'Vertebrae', level)
        for key, name, role in [
            ('body', 'vertebral body', 'vertebral_body'),
            ('superior-endplate', 'superior endplate', 'endplate'),
            ('inferior-endplate', 'inferior endplate', 'endplate'),
            ('posterior-wall', 'posterior vertebral wall', 'cortex'),
        ]:
            add(level + '-' + key, level.upper() + ' ' + name, role, sid, 'Vertebrae', level)
    ordinal_body = (
        'First through sixth vertebra cranial to the lowest mobile disc, according to the selected field.'
    )
    for key, name, kind in [
        ('body', 'Vertebral body', 'vertebral_body'),
        ('superior-endplate', 'Superior endplate', 'endplate'),
        ('inferior-endplate', 'Inferior endplate', 'endplate'),
        ('posterior-wall', 'Posterior vertebral wall', 'cortex'),
    ]:
        add(
            'relative-' + key,
            name + ' relative to lowest mobile disc',
            kind,
            'relative-vertebral-body',
            relative=ordinal_body,
        )
    ordinal_disc = 'Lowest, second-lowest or third-lowest mobile disc or segment.'
    for k, n, role in [('disc', 'Disc', 'disc'), ('canal', 'Central canal', 'canal')]:
        add('relative-' + k, n + ' at selected mobile level', role, 'relative-level', relative=ordinal_disc)
    for k, n in [('recess', 'lateral recess'), ('foramen', 'neural foramen')]:
        paired(
            'relative-' + k,
            n + ' at selected mobile level',
            'compartment',
            'relative-level',
            relative=ordinal_disc,
        )
    for level in INTERSPACES:
        label = level.upper().replace('-', '–')
        for key, name, role, suffix, heading in (
            ('disc', 'Disc', 'disc', 'disc', 'Discs and canal'),
            ('endplates', 'Opposing endplates', 'endplate', 'disc', 'Discs and canal'),
            ('canal', 'Central canal', 'canal', 'canal', 'Discs and canal'),
            ('ligamentum-flavum', 'Ligamentum flavum', 'ligament', 'canal', None),
            ('epidural-fat', 'Epidural fat', 'epidural_tissue', 'canal', None),
        ):
            add(level + '-' + key, label + ' ' + name, role, level + '-' + suffix, heading, level)
        for side in SIDES:
            for k, name, role, heading in [
                ('recess', 'lateral recess', 'compartment', 'Discs and canal'),
                ('foramen', 'neural foramen', 'compartment', 'Foramina and facets'),
                ('facet', 'facet joint', 'joint', 'Foramina and facets'),
            ]:
                sid = level + '-' + side + '-' + k
                add(sid, label + ' ' + side + ' ' + name, role, sid, heading, level, side)
    for k, name in [
        ('pars', 'pars interarticularis'),
        ('pedicle', 'pedicle'),
        ('lamina', 'lamina'),
        ('transverse-process', 'transverse process'),
        ('articular-process', 'articular process'),
    ]:
        paired(
            k,
            name,
            'posterior_element',
            'pars-and-posterior-elements',
            'Pars and posterior elements',
            ordinal_body,
        )
    add(
        'spinous-process',
        'Spinous process',
        'posterior_element',
        'pars-and-posterior-elements',
        'Pars and posterior elements',
        relative=ordinal_body,
    )
    add(
        'sacrum', 'Whole sacrum', 'whole_bone', 'sacrum-and-sacroiliac-joints', 'Sacrum and sacroiliac joints'
    )
    add('central-sacrum', 'Central sacrum', 'bone_region', 'sacrum-and-sacroiliac-joints')
    paired(
        'sacral-ala',
        'sacral ala',
        'bone_region',
        'sacrum-and-sacroiliac-joints',
        'Sacrum and sacroiliac joints',
    )
    paired(
        'sacroiliac-joint',
        'sacroiliac joint',
        'joint',
        'sacrum-and-sacroiliac-joints',
        'Sacrum and sacroiliac joints',
    )
    add(
        'paraspinal-tissues',
        'Paraspinal soft tissues',
        'soft_tissue',
        'paraspinal',
        'Paraspinal soft tissues',
    )
    paired('intrinsic-back', 'intrinsic back muscles', 'muscle_group', 'paraspinal')
    paired('iliopsoas', 'iliopsoas group surrounding the psoas target', 'muscle_group', 'paraspinal')
    paired('psoas', 'psoas muscle', 'muscle', 'paraspinal')
    add('subcutaneous', 'Posterior subcutaneous tissues', 'soft_tissue', 'paraspinal')
    paired('kidney', 'kidney', 'organ', None, 'Retroperitoneum')
    add('abdominal-aorta', 'Visualised abdominal aorta', 'vessel', heading='Retroperitoneum')
    return result


def atlas_href(label, kind, row=None):
    query = {'exam': 'ct.chest-abdomen-pelvis', 'label': label, 'representation': kind, 'from': EXAM}
    if row:
        query['row'] = row
    anchor = 'source-surface' if kind == 'model' else 'ct-section'
    return '/app/anatomy/ct-torso-s0028/index.html?' + urlencode(query) + '#' + anchor


def atlas_references(root):
    native = read(root, ATLAS + '/manifest.json')
    evidence = read(root, VERIFIED)
    independent = read(root, CT_PROOF)
    probes = {r['class']: r for r in evidence['probes']}
    labels = {r['sourceLabel']: r for r in native['labels']}
    if (
        native['id'] != 's0028'
        or native['shape'] != [299, 299, 394]
        or evidence['storedSamples'] != 35223994
        or independent['ct_samples_compared'] != evidence['storedSamples']
        or independent['grid'] != native['shape']
        or independent['sform'] != native['affine']
        or not independent['empty_L6']
        or independent['clinical_approval']
    ):
        raise ValueError('Changed lumbar CT reference grid')
    # The opening row controls can change view between CT, label map and surface.
    sources = [('vertebrae_' + l.upper(), l + '-vertebra', l + '-body', 'bones') for l in BODIES[:5]]
    sources.append(('sacrum', 'sacrum', 'sacrum-and-sacroiliac-joints', 'bones'))
    for side in SIDES:
        sources.extend(
            [
                ('autochthon_' + side, side + '-intrinsic-back', 'paraspinal', None),
                ('iliopsoas_' + side, side + '-iliopsoas', 'paraspinal', None),
            ]
        )
    links = []
    for name, target, sid, row in sources:
        label = labels[name]
        probe = probes[name]
        mesh = label.get('mesh')
        if (
            not mesh
            or not label['voxelCount']
            or probe['position'] != label['focus']
            or label['code'] not in probe['members']
            or {p['axis'] for p in probe['sections']} != {0, 1, 2}
        ):
            raise ValueError('Unverified s0028 label, planes, or surface: ' + name)
        faces = [
            (axis, end)
            for axis, size in enumerate(native['shape'])
            for n, end, limit in [(0, 'min', 0), (1, 'max', size - 1)]
            if label['boundsIndex'][n][axis] == limit
        ]
        proof = independent['labels'][name]
        if (
            proof['code'] != label['code']
            or proof['voxels'] != label['voxelCount']
            or proof['focus'] != label['focus']
            or proof['vertices'] != mesh['vertices']
            or proof['triangles'] != mesh['triangles']
            or proof['source_grid_faces'] != [list(f) for f in faces]
            or {p['axis'] for p in proof['planes']} != {0, 1, 2}
        ):
            raise ValueError('Independent CT comparison differs at ' + name)
        if (
            faces != ([(2, 'max')] if name.startswith('autochthon_') else [])
            or bool(faces) != label['touchesGridEdge']
        ):
            raise ValueError('Review changed lumbar CT source extent: ' + name)
        if name.startswith('vertebrae_'):
            limitation = 'One whole source-numbered vertebra. Body, endplates, posterior wall, pars, pedicles and other posterior elements share the same label.'
        elif name == 'sacrum':
            limitation = 'Whole sacrum in this scan. S1, individual sacral alae, central sacrum and sacroiliac joints lack separate masks.'
        elif name.startswith('autochthon_'):
            limitation = 'Side-specific intrinsic back muscle group. The superior scan edge truncates the mask. Individual muscles, atrophy and collections have no separate labels.'
        else:
            limitation = 'Whole ipsilateral iliopsoas group. Psoas alone and a potential collection are not separately segmented.'
        for kind in KINDS:
            links.append(
                dict(
                    investigation_id=EXAM,
                    requirement_id=EXAM + '.anatomy.' + target,
                    representation=kind,
                    status='partial',
                    source_id='ct-torso-s0028',
                    source_modality='CT',
                    source_label=name,
                    source_level=name.removeprefix('vertebrae_') if name.startswith('vertebrae_') else None,
                    source_side=next((side for side in SIDES if name.endswith('_' + side)), None),
                    source_comparison=CT_PROOF + '#/labels/' + name,
                    source_section_id=sid,
                    source_label_code=label['code'],
                    source_voxels=label['voxelCount'],
                    focus=label['focus'],
                    reaches_grid_edge=bool(faces),
                    source_grid_faces=[list(face) for face in faces],
                    ct_sample_sha256=native['ctSampleSHA256'],
                    mask_sha256=label['sourceSHA256'],
                    surface_sha256=mesh['sha256'] if kind == 'model' else None,
                    surface_decoded_sha256=mesh['decodedSHA256'] if kind == 'model' else None,
                    complete_extent=False,
                    current_patient_registration=False,
                    clinical_approval=False,
                    href=atlas_href(name, kind, row),
                    report_launch_href=atlas_href(name, 'clinical_image' if not row else kind, row),
                    limitation=limitation,
                )
            )
    return links


def panel_references(root):
    by_package = {a['package']: a for a in read(root, FIGURES)['articles']}
    limits = {
        'PMC5168473.1': {
            'fig1': ('bilateral-baseline.png', 'baseline'),
            'fig2': ('bilateral-followup.png', 'one-year follow-up'),
        },
        'PMC13110099.1': {'FIG1': ('left-pars-pedicle.jpg', 'presentation')},
    }
    links = []
    for package, figures in limits.items():
        article = by_package[package]
        for figure in article['figures']:
            fid = figure['id']
            filename, time = figures[fid]
            refs = {p['panel']: p for p in figure['independent_web_panel_comparison']}
            if (
                filename != figure['image']
                or hashlib.sha256(
                    (root / 'web/reference-media/lesson-sources/lumbar-pars-ct' / filename).read_bytes()
                ).hexdigest()
                != figure['sha256']
            ):
                raise ValueError('Published CT figure differs: ' + filename)
            bilateral = package == 'PMC5168473.1'
            if set(refs) != set('abc' if bilateral else 'ABCD'):
                raise ValueError('Unexpected published panel set')
            # The second paper's A and B are plain radiographs. The native reader opens a
            # case, then exposes the authored planes through controls within that case.
            panels = (
                (
                    ('a', 'right', ('right-pars',)),
                    ('b', 'left', ('left-pars',)),
                    ('c', 'axial', ('right-pars', 'left-pars')),
                )
                if bilateral
                else (
                    ('C', 'sagittal', ('left-pars', 'left-pedicle')),
                    ('D', 'axial', ('left-pars', 'left-pedicle')),
                )
            )
            case = 'bilateral' if bilateral else 'pedicle'
            for panel, view, targets in panels:
                for target in targets:
                    links.append(
                        dict(
                            investigation_id=EXAM,
                            requirement_id=EXAM + '.anatomy.' + target,
                            representation='clinical_image',
                            status='partial',
                            source_id=package,
                            source_modality='CT',
                            source_section_id='pars-and-posterior-elements',
                            href=CASE_PAGE + '#' + case,
                            viewer_plane_control=view,
                            source_figure=fid,
                            source_panel=panel,
                            source_timepoint=time,
                            source_side=target.split('-')[0],
                            source_level='L5',
                            doi=article['doi'],
                            image_sha256=figure['sha256'],
                            image_file=filename,
                            source_pdf_page=article['source']['pdf']['url'] + '#page=' + str(figure['page']),
                            panel_comparison=refs[panel],
                            complete_extent=False,
                            current_patient_registration=False,
                            clinical_approval=False,
                            limitation='Author-annotated single-case CT panel. Only this side, L5 level and time point are depicted. The image supplies neither a segmented map nor a surface.',
                        )
                    )
    return links


def contexts():
    rows = []
    for sid, label, limit in [
        (
            'relative-vertebral-body',
            'vertebrae_L3',
            'An independently numbered reference L3 cannot identify an ordinal patient vertebra or fracture.',
        ),
        (
            's1-body',
            'sacrum',
            'The source sacrum contains S1 without a distinct S1 body label or separate surface.',
        ),
        (
            'pars-and-posterior-elements',
            'vertebrae_L5',
            'Whole L5 supplies landmarks without a pars or pedicle surface. The published case figures come from different subjects.',
        ),
    ]:
        for mode in ('model',) if sid == 'pars-and-posterior-elements' else KINDS:
            rows.append(
                dict(
                    source_id='ct-torso-s0028',
                    source_section_id=sid,
                    source_label=label,
                    representation=mode,
                    href=atlas_href(label, mode, 'bones'),
                    representation_credit=False,
                    clinical_approval=False,
                    limitation=limit,
                )
            )
    rows.append(dict(source_id='PMC4805617.1', source_section_id='numbering',
                     href='/app/radiology/vertebral-numbering/index.html?from=ct.spine-lumbar',
                     proof='docs/vertebral-numbering/source-comparison.json',
                     representation='published_case_comparison', representation_credit=False, clinical_approval=False,
                     limitation='These four separately imaged patients illustrate enumeration. Establish the level on the current examination independently.'))
    return rows


def report_links(links, source_contexts):
    """Exact clickable routes by authored section, including viewer actions reached after launch."""
    rows = {}
    for r in links:
        sid = r['source_section_id']
        href = r.get('report_launch_href', r['href'])
        if href not in rows.setdefault(sid, []):
            rows[sid].append(href)
    for r in source_contexts:
        if r['href'] not in rows.setdefault(r['source_section_id'], []):
            rows[r['source_section_id']].append(r['href'])
    return rows


def build(root=ROOT):
    author, compiled, fast = reports(root)
    sections, descriptor = structured(author, compiled)
    fast_sections, rapid = quick_records(fast)
    targets = anatomy(author, fast)
    records = descriptor + rapid
    if len({r['id'] for r in records + targets}) != len(records) + len(targets):
        raise ValueError('Duplicate lumbar CT inventory identity')
    for section in sections:
        section['anatomical_requirement_ids'] = [
            t['id'] for t in targets if t['source_section_id'] == section['id']
        ]
    for section in fast_sections:
        section['anatomical_requirement_ids'] = [
            t['id']
            for t in targets
            if any(p.get('heading') == section['heading'] for p in t['report_provenance'])
        ]
    partial = atlas_references(root) + panel_references(root)
    context = contexts()
    return dict(
        schema_version=1,
        schema='primer.typed-descriptor-requirements/1',
        investigation_id=EXAM,
        guide_id=author['guide_id'],
        title=author['title'],
        clinical_validation_status='unreviewed',
        clinical_approval=False,
        representation_completion_claim=False,
        patient_evidence_provided=False,
        source_report=dict(
            author_path=AUTHOR,
            compiled_path=COMPILED,
            fast_report_path=QUICK,
            author_investigation_sha256=digest(author),
            compiled_investigation_sha256=digest(compiled),
            fast_report_sha256=digest(fast),
            source_section_ids=[s['id'] for s in author['sections']],
            compiled_section_order=[s['anatomy_id'] for s in compiled['sections']],
            source_section_count=len(sections),
            quick_section_headings=list(QUICK_TYPES),
            dictation_free_text_marker='[]',
        ),
        sources=compiled['sources']
        + [
            dict(id='s0028', proof=CT_PROOF, atlas_proof=VERIFIED),
            dict(id='lumbar-pars-figures', proof=FIGURES),
        ],
        conventions=dict(
            numbering='Named rows represent contingent alternatives under the four explicit lowest-mobile-disc conventions. Indeterminate numbering requires relative rows. No universal L5–S1 assignment.',
            relative='Relative bodies count cranially from the lowest mobile disc. Relative spaces count lowest, second-lowest or third-lowest. These anchors do not imply corresponding named levels or a finding.',
            representations='Approximate source context, CT pixels, segmentation and whole-source surfaces have distinct identities. Patient assessments require the actual imaging and supporting data.',
            scope='Counts describe reportable anatomy across possible forms and choices. Presence of a field or selection is not proof of a structure, finding, acquisition, temporal comparison or independent clinical approval.',
            fast='Quick and dictation statements retain their actual scope and separate provenance. The static text does not enforce structured numbering or dependency controls.',
        ),
        sections=sections,
        quick_report_sections=fast_sections,
        anatomical_requirements=targets,
        evidence_requirements=records,
        evidence_criteria=CRITERIA,
        source_contexts=context,
        partial_source_links=partial,
        report_source_links=report_links(partial, context),
        representation_limits=[
            'The image, mask and surface of a whole vertebra are partial parent anatomy. Independently isolated bodies, endplates, pars, pedicles and foramina remain separate requirements.',
            'Case s0028 has no L6 label. The sacrum does not isolate S1. A source-numbered L3 has no established relationship to the ordinal selected in an indeterminate patient examination.',
            'The paired autochthon groups contact the superior source boundary. An iliopsoas mask includes tissue beyond the individually requested psoas muscle.',
            'The sacroiliac joint space, thecal sac, intrathecal roots and level-specific disc or canal compartments lack a dedicated representation in these CT report links.',
            'The rapid template names the visualised kidneys and aorta. It has no study-specific source link for these incidentals and cannot establish coverage in the current scan.',
            'PMC panels are marked single-case CT slices. Only panels C and D in the pedicle case are CT. The separate s0028 vertebral surface depicts a different person.',
        ],
        counts=dict(
            anatomical_requirements=len(targets),
            representation_obligations=3 * len(targets),
            typed_evidence_records=len(records),
            evidence_records_by_type=dict(sorted(Counter(r['requirement_type'] for r in records).items())),
            evidence_records_by_format=dict(
                sorted(Counter(r['report_provenance']['format'] for r in records).items())
            ),
        ),
    )


def references(inventory, root=ROOT):
    if inventory != build(root):
        raise ValueError('Lumbar CT inventory differs from the exact report and reviewed anatomy')
    links = inventory['partial_source_links']
    targets = {t['id'] for t in inventory['anatomical_requirements']}
    if not all(r['requirement_id'] in targets for r in links):
        raise ValueError('A lumbar CT source targets an unreviewed structure')
    return links


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    data = build()
    path = ROOT / OUTPUTS[EXAM]
    if args.write:
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    links = references(read(ROOT, OUTPUTS[EXAM]))
    print(json.dumps({**data['counts'], 'partial_source_links': len(links)}))


if __name__ == '__main__':
    main()
