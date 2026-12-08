"""Export every performed study's report template as RadProof (M3GAN) template text.

Every template opens with the clinical history and the comparison, then the study name, as Peter asked
(2026-11-19). RadProof puts a template's first line in Prism's title slot, so Clinical history takes it:
  **__Clinical history:__** []  bold and underlined, each with a blank to fill
  **__Comparison:__** []
  **__<Study title>:__**       bold and underlined, in sentence case: no heading is all capitals
                               (Peter, 2026-11-19); {Side} where Prism supplies the side, radiograph{s}
                               for the views. The bar itself prints the first line in capitals.
  **__Protocol:__** / **__Technique:__**  MRI protocol or CT technique (no other modality has one)
  **__Findings:__**            after a protocol or technique; radiographs, ultrasound and
                               fluoroscopy run from the study title straight into their findings
  **__Impression:__** (dictation) or **__Conclusion:__** (normal report)
The dictation layout (--dictation) is the live one and differs: the study name first, then
**__Clinical history:__** [] and **__Comparison:__** [], a plain Protocol: or Technique: with a plain
Findings: after it (CT and MRI only), the findings, then **__Conclusion:__** [] and **__Recommendation:__** [].
Each of those four headings keeps its blank beside it: the bar leaves out a line that holds only a blank
and the heading above it (see dictation_text).
The normal-report layout writes one sentence per line. Every line reads on its own, adjective first: a
bare "Normal." under Spleen is written "Normal spleen.", and a line that two sections share takes its
heading ("Right vertebral artery: patent ..."). Headings under one subheading that are normal in the same
words are said once ("Intact intrinsic ligaments.", "Right carotid: no plaque or stenosis."). A section
that only restates the conclusion (stage, category) is left out.
A single-region radiograph says radiograph{s}: the bar adds the s for two or more views, which it reads
from Prism's title ("Right knee, two views").
RadProof markup: ** toggles bold, __ toggles underline; a short line ending in a colon is a heading.

Usage: python3 tools/authoring/radproof_export.py --dictation > radproof-templates.json
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from primer import report_templates as rt  # noqa: E402

DATA = ROOT / 'data' / 'radiology'
MULTI_REGION = {'ct.trauma-panscan', 'ct.oncology-staging', 'xr.acute-abdomen-series', 'ra.recist',
                'oncology.recist-follow-up', 'ra.ct-peritoneal-carcinomatosis', 'mg.mammogram-ultrasound'}
# Normal lines that say nothing without their heading.
BARE = {'Normal.', 'None.', 'Clear.', 'Intact.', 'Patent.', 'Preserved.', 'Not involved.'}
# One region, so one radiograph or several by the views Prism's title gives.
COUNTED = re.compile(r"^(?:\{Side\} )?[A-Za-z' -]+ radiographs?$")
VIEWS = re.compile(r', (?:PA and lateral|AP|supine)$')  # Prism's title gives the views
NAME = re.compile(r"^[A-Za-z0-9 ,()&+'.\-]{1,80}$")


# Sections that restate the conclusion in a normal report: the stage or the category.
SUMMARY = re.compile(r'^(?:[A-Za-z]{1,4}-RADS|(?:FIGO |Modified Bell )?[Ss]tage|Classification|Resectability'
                     r'|(?:[A-Za-z-]+ )?[Cc]ategory|Response assessment|Expression for therapy)$')
# "None." under these headings needs more than "No <heading>.".
NONE = {'Fractures': 'No fracture.', 'Strictures': 'No stricture.', 'Subdural collections': 'No subdural collection.',
        'Other pain generators': 'No other pain generator.', 'Lines and tubes': 'No lines or tubes.',
        'Satellite lesions and lymph nodes': 'No satellite lesion or lymphadenopathy.',
        'Joint and neurovascular bundle': 'No joint or neurovascular involvement.'}
PROPER = {'Graf', 'Agatston', 'Böhler', 'Lisfranc', 'Baker', 'Morton', 'Achilles', 'Hoffa', 'Meckel', 'Bosniak', 'Bern'}


def study_title(title):
    parts = title.split(' / ')
    if len(parts) >= 2 and parts[0].replace('Right', 'Left').replace('right', 'left') == parts[1]:
        if len(parts) > 2:  # right, left or both: one template serves all three, so it names no side
            return re.sub(r'\b[Rr]ight ', '', parts[0])
        return parts[0].replace('Right', '{Side}').replace('right', '{side}')
    return parts[0]


def lower_first(text):
    first = re.match(r"[\w'-]+", text).group()
    proper = first in PROPER or first.isupper() or any(c.isupper() or c.isdigit() for c in first[1:])
    return text if proper else text[0].lower() + text[1:]


def self_contained(heading, sentence):
    """A bare normal ("Normal.", "None.") as a sentence that names its subject."""
    if sentence not in BARE:
        return sentence
    if sentence in {'None.', 'Not involved.'}:
        return NONE.get(heading) or 'No ' + lower_first(heading).replace(' and ', ' or ') + '.'
    return f'{sentence[:-1]} {lower_first(heading)}.'


def findings(item, multi_region):
    """The normal findings, one sentence per line, each readable without its section heading.

    Headings under one subheading that are all normal in the same words are said once, of the
    subheading ("Intact intrinsic ligaments.", "Lumbar discs: no disc herniation ..."). In a
    multi-region study a subheading is the region, printed above its lines.
    """
    rows = []  # (label, line, always labelled); a row without a label is printed as it is
    for group, members in rt._blocks([section for section in item['sections']
                                      if multi_region or not SUMMARY.match(section['heading'])]):
        normals = [sentences(section['normal']) for section in members]
        if multi_region and not group:
            rows += [(None, line, False) for line in [members[0]['heading'], *normals[0]]]
            continue
        if multi_region:
            rows.append((None, group, False))
        elif group and len(normals[0]) == 1 and all(lines == normals[0] for lines in normals):
            rows.append((group, self_contained(group, normals[0][0]), normals[0][0] not in BARE))
            continue
        rows += [(section['heading'], self_contained(section['heading'], sentence), False)
                 for section, lines in zip(members, normals) for sentence in lines]
    shared = {line for label, line, _ in rows if label and sum(bool(other) and text == line for other, text, _ in rows) > 1}
    return [f'{label}: {lower_first(line)}' if label and (always or line in shared) else line for label, line, always in rows]


def is_radiograph(identifier, item):
    return rt.acquisition_heading(identifier, item) is None and 'radiograph' in item['title'].lower()


def counted(text):
    return re.sub(r'\bradiographs?\b', 'radiograph{s}', text)


def sentences(text):
    return [s if s.endswith('.') else s + '.' for s in re.split(r'(?<=\.)\s+(?=[A-Z])', text.strip()) if s]


# Every template opens with the clinical history and the comparison, then the study name (Peter, 2026-11-19).
# RadProof puts a template's first line in Prism's title slot, so Clinical history takes that line and the
# study name follows, a heading like the others.
HISTORY = ['**__Clinical history:__**', '[]', '', '**__Comparison:__**', '[]', '']
# Bold and underline only for headings (Peter's M3GAN layout, 2026-11-19): every section heading is both,
# as RadProof sets out a section heading; subheadings and the headings with a blank are plain.
# The dictation layout's own four headings, each with its blank beside it (see dictation_text).
OPENING = ['**__Clinical history:__** []', '', '**__Comparison:__** []', '']
CLOSING = ['**__Conclusion:__** []', '', '**__Recommendation:__** []']
SECTION = {name + ':': '**__' + name + ':__**' for name in ('Protocol', 'Technique', 'Findings', 'Impression', 'Recommendation')}


def title_heading(title):
    """The study name as a heading: bold, underlined and in sentence case, never all capitals (Peter, 2026-11-19)."""
    return '**__' + title + ':__**'


def dictation_text(item, acquisition, title):
    """The study name, then clinical history, comparison, the protocol or technique, the findings, conclusion and
    recommendation.

    The study name is the first line because the bar takes a template's first line for the study title. Each of the
    four section headings every report has is bold and underlined with its blank beside it, on one line: the bar
    leaves out a line that holds only a blank, and with it a heading that then has nothing under it (Peter's photos
    of an MRI shoulder, 2026-11-30, and a soft tissue ultrasound, 2026-12-01: the headings were stored, with the
    blank on the line below, and none reached Prism). Protocol, Technique and Findings are subheadings, typed plain
    (Peter: "protocol/findings subheadings should not be bolded"), and Findings stands only under a protocol or
    technique, to part the findings from it: an ultrasound or a radiograph has its findings straight under the
    comparison (Peter, 2026-12-01: "Findings subheading not required for ultrasound").

    Peter's photo of abdominal radiographs (2026-12-01) confirmed this form reaches Prism whole. His "goal state"
    (history and comparison first, each blank on the line below) replaced it that day, and on 2026-12-07 his photos
    of finger radiographs and a shoulder ultrasound showed the four headings dropped again although RadProof had
    stored them: he chose to switch every template back to this form ("Yes, switch all"). On 2026-12-08 he chose
    the history-first form once more ("Keep [] below"); his abdominal radiograph then lost its headings at F8
    alone, and he chose this form again ("Yes, switch now")."""
    draft = rt.render_dictation(item, acquisition)
    study = draft['text'].split('\n\n', 2)[2]
    closing = '\n\nImpression:\n[]\n\nRecommendation:\n[]'
    assert study.endswith(closing)
    study = study[:-len(closing)].split('\n')
    # A draft with a study name of its own keeps it; otherwise the name is the study title as this export writes
    # it, with {side} and radiograph{s}.
    name = draft['title'] if draft['title'] != item['title'] else title
    if acquisition:
        assert study[1] == acquisition + ':' and study[3:5] == ['', 'Findings:']
        body = [acquisition + ':', study[2], '', 'Findings:', *study[5:]]
    else:
        body = study[1:]
    return '\n'.join([title_heading(name), *OPENING, *body, '', *CLOSING])


# The practice's own templates that answer to the same Prism titles as one of Peter's (2026-12-08, Peter: "Yes,
# replace them", after asking that every template be "all the same"). A personal template with a practice
# template's name replaces it for his profile, so the one Peter template that reports each study takes the practice
# name; F8 then has only his layout to insert.
PRACTICE_NAMES = {
    'Abdominal and erect chest radiographs': 'xr.acute-abdomen-series',
    'Abdominal radiograph': 'xr.abdomen',
    'Acromioclavicular joint radiograph': 'xr.ac-joints',
    'Ankle radiograph': 'xr.ankle',
    'Ankle stress radiograph': 'xr.ankle-stress',
    'Bone age': 'xr.bone-age',
    'Bone densitometry': 'dxa.bone-densitometry',
    'Calcaneus radiograph': 'xr.calcaneus',
    'Cervical spine flexion and extension radiographs': 'xr.cervical-spine-flexion-extension',
    'Cervical spine radiograph': 'xr.spine-cervical',
    'Chest radiograph': 'ra.chest-radiography',
    'Clavicle radiograph': 'xr.clavicle',
    'Contrast enema': 'fl.contrast-enema',
    'CT abdomen and pelvis': 'ra.acute-abdomen',
    'CT abdomen and pelvis (multiphase)': 'ct.abdomen-multiphase',
    'CT angiogram of the brain': 'ct.angiogram-brain',
    'CT angiogram of the lower limbs': 'ct.angiogram-lower-limbs',
    'CT angiogram of the neck vessels': 'ct.angiogram-carotids',
    'CT angiogram of the upper limb': 'ct.angiogram-upper-limb',
    'CT aortogram': 'ra.ct-acute-aortic-syndrome',
    'CT brain': 'neuro.ct-brain-routine',
    'CT calcium score': 'ct.calcium-score',
    'CT chest': 'ra.ct-mediastinum',
    'CT chest high resolution': 'ra.hrct-lung',
    'CT chest, abdomen and pelvis': 'ct.chest-abdomen-pelvis',
    'CT neck': 'ct.neck',
    'CT pelvis': 'ct.pelvis',
    'CT sinuses': 'ct.sinuses',
    'CT skull base to pubic symphysis': 'ct.oncology-staging',
    'CT trauma (pan-scan)': 'ct.trauma-panscan',
    'Elbow radiograph': 'xr.elbow',
    'Facial bones radiograph': 'xr.facial-bones',
    'Femur radiograph': 'xr.femur',
    'Finger radiograph': 'xr.finger',
    'Foot radiograph': 'xr.foot',
    'Forearm radiograph': 'xr.forearm',
    'Hand radiograph': 'xr.hand',
    'Hip radiograph': 'xr.hip',
    'Humerus radiograph': 'xr.humerus',
    'Immigration chest radiograph': 'xr.chest-immigration',
    'Knee radiograph': 'xr.knee',
    'Lateral cephalogram': 'xr.cephalogram',
    'Lower leg radiograph': 'xr.tibia-fibula',
    'Lower limb alignment radiograph': 'xr.lower-limb-alignment',
    'Lumbar spine flexion and extension radiographs': 'xr.lumbar-spine-flexion-extension',
    'Lumbar spine radiograph': 'xr.spine-lumbar',
    'Mandible radiograph': 'xr.mandible',
    'MR angiogram of the brain': 'mri.angiogram-brain',
    'MR angiogram of the neck vessels': 'mri.angiogram-carotids',
    'MRI internal auditory canals': 'ra.tinnitus',
    'MRI liver and pancreas': 'ra.liver-masses',
    'MRI neck': 'ra.mri-neck-spaces',
    'MRI prostate': 'ra.mri-prostate',
    'MRI rectum': 'ra.mri-rectal-cancer',
    'Orbits radiograph': 'xr.orbits',
    'Pelvis and hip radiograph': 'xr.pelvis-hips',
    'Retrograde pyelogram in theatre': 'fl.retrograde-pyelogram',
    'Rib radiograph': 'xr.ribs',
    'Sacroiliac joint radiograph': 'xr.sacroiliac',
    'Sacrum and coccyx radiograph': 'xr.sacrum-coccyx',
    'Scaphoid radiograph': 'xr.scaphoid',
    'Scapula radiograph': 'xr.scapula',
    'Scoliosis radiograph': 'xr.scoliosis',
    'Sesamoid radiograph': 'xr.sesamoid',
    'Shoulder radiograph': 'xr.shoulder',
    'Sinuses radiograph': 'xr.sinuses',
    'Skull radiograph': 'xr.skull',
    'Soft tissue neck radiograph': 'xr.soft-tissue-neck',
    'Standing foot radiographs (both)': 'xr.standing-feet',
    'Standing knee radiographs (both)': 'xr.standing-knees',
    'Sternoclavicular joint radiograph': 'xr.sternoclavicular',
    'Sternum radiograph': 'xr.sternum',
    'Temporomandibular joint radiograph': 'xr.tmj',
    'Thoracic spine radiograph': 'xr.spine-thoracic',
    'Toe radiograph': 'xr.toe',
    'Ultrasound abdomen and pelvis (female)': 'us.abdomen-pelvis-female',
    'Ultrasound abdomen and pelvis (male)': 'us.abdomen-pelvis-male',
    'Ultrasound both lower limb veins': 'us.lower-limb-veins-bilateral',
    'Ultrasound breasts': 'ra.ultrasound-breast',
    'Ultrasound carotid Doppler': 'ra.carotid-obstruction',
    'Ultrasound infant hips': 'ra.ultrasound-ddh',
    'Ultrasound lower limb veins': 'us.venous-duplex-lower-limb',
    'Ultrasound neck': 'us.soft-tissue-neck',
    'Ultrasound neonatal brain': 'ra.ultrasound-neonatal-brain',
    'Ultrasound pelvis': 'ra.ultrasound-acute-gynaecology',
    'Ultrasound pleural space': 'ra.thoracic-ultrasound',
    'Ultrasound renal tract': 'us.renal-bladder',
    'Ultrasound-guided biopsy': 'template:biopsy-safety-report',
    'Wrist radiograph': 'xr.wrist',
}
# Practice templates whose study one of Peter's already reports under another name (or under the practice's own
# name for a related study, as his mammogram and breast ultrasound does): a copy of his template under
# the practice name hides the practice's own. A copy has no Prism titles of its own: his template keeps those.
PRACTICE_COPIES = {
    'Unilateral mammogram and breast ultrasound': 'mg.mammogram-ultrasound',
    'Mobile chest radiograph': 'ra.chest-radiography',
    'Ultrasound chest wall': 'msk.ultrasound-soft-tissue-mass',
    'Ultrasound lower limb soft tissues': 'msk.ultrasound-soft-tissue-mass',
    'Ultrasound upper limb soft tissues': 'msk.ultrasound-soft-tissue-mass',
}


def practice_copies(templates):
    """Copies of Peter's templates under the practice names in PRACTICE_COPIES."""
    by_id = {template['id']: template for template in templates}
    return [{'id': identifier, 'name': name, 'names': [], 'text': by_id[identifier]['text'], 'copy': True}
            for name, identifier in PRACTICE_COPIES.items()]


