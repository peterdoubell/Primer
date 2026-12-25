"""Every structure a study is routinely reported on has a heading (tools/authoring/report_structures_20261117.py)."""
import json
import re
import sys
from pathlib import Path

from primer import report_templates as rt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'authoring'))
import radproof_export  # noqa: E402
import report_structures_20261117 as structures  # noqa: E402

PRISM = json.loads((ROOT / 'data/radiology/prism-titles.json').read_text())


def _performed():
    excluded = set(PRISM['not_performed_studies'])
    return {identifier: item for identifier, item in rt.library().items() if identifier not in excluded}


def _headings(identifier):
    return [section['heading'] for section in rt.library()[identifier]['sections']]


def _groups(identifier):
    return {group: [section['heading'] for section in members]
            for group, members in rt._blocks(rt.library()[identifier]['sections']) if group}


def test_the_templates_are_what_the_authoring_content_writes():
    blocks, specs = structures.parse(structures.CONTENT)
    assert len(specs) >= 170
    library = rt.library()
    for identifier, ops in specs.items():
        current = library[identifier]['sections']
        assert structures.build(identifier, current, structures.expand(ops, blocks)) == current, identifier


def test_no_heading_hides_structures_behind_a_collective_word():
    collective = {'Tendons', 'Ligaments', 'Nerves', 'Valves', 'Vascular', 'Access', 'Pelvic organs', 'Alternative findings'}
    hidden = re.compile(r'^(?:Other|Remaining)\b.*\b(?:organs|chest|abdomen)\b')
    for identifier, item in _performed().items():
        for section in item['sections']:
            heading = section['heading']
            assert heading not in collective and not hidden.search(heading), (identifier, heading)


def test_wrist_mri_lists_its_ligaments_under_intrinsic_and_extrinsic_subheadings():
    groups = _groups('msk.mri-wrist')
    assert groups['Intrinsic ligaments'] == ['Scapholunate ligament', 'Lunotriquetral ligament']
    assert groups['Extrinsic ligaments'] == [
        'Radioscaphocapitate ligament', 'Long and short radiolunate ligaments', 'Ulnolunate and ulnotriquetral ligaments',
        'Dorsal radiocarpal ligament', 'Dorsal intercarpal ligament']
    assert groups['Triangular fibrocartilage complex'] == [
        'Articular disc', 'Foveal and styloid attachments', 'Dorsal and volar radioulnar ligaments']
    assert [heading.split(' ')[0] for heading in groups['Extensor tendons']] == ['First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth']
    assert list(groups) == ['Bones and alignment', 'Joints', 'Intrinsic ligaments', 'Extrinsic ligaments',
                            'Triangular fibrocartilage complex', 'Extensor tendons', 'Flexor tendons', 'Nerves']
    headings = _headings('msk.mri-wrist')
    for structure in ('Scaphoid', 'Lunate', 'Distal radioulnar joint', 'Median nerve and carpal tunnel',
                      'Ulnar nerve and Guyon canal', 'Soft tissues'):
        assert structure in headings


def test_joint_studies_name_each_ligament_tendon_and_compartment():
    required = {
        'ra.mri-knee': ['Medial meniscus', 'Lateral meniscus', 'Anterior cruciate ligament', 'Posterior cruciate ligament',
                        'Medial collateral ligament', 'Lateral collateral ligament', 'Posterolateral corner',
                        'Quadriceps tendon', 'Patellar tendon', 'Medial compartment', 'Lateral compartment',
                        'Patellofemoral compartment', 'Popliteal fossa'],
        'ra.mri-shoulder': ['Supraspinatus tendon', 'Infraspinatus tendon', 'Subscapularis tendon', 'Teres minor tendon',
                            'Long head of biceps tendon', 'Superior labrum and biceps anchor', 'Anterior labrum',
                            'Posterior labrum', 'Glenohumeral joint', 'Acromioclavicular joint'],
        'ra.mri-elbow': ['Common extensor tendon', 'Common flexor tendon', 'Triceps tendon', 'Ulnar collateral ligament',
                         'Radial collateral ligament', 'Lateral ulnar collateral ligament', 'Annular ligament',
                         'Ulnar nerve', 'Median nerve'],
        'ra.mri-ankle': ['Anterior talofibular ligament', 'Calcaneofibular ligament', 'Posterior talofibular ligament',
                         'Deltoid ligament', 'Spring ligament', 'Tibialis posterior tendon', 'Peroneus longus tendon',
                         'Peroneus brevis tendon', 'Achilles tendon', 'Plantar fascia', 'Sinus tarsi', 'Talus'],
        'msk.mri-hip': ['Labrum', 'Articular cartilage', 'Ligamentum teres', 'Gluteus medius and minimus tendons',
                        'Iliopsoas tendon and bursa', 'Hamstring origin', 'Femoral head and neck'],
        'msk.ultrasound-wrist': ['First compartment (APL and EPB)', 'Sixth compartment (ECU)',
                                 'Median nerve and carpal tunnel', 'Dorsal scapholunate ligament'],
        'ra.ultrasound-shoulder': ['Long head of biceps tendon', 'Subscapularis tendon', 'Supraspinatus tendon',
                                   'Infraspinatus tendon', 'Teres minor tendon', 'Acromioclavicular joint'],
    }
    for identifier, structures_ in required.items():
        headings = _headings(identifier)
        for structure in structures_:
            assert structure in headings, (identifier, structure)


def test_every_study_of_a_region_lists_the_whole_region():
    regions = [
        (r'^CT abdomen and pelvis\b', ['liver', 'gallbladder', 'pancrea', 'spleen', 'adrenal', 'kidney', 'bladder',
                                       'bowel', 'periton', 'lung bases', 'bones']),
        (r'^(?:HRCT|Low-dose CT|CT) chest(?!, abdomen)', ['lung|nodule|interstitium', 'pleura', 'mediastin|lymph nodes',
                                                         'heart|pericardium', 'upper abdomen|adrenal', 'bones']),
        (r'^MRI brain(?! and spine)', ['ventricles', 'orbits', 'sinuses', 'skull']),
        (r'^MRI (?:lumbar|cervical) spine$', ['alignment', 'vertebrae', 'l4-5|c5-6', 'paraspinal']),
        (r'^Ultrasound abdomen(?: and pelvis, (?:fe)?male)?$', ['liver', 'gallbladder', 'bile ducts', 'pancreas', 'spleen',
                                                               'right kidney', 'left kidney', 'aorta']),
    ]
    matched = 0
    for identifier, item in _performed().items():
        headings = ' | '.join(section['heading'] for section in item['sections']).lower()
        for title, words in regions:
            if re.search(title, item['title']) and 'RECIST' not in item['title']:
                matched += 1
                for word in words:
                    assert re.search(word, headings), (identifier, word, headings)
    assert matched >= 30


def test_spine_mri_reports_every_disc_level():
    # A disc level is written one way, as Peter's own template writes it: C2-3 and L4-5, C7-T1 and L5-S1.
    assert _groups('ra.mri-lumbar-disc')['Lumbar discs'] == ['T12-L1', 'L1-2', 'L2-3', 'L3-4', 'L4-5', 'L5-S1']
    assert _groups('neuro.mri-spine-cervical')['Cervical discs'] == ['C2-3', 'C3-4', 'C4-5', 'C5-6', 'C6-7', 'C7-T1']
    for identifier, item in _performed().items():
        assert not re.search(r'\b([CTL])\d{1,2}-\1\d{1,2}\b', json.dumps(item['sections'])), identifier


def test_bilateral_and_multi_region_studies_group_their_headings():
    assert list(_groups('ct.trauma-panscan')) == ['Brain', 'Cervical spine', 'Chest', 'Abdomen and pelvis', 'Skeletal']
    assert list(_groups('ct.oncology-staging')) == ['Neck', 'Chest', 'Abdomen and pelvis']
    assert list(_groups('ct.angiogram-lower-limbs')) == ['Right leg', 'Left leg']
    assert _groups('ra.carotid-obstruction')['Right carotid'] == [
        'Right common carotid artery', 'Right internal carotid artery', 'Right external carotid artery']
    assert _groups('cardiology.echocardiography')['Valves'] == ['Aortic valve', 'Mitral valve', 'Tricuspid valve', 'Pulmonary valve']


