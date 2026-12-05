"""Presentation changes must retain every authored observation and constraint."""
import copy
import gzip
import json
from pathlib import Path
from tools.report_compartments import apply_compartments
from tools.build_descriptor_reporting import digest

ROOT = Path(__file__).resolve().parents[1]
OLD = '9ab4c575a5d1915788d21f278bafed5873308c36cfb3ee74c49cba8a24c1d8d2'


def catalog():
    return json.loads(gzip.decompress((ROOT/'data/radiology/descriptor-reporting.json.gz').read_bytes()))


def test_every_structure_has_one_compartment_and_all_clinical_content_is_preserved():
    previous = json.loads(gzip.decompress((ROOT/f'data/radiology/descriptor-history/{OLD}.json.gz').read_bytes()))
    current = catalog()
    before_static = json.loads(gzip.decompress((ROOT/'data/radiology/descriptor-history/c62d5d99c51ce26c55274180b652f302cf66b1f51242645cdbbeedffd44c1e44.json.gz').read_bytes()))
    archived_aortic_class = next(s for e in before_static['forms']['rad.5.aorta']['investigations']
                                 if e['id'] == 'ra.ct-acute-aortic-syndrome' for s in e['sections']
                                 if s['anatomy_id'] == 'dissection-class')
    archived_lumens = {e['id']:s for f in before_static['forms'].values() for e in f['investigations']
                       for s in e['sections'] if s['anatomy_id']=='gallbladder-lumen'}
    archived_examinations = {e['id']:s for f in before_static['forms'].values() for e in f['investigations']
                             for s in e['sections'] if s['anatomy_id']=='examination'}
    before_format = json.loads(gzip.decompress((ROOT/'data/radiology/descriptor-history/2c97a03290803ef7ce536452c0a1852351514aec9d1deae6c24dda900c154185.json.gz').read_bytes()))
    before_knee = next(e for f in before_format['forms'].values() for e in f['investigations'] if e['id'] == 'ra.mri-knee')
    prior_contrast_change = json.loads(gzip.decompress((ROOT /
        'data/radiology/descriptor-history/7a22ad82beb94d8a742e4e3a6122328dc7ffa67e05ae730ad5587a84daa9ae1c.json.gz').read_bytes()))
    count = new = 0
    for guide, form in current['forms'].items():
        old_exams = {e['id']: e for e in previous['forms'][guide]['investigations']}
        for exam in form['investigations']:
            if exam['id'] == 'ra.mri-lumbar-disc':
                # This comparison concerns the earlier compartment-only release. Clinical changes are tested separately.
                exam = next(old for old in prior_contrast_change['forms'][guide]['investigations'] if old['id'] == exam['id'])
            rows = {s['id']: s for s in exam['sections']}
            if exam['id'] not in old_exams:
                # Examinations added after this archive: one compartment per structure.
                membership = [key for c in exam['compartments'] for key in c['section_ids']]
                assert sorted(membership) == sorted(rows) and all(s['compartment'] for s in rows.values())
                new += 1
                continue
            old = {s['id']: s for s in old_exams[exam['id']]['sections']}
            assert rows.keys() == old.keys()
            membership = [key for c in exam['compartments'] for key in c['section_ids']]
            assert len(membership) == len(set(membership)) == len(rows)
            assert set(membership) == set(rows)
            if exam['id'] == 'ra.mri-knee':
                rows = {s['id']: s for s in before_knee['sections']}
            for key, section in rows.items():
                assert section['compartment']
                if exam['id'] == 'ra.ct-acute-aortic-syndrome' and section['anatomy_id'] == 'dissection-class':
                    # The newer extent option and its rules have a separate exact catalogue-delta test.
                    assert section['compartment'] == archived_aortic_class['compartment']
                    section = archived_aortic_class
                if section['anatomy_id']=='gallbladder-lumen':
                    # Compare the compartment-only revision before the later clinical wording update.
                    archived = archived_lumens[exam['id']]
                    assert section['compartment'] == archived['compartment']
                    section = archived
                if section['anatomy_id']=='examination' and any(
                    f['text']=='Assessment is limited by [motion / metal artefact / incomplete coverage / low signal].'
                    for f in section['findings']
                ):
                    # The acquisition-limitation regression compares this entire row to its immediate predecessor.
                    archived = archived_examinations[exam['id']]
                    assert section['compartment'] == archived['compartment']
                    section = archived
                assert {k:v for k,v in section.items() if k not in ('compartment','report_section_id','report_section_label')} == {k:v for k,v in old[key].items() if k not in ('report_section_id','report_section_label')}
            count += 1
    assert count == 225 and new == 121  # 109 and 110: the soft tissue neck ultrasound and CT chest, abdomen and pelvis (2026-11-19); eleven practice studies (2026-11-30)


def test_knee_compartments_join_related_tissues_and_keep_patella_out_of_medial_compartment():
    exam = next(e for f in catalog()['forms'].values() for e in f['investigations'] if e['id']=='ra.mri-knee')
    rows = {s['anatomy_id']:s['compartment'] for s in exam['sections']}
    assert {rows[k] for k in ('medial-meniscus-body','medial-femoral-cartilage','mcl-superficial','medial-femoral-bone','pes-bursa')} == {'Medial compartment'}
    assert rows['patellar-medial-cartilage'] == rows['mpfl'] == rows['quadriceps'] == 'Patellofemoral compartment'
    assert rows['lcl'] == rows['lateral-meniscus-body'] == rows['lateral-tibial-cartilage']
    assert rows['acl'] == rows['pcl'] == 'Intercondylar compartment'
    assert rows['baker-cyst'] == 'Posterior compartment'


def test_compartment_compilation_is_idempotent_and_does_not_change_ids():
    forms = copy.deepcopy(catalog()['forms'])
    before = copy.deepcopy(forms)
    apply_compartments(forms,digest)
    assert forms == before
