"""Examination pages for the eleven practice-study templates (Peter, 2026-11-30: "build examination pages for the
eleven new templates").

practice_studies_20261130.py gave eleven practice studies a fast template of their own. Each now becomes a served
examination: its selectable report rows are the rows of the examination of the same region that Primer already
serves (with the other modality's statements removed where the modality differs, as examination_additions_20261112.py
does for its splits), and a row written here for what the study adds (enhancement, the scaphoid, the drain).

Writes data/radiology/anatomic-additions-20261130.json. Then rebuild the selectable reports from the shipped catalogue:
  python3 tools/build_descriptor_reporting.py --catalog <catalog.json> --archive-current
Run from the repository root: python3 tools/authoring/examination_pages_20261130.py   (idempotent)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools.build_descriptor_reporting import compile_statement  # noqa: E402
from tools.authoring import lumbar_mri_contrast  # noqa: E402

DATA = ROOT / 'data' / 'radiology'
OUT = DATA / 'anatomic-additions-20261130.json'
SOURCES = [{'id': 'acr-parameters', 'title': 'ACR practice parameters and technical standards',
            'url': 'https://www.acr.org/clinical-resources/clinical-tools-and-reference/practice-parameters-and-technical-standards'}]


def finding(identifier, label, text, needs=None):
    item = {'id': identifier, 'label': label, 'text': text}
    if needs:
        item['requires_any'] = needs
    return item


def row(identifier, label, group, normal, findings):
    return {'id': identifier, 'label': label, 'group': group, 'normal': normal, 'source_ids': ['acr-parameters'], 'findings': findings}


def technique_row():
    return {'id': 'technique', 'label': 'Examination performed', 'group': 'Technique', 'normal': None, 'source_ids': ['acr-parameters'],
            'exclude_from_bulk_normal': True,
            'findings': [finding('assessment', 'Examination performed',
                                 'The examination was performed [to the standard protocol / with a modified protocol / as a limited examination].')]}


def enhancement(where, patterns):
    return row('enhancement', 'Enhancement', 'Enhancement', f'There is no abnormal {where} enhancement.', [
        finding('lesion', 'Enhancing lesion', 'An enhancing lesion is present, with [ring / solid / nodular / heterogeneous] enhancement.'),
        finding('size', 'Lesion size', 'The enhancing lesion measures __ mm.', ['lesion']),
        finding('pattern', 'Pattern of enhancement', f'There is {patterns} enhancement.')])


# This bone CT has its own protocol and observable findings. The MRI guide supplies lesson context.
LUMBAR_CT_SOURCES = [
    {'id': 'acr-low-back', 'title': 'ACR Appropriateness Criteria: Low Back Pain',
     'url': 'https://acsearch.acr.org/docs/69483/narrative/'},
    {'id': 'ct-thecal-sac', 'title': 'Peacock and Timpone: CT assessment of thecal sac effacement',
     'url': 'https://pmc.ncbi.nlm.nih.gov/articles/PMC7963836/'},
    {'id': 'whole-spine-count', 'title': 'Tins and Balain: whole-spine enumeration and numerical variants',
     'url': 'https://doi.org/10.1007/s13244-016-0468-7'},
    {'id': 'ct-pars', 'title': 'Sasaji and colleagues: serial CT of bilateral L5 pars defects',
     'url': 'https://pmc.ncbi.nlm.nih.gov/articles/PMC5168473/'},
]


def lumbar_ct_rows():
    from tools.authoring.lumbar_ct import sections
    return sections(row, finding)


# The examination each page takes its rows from, the performed modality, and the rows written here.
PAGES = {
    'ct.brain-contrast': {'title': 'CT brain with contrast', 'modality': 'CT', 'from': ['neuro.ct-brain-routine'],
                          'rows': [enhancement('parenchymal or meningeal', '[leptomeningeal / pachymeningeal / ependymal]')]},
    'mri.brain-contrast': {'title': 'MRI brain with contrast', 'modality': 'MRI', 'from': ['neuro.mri-brain-routine'],
                           'rows': [enhancement('parenchymal, meningeal or ependymal', '[leptomeningeal / pachymeningeal / ependymal / cranial nerve]')]},
    'xr.pelvis-hips': {'title': 'Pelvis and hip radiographs', 'modality': 'Radiography', 'from': ['xr.pelvis'], 'rows': []},
    'ct.neck': {'title': 'CT neck with contrast', 'modality': 'CT', 'from': ['ra.mri-neck-spaces'], 'rows': []},
    'ct.spine-lumbar': {'title': 'CT lumbar spine', 'modality': 'CT', 'from': [],
                        'guide': 'rad.4.spine-imaging', 'teaching': 'ra.mri-lumbar-disc', 'rows': lumbar_ct_rows()},
    'ct.spine-thoracic': {'title': 'CT thoracic spine', 'modality': 'CT', 'from': ['ra.thoracolumbar-injury'],
                          # The trauma study's own coverage line, its lumbar and single-level rows and its clinical grading go.
                          'drop': {'Modality and coverage', 'Clinical neurological status', *(f'T{n}' for n in range(1, 13)),
                                   *(f'L{n}' for n in range(1, 6))},
                          'rows': [
        technique_row(),
        row('thoracic-vertebrae', 'Thoracic vertebrae', 'Vertebrae', 'The thoracic vertebral body heights are normal, with no fracture.', [
            finding('fracture', 'Vertebral fracture',
                    'There is a [compression / burst / Chance] fracture of [T1 / T2 / T3 / T4 / T5 / T6 / T7 / T8 / T9 / T10 / T11 / T12].'),
            finding('height', 'Height loss', 'The vertebral body has lost __ % of its height.', ['fracture']),
            finding('lesion', 'Bone lesion', 'There is a [lytic / sclerotic / mixed] lesion in the [upper / mid / lower] thoracic spine.')]),
        row('discs-and-canal', 'Discs and canal', 'Discs and canal', 'There is no disc herniation or central canal stenosis.', [
            finding('disc', 'Disc herniation', 'There is a [protrusion / extrusion / calcified disc] in the [upper / mid / lower] thoracic spine.'),
            finding('stenosis', 'Canal stenosis', 'There is [mild / moderate / severe] central canal stenosis.', ['disc'])]),
        row('posterior-elements-and-costovertebral-joints', 'Posterior elements and costovertebral joints', 'Vertebrae',
            'The posterior elements are intact and the costovertebral joints are normal.', [
                finding('fracture', 'Posterior element fracture',
                        'There is a [lamina / pedicle / spinous process / transverse process] fracture in the [upper / mid / lower] thoracic spine.'),
                finding('costovertebral', 'Costovertebral joint', 'There is costovertebral [arthropathy / dislocation].')])]},
    'mri.thigh': {'title': 'MRI thigh', 'modality': 'MRI', 'from': ['ra.mri-hamstring'], 'rows': [
        row('femur', 'Femur', 'Bone', 'The femoral marrow signal is normal, with no stress injury.', [
            finding('stress', 'Stress injury', 'There is a [stress reaction / stress fracture] of the femoral [neck / shaft / condyle].'),
            finding('lesion', 'Focal lesion', 'There is a focal marrow lesion in the femoral [head / neck / shaft / condyle].'),
            finding('size', 'Lesion size', 'The femoral lesion measures __ mm.', ['lesion'])]),
        row('quadriceps', 'Quadriceps', 'Muscles', 'The quadriceps muscles and tendon are normal.', [
            finding('injury', 'Quadriceps injury',
                    'There is a [strain / partial tear / complete tear / contusion] of the [rectus femoris / vastus lateralis / vastus medialis / vastus intermedius].'),
            finding('length', 'Length of injury', 'The quadriceps injury measures __ mm in length.', ['injury'])]),
        row('adductors', 'Adductors', 'Muscles', 'The adductor muscles are normal.', [
            finding('injury', 'Adductor injury', 'There is a [strain / partial tear / avulsion] of the adductor [longus / brevis / magnus].'),
            finding('length', 'Length of injury', 'The adductor injury measures __ mm in length.', ['injury'])]),
        row('soft-tissues', 'Soft tissues', 'Soft tissues', 'There is no soft tissue mass or collection.', [
            finding('mass', 'Mass or collection', 'There is a soft tissue [mass / collection / haematoma] in the [anterior / medial / posterior] thigh.'),
            finding('size', 'Size', 'It measures __ mm.', ['mass'])])]},
    'mri.spine-lumbar-contrast': {'title': 'MRI lumbar spine with contrast', 'modality': 'MRI',
                                  'from': ['ra.mri-lumbar-disc'], 'rows': []},
    'xr.scaphoid': {'title': 'Scaphoid radiographs', 'modality': 'Radiography', 'from': ['xr.wrist'], 'rows': [
        row('scaphoid-views', 'Scaphoid', 'Scaphoid', 'There is no scaphoid fracture on the dedicated views.', [
            finding('fracture', 'Scaphoid fracture', 'There is a fracture of the scaphoid [waist / proximal pole / distal pole / tubercle].'),
            finding('displacement', 'Displacement', 'The scaphoid fracture is displaced by __ mm.', ['fracture']),
            finding('complication', 'Complication', 'There is scaphoid [nonunion / avascular necrosis / humpback deformity].')])]},
    'us.guided-drainage': {'title': 'Ultrasound-guided drainage', 'modality': 'Ultrasound', 'from': [],
                           'guide': 'rad.5.ir-basics', 'teaching': 'ra.ultrasound-joint-injection', 'rows': [
        technique_row(),
        row('consent', 'Consent and time-out', 'Procedure', 'Informed consent was obtained and a time-out completed.', [
            finding('anaesthesia', 'Anaesthesia', 'The procedure was done under [local anaesthetic / local anaesthetic and sedation / general anaesthetic].')]),
        row('drain', 'Drain', 'Procedure', 'A drain was placed in the collection under ultrasound guidance.', [
            finding('site', 'Collection', 'The collection is [intra-abdominal / pelvic / hepatic / perinephric / pleural / subcutaneous].'),
            finding('size', 'Drain size', 'The drain is __ French, placed by [Seldinger / trocar] technique.'),
            finding('fluid', 'Fluid', 'The aspirated fluid is [purulent / serous / blood-stained / bilious], sent for microscopy and culture.'),
            finding('volume', 'Volume aspirated', 'The volume aspirated is __ mL.')]),
        row('complications', 'Complications', 'Complications', 'There was no immediate complication.', [
            finding('complication', 'Complication', 'There was [haemorrhage / bowel injury / a vasovagal episode / drain malposition].')])]},
    'mg.mammogram-ultrasound': {'title': 'Mammogram and breast ultrasound', 'modality': 'Mammography',
                                'from': ['ra.mammography', 'ra.ultrasound-breast'], 'rows': []},
}


def build():
    import examination_additions_20261112 as splits  # the modality filter and the row cloning written for the splits
    investigations = {}
    for identifier, page in PAGES.items():
        rows, seen, guide, teaching = [], set(), page.get('guide'), page.get('teaching')
        for position, base in enumerate(page['from']):
            form_id, sections = splits.compiled_rows(base)
            if position == 0:
                guide = form_id
                teaching = base if base in splits.INVESTIGATIONS else next(
                    i.get('base_investigation_id') for f in splits.FORMS.values() for i in f['investigations'] if i['id'] == base)
            modality = page['modality'] if len(page['from']) == 1 else ('Radiography' if position == 0 else 'Ultrasound')
            for cloned in splits.source_rows(sections, modality):
                if cloned['label'] in page.get('drop', ()):
                    continue
                if page['modality'] == 'CT':  # marrow oedema is an MRI finding
                    for item in cloned['findings']:
                        item['text'] = item['text'].replace(' with [marrow oedema / no marrow oedema]', '')
                if position and cloned['id'] in seen:
                    cloned['id'] = 'ultrasound-' + cloned['id']
                    cloned['label'] = cloned['label'] + ' (ultrasound)' if cloned['label'] in {r['label'] for r in rows} else cloned['label']
                if cloned['id'] in seen:
                    continue
                seen.add(cloned['id'])
                rows.append(cloned)
        for authored in page['rows']:
            assert authored['id'] not in seen, (identifier, authored['id'])
            seen.add(authored['id'])
            rows.append(authored)
        rows.sort(key=lambda item: item['id'] != 'technique')  # the examination performed comes first
        if len(rows) < 3:
            raise SystemExit(f'{identifier}: too few rows')
        for position, authored in enumerate(rows):
            source = {'investigation_id': identifier, 'step_index': position}
            for item in authored['findings']:
                compiled = compile_statement(item['text'], kind='finding', label=item['label'], source=source)
                if any(slot['kind'] == 'context' for slot in compiled['slots']):
                    raise SystemExit(f'{identifier}/{authored["id"]}: unenumerated blank in {item["text"]!r}')
            if authored['normal'] and compile_statement(authored['normal'], kind='normal', source=source)['slots']:
                raise SystemExit(f'{identifier}/{authored["id"]}: a normal statement has slots')
        investigations[identifier] = {'guide_id': guide, 'title': page['title'], 'modality': page['modality'],
                                      'base_investigation_id': teaching, 'sections': rows}
    return {'version': '2026-11-30', 'sources': [*SOURCES, *LUMBAR_CT_SOURCES], 'investigations': investigations,
            'coverage': [{'investigation_id': identifier, 'expected_anatomy_ids': [r['id'] for r in item['sections']]}
                         for identifier, item in investigations.items()]}


def main():
    current = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else None
    # Once the catalogue holds these pages, the rows they were cloned from are read back from this file, not rebuilt.
    result = current if current and set(current['investigations']) == set(PAGES) else build()
    # Refresh the two lumbar pages while retaining independently edited rows of the other pages.
    lumbar = result['investigations']['ct.spine-lumbar']
    lumbar['sections'] = lumbar_ct_rows()
    lumbar['reviewed_at'] = '2026-12-03'
    lumbar['use_authored_normals'] = True
    coverage = next(entry for entry in result['coverage'] if entry['investigation_id'] == 'ct.spine-lumbar')
    coverage['expected_anatomy_ids'] = [section['id'] for section in lumbar['sections']]
    contrast = result['investigations']['mri.spine-lumbar-contrast']
    lumbar_mri_contrast.apply(contrast)
    for entry in result['coverage']:
        if entry['investigation_id'] == 'mri.spine-lumbar-contrast':
            entry['expected_anatomy_ids'] = [section['id'] for section in contrast['sections']]
    contrast['report_title'] = 'MRI lumbar spine'
    sources = {source['id']: source for source in result['sources']}
    sources[lumbar_mri_contrast.SOURCE['id']] = lumbar_mri_contrast.SOURCE
    sources.update((source['id'], source) for source in LUMBAR_CT_SOURCES)
    result['sources'] = list(sources.values())
    text = json.dumps(result, ensure_ascii=False, indent=1) + '\n'
    if not OUT.exists() or OUT.read_text(encoding='utf-8') != text:
        OUT.write_text(text, encoding='utf-8')
    for identifier, item in result['investigations'].items():
        print(f'{identifier}: {len(item["sections"])} rows, guide {item["guide_id"]}, teaching {item["base_investigation_id"]}')


if __name__ == '__main__':
    main()