def test_a_subheading_is_set_out_in_every_layout():
    report = rt.quick_report('msk.mri-wrist')
    assert report['headings'][:5] == ['Protocol', 'Findings', 'Bones and alignment', 'Distal radius and ulna', 'Scaphoid']
    # A study without text of its own lists its headings with a blank each, subheadings set apart.
    plain = {key: value for key, value in rt.library()['msk.mri-wrist'].items() if key != 'dictation'}
    assert ('\n\nIntrinsic ligaments:\nScapholunate ligament: []\nLunotriquetral ligament: []\n\nExtrinsic ligaments:\n'
            in rt.render_dictation(plain, 'Protocol')['text'])
    assert '\n\nIntrinsic ligaments:\nScapholunate ligament:\n• Intact.\nLunotriquetral ligament:\n• Intact.\n\n' in report['normal']
    assert 'Scapholunate ligament:\n• Intact.\n• [Partial / Complete] tear of the [volar / membranous / dorsal] component' in report['template']
    dictation = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    # RadProof sets out a part of a report in bold; the headings under it keep their blanks.
    # Bold and underline only for section headings: a subheading stands apart, plain.
    assert ('\n\nIntrinsic ligaments:\nScapholunate ligament: []\nLunotriquetral ligament: []\n\nExtrinsic ligaments:\n'
            in radproof_export.dictation_text(plain, 'Protocol', 'MRI {side} wrist'))
    # Since 2026-11-30 the wrist's own dictation lines are rapid text, each structure under its subheading.
    assert '\n[] scapholunate ligament.\nIntact lunotriquetral ligament.\n\nExtrinsic ligaments:\n' in dictation['msk.mri-wrist']
    # Every template opens with clinical history and comparison, then the study title: no heading is all capitals.
    assert dictation['msk.mri-wrist'].startswith(
        '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__MRI {side} wrist:__**\nProtocol:\n')
    library = rt.library()
    for identifier, text in dictation.items():
        lines = text.split('\n')
        # Clinical history and comparison open the template, each joined to its blank; the study name follows them.
        title = re.fullmatch(r'\*\*__(.+):__\*\*', lines[3]).group(1)
        assert lines[:3] == radproof_export.OPENING and lines[-3:] == radproof_export.CLOSING, identifier
        # Only a title that is acronyms throughout (CT KUB, FDG PET/CT) is in capitals.
        assert title != title.upper() or library[identifier]['title'] == library[identifier]['title'].upper(), title
    assert '\n\nFindings:\n' in dictation['msk.mri-wrist']
    lumbar = {key: value for key, value in rt.library()['ra.mri-lumbar-disc'].items() if key != 'dictation'}
    assert ('\n\nLumbar discs:\nT12-L1: []\nL1-2: []\nL2-3: []\nL3-4: []\nL4-5: []\nL5-S1: []\n\n'
            in radproof_export.dictation_text(lumbar, 'Protocol', 'MRI lumbar spine'))
    for text in dictation.values():
        assert '[ ]' not in text
        # Bold and underline only for section headings, each a whole line; everything else is plain.
        headings = [line for line in text.split('\n') if '**' in line or '__' in line]  # not T2*
        assert all(re.fullmatch(r'\*\*__[^_*]+:__\*\*(\x0b\[\])?', line) for line in headings), headings
        assert {'**__Clinical history:__**\x0b[]', '**__Comparison:__**\x0b[]', '**__Conclusion:__**\x0b[]', '**__Recommendation:__**\x0b[]'} <= set(headings)
        assert '**__Impression:__**' not in headings  # one closing for every dictation template


def test_the_normal_report_says_a_group_once_when_all_of_it_is_normal():
    normal = {template['id']: template['text'] for template in radproof_export.export()}
    wrist = normal['msk.mri-wrist']
    assert ('Intact intrinsic ligaments.\nIntact extrinsic ligaments.\nIntact triangular fibrocartilage complex.\n'
            'Normal extensor tendons.\nNormal flexor tendons.\n') in wrist
    assert 'No scaphoid fracture, nonunion or avascular necrosis.' in wrist
    assert 'Lumbar discs: no disc herniation, canal stenosis or foraminal stenosis.' in normal['ra.mri-lumbar-disc']
    assert 'Coronary arteries: no plaque or stenosis.' in normal['ra.ct-coronary']
    assert 'Intact menisci.\nIntact cruciate ligaments.\n' in normal['ra.mri-knee']
    # A group that is not uniform keeps a line for each heading, and a proper noun keeps its capital.
    assert 'Intact peroneus longus tendon.\nIntact peroneus brevis tendon.\nIntact peroneal retinaculum.' in normal['ra.mri-ankle']
    assert 'Intact Achilles tendon.' in normal['ra.mri-ankle'] and 'Normal Hoffa fat pad.' in normal['ra.mri-knee']
    # A whole-body study prints each region above its own lines.
    lines = normal['ct.trauma-panscan'].split('\n')
    assert lines[lines.index('Cervical spine') + 1] == 'Intact craniocervical junction.'
    assert [line for line in lines if line in {'Brain', 'Cervical spine', 'Chest', 'Abdomen and pelvis', 'Skeletal'}] == [
        'Brain', 'Cervical spine', 'Chest', 'Abdomen and pelvis', 'Skeletal']


def test_ct_and_mri_of_the_same_organ_keep_their_own_vocabulary():
    for identifier, item in _performed().items():
        text = json.dumps(item['sections'], ensure_ascii=False)
        if re.search(r'\bCT\b|\bHRCT\b', item['title']):
            assert not re.search(r'marrow signal|opposed phase|T2 hyperintens|flow void', text), identifier
        if re.search(r'\bMRI\b|\bMRCP\b', item['title']):
            assert not re.search(r'\[ \] HU\b|hyperdense', text), identifier


def test_studies_of_one_kind_read_alike():
    # Every adult chest radiograph has the same headings, after any heading of its own question.
    chest = ['Lungs', 'Pleura', 'Heart and mediastinum', 'Hila', 'Diaphragm', 'Bones and soft tissues']
    for identifier in ('ra.chest-radiography', 'xr.chest-immigration', 'ra.tuberculosis', 'ra.cardiovascular-devices'):
        headings = _headings(identifier)
        start = headings.index('Lungs')
        assert headings[start:start + 6] == chest, identifier
    # A limb radiograph reports its bones before alignment and joints, and its soft tissues last.
    for identifier, item in _performed().items():
        if re.fullmatch(r'Right [a-z ]+ radiographs / Left [a-z ]+ radiographs', item['title']):
            headings = _headings(identifier)
            assert headings[-1].lower().endswith('soft tissues'), identifier
            if 'stress' not in identifier:
                assert not re.search(r'joint|alignment|mortise', headings[0], re.I), identifier
    # Every chest CT names the mediastinum, nodes, heart and great vessels as the general study does.
    old = {'Heart and great vessels', 'Mediastinum and lymph nodes', 'Lungs and pleura', 'Chest wall and bones',
           'Heart and aorta', 'Pulmonary arteries and heart', 'Mediastinum'}
    for identifier, item in _performed().items():
        if re.match(r'(?:HRCT|Low-dose CT|CT) chest(?!, abdomen)', item['title']):
            assert not old & set(_headings(identifier)), identifier
    # Spine injury: alignment and vertebrae first, the classification last.
    for identifier in ('ra.cervical-spine-injury', 'mri.cervical-spine-trauma', 'ra.thoracolumbar-injury',
                       'ra.thoracolumbar-fractures', 'mri.thoracolumbar-trauma'):
        headings = _headings(identifier)
        assert headings[:2] == ['Alignment', 'Vertebrae'] and headings[-1] == 'Classification', identifier
    # Every procedure records consent and time-out, and ends with its complications.
    for identifier, item in _performed().items():
        sections = {section['heading']: section for section in item['sections']}
        if 'Procedure' in sections:
            assert sections['Procedure']['normal'].startswith('Informed consent obtained. Time-out completed.'), identifier
            assert _headings(identifier)[-1] == 'Complications', identifier
    # CT and MRI of the brain name its parts alike.
    for identifier in ('neuro.ct-brain-routine', 'neuro.mri-brain-routine'):
        assert {'Brainstem and cerebellum', 'Ventricles and basal cisterns', 'Sulci and extra-axial spaces', 'Orbits',
                'Paranasal sinuses and mastoids', 'Skull and scalp'} <= set(_headings(identifier)), identifier


