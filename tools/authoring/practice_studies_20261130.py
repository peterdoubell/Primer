"""Practice studies that pulled another study's text (review of every template, 2026-11-30).

Peter asked for a review of all templates. Read beside the practice's own normal report for each of its 176
studies, thirteen practice studies were answered by a Primer template written for a narrower question:

  CT brain                          the stroke protocol (CT angiogram and perfusion); the routine CT brain
                                    template existed and held only the "with contrast" titles
  CT brain with contrast            the template headed "CT brain without contrast", unenhanced technique
  MRI brain with contrast           the unenhanced MRI brain
  Pelvis and hip radiograph         hip arthroplasty
  CT neck                           cancer staging
  CT lumbar spine, CT thoracic spine   one "CT thoracic and lumbar spine, trauma"
  MRI thigh                         hamstring injury
  MRI lumbar spine with contrast    the postoperative spine
  Scaphoid radiograph               wrist trauma
  Ultrasound-guided drainage        the biopsy note
  Mammogram and breast ultrasound (bilateral and unilateral)   mammography alone

Each now has a template of its own, written from Primer's existing headings for the region and the practice's
normal report, and takes the practice's Prism titles. The narrower templates keep their own text and take titles
that name them. Their examination pages (selectable report rows) are built by examination_pages_20261130.py.

Writes:
  data/radiology/report-templates/practice-studies-20261130.json   the eleven fast templates
  data/radiology/report-templates/msk-lower.json                   hip arthroplasty is titled as the knee's and shoulder's are
  data/radiology/prism-titles.json and tools/authoring/practice_examinations.json   the titles and the practice map

Then: python3 tools/authoring/ultrasound_us_titles_20261130.py and python3 tools/authoring/rapid_dictation_20261130.py
Run from the repository root: python3 tools/authoring/practice_studies_20261130.py   (idempotent)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mri_protocols_20261130 import PROTOCOLS  # noqa: E402

DATA = ROOT / 'data' / 'radiology'
LIBRARY = DATA / 'report-templates'
OUT = LIBRARY / 'practice-studies-20261130.json'
IDENTIFIERS = ['ct.brain-contrast', 'mri.brain-contrast', 'xr.pelvis-hips', 'ct.neck', 'ct.spine-lumbar', 'ct.spine-thoracic',
               'mri.thigh', 'mri.spine-lumbar-contrast', 'xr.scaphoid', 'us.guided-drainage', 'mg.mammogram-ultrasound']

HIP_OLD = 'Pelvis and right hip radiographs / Pelvis and left hip radiographs'
HIP_NEW = 'Right hip arthroplasty radiographs / Left hip arthroplasty radiographs'

# Prism titles after the move: the practice's titles go to the study they name; a narrower study takes titles that name it.
TITLES = {
    'neuro.ct-brain-routine': ['CT brain', 'CT head', 'brain CT', 'head CT', 'CT of the brain', 'CT brain without contrast',
                               'non-contrast CT brain'],
    'ct.brain-contrast': ['CT brain with contrast', 'contrasted CT brain', 'CT brain pre and post contrast', 'CT head with contrast',
                          'post-contrast CT brain'],
    'ra.acute-stroke': ['CT brain stroke protocol', 'CT stroke', 'CT brain stroke', 'stroke CT', 'CT brain perfusion',
                        'CT brain and CT angiogram stroke'],
    'neuro.mri-brain-routine': ['MRI brain', 'MR brain', 'MRI head', 'brain MRI', 'MRI brain with diffusion', 'MRI brain limited',
                                'MRI brain without contrast'],
    'mri.brain-contrast': ['MRI brain with contrast', 'MRI brain pre and post contrast', 'contrasted MRI brain',
                           'MR brain with gadolinium', 'MRI brain with gadolinium'],
    'xr.pelvis-hips': ['pelvis and hip', 'hips', 'hips and pelvis', 'both hips'],
    'ra.hip-arthroplasty': ['hip replacement', 'hip arthroplasty', 'total hip replacement', 'THR', 'pelvis and hip arthroplasty'],
    'ct.neck': ['CT neck', 'CT soft tissue neck', 'neck CT', 'CT neck with contrast'],
    'ra.head-neck-malignancy': ['CT neck cancer staging', 'CT neck staging', 'CT neck tumour'],
    'ct.spine-lumbar': ['CT lumbar spine', 'CT l-spine', 'CT lumbosacral spine'],
    'ct.spine-thoracic': ['CT thoracic spine', 'CT t-spine', 'CT dorsal spine'],
    'ra.thoracolumbar-injury': ['CT thoracic and lumbar spine', 'CT spine trauma', 'CT thoracolumbar spine trauma'],
    'mri.thigh': ['MRI thigh', 'MRI upper leg', 'MRI femur', 'thigh MRI'],
    'ra.mri-hamstring': ['MRI hamstrings', 'MRI hamstring', 'MRI hamstring injury', 'MRI thigh hamstrings'],
    'mri.spine-lumbar-contrast': ['MRI lumbar spine with contrast', 'MRI lumbar spine pre and post contrast', 'MRI l-spine with contrast'],
    'msk.mri-spine-lumbar-postoperative': ['post-operative MRI lumbar spine', 'MRI lumbar spine postoperative', 'MRI lumbar spine post-op'],
    'xr.scaphoid': ['scaphoid', 'scaphoid views', 'wrist scaphoid views'],
    'ra.wrist-fractures': ['wrist trauma', 'wrist fracture'],
    'us.guided-drainage': ['ultrasound guided drainage', 'U/S guided drainage', 'abscess drainage', 'cyst drainage',
                           'percutaneous drainage', 'drain insertion'],
    'template:biopsy-safety-report': ['ultrasound guided biopsy', 'U/S guided biopsy', 'ultrasound guided FNA', 'U/S guided FNA',
                                      'fine needle aspiration', 'FNA', 'ultrasound guidance', 'U/S guidance', 'core biopsy',
                                      'ultrasound guided core biopsy', 'U/S guided core biopsy'],
    # The practice performs the two together and files every mammogram title under them; Prism writes ultrasound as U/S.
    'mg.mammogram-ultrasound': ['mammogram', 'mammography', 'bilateral mammogram', 'mammogram and ultrasound', 'mammogram with ultrasound',
                                'screening mammogram', 'diagnostic mammogram', 'unilateral mammogram', 'mammogram and breast ultrasound',
                                'single breast mammogram', 'unilateral mammogram and ultrasound', 'one breast mammogram',
                                'mammogram and U/S', 'mammogram with U/S', 'mammogram and U/S breast', 'mammogram and U/S breasts',
                                'mammogram and U/S breast/s', 'mammogram and breast U/S', 'unilateral mammogram and U/S'],
    'ra.mammography': ['mammogram only', 'mammography only', 'mammogram without ultrasound'],
}
PRACTICE = {
    'CT brain': 'neuro.ct-brain-routine', 'CT brain with contrast': 'ct.brain-contrast', 'MRI brain with contrast': 'mri.brain-contrast',
    'Pelvis and hip radiograph': 'xr.pelvis-hips', 'CT neck': 'ct.neck', 'CT lumbar spine': 'ct.spine-lumbar',
    'CT thoracic spine': 'ct.spine-thoracic', 'MRI thigh': 'mri.thigh', 'MRI lumbar spine with contrast': 'mri.spine-lumbar-contrast',
    'Scaphoid radiograph': 'xr.scaphoid', 'Ultrasound-guided drainage': 'us.guided-drainage',
    'Mammogram and breast ultrasound': 'mg.mammogram-ultrasound', 'Unilateral mammogram and breast ultrasound': 'mg.mammogram-ultrasound',
}

# A Prism title the practice files under several studies ("MRI PELVIS" is the female pelvis, the prostate, the rectum
# or a perianal fistula) was left to the practice's own templates, so that study opened with the practice's text and
# none of the house headings (Peter's photo of an MRI female pelvis, 2026-11-30). Each Primer template of those
# studies now carries the title as well, as the practice's do; Prism writes ultrasound as U/S.
SHARED = {
    'MRI pelvis': ['mri.female-pelvis', 'ra.mri-prostate', 'ra.mri-rectal-cancer', 'ra.mri-perianal-fistula'],
    **{title: ['us.abdomen-pelvis-female', 'us.abdomen-pelvis-male'] for title in (
        'ultrasound abdomen and pelvis', 'U/S abdomen and pelvis', 'abdominal and pelvic ultrasound', 'sonar abdomen and pelvis')},
    # Prism's "SKULL BASE TO SYMPH PUBIS/CONTRAST" (Peter, 2026-12-10: "should link to templates for either trauma
    # pan-scan or onco"): both templates are offered for it, and he picks one.
    **{title: ['ct.oncology-staging', 'ct.trauma-panscan'] for title in (
        'skull base to symph pubis/contrast', 'skull base to symph pubis')},
}

BONE_CT = 'Unenhanced; thin bone-kernel axial with sagittal and coronal reformats.'
LEVELS = ('T12-L1', 'L1-2', 'L2-3', 'L3-4', 'L4-5', 'L5-S1')


def existing():
    """The library's templates, without this script's own file."""
    templates = {}
    for path in sorted(LIBRARY.glob('*.json')):
        if path != OUT:
            templates.update(json.loads(path.read_text(encoding='utf-8'))['templates'])
    return templates


def borrowed(item, *headings):
    """Sections of an existing template, as (heading, subheading, normal, finding lines)."""
    by_heading = {section['heading']: section for section in item['sections']}
    return [(heading, by_heading[heading].get('group'), by_heading[heading]['normal'], by_heading[heading].get('options', []))
            for heading in headings]


def examinations():
    library = existing()
    ct_brain, mri_brain = library['neuro.ct-brain-routine'], library['neuro.mri-brain-routine']
    pelvis, hip, lumbar = library['xr.pelvis'], library['xr.hip'], library['ra.mri-lumbar-disc']
    neck, nodes = library['ra.mri-neck-spaces'], library['ct.neck-nodes']
    mammogram, breast = library['ra.mammography'], library['ra.ultrasound-breast']
    brain_rest = ('Basal ganglia and thalami', 'Brainstem and cerebellum', 'Ventricles and basal cisterns',
                  'Sulci and extra-axial spaces')
    return [
        {'id': 'ct.brain-contrast', 'title': 'CT brain with contrast',
         'technique': ('Unenhanced and post-contrast, skull base to vertex; brain and bone reconstructions.', []),
         'sections': [
             *borrowed(ct_brain, 'Cerebral hemispheres'),
             ('Enhancement', None, 'No abnormal parenchymal or meningeal enhancement.',
              ['[Ring / Solid / Nodular] enhancing lesion [ ] mm in the [ ].', '[Leptomeningeal / Pachymeningeal / Ependymal] enhancement [ ].']),
             *borrowed(ct_brain, *brain_rest, 'Sella and craniocervical junction'),
             ('Intracranial vessels', None, 'Normally opacified dural venous sinuses and major arteries.',
              ['Filling defect in the [superior sagittal / transverse / sigmoid / straight] sinus.', 'Aneurysm [ ] mm of the [ ].']),
             *borrowed(ct_brain, 'Orbits', 'Paranasal sinuses and mastoids'),
             ('Skull and scalp', None, 'No skull lesion or scalp abnormality.', ['[Fracture / Bone lesion / Scalp lesion] [ ].'])],
         'impression': 'Normal CT brain.'},
        {'id': 'mri.brain-contrast', 'title': 'MRI brain with contrast',
         'technique': ('Sagittal T1, axial T2 and FLAIR, DWI with ADC, SWI; 3D T1 before and after gadolinium.', []),
         'sections': [
             *borrowed(mri_brain, 'Cerebral hemispheres', 'Basal ganglia and thalami', 'Brainstem and cerebellum'),
             ('Enhancement', None, 'No abnormal parenchymal, meningeal or ependymal enhancement.',
              ['[Ring / Solid / Nodular] enhancing lesion [ ] mm in the [ ].',
               '[Leptomeningeal / Pachymeningeal / Ependymal / Cranial nerve] enhancement [ ].']),
             *borrowed(mri_brain, 'Diffusion and susceptibility', 'Ventricles and basal cisterns', 'Sulci and extra-axial spaces',
                       'Pituitary and sella', 'Corpus callosum and pineal region', 'Craniocervical junction'),
             ('Intracranial vessels', None, 'Normal intracranial flow voids. Patent dural venous sinuses.',
              ['[Aneurysm / Absent flow void / Malformation] [ ].', 'Filling defect in the [superior sagittal / transverse / sigmoid / straight] sinus.']),
             *borrowed(mri_brain, 'Orbits', 'Paranasal sinuses and mastoids', 'Skull and scalp')],
         'impression': 'Normal MRI brain.'},
        {'id': 'xr.pelvis-hips', 'title': 'Pelvis and hip radiographs', 'technique': None,
         'sections': [
             ('Pelvic ring', None, 'Intact. No pelvic fracture.', borrowed(pelvis, 'Pelvic ring')[0][3]),
             ('Proximal femora', None, 'No proximal femoral fracture.', borrowed(hip, 'Proximal femur')[0][3]),
             ('Hip joints', None, 'Preserved hip joint spaces. Normal femoral head contour.',
              ['[Right / Left / Bilateral] [osteoarthritis / avascular necrosis / cam morphology / acetabular dysplasia] [ ].']),
             *borrowed(pelvis, 'Sacroiliac joints and symphysis', 'Bones and soft tissues')],
         'impression': 'Normal pelvis and hip radiographs.'},
        {'id': 'ct.neck', 'title': 'CT neck with contrast', 'technique': (nodes['technique']['normal'], []),
         'sections': [
             *borrowed(neck, 'Nasopharynx', 'Oral cavity and oropharynx'),
             ('Hypopharynx and larynx', 'Pharynx and larynx', 'Normal. Patent airway.', borrowed(neck, 'Hypopharynx and larynx')[0][3]),
             *borrowed(neck, 'Parapharyngeal and masticator spaces', 'Carotid spaces', 'Retropharyngeal and perivertebral spaces',
                       'Parotid glands', 'Submandibular glands', 'Thyroid gland'),
             ('Lymph nodes', None, 'No cervical lymphadenopathy.', ['Level [ ] node, [ ] mm short axis, [necrotic / extranodal extension / round].']),
             *borrowed(nodes, 'Lung apices and bones')],
         'impression': 'Normal CT neck.'},
        {'id': 'ct.spine-lumbar', 'title': 'CT lumbar spine', 'technique': (BONE_CT, ['Portal venous phase after IV contrast.']),
         'sections': [
             ('Alignment', None, 'Normal lumbar alignment and lordosis.',
              ['[Anterolisthesis / Retrolisthesis] of [ ] on [ ], grade [1 / 2 / 3 / 4].', '[Scoliosis / Loss of lordosis] [ ].',
               'Transitional lumbosacral vertebra [ ].', 'Numbering is indeterminate on the available images.',
               'Finding at the [lowest / second-lowest / third-lowest] mobile disc space: [ ].']),
             ('Vertebrae', None, 'Normal vertebral heights. No fracture.',
              ['[Compression / Burst / Transverse process] fracture of [ ], [ ] percent height loss.', '[Lytic / Sclerotic] lesion in [ ].']),
             ('Pars and posterior elements', None, 'Intact pars interarticularis and posterior elements.',
              ['[Unilateral / Bilateral] pars defect at [ ].', '[Lamina / Pedicle / Transverse process / Spinous process / Articular process] fracture at [ ].']),
             ('Discs and canal', None, 'Preserved disc heights. No osseous central canal narrowing.',
              ['Level [ ]: disc [bulge / protrusion / extrusion] with [mild / moderate / severe] canal stenosis.',
               'Vacuum phenomenon and disc height loss at [ ].', 'Intrathecal root detail is limited on this CT.']),
             ('Foramina and facets', None, 'Patent neural foramina. Normal facet joints.',
              ['[Mild / Moderate / Severe] [right / left / bilateral] foraminal stenosis at [ ].', 'Facet arthropathy at [ ].']),
             ('Sacrum and sacroiliac joints', None, 'Normal.', ['[Sacral fracture / Sacroiliitis / Sacroiliac degenerative change] [ ].']),
             ('Paraspinal soft tissues', None, 'Normal.', ['[Paraspinal mass / Haematoma / Collection] [ ].']),
             ('Retroperitoneum', None, 'Normal visualised kidneys and aorta.', ['[Renal calculus / Hydronephrosis / Aortic aneurysm] [ ].'])],
         'impression': 'Normal CT lumbar spine.'},
        {'id': 'ct.spine-thoracic', 'title': 'CT thoracic spine', 'technique': (BONE_CT, ['Portal venous phase after IV contrast.']),
         'sections': [
             ('Alignment', None, 'Normal thoracic alignment and kyphosis.', ['[Kyphosis / Scoliosis / Listhesis] at [ ].']),
             ('Vertebrae', None, 'Normal vertebral heights. No fracture.',
              ['[Compression / Burst / Chance] fracture of [ ], [ ] percent height loss.', '[Lytic / Sclerotic] lesion in [ ].']),
             ('Posterior elements and costovertebral joints', None, 'Intact posterior elements. Normal costovertebral joints.',
              ['[Lamina / Pedicle / Spinous process / Transverse process] fracture at [ ].', 'Costovertebral [arthropathy / dislocation] at [ ].']),
             ('Discs and canal', None, 'No disc herniation or central canal stenosis.',
              ['Level [ ]: [protrusion / extrusion / calcified disc] with [mild / moderate / severe] canal stenosis.']),
             ('Foramina and facets', None, 'Patent neural foramina.', ['[Foraminal stenosis / Facet arthropathy] at [ ].']),
             ('Paraspinal soft tissues', None, 'Normal.', ['[Paraspinal mass / Haematoma / Collection] [ ].']),
             ('Posterior mediastinum and lungs', None, 'Normal visualised aorta, lungs and pleura.',
              ['[Pleural effusion / Aortic aneurysm / Lung lesion] [ ].'])],
         'impression': 'Normal CT thoracic spine.'},
        {'id': 'mri.thigh', 'title': 'MRI right thigh / MRI left thigh',
         'technique': ('Axial T1 and T2 fat-sat; coronal and sagittal STIR; skin marker at the site of symptoms.',
                       ['T1 fat-sat after gadolinium.']),
         'sections': [
             ('Femur', None, 'Normal femoral marrow signal. No stress injury.',
              ['[Stress reaction / Stress fracture / Focal lesion] of the femoral [neck / shaft / condyle], [ ] mm.']),
             ('Quadriceps', 'Muscles', 'Normal quadriceps muscles and tendon.',
              ['[Rectus femoris / Vastus] [strain / tear / contusion] at the [ ], [ ] mm.']),
             ('Hamstrings', 'Muscles', 'Normal hamstring muscles and tendons.',
              ['[Biceps femoris / Semitendinosus / Semimembranosus] [strain / tear / avulsion] at the [ ], [ ] mm.']),
             ('Adductors', 'Muscles', 'Normal adductor muscles.', ['Adductor [strain / tear / avulsion] at the [ ], [ ] mm.']),
             ('Hip and knee', None, 'Normal visualised hip and knee joints.', ['[Hip / Knee] [effusion / osteoarthritis] [ ].']),
             ('Nerves and vessels', None, 'Normal sciatic nerve and neurovascular bundles.',
              ['[Deep vein thrombosis / Sciatic nerve thickening / Vascular malformation] [ ].']),
             ('Soft tissues', None, 'No soft tissue mass or collection.',
              ['[Soft tissue mass / Collection / Haematoma / Cellulitis] [ ], [ ] mm.'])],
         'impression': 'Normal MRI thigh.'},
        {'id': 'mri.spine-lumbar-contrast', 'title': 'MRI lumbar spine with contrast',
         'technique': ('Sagittal T1, T2 and STIR; axial T2; sagittal and axial T1 fat-sat before and after gadolinium.', []),
         'sections': [
             *borrowed(lumbar, 'Alignment', 'Vertebrae', 'Conus and cauda equina', *LEVELS),
             ('Enhancement', None, 'No abnormal enhancement. No epidural collection.',
              ['[Discitis / Epidural abscess / Leptomeningeal enhancement / Enhancing nerve root] at [ ].',
               'Enhancing [intradural / epidural / vertebral] lesion [ ] mm at [ ].']),
             *borrowed(lumbar, 'Facet joints and ligamentum flavum', 'Sacrum and sacroiliac joints', 'Paraspinal soft tissues',
                       'Retroperitoneum')],
         'impression': 'Normal MRI lumbar spine.'},
        {'id': 'xr.scaphoid', 'title': 'Right scaphoid radiographs / Left scaphoid radiographs', 'technique': None,
         'sections': [
             ('Scaphoid', None, 'No scaphoid fracture.',
              ['[Waist / Proximal pole / Distal pole / Tubercle] fracture, displacement [ ] mm.', 'Humpback deformity [ ].',
               '[Nonunion / Avascular necrosis] of the scaphoid [ ].']),
             ('Distal radius and other carpal bones', None, 'No distal radius or other carpal fracture.',
              ['[Distal radius / Triquetral / Hamate / Lunate] fracture [ ].']),
             ('Carpal alignment', None, 'Normal carpal alignment and arcs. No scapholunate widening.',
              ['Scapholunate interval [ ] mm.', '[Perilunate / Lunate] dislocation [ ].']),
             ('Soft tissues', None, 'Preserved scaphoid fat stripe. No soft tissue swelling.',
              ['[Obliterated scaphoid fat stripe / Soft tissue swelling] [ ].'])],
         'impression': 'No scaphoid fracture.'},
        {'id': 'us.guided-drainage', 'title': 'Ultrasound-guided drainage',
         'technique': ('Ultrasound-guided drainage under local anaesthetic after informed consent.', []),
         'sections': [
             ('Collection', None, 'Collection identified with a safe access route.', ['Collection [ ] x [ ] mm in the [ ]; route via [ ].']),
             ('Procedure', None, 'Informed consent obtained. Time-out completed. Ultrasound-guided drain placement in the collection.',
              ['Drain [ ] Fr placed by [Seldinger / trocar] technique.', 'Needle aspiration only, [ ] G.']),
             ('Fluid', None, 'Fluid aspirated and sent for microscopy and culture.',
              ['Of [ ] mL [purulent / serous / blood-stained / bilious] fluid.']),
             ('Complications', None, 'No immediate complication.', ['[Haemorrhage / Bowel injury / Vasovagal episode] [ ].'])],
         'impression': 'Uncomplicated ultrasound-guided drainage.'},
        {'id': 'mg.mammogram-ultrasound', 'title': 'Mammogram and breast ultrasound',
         'technique': ('Two-view mammogram of each breast and ultrasound of the breast and axilla.', []),
         'sections': [
             *[(heading, 'Mammogram', normal, options) for heading, _, normal, options in
               borrowed(mammogram, 'Breast composition', 'Masses', 'Calcifications', 'Asymmetry and distortion', 'Skin, nipples and axillae')],
             *[(heading, 'Ultrasound', normal, options) for heading, _, normal, options in
               borrowed(breast, 'Breast', 'Vascularity and associated features', 'Axilla')],
             *borrowed(mammogram, 'BI-RADS')],
         'impression': 'No mammographic or sonographic evidence of malignancy (BI-RADS 1).'},
    ]


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


def template_text(exams):
    """The fast templates in the library's hand-formatted layout (as examination_additions_20261119.py writes it)."""
    blocks = []
    for exam in exams:
        sections = []
        for heading, group, normal, options in exam['sections']:
            head = ', '.join(f'"{key}": {dumps(value)}' for key, value in
                             (('heading', heading), ('group', group), ('normal', normal)) if value is not None)
            lines = (',\n' + ' ' * 21).join(dumps(option) for option in options)
            sections.append(f'        {{{head},\n         "options": [{lines}]}}')
        technique = ''
        if exam['technique']:
            normal, options = exam['technique']
            normal = PROTOCOLS.get(exam['id'], normal)  # an MRI's fuller protocol (mri_protocols_20261130.py)
            technique = (f'      "technique": {{"normal": {dumps(normal)},\n'
                         f'                    "options": [{", ".join(dumps(option) for option in options)}]}},\n')
        blocks.append(f'    "{exam["id"]}": {{\n      "title": {dumps(exam["title"])},\n'
                      f'      "radiograph": {dumps(exam["technique"] is None)},\n' + technique
                      + '      "sections": [\n' + ',\n'.join(sections) + '\n      ],\n'
                      f'      "impression": {dumps(exam["impression"])}\n    }}')
    return ('{\n  "schema": "primer.fast-report-templates/1",\n  "revision": "2026-11-30",\n  "templates": {\n'
            + ',\n'.join(blocks) + '\n  }\n}\n')