def export(*, dictation=False):
    library = rt.library()
    prism = json.loads((DATA / 'prism-titles.json').read_text())
    practice = {n['name'].lower(): n['name'] for n in json.loads((DATA / 'radproof-practice-library.json').read_text())['templates']}
    out, names = [], set()
    for identifier, item in library.items():
        if identifier in prism['not_performed_studies']:
            continue
        title = study_title(item['title'])
        name = title.replace('{Side} ', '').replace('{side} ', '')
        name = re.sub(r'[^A-Za-z0-9 ,()&+\'.\-]', ' ', name[0].upper() + name[1:]).replace('  ', ' ').strip()
        # A personal template with a practice template's name replaces it for that profile. Peter uses only his
        # own (2026-12-03): beside the practice's "MRI shoulder", his "MRI shoulder (Primer)" was passed over at F8.
        name = practice.get(name.lower(), name)
        name = {v: k for k, v in PRACTICE_NAMES.items()}.get(identifier, name)
        base, n = name, 2
        while name.lower() in names:
            name, n = f'{base} ({n})', n + 1
        names.add(name.lower())
        assert NAME.match(name), name
        impression = item['impression'] if isinstance(item['impression'], list) else [item['impression']]
        radiograph = is_radiograph(identifier, item)
        if radiograph and COUNTED.match(VIEWS.sub('', title)):
            title = VIEWS.sub('', title)
            title, impression = counted(title), [counted(line) for line in impression]
        lines = [*HISTORY, title_heading(title)]
        acquisition = rt.acquisition_heading(identifier, item)
        if acquisition:
            lines += [SECTION[acquisition + ':'], item['technique']['normal'], '']
        if not radiograph:
            lines.append(SECTION['Findings:'])
        lines += findings(item, identifier in MULTI_REGION)
        lines += ['', '**__Conclusion:__**', *impression]
        text = dictation_text(item, acquisition, title) if dictation else '\n'.join(lines)
        # A title the practice files under several studies is carried by each of them.
        shared = [shared_title for shared_title, owners in prism.get('shared_titles', {}).items() if identifier in owners]
        out.append({'id': identifier, 'name': name, 'names': [*prism['titles'][identifier], *shared], 'text': text})
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dictation', action='store_true', help='Export the editable dictation templates.')
    result = export(dictation=parser.parse_args().dictation)
    result += practice_copies(result)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(',', ':')))
    print(len(result), 'templates;', sum(len(t['names']) for t in result), 'Prism titles', file=sys.stderr)