def test_one_name_for_one_set_of_structures():
    def parts(heading):  # the words, in any order: "Thyroid and salivary glands" is "Salivary and thyroid glands"
        return tuple(sorted(word for word in re.findall(r'[a-z0-9]+', heading.lower()) if word != 'and'))
    names = {}
    for item in _performed().values():
        for section in item['sections']:
            names.setdefault(parts(section['heading']), set()).add(section['heading'])
    assert [sorted(found) for found in names.values() if len(found) > 1] == []  # not "Bones and soft tissues" and "Soft tissues and bones"


def test_the_soft_tissue_neck_ultrasound_surveys_the_whole_neck():
    """Peter asked for it (2026-11-19): the general neck ultrasound, apart from the lymph node study."""
    assert _headings('us.soft-tissue-neck') == [
        'Area of concern', 'Parotid glands', 'Submandibular glands', 'Thyroid gland', 'Right neck', 'Left neck',
        'Vessels', 'Muscles and soft tissues']
    assert _groups('us.soft-tissue-neck') == {
        'Salivary and thyroid glands': ['Parotid glands', 'Submandibular glands', 'Thyroid gland'],
        'Lymph nodes': ['Right neck', 'Left neck']}
    # The practice's general neck titles choose it; the lymph node study keeps its own.
    assert {'ultrasound soft tissue neck', 'ultrasound neck', 'sonar neck'} <= set(PRISM['titles']['us.soft-tissue-neck'])
    assert PRISM['titles']['ra.cervical-lymph-nodes'] == ['ultrasound neck lymph nodes', 'U/S neck lymph nodes',
                                                       'ultrasound cervical lymph nodes', 'U/S cervical lymph nodes']
    assert PRISM['practice_studies']['Ultrasound neck'] == 'us.soft-tissue-neck'
    dictation = {template['id']: template for template in radproof_export.export(dictation=True)}
    neck = dictation['us.soft-tissue-neck']
    assert neck['name'] == 'Ultrasound neck'  # the practice's name, so it replaces the practice's own
    # Its dictation text is rapid text since 2026-11-30: the area of concern, then the normal neck already written.
    assert '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Ultrasound soft tissue neck:__**\nArea of concern = [].\nNormal parotid and submandibular glands.\n' in neck['text']
    # The click builder has the same structures, every finding enumerated.
    from primer.reporting_bridge import descriptor_forms
    investigation = next(i for form in descriptor_forms()['forms'].values() for i in form['investigations']
                         if i['id'] == 'us.soft-tissue-neck')
    assert investigation['modality'] == 'Ultrasound'
    assert [section['label'] for section in investigation['sections']][1:] == [
        'Area of concern', 'Parotid glands', 'Submandibular glands', 'Thyroid gland', 'Right neck', 'Left neck',
        'Vessels', 'Muscles and soft tissues']


def test_mri_cervical_spine_keeps_its_protocol_in_the_uniform_layout():
    """Peter's own template gave the protocol and the normal wording (photo, 2026-11-19); he then asked for
    uniformity throughout reports, the cervical spine upgraded where appropriate and its protocol unchanged."""
    item = rt.library()['neuro.mri-spine-cervical']
    protocol = 'Sagittal T1 and T2 weighted sequences. Axial T2 and T2* sequences. Right and left sagittal oblique T2 sequences.'
    assert item['technique']['normal'] == protocol
    assert _headings('neuro.mri-spine-cervical') == [
        'Alignment', 'Vertebrae', 'Posterior fossa and craniocervical junction', 'Spinal cord',
        'C2-3', 'C3-4', 'C4-5', 'C5-6', 'C6-7', 'C7-T1',
        'Facet and uncovertebral joints', 'Paraspinal soft tissues', 'Vertebral arteries and thyroid', 'Lung apices']
    # The same layout as every other MRI: Protocol, Findings, Impression and Recommendation.
    dictation = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    # Rapid text since 2026-11-30: its normal report already written under Findings, then a free line.
    assert dictation['neuro.mri-spine-cervical'].startswith(
        '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__MRI cervical spine:__**\nProtocol:\n'
        + protocol + '\n\nFindings:\n[] vertebral alignment.\n')
    assert dictation['neuro.mri-spine-cervical'].endswith('C7-T1: [] Canal AP diameter = [] mm.\n\n**__Conclusion:__**\x0b[]\n\n**__Recommendation:__**\x0b[]')
    # The normal report says what his template says, in his words.
    normal = {template['id']: template['text'] for template in radproof_export.export()}['neuro.mri-spine-cervical']
    for sentence in ('Normal vertebral body alignment.', 'Normal marrow and intervertebral disc signal.',
                     'Normal cord calibre and signal.\nNormal CSF signal.', 'Normal visualised posterior fossa structures.',
                     'Clear lung apices.', 'Cervical discs: no disc herniation, canal stenosis or foraminal stenosis.'):
        assert sentence in normal, sentence
    # Every MRI acquisition is headed Protocol.
    assert '\nProtocol:\nT2 in axial, sagittal and coronal planes' in dictation['ra.mri-prostate']
    assert not [identifier for identifier, text in dictation.items()
                if re.search(r'\bMRI?\b|\bMRCP\b', rt.library()[identifier]['title']) and '**__Technique:__**' in text]


def test_oncology_scans_state_the_practices_own_technique():
    """Peter's photos of the practice's oncology reports (2026-11-19) give the wording, kept word for word."""
    technique = lambda identifier: rt.library()[identifier]['technique']['normal']
    assert technique('ct.oncology-staging') == 'Arterial phase neck, chest and upper abdomen. Portal venous abdomen and pelvis.'
    for identifier in ('ra.recist', 'oncology.recist-follow-up', 'ra.ct-peritoneal-carcinomatosis'):
        assert technique(identifier) == 'Arterial phase chest and upper abdomen. Portal venous abdomen and pelvis.', identifier


def test_ct_chest_abdomen_and_pelvis_is_the_staging_scan_without_the_neck():
    """Peter asked for it (2026-11-19): the plain chest, abdomen and pelvis titles picked the RECIST lesion table,
    where the practice reports organ by organ."""
    library = rt.library()
    cap, staging = library['ct.chest-abdomen-pelvis'], library['ct.oncology-staging']
    assert cap['title'] == 'CT chest, abdomen and pelvis with contrast'
    assert cap['sections'] == [section for section in staging['sections'] if section.get('group') != 'Neck']
    assert list(_groups('ct.chest-abdomen-pelvis')) == ['Chest', 'Abdomen and pelvis']
    assert _headings('ct.chest-abdomen-pelvis')[-2:] == ['Bones', 'Target lesions']
    # The practice's technique, word for word, and the neck added for the staging scan.
    assert cap['technique']['normal'] == 'Arterial phase chest and upper abdomen. Portal venous abdomen and pelvis.'
    assert staging['technique']['normal'] == 'Arterial phase neck, chest and upper abdomen. Portal venous abdomen and pelvis.'
    # The plain titles choose it; the RECIST baseline table keeps titles that name it.
    assert {'CT chest abdomen and pelvis', 'CT CAP'} <= set(PRISM['titles']['ct.chest-abdomen-pelvis'])
    assert PRISM['titles']['ra.recist'] == ['CT chest abdomen and pelvis RECIST baseline', 'CT CAP baseline']
    assert PRISM['practice_studies']['CT chest, abdomen and pelvis'] == 'ct.chest-abdomen-pelvis'
    dictation = {template['id']: template for template in radproof_export.export(dictation=True)}
    assert dictation['ct.chest-abdomen-pelvis']['name'] == 'CT chest, abdomen and pelvis'  # the practice's name
    assert dictation['ct.chest-abdomen-pelvis']['text'].startswith(
        '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__CT chest, abdomen and pelvis with contrast:__**\n'
        'Technique:\nArterial phase chest and upper abdomen. Portal venous abdomen and pelvis.\n\n'
        'Findings:\nChest:\nNo pulmonary nodule, mass or consolidation.\nNo pleural or pericardial effusion.\n')
    # The click builder has a row for each heading and takes the same technique by default.
    from primer.reporting_bridge import descriptor_forms
    investigation = next(i for form in descriptor_forms()['forms'].values() for i in form['investigations']
                         if i['id'] == 'ct.chest-abdomen-pelvis')
    assert investigation['modality'] == 'CT'
    assert [section['label'] for section in investigation['sections']][1:] == _headings('ct.chest-abdomen-pelvis')
    assert investigation['report_protocol']['standard_text'] == cap['technique']['normal']


