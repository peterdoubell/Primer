import gzip
import json
from pathlib import Path

from fastapi.testclient import TestClient

from primer.report_templates import render
from primer.server import app
from tools.authoring.examination_additions_20261112 import source_rows
from tools.authoring.static_gallbladder import STATIC_GALLBLADDER

RAD = Path(__file__).resolve().parents[1]/'data/radiology'
CT = {'ct.liver-mass','ct.liver-lirads','ct.liver-lirads-calculated'}
STATIC = CT | {'ra.liver-masses','ra.liver-lirads','liver.lirads-calculated','ra.pancreatic-cysts',
               'ra.ct-pancreatitis','ra.ct-pancreatic-cancer'}
PREVIOUS = 'c62d5d99c51ce26c55274180b652f302cf66b1f51242645cdbbeedffd44c1e44'
BEFORE_ACOUSTIC = 'c39062eea9d8f15679663b221c7c0f5d5f0b64d03114f835528117160c1e825a'
BEFORE_PAGES = '3691a9947b1ec4909b1a5f1d42a532093b0f065b06ad778632211c228470ad3e'


def test_only_stone_and_sludge_fields_change_in_the_nine_static_reports():
    old = json.loads(gzip.decompress((RAD/'descriptor-history'/(PREVIOUS+'.json.gz')).read_bytes()))
    packed = gzip.decompress((RAD/'descriptor-reporting.json.gz').read_bytes())
    assert packed == (RAD/'descriptor-reporting.json').read_bytes()
    # This historical comparison ends immediately before the acquisition-limitations correction.
    current = json.loads(gzip.decompress((RAD/'descriptor-history'/(BEFORE_ACOUSTIC+'.json.gz')).read_bytes()))
    changed = []
    # Eleven examination pages were added on 2026-11-30 (anatomic-additions-20261130.json); the catalogue just before them
    # still has this receipt's summary, and the pages themselves are outside it.
    pages = set(json.loads((RAD/'anatomic-additions-20261130.json').read_text())['investigations'])
    before_pages = json.loads(gzip.decompress((RAD/'descriptor-history'/(BEFORE_PAGES+'.json.gz')).read_bytes()))
    assert before_pages['summary'] == old['summary'] and len(pages) == 11
    for guide, form in current['forms'].items():
        prev = old['forms'][guide]['investigations']
        kept = [i for i in form['investigations'] if i['id'] not in pages]
        assert [i['id'] for i in kept] == [i['id'] for i in prev]
        for before, after in zip(prev, kept):
            if before == after:
                continue
            assert after['id'] in STATIC
            section, = [s for s in after['sections'] if s['anatomy_id']=='gallbladder-lumen']
            prev_section, = [s for s in before['sections'] if s['id']==section['id']]
            for n, field in enumerate(section['findings']):
                key=field['id'].rsplit(':',1)[1]
                if key not in STATIC_GALLBLADDER: continue
                prior=prev_section['findings'][n]
                assert field['id'] == prior['id'] and field.get('requires_any') == prior.get('requires_any')
                assert field['text']==STATIC_GALLBLADDER[key] and 'mobile' in prior['text'].lower()
                assert 'mobile' not in field['text'].lower() and 'impacted' not in field['text'].lower()
                changed.append((after['id'], key))
                prev_section['findings'][n]=field
            assert before==after
    assert set(changed) == {(exam, field) for exam in STATIC for field in STATIC_GALLBLADDER}


def test_ct_selector_matches_authoring_and_ultrasound_retains_positional_observations():
    with TestClient(app) as client:
        for exam in sorted(STATIC|{'ra.ultrasound-gallbladder'}):
            ref=client.get('/api/radiology/modules/'+exam).json()['radiology_reference']
            inv, = [i for i in ref['structured_form']['descriptor_form']['investigations'] if i['id']==exam]
            row=next(s for s in inv['sections'] if s['anatomy_id']=='gallbladder-lumen')
            findings={f['id'].rsplit(':',1)[1]:f['text'] for f in row['findings']}
            if exam in STATIC:
                assert {k:findings[k] for k in STATIC_GALLBLADDER} == STATIC_GALLBLADDER
            else:
                assert 'mobile calculus' in findings['stones'] and 'Mobile layering' in findings['sludge']
                cloned, = source_rows([row],'CT')
                assert all(f['text']==STATIC_GALLBLADDER[f['id']] for f in cloned['findings'] if f['id'] in STATIC_GALLBLADDER)


def test_lirads_drafts_require_selection_for_cirrhotic_morphology():
    files = ['abdomen.json','additions-20261112.json']
    templates = {k:v for name in files for k,v in json.loads((RAD/'report-templates'/name).read_bytes())['templates'].items()}
    for key in ['ct.liver-lirads','ra.liver-lirads','ct.liver-lirads-calculated','liver.lirads-calculated']:
        template=templates[key]
        normal=render(template,normal=True)
        assert 'Cirrhotic liver morphology.' not in normal
        assert 'If routine HCC surveillance remains indicated, continue in 6 months.' in normal
        if key in ('ct.liver-lirads','ra.liver-lirads'):
            section=next(s for s in template['sections'] if s['heading']=='Background liver')
            assert section['normal']=='Smooth liver contour.'
            assert 'Cirrhotic liver morphology.' in section['options']
            assert 'Cirrhotic liver morphology.' in render(template)