def with_drafts(text):
    """The file with any dictation text the rapid script has already written kept in place."""
    if not OUT.exists():
        return text
    current = json.loads(OUT.read_text(encoding='utf-8'))['templates']
    for identifier, item in current.items():
        if 'dictation' not in item:
            continue
        opening = f'    "{identifier}": {{\n'
        if opening not in text:
            continue
        draft = item['dictation']
        findings = ',\n'.join('          ' + dumps(line) for line in draft['findings'])
        block = ('      "dictation": {\n'
                 f'        "title": {dumps(draft["title"])},\n'
                 f'        "technique": {dumps(draft["technique"])},\n'
                 '        "findings": [\n' + findings + '\n        ]\n      },\n')
        start = text.index(opening) + len(opening)
        text = text[:start] + block + text[start:]
    return text


def rewrite_json(path, change):
    text = path.read_text(encoding='utf-8')
    data = json.loads(text)
    if json.dumps(data, ensure_ascii=False, indent=1) + '\n' != text:
        raise SystemExit(f'{path.name} is not in the expected layout')
    change(data)
    after = json.dumps(data, ensure_ascii=False, indent=1) + '\n'
    if after != text:
        path.write_text(after, encoding='utf-8')


def main():
    exams = examinations()
    assert [exam['id'] for exam in exams] == IDENTIFIERS
    text = with_drafts(template_text(exams))
    if not OUT.exists() or OUT.read_text(encoding='utf-8') != text:
        OUT.write_text(text, encoding='utf-8')
    # Hip arthroplasty names itself, as the knee and the shoulder arthroplasty radiographs do.
    path = LIBRARY / 'msk-lower.json'
    before = path.read_text(encoding='utf-8')
    after = before.replace(dumps(HIP_OLD), dumps(HIP_NEW))
    if after != before:
        path.write_text(after, encoding='utf-8')

    def titles(data):
        owned = {title.lower(): identifier for identifier, names in data['titles'].items() for title in names}
        for identifier, names in TITLES.items():
            data['titles'][identifier] = list(names)
        seen = {}
        for identifier, names in data['titles'].items():
            for title in names:
                if seen.setdefault(title.lower(), identifier) != identifier:
                    raise SystemExit(f'{title!r} is owned by {seen[title.lower()]} and {identifier}')
        lost = set(owned) - set(seen)
        if lost:
            raise SystemExit(f'titles dropped: {sorted(lost)}')
        data['practice_studies'].update(PRACTICE)
        data['shared_titles'] = SHARED
    rewrite_json(DATA / 'prism-titles.json', titles)
    rewrite_json(ROOT / 'tools' / 'authoring' / 'practice_examinations.json', lambda data: data.update(PRACTICE))
    print(f'{len(exams)} practice study templates; {sum(len(names) for names in TITLES.values())} Prism titles placed')


if __name__ == '__main__':
    main()