def test_the_trauma_panscan_follows_peters_own():
    """Peter's own panscan template (photo, 2026-11-20): its regions, what each reports and its wording, in the
    uniform layout."""
    item = rt.library()['ct.trauma-panscan']
    cap = rt.library()['ct.chest-abdomen-pelvis']['technique']['normal']
    assert item['technique']['normal'] == 'Uncontrasted brain and cervical spine. ' + cap
    assert _groups('ct.trauma-panscan') == {
        'Brain': ['Brain parenchyma', 'Haemorrhage', 'Ventricles and basal cisterns', 'Orbits',
                  'Paranasal sinuses and mastoids', 'Skull and facial bones'],
        'Cervical spine': ['Craniocervical junction', 'Cervical alignment', 'Cervical vertebrae', 'Prevertebral soft tissues'],
        'Chest': ['Airways', 'Mediastinum and aorta', 'Heart and pericardium', 'Pleura', 'Lungs', 'Diaphragm'],
        'Abdomen and pelvis': ['Liver', 'Gallbladder and bile ducts', 'Pancreas and spleen', 'Adrenal glands, kidneys and bladder',
                               'Stomach and bowel', 'Peritoneum and retroperitoneum', 'Abdominal vessels'],
        'Skeletal': ['Sternum and ribs', 'Shoulder girdles', 'Thoracic and lumbar spine', 'Pelvis and hips'],
    }
    assert _headings('ct.trauma-panscan')[-1] == 'Lines and devices'
    # The normal report reads as his does, region by region.
    normal = {template['id']: template['text'] for template in radproof_export.export()}['ct.trauma-panscan']
    for block in ('Brain\nNormal grey-white differentiation.\nNormal midline and posterior fossa structures.\n',
                  'Normal orbital contents.\nClear paranasal sinuses and mastoids.\nNo craniofacial fracture.\n',
                  'Cervical spine\nIntact craniocervical junction.\nNormal vertebral alignment.\nNo fracture or dislocation.\n'
                  'No prevertebral soft tissue swelling.\n',
                  'Chest\nMajor airways patent and undisplaced.\nNo major vascular injury.\n',
                  'No pneumothorax or haemothorax.\nNo pulmonary contusion.\n',
                  'Abdomen and pelvis\nNo focal liver lesion or contour irregularity.\n',
                  'Normal pancreas and spleen.\nNormal adrenal glands, kidneys and bladder.\nNo gastric or bowel wall thickening.\n'
                  'No haemoperitoneum or pneumoperitoneum.\n',
                  'Skeletal\nNo sternal or rib fracture.\nShoulder joints intact.\n', 'No pelvic or hip fracture.\n'):
        assert block in normal, block
    # The practice calls it a panscan, and that title chooses it.
    assert {'panscan', 'pan-scan', 'CT panscan', 'trauma panscan'} <= set(PRISM['titles']['ct.trauma-panscan'])
    # The click builder takes the same technique by default.
    from primer.reporting_bridge import descriptor_forms
    investigation = next(i for form in descriptor_forms()['forms'].values() for i in form['investigations']
                         if i['id'] == 'ct.trauma-panscan')
    assert investigation['report_protocol']['standard_text'] == item['technique']['normal']


def test_densitometry_keeps_peters_line_for_each_site():
    """Peter's own densitometry template (photo, 2026-11-20): the sites he reports, each with his line to fill, in
    the uniform layout."""
    import densitometry_dictation_20261120 as densitometry
    identifier = 'dxa.bone-densitometry'
    item = rt.library()[identifier]
    assert _headings(identifier) == ['Spine', 'Left hip', 'Left neck of femur', 'Right hip', 'Right neck of femur', 'Forearm']
    assert not _groups(identifier)
    # The library holds what the script writes: one dictation line for each heading, in the same order.
    text = densitometry.PATH.read_text(encoding='utf-8')
    assert densitometry.rewrite(text) == text
    assert item['dictation'] == densitometry.draft(item)
    assert item['technique']['normal'] == item['dictation']['technique'] == densitometry.TECHNIQUE
    value = 'BMD = []. T-score = []. Classification = [].'
    lines = '\n'.join([*(f'{site}: {value}' for site in _headings(identifier)[:-1]), f'Forearm: side = []. {value}', '[]'])
    # The uniform layout around his lines: history, comparison, study name, then impression and recommendation.
    assert rt.quick_report(identifier)['dictation']['text'] == (
        'Clinical history:\n[]\n\nComparison:\n[]\n\nBone densitometry (DXA)\n' + lines
        + '\n\nImpression:\n[]\n\nRecommendation:\n[]')
    exported = {template['id']: template for template in radproof_export.export(dictation=True)}[identifier]
    assert exported['name'] == 'Bone densitometry'  # the practice's name
    assert exported['text'] == (
        '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Bone densitometry (DXA):__**\n' + lines
        + '\n\n**__Conclusion:__**\x0b[]\n\n**__Recommendation:__**\x0b[]')
    # The fast template offers the same line under every heading; the forearm's names its side.
    assert all(section['options'][0] == 'BMD = [ ], T-score = [ ] ([ ]).' for section in item['sections'][:-1])
    assert item['sections'][-1]['options'] == ['[Right / Left] forearm: BMD = [ ], T-score = [ ] ([ ]).']
    # A normal T-score is -1.0 or above (WHO).
    assert all(section['normal'] == f"{section['heading']} T-score at or above -1.0." for section in item['sections'])


def test_prism_writes_ultrasound_as_u_s():
    """Peter's Prism titles read "U/S BREAST/S" (2026-11-30): every "ultrasound ..." title has its "U/S ..." twin."""
    import ultrasound_us_titles_20261130 as titles
    text = titles.PATH.read_text(encoding='utf-8')
    assert titles.rewrite(text) == text
    owned = {title.lower() for names in PRISM['titles'].values() for title in names}
    for names in PRISM['titles'].values():
        for title in names:
            if title.lower().startswith('ultrasound '):
                assert 'u/s ' + title.lower()[len('ultrasound '):] in owned, title
    assert {'U/S breast', 'U/S breasts', 'U/S breast/s'} <= set(PRISM['titles']['ra.ultrasound-breast'])
    assert {'U/S abdomen', 'U/S whole abdomen inc pelvis'} <= set(PRISM['titles']['us.abdomen'])
    assert 'U/S thyroid' in PRISM['titles']['ra.ultrasound-thyroid']


def test_abdomen_and_thyroid_ultrasound_keep_peters_rapid_reporting_text():
    """Peter's existing templates for these two (2026-11-30): the normal report already written, a blank only where a
    measurement or a finding goes, inside the uniform layout."""
    import rapid_dictation_20261130 as rapid
    for path in rapid.LIBRARY.glob('*.json'):
        text = path.read_text(encoding='utf-8')
        assert rapid.rewrite(text) == text, path.name
    library = rt.library()
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    for identifier in rapid.IDENTIFIERS:
        item = library[identifier]
        lines = rapid.lines(identifier, item)
        assert item['dictation'] == rapid.draft(identifier, item)
        body = '\n'.join(lines)
        assert item['dictation']['title'] == item['title']  # Primer shows the title; the export writes {side}
        title = radproof_export.study_title(item['title'])
        assert rt.quick_report(identifier)['dictation']['text'] == (
            f"Clinical history:\n[]\n\nComparison:\n[]\n\n{item['title']}\n{body}\n\nImpression:\n[]\n\nRecommendation:\n[]")
        assert exported[identifier] == (
            f"**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__{title}:__**\n{body}"
            '\n\n**__Conclusion:__**\x0b[]\n\n**__Recommendation:__**\x0b[]')
    assert 'The right kidney measures [] mm, the left [] mm in bipolar length.' in exported['us.abdomen']
    assert 'The right lobe measures [] x [] x [] mm.' in exported['ra.ultrasound-thyroid']
    # The remaining ultrasound studies take their own normal report and a free line.
    assert len(rapid.REMAINING) == 33 and not set(rapid.REMAINING) & set(rapid.TEXT)
    # Studies that report measurements have a blank for each.
    assert 'Crown-rump length = [] mm. Heart rate = [] bpm.' in exported['us.early-pregnancy']
    assert 'Right renal artery: patent. Peak systolic velocity = [] cm/s. Renal-aortic ratio = [].' in exported['us.renal-doppler']
    assert 'ICA/CCA ratio = [].' in exported['ra.carotid-obstruction']
    # A CT or an MRI has a blank where its normal line is about something the report measures; every such line is in use.
    used = {line for identifier, item in library.items() if rt.acquisition_heading(identifier, item) and rapid.rapid(identifier, item)
            for line in rapid.lines(identifier, item)}
    # The measured wording replaced the plain one; the studies rewritten in Peter's style (2026-12-11) word their own.
    assert not set(rapid.CT_MRI_MEASURES) & used
    assert ('L4-5: no disc herniation or foraminal stenosis. Canal AP diameter = [] mm.\nL5-S1: no disc herniation' in exported['mri.spine-lumbar-contrast']
            and 'C7-T1: [] Canal AP diameter = [] mm.\n' in exported['neuro.mri-spine-cervical'])
    seen = {line for identifier, item in library.items() if item['radiograph'] and rapid.rapid(identifier, item)
            for line in rapid.lines(identifier, item)}
    # As for CT and MRI: the studies rewritten in Peter's style (2026-12-11) word their own measured lines.
    assert not set(rapid.XR_MEASURES) & seen
    assert 'Cobb angle = [] degrees.' in exported['xr.scoliosis'] and 'Acromiohumeral interval = [] mm.' in exported['xr.shoulder']
    assert ('LVEDD = [] mm. LVESD = [] mm. IVSd = [] mm. LVPWd = [] mm.\n' in exported['cardiology.echocardiography']
            and 'Ejection fraction = [] %.' in exported['cardiology.echocardiography']
            and 'Estimated pulmonary artery systolic pressure = [] mmHg.\n[]\n' in exported['cardiology.echocardiography'])
    assert 'Right internal carotid stenosis = [] % (NASCET).' in exported['ct.angiogram-carotids'] and 'RV/LV ratio = [].' in exported['ra.pulmonary-hypertension']
    assert 'Left internal carotid stenosis = [] % (NASCET).' in exported['mri.angiogram-carotids']
    assert 'Agatston score = [].' in exported['ct.calcium-score'] and 'Ascending aorta = [] mm.' in exported['ra.thoracic-aorta-measurement']
    assert 'Normal compressible appendix. Diameter = [] mm. No appendicolith.\n' in exported['ra.appendicitis']
    assert 'Cross-sectional area = [] mm².' in exported['msk.ultrasound-wrist']
    assert 'The cord terminates at []. Normal cord pulsation.\n' in exported['ra.ultrasound-neonatal-spine']
    assert all('[]' in '\n'.join(rapid.lines(identifier, library[identifier])[:-1]) for identifier in rapid.MEASURES)
    assert 'Basilar artery: mean flow velocity = [] cm/s.' in exported['us.transcranial-doppler']
    assert 'Left hip:\n[] femoral head.\nAlpha angle = [] degrees. Beta angle = [] degrees.' in exported['ra.ultrasound-ddh']
    listed = {identifier for identifier, item in _performed().items()
              if re.search(r'ltrasound|Doppler|duplex', item['title']) and 'dictation' not in item}
    assert not listed
    assert ('**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Ultrasound {side} ankle:__**\nLateral ligaments:\n[] anterior talofibular ligament.\n' in exported['msk.ultrasound-ankle']
            and exported['msk.ultrasound-ankle'].endswith('No ganglion cysts, soft tissue masses or collections.\n[]\n\n**__Conclusion:__**\x0b[]\n\n**__Recommendation:__**\x0b[]'))
    assert '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Ultrasound {side} knee:__**\nAnterior knee:\nIntact quadriceps and patellar tendons.\n' in exported['msk.ultrasound-knee']
    assert ('**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Ultrasound {side} shoulder:__**\nRotator cuff:\n[] supraspinatus tendon.\n'
            in exported['ra.ultrasound-shoulder'])
    assert 'No cervical lymphadenopathy.\nPatent carotid arteries and internal jugular veins.\n' in exported['us.soft-tissue-neck']
    assert 'Normal epididymides and spermatic cords.\nNo hydrocele or varicocele.\n' in exported['us.scrotum-adult']
    assert ('Normal uterus. Endometrial thickness = [] mm.\nNormal right ovary. Volume = [] mL.\nNormal left ovary. Volume = [] mL.\n'
            'No adnexal masses or free fluid.\nNormal urinary bladder.\n[]\n' in exported['ra.ultrasound-acute-gynaecology'])
    assert ('**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Ultrasound kidneys and bladder:__**\nThe right kidney measures [] mm, the left [] mm in bipolar length.\n'
            in exported['us.renal-bladder'])
    assert '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Ultrasound breast:__**\n[]\nNormal fibroglandular tissue.\nNo breast masses or duct dilatation.\n' in exported['ra.ultrasound-breast']
    # Abdomen and pelvis, female and male, take the abdomen's text with the pelvic organs after the bladder.
    for identifier, lines in rapid.PELVIS.items():
        assert [line for line in rapid.TEXT[identifier] if line not in lines] == rapid.TEXT['us.abdomen']
    assert ('Normal urinary bladder.\nNormal uterus. Endometrial thickness = [] mm.\nNormal ovaries.\nNo abdominopelvic'
            in exported['us.abdomen-pelvis-female'])
    assert 'Normal urinary bladder.\nNormal prostate. Prostate volume = [] mL.\nNo abdominopelvic' in exported['us.abdomen-pelvis-male']
    assert '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Ultrasound abdomen and pelvis, female:__**\nNo focal liver lesion or contour irregularity.\n' in exported['us.abdomen-pelvis-female']


def test_every_rapid_text_has_one_format():
    """Peter, 2026-11-30: "bring uniformity in standard and format to all templates". One format for the dictation
    lines of every performed study (tools/authoring/rapid_dictation_20261130.py)."""
    import rapid_dictation_20261130 as rapid
    library = rt.library()
    blank = re.compile(r'= \[\]|measures \[\]|the left \[\]|\[\] x \[\]|x \[\] mm|at \[\]|weeks \[\] days|, \[\] (?:cm/s|mm|degrees) on|, \[\] on the left')
    studies = [identifier for identifier, item in library.items() if rapid.rapid(identifier, item)]
    assert len(studies) >= 300
    for identifier in studies:
        lines = rapid.lines(identifier, library[identifier])
        if identifier in rapid.OWN_REPORT:
            continue  # Peter's own findings, word for word (2026-12-10)
        assert lines[-1] == '[]' and lines.count('[]') == 1, identifier  # one free line, last
        groups = {section.get('group') for section in library[identifier]['sections']}
        for line in lines[:-1]:
            where = (identifier, line)
            if line == '':
                continue  # a subheading's lines stand apart as a paragraph
            region = (identifier in radproof_export.MULTI_REGION or line[:-1] in groups) and line.endswith(':') and '[]' not in line
            assert line.endswith('.') or region, where  # a sentence, or a region of a whole-body study
            assert not re.search(r'\bml\b', line) and not re.search(r'\bNo\b[^.]*\b(?:lesions|fractures)\b', line), where
            rest = line
            while blank.search(rest):
                rest = blank.sub('', rest)
            assert '[]' not in rest, where  # a measurement reads "<what> = [] <unit>"
    # The only performed study outside this script is densitometry, whose own script writes the same format.
    assert {identifier for identifier in _performed() if identifier not in studies} == rapid.OWN_TEXT == {'dxa.bone-densitometry'}
    dxa = '\n'.join(library['dxa.bone-densitometry']['dictation']['findings']).split('\n')
    assert dxa[-1] == '[]' and all(line.endswith('.') and '[]' not in blank.sub('', line) for line in dxa[:-1])
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    # In Peter's style since 2026-12-11.
    assert ('Informed consent obtained. Time-out completed.\nUltrasound-guided paracentesis at the marked site.\n'
            'Fluid appearance = []. Volume drained = [] mL. Sent for analysis.\nNo immediate complications.\n[]\n'
            in exported['us.paracentesis'])


def test_each_practice_study_is_answered_by_a_template_of_that_study():
    """Review of every template (Peter, 2026-11-30): read beside the practice's own normal reports, thirteen practice
    studies pulled the text of a narrower study. Each has its own template now (tools/authoring/practice_studies_20261130.py)."""
    import practice_studies_20261130 as practice
    import rapid_dictation_20261130 as rapid
    library = rt.library()
    assert practice.with_drafts(practice.template_text(practice.examinations())) == practice.OUT.read_text(encoding='utf-8')
    assert set(practice.IDENTIFIERS) <= set(library)
    for study, identifier in practice.PRACTICE.items():
        assert PRISM['practice_studies'][study] == identifier
    for identifier, names in practice.TITLES.items():
        assert PRISM['titles'][identifier][:len(names)] == names, identifier  # the U/S twins follow
    exported = {template['id']: template for template in radproof_export.export(dictation=True)}
    assert len(exported) == 332
    owner = {title.lower(): identifier for identifier in exported for title in PRISM['titles'][identifier]}
    # A plain CT brain is the routine study: no CT angiogram, no perfusion. The stroke protocol is asked for by name.
    routine = exported['neuro.ct-brain-routine']['text']
    assert owner['ct brain'] == owner['ct head'] == 'neuro.ct-brain-routine' and owner['ct stroke'] == 'ra.acute-stroke'
    # Peter's own CT brain (2026-12-11): no technique, his lines word for word.
    assert ('**__CT brain without contrast:__**\n[]\nThe surface sulci, basal cisterns and 4th ventricle are patent.\n' in routine
            and 'No craniofacial fractures or sinister bone lesions.\n[]\n\n**__Conclusion:__**' in routine and 'Technique:' not in routine)
    assert not re.search(r'perfusion|ASPECTS|angiogram|vessel occlusion', routine)
    # With contrast is its own study, with its own technique and an enhancement line.
    for identifier, name, line in (('ct.brain-contrast', 'CT brain with contrast', '[] enhancement.'),
                                   ('mri.brain-contrast', 'MRI brain with contrast', '[] enhancement.'),
                                   ('mri.spine-lumbar-contrast', 'MRI lumbar spine with contrast', 'No abnormal enhancement.')):
        text = exported[identifier]['text']
        assert owner[name.lower()] == identifier and f'**__{name}:__**' in text and line + '\n' in text, identifier
        assert re.search(r'post-?contrast|after gadolinium', text), identifier
    assert 'with contrast' not in ' '.join(exported['neuro.mri-brain-routine']['names'] + exported['neuro.ct-brain-routine']['names']).replace(
        'without contrast', '')
    # A pelvis and hip radiograph is of native hips; the arthroplasty template is named for what it reports.
    assert owner['pelvis and hip'] == owner['both hips'] == 'xr.pelvis-hips' and owner['hip replacement'] == 'ra.hip-arthroplasty'
    assert '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Pelvis and hip radiograph{s}:__**\nNo fractures or sinister bone lesions.\nPelvic ring intact.\n' in exported['xr.pelvis-hips']['text']
    assert 'arthroplasty' not in exported['xr.pelvis-hips']['text']
    assert '**__{Side} hip arthroplasty radiograph{s}:__**' in exported['ra.hip-arthroplasty']['text']
    # General studies of a region, not its cancer staging, trauma or hamstring protocol.
    assert owner['ct neck'] == 'ct.neck' and 'tumour' not in exported['ct.neck']['text']
    assert owner['ct lumbar spine'] == 'ct.spine-lumbar' and owner['ct thoracic spine'] == 'ct.spine-thoracic'
    assert '**__CT lumbar spine:__**' in exported['ct.spine-lumbar']['text'] and 'Normal facet joints.' in exported['ct.spine-lumbar']['text']
    assert '**__CT thoracic spine:__**' in exported['ct.spine-thoracic']['text']
    assert owner['mri thigh'] == 'mri.thigh' and '**__MRI {side} thigh:__**' in exported['mri.thigh']['text']
    assert owner['scaphoid'] == 'xr.scaphoid' and '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__{Side} scaphoid radiograph{s}:__**\nNo scaphoid fractures.\n' in exported['xr.scaphoid']['text']
    assert owner['abscess drainage'] == 'us.guided-drainage' and 'Drain size = [] Fr.' in exported['us.guided-drainage']['text']
    assert 'drain' not in ' '.join(exported['template:biopsy-safety-report']['names'])
    # Every mammogram title the practice uses is its combined study, in Peter's own words (2026-12-11).
    combined = exported['mg.mammogram-ultrasound']['text']
    assert owner['mammogram'] == owner['mammogram and ultrasound'] == owner['unilateral mammogram'] == 'mg.mammogram-ultrasound'
    assert ('**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__Mammogram and breast ultrasound:__**\n[]\n'
            'No breast masses, architectural distortion or pleomorphic calcification.\n[]\nNo skin thickening or nipple retraction.\n'
            'No mammographically occult lesions or adenopathy visualised on ultrasound.\n\n**__Conclusion:__**') in combined
    # His CT abdomen and pelvis: his technique and lines word for word (2026-12-11).
    assert ('**__CT abdomen and pelvis with contrast:__**\nTechnique:\nArterial phase upper abdomen, portal venous phase abdomen '
            'and pelvis.\n\nFindings:\nNo focal liver lesions or contour irregularity.\nNo intra or extrahepatic biliary dilatation. '
            '[] gallbladder.\nNormal pancreas and spleen.\nNormal adrenal glands, kidneys and urinary bladder.\n[]\nNo gastric or bowel '
            'wall thickening.\nNo abdominopelvic adenopathy.\nNo peritoneal deposits or ascites.\nThe lung bases are clear. No pleural '
            'effusion.\nNo cardiomegaly or pericardial effusion.\nNo sinister bone lesions.\n\n**__Conclusion:__**') in exported['ra.acute-abdomen']['text']
    assert rapid.TEXT['mg.mammogram-ultrasound'][7:11] == rapid.TEXT['ra.ultrasound-breast'][:4]
    # The narrower studies keep their own text and are still asked for by name.
    assert 'No hamstring' not in exported['mri.thigh']['text'] and owner['mri hamstrings'] == 'ra.mri-hamstring'
    assert owner['ct neck staging'] == 'ra.head-neck-malignancy' and owner['wrist trauma'] == 'ra.wrist-fractures'
    assert owner['post-operative mri lumbar spine'] == 'msk.mri-spine-lumbar-postoperative'
    assert owner['ct spine trauma'] == 'ra.thoracolumbar-injury'
    # A title the practice files under several studies ("MRI PELVIS") is carried by each Primer template of those studies,
    # so the study no longer opens with the practice's own text, without the house headings.
    assert PRISM['shared_titles'] == practice.SHARED
    # Prism's "SKULL BASE TO SYMPH PUBIS/CONTRAST" offers the oncology staging and the trauma pan-scan (Peter, 2026-12-10).
    assert practice.SHARED['skull base to symph pubis/contrast'] == ['ct.oncology-staging', 'ct.trauma-panscan']
    for title, owners in practice.SHARED.items():
        assert title.lower() not in owner and len(owners) > 1
        for identifier in owners:
            template = exported[identifier]
            assert title in template['names'], (title, identifier)
            assert re.match(r'\*\*__Clinical history:__\*\*\x0b\[\]\n\*\*__Comparison:__\*\*\x0b\[\]\n\n\*\*__[^\n]+:__\*\*\n', template['text'])
    female = exported['mri.female-pelvis']['text']
    assert '**__Clinical history:__**\x0b[]\n**__Comparison:__**\x0b[]\n\n**__MRI female pelvis:__**\nProtocol:\nSagittal T2. Axial and coronal T2, 4 mm,' in female and '\n\nFindings:\nNormal uterus and zonal anatomy.' in female
    # The lumbar spine with contrast reports every level, as the lumbar spine does.
    lumbar = [section for section in library['ra.mri-lumbar-disc']['sections']]
    contrast = [section for section in library['mri.spine-lumbar-contrast']['sections'] if section['heading'] != 'Enhancement']
    assert contrast == lumbar


def test_the_review_leaves_every_line_with_its_subject_and_said_once():
    """Review of every template (Peter, 2026-11-30): no line that lost its subject with its heading, nothing said twice,
    nothing a modality cannot show, and a blank where the report must give a value."""
    import rapid_dictation_20261130 as rapid
    library = rt.library()
    orphans = {'No invasion.', 'No slip.', 'No sagging.', 'No subluxation.', 'No displacement.', 'Patent, without stenosis.',
               'Normal flow voids.', 'Intact tendons.', 'Normal tendons.', 'No dilatation or filling defect.', 'A-line pattern.',
               'No other bone lesion.'}
    for identifier, item in library.items():
        if not rapid.rapid(identifier, item):
            continue
        lines = rapid.lines(identifier, item)
        where = (identifier, lines)
        assert not orphans & set(lines), where
        assert not re.search(r'^[A-Z][A-Za-z ]+: (?:no calcification|no focal or diffuse marrow lesion)\.$', '\n'.join(lines), re.M), where
        if identifier not in radproof_export.MULTI_REGION:
            # Once in each region: a two-sided study ("Right leg:", "Left leg:") says the same of each side.
            blocks, block = [], []
            for line in lines:
                if line.endswith(':') and '[]' not in line:
                    blocks.append(block)
                    block = []
                elif line and line != '[]':  # free lines may stand more than once
                    block.append(line)
            for said in [*blocks, block]:
                assert len(said) == len(set(said)), where
        text = '\n'.join(lines)
        if re.search(r'\bCT\b', item['title']):
            assert 'cord signal' not in text and 'marrow signal' not in text, where
        if item['radiograph']:
            assert 'oedema' not in text, where
        # Nothing the report must state is preset: breast density, skeletal maturity, a RECIST response.
        assert not re.search(r'Category [A-D]:|Skeletally mature|Complete response|No prior mammograms', text), where
    for identifier, changes in rapid.REFINE.items():
        if identifier in rapid.OWN_REPORT:
            continue  # rewritten in Peter's style (2026-12-11)
        lines = rapid.lines(identifier, library[identifier])
        for old, new in changes:
            assert old not in lines or old in [new, *(new if isinstance(new, list) else [])], (identifier, old)
    # A study whose report always ends in a category has a blank for it, last before the free line.
    for identifier, line in rapid.CATEGORY.items():
        assert rapid.lines(identifier, library[identifier])[-2:] == [line, '[]'], identifier
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    assert 'Sum of diameters = [] mm. Baseline = [] mm. Nadir = [] mm.\n' in exported['oncology.recist-follow-up']
    assert 'Overall response = [] (RECIST 1.1).' in exported['oncology.recist-follow-up']
    assert 'Risser grade = [].' in exported['xr.scoliosis'] and 'Breast density category = [].' in exported['ra.mammography']
    assert 'Right kidney length = [] mm.' in exported['mri.kidneys']
    assert 'Hip-knee-ankle angle = [] degrees on the right, [] degrees on the left.' in exported['xr.lower-limb-alignment']
    assert 'No acute or healing fractures.\nNo lytic or sclerotic bone lesions.\n' in exported['ra.child-abuse-imaging']  # the practice's myeloma survey too
    assert 'Normal cord signal' not in exported['ra.cervical-spine-injury'] and 'Normal cord signal.' in exported['mri.cervical-spine-trauma']
    # Procedures record what the practice's own notes record.
    assert 'Target = []. Safe access route identified.' in exported['ct.guided-biopsy']
    assert 'Level = []. Needle gauge = [].' in exported['fl.lumbar-puncture'] and 'Volume injected = [] mL.' in exported['fl.hip-arthrogram']


def test_mri_brain_is_peters_own_report():
    """Peter, 2026-12-10: "update mri brain template to something closer to this", with a photo of his own typed MRI
    brain report: his protocol, brain, orbits and internal auditory meatus each named on a line of its own, and his
    findings word for word; the enhanced study adds what follows gadolinium and a free line for enhancement."""
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    protocol = ('Protocol:\nBrain:\nAxial T2 FLAIR fat-sat, axial DWI and SWI, sagittal T1 FLAIR, axial and coronal T2. Axial T1.{brain}\n'
                'Orbits:\nAxial and coronal T1 fat-sat{orbits}.\nInternal auditory meatus:\n3D axial T2 CUBE (0.6 mm slice thickness).\n\n'
                'Findings:\nThe surface sulci, basal cisterns and 4th ventricle are patent.\n[] atrophy.\nNormal grey-white differentiation.\n'
                '[] T2 FLAIR white matter hyperintensities.\n[] restricted diffusion.\nNormal midline and posterior fossa structures.\n'
                'No intra or extra-axial space-occupying lesions or haemorrhage.\nThe midline is central. No hydrocephalus.\n{contrast}'
                'Normal orbital contents.\nParanasal sinuses and mastoid air cells clear.\nNo sinister craniofacial bone lesions.\n[]\n\n')
    assert '**__MRI brain:__**\n' + protocol.format(brain='', orbits='', contrast='') in exported['neuro.mri-brain-routine']
    assert '**__MRI brain with contrast:__**\n' + protocol.format(
        brain=' Axial and coronal T1 postcontrast, 3D axial T1 MP-RAGE.', orbits=' pre and postcontrast',
        contrast='[] enhancement.\n') in exported['mri.brain-contrast']
    # Only these two protocols are set out in parts.
    assert sorted(identifier for identifier, text in exported.items() if 'Protocol:\nBrain:\n' in text) == [
        'mri.brain-contrast', 'neuro.mri-brain-routine']


def test_chest_radiograph_is_peters_own_report():
    """Peter, 2026-12-10: "update chest radiograph template", with a photo of his own typed chest report: his lines
    word for word, for the chest radiograph and its mobile copy."""
    lines = ('Major airways patent and undisplaced.\nNormal cardiomediastinal contours.\nCardiothoracic ratio = []\n'
             'Normal bronchovascular markings.\nNormal pulmonary insufflation.\nNo confluent airspace opacification.\n'
             'No pulmonary nodules, masses or cavities.\nNo pleural effusion or pneumothorax.\nNo sinister bone lesions.\n[]\n\n')
    templates = radproof_export.export(dictation=True)
    exported = {template['name']: template['text'] for template in [*templates, *radproof_export.practice_copies(templates)]}
    for name in ('Chest radiograph', 'Mobile chest radiograph'):
        assert '**__Chest radiograph{s}:__**\n' + lines + '**__Conclusion:__**' in exported[name], name


def test_mri_lumbar_spine_is_peters_own_report():
    """Peter, 2026-12-10: "update mri lumbar spine", with a photo of his own typed report: his protocol and lines word for
    word, each level a blank of its own."""
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    levels = '\n\n'.join(level + ': []' for level in ('T12-L1', 'L1-2', 'L2-3', 'L3-4', 'L4-5', 'L5-S1'))
    assert ('**__MRI lumbar spine:__**\nProtocol:\nAxial and sagittal T1 and T2 weighted sequences.\n\nFindings:\n'
            '[] vertebral alignment.\n[] vertebral body height loss.\n[] marrow and disc signal.\nNormal CSF signal.\n'
            'The cord terminates normally at T12-L1.\n\n' + levels + '\n\n**__Conclusion:__**') in exported['ra.mri-lumbar-disc']


def test_mri_knee_is_peters_own_report():
    """Peter, 2026-12-17: "update mri knee template", with a photo of his own typed report: his protocol and his lines
    word for word under his compartment subheadings, and the one free line last."""
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    assert ('**__MRI {side} knee:__**\nProtocol:\nCoronal T1 and STIR, sagittal 3D PD fat-sat, axial PD fat-sat, sagittal T2.\n\n'
            'Findings:\nPeriarticular soft tissue:\nNo significant soft tissue oedema.\nSmall joint effusions.\n\n'
            'Medial compartment:\nNormal meniscus.\nNo chondromalacia.\nNormal marrow signal. No contusion.\n'
            'Medial collateral ligament intact. Normal pes anserinus.\n\n'
            'Lateral compartment:\nNormal meniscus.\nNo chondromalacia.\nNormal marrow signal. No contusion.\n'
            'Collateral ligament, popliteus tendon, meniscopopliteal fascicles, proximal tibiofibular joint and iliotibial band intact.\n\n'
            'Intercondylar compartment:\nACL and PCL intact.\n\n'
            'Femoropatellar compartment:\nNormal alignment.\nNo chondromalacia.\n[]\n\n**__Conclusion:__**') in exported['ra.mri-knee']
    # The postoperative knee keeps the ESSR protocol and its own lines.
    assert 'Coronal T1 and STIR, sagittal 3D PD fat-sat' not in exported['msk.mri-knee-postoperative']


def test_every_mri_sets_out_its_protocol_sequence_by_sequence():
    """Peter, 2026-11-30: "add protocol and findings subheadings to all MRIs (with international standard protocols
    detailed)". Every performed MRI prints Protocol and Findings, and its protocol is written out in sentences
    (tools/authoring/mri_protocols_20261130.py); his own cervical spine protocol stays word for word."""
    import mri_protocols_20261130 as protocols
    for path in protocols.LIBRARY.glob('*.json'):
        text = path.read_text(encoding='utf-8')
        assert protocols.rewrite(text) == text, path.name
    library = _performed()
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    mri = [identifier for identifier, item in library.items() if rt.acquisition_heading(identifier, item) == 'Protocol']
    assert len(mri) == 90 and set(mri) == set(protocols.PROTOCOLS) | protocols.UNCHANGED
    for identifier in mri:
        protocol = library[identifier]['technique']['normal']
        text = exported[identifier]
        assert 'Protocol:\n' + '\n'.join(radproof_export.protocol_lines(protocol)) + '\n\nFindings:\n' in text, identifier
        if identifier in protocols.UNCHANGED | protocols.OWN:
            continue
        assert protocol == protocols.PROTOCOLS[identifier] and protocol.count('. ') >= 1, identifier  # sentences, not one clause
        assert re.search(r'axial|coronal|sagittal|plane|axis|cine|station|3D', protocol, re.I), identifier
    assert library['neuro.mri-spine-cervical']['technique']['normal'] == (
        'Sagittal T1 and T2 weighted sequences. Axial T2 and T2* sequences. Right and left sagittal oblique T2 sequences.')


def test_every_template_has_the_four_headings_plain_subheadings_and_grouped_findings():
    """Peter, 2026-11-30: "all templates should include clinical history, comparison, comment/conclusion and
    recommendation headings. protocol/findings subheadings should not be bolded. for msk mri's group findings under
    subheadings, e.g rotator cuff, glenoid labrum complex etc. apply to all". Clinical history and comparison come
    first, as in Peter's own typed reports (2026-12-08), each heading joined to its blank by a soft line break."""
    import rapid_dictation_20261130 as rapid
    library = rt.library()
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    assert len(exported) == 332
    for identifier, text in exported.items():
        lines = text.split('\n')
        # The bar leaves out a heading whose only content is a blank on the line below: each of the four headings is
        # joined to its blank by a soft line break, which Prism shows as a new line; no blank stands alone under one.
        assert lines[:3] == ['**__Clinical history:__**\x0b[]', '**__Comparison:__**\x0b[]', ''] and re.fullmatch(r'\*\*__.+:__\*\*', lines[3]) and lines[4], identifier
        assert lines[-4:] == ['', '**__Conclusion:__**\x0b[]', '', '**__Recommendation:__**\x0b[]'] and lines[-5], identifier
        bold = [line for line in lines if '**' in line]
        assert bold == [lines[0], lines[1], lines[3], lines[-3], lines[-1]], identifier
        assert chr(0x2028) not in text, identifier  # a line separator shows as a box in Prism (2026-12-08)
        assert not any(line == '[]' and lines[position - 1].endswith(':') for position, line in enumerate(lines)), identifier
        # Findings parts the findings from a protocol or technique, and stands nowhere else (ultrasound, radiographs).
        acquisition = None if identifier in radproof_export.NO_ACQUISITION else rt.acquisition_heading(identifier, library[identifier])
        assert ('Findings:' in lines) == bool(acquisition) and (acquisition is None or lines[4] == acquisition + ':'), identifier
        assert ('Protocol:' in lines) == (acquisition == 'Protocol') and ('Technique:' in lines) == (acquisition == 'Technique'), identifier
    shoulder = exported['ra.mri-shoulder']
    # In Peter's style since 2026-12-11, its subheadings kept.
    assert 'Findings:\nBones:\nNo fractures, bone marrow oedema or sinister bone lesions.\n' in shoulder
    assert '\n\nLabrum and capsule:\n' in shoulder and '\n\nJoints:\n' in shoulder
    # Every study with subheadings sets them out; one said in a single line has no heading over it.
    grouped = 0
    for identifier, item in library.items():
        if not rapid.rapid(identifier, item) or identifier in rapid.TEXT or identifier in radproof_export.MULTI_REGION:
            continue
        lines = rapid.lines(identifier, item)
        names = {group for group, members in rt._blocks(item['sections']) if group}
        for position, line in enumerate(lines):
            if line.endswith(':') and line[:-1] in names:
                grouped += 1
                assert position == 0 or lines[position - 1] == '', (identifier, line)
                assert lines[position + 1] and lines[position + 2] and lines[position + 2] != '[]', (identifier, line)
    assert grouped >= 60  # the uniformity review (2026-12-12) names some MSK groups by the house skeleton (Bones:, Joints:)
    for identifier in ('ra.mri-knee', 'ra.mri-ankle', 'msk.mri-hip', 'ra.mri-elbow', 'msk.mri-foot', 'msk.mri-wrist'):
        assert re.search(r'\n[A-Z][a-z ,]+:\n[A-Z\[].+\.\n[A-Z\[].+\.\n', '\n' + exported[identifier].split('Findings:\n')[1]), identifier


def test_every_template_reads_in_one_house_style():
    """Peter, 2026-12-12: "review and refine all templates, with uniformity in formatting, style and structure". Every
    template's findings follow one house style taken from his own typed reports: one wording per finding, plural
    negatives, his vocabulary ("adenopathy", "No sinister bone lesions."), one line form per kind of line. His own
    reports stand as he typed them; the studies Primer's anatomy inventories trace line by line keep their lines."""
    import rapid_dictation_20261130 as rapid
    canon = {'ra.acute-abdomen', 'neuro.ct-brain-routine', 'neuro.mri-brain-routine', 'mri.brain-contrast', 'ra.chest-radiography',
             'ra.mri-lumbar-disc', 'mg.mammogram-ultrasound', 'ct.sinuses', 'ra.ct-temporal-bone', 'ct.trauma-panscan',
             'ct.oncology-staging', 'us.abdomen', 'ra.ultrasound-thyroid', 'dxa.bone-densitometry', 'ra.mri-knee'}
    traced = {'us.soft-tissue-neck', 'ct.chest-abdomen-pelvis', 'ct.liver-mass', 'ct.liver-lirads', 'ct.liver-lirads-calculated',
              'ct.spine-lumbar', 'mri.spine-lumbar-contrast', 'msk.mri-spine-lumbar-postoperative'}
    rejected = re.compile(r'\blymphadenopathy\b|\bunremarkable\b|within normal limits|\bsignificant\b|^No fracture\.$|^No effusion\.$'
                          r'|No soft tissue abnormality|\bfree gas\b|No suspicious|\bincluded\b|No hernia\.|\bfat stranding\b'
                          r'|^Other(?: structures)?:$|^(?:Tendons|Ligaments|Nerves|Valves|Arteries|Veins):$|\b([CTLS])\d{1,2}-\1\d'
                          r'|No (?:adnexal|focal|breast|soft tissue|intracranial) (?:mass|lesion|cyst)\b(?!es)')
    level = re.compile(r'(?:[CTLS]\d{1,2}-[CTLS]?\d{1,2}|[A-Z][a-z -]+): \[\].*')  # a disc level or a labelled blank
    library = rt.library()
    exported = {template['id']: template['text'] for template in radproof_export.export(dictation=True)}
    checked = 0
    for identifier, item in library.items():
        if not rapid.rapid(identifier, item) or identifier in canon | traced:
            continue
        lines = rapid.lines(identifier, item)
        checked += 1
        # Free lines: at most three; the last line is one, unless the study follows his CT abdomen and pelvis (a free line
        # after the solid organs, none at the end) or his lumbar spine (each level its own blank).
        assert lines.count('[]') <= 3 and lines[0] != '', identifier
        assert lines[-1] == '[]' or level.fullmatch(lines[-1]) or ('[]' in lines and lines[-1].startswith('No ')), identifier
        for before, line in zip(['', *lines], lines):
            where = (identifier, line)
            assert not rejected.search(line), where
            assert not (line == before == ''), where
            assert line in ('', '[]') or line.endswith(('.', ':', '= []')) or level.fullmatch(line), where  # '= []' as in his chest radiograph
    assert checked >= 300
    # One bones line in every limb radiograph, as in his chest radiograph and CT brain.
    for identifier in ('xr.knee', 'xr.ankle', 'xr.hip', 'xr.elbow', 'xr.hand', 'xr.foot', 'xr.shoulder', 'xr.wrist', 'xr.femur', 'xr.humerus'):
        assert 'No fractures or sinister bone lesions.\n' in exported[identifier], identifier
