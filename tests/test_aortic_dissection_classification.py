"""Explicit acute-aortic classification conflicts in the compiled form, reader and versioned bridge."""
import copy
import gzip
import json
import subprocess
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest

from primer import reporting_bridge as bridge
from primer.descriptor_reporting import render_descriptors

ROOT = Path(__file__).resolve().parents[1]
RAD = ROOT / 'data/radiology'
EXAM = 'ra.ct-acute-aortic-syndrome'
GUIDE = 'rad.5.aorta'
PREVIOUS = 'a2e5a1dacf9044f986aa280e3923d6bcbf30c8cb1f83f34e01e7d3b2a0e28e6e'
UNRESOLVED = 'indeterminate on the available images'


def occurrence(section, field, values=()):
    return {'findings': {EXAM + ':' + section + ':' + field:
                         {'slot-' + str(n): value for n, value in enumerate(values, 1)}}}


def state(grade, section, observation):
    selections = {'anatomy-' + section: observation}
    if grade:
        selections['anatomy-dissection-class'] = occurrence('dissection-class', 'assessment', [grade])
    return {'investigation_id': EXAM, 'report_fields': {'clinical_history': 'Synthetic history.'}, 'selections': selections}


@pytest.fixture(scope='module')
def catalog():
    return json.loads((RAD / 'descriptor-reporting.json').read_bytes())


def test_only_the_aortic_study_changed_and_its_archive_remains_renderable(catalog):
    old = json.loads(gzip.decompress((RAD / 'descriptor-history' / (PREVIOUS+'.json.gz')).read_bytes()))
    assert old['schema_hash'] == PREVIOUS
    assert {k for k in catalog if old[k] != catalog[k]} == {'forms', 'schema_hash'}
    assert {k for k in old['forms'] if old['forms'][k] != catalog['forms'][k]} == {GUIDE}
    prior, current = old['forms'][GUIDE], catalog['forms'][GUIDE]
    changed = [(a,b) for a,b in zip(prior['investigations'], current['investigations']) if a!=b]
    (a,b), = changed
    assert a['id'] == b['id'] == EXAM
    assert {k for k in b if a.get(k) != b[k]} == {'classification_constraint', 'sources', 'sections'}
    (before,after), = [(x,y) for x,y in zip(a['sections'],b['sections']) if x!=y]
    assert before['anatomy_id'] == after['anatomy_id'] == 'dissection-class'
    old_field, = before['findings']
    new_field, = after['findings']
    assert new_field['source']['reviewed_at'] == '2026-12-03'
    assert new_field['slots'][0]['options'] == old_field['slots'][0]['options'] + [{'label':UNRESOLVED,'value':UNRESOLVED}]
    assert any(s['url']=='https://doi.org/10.1016/j.jacc.2022.08.004' for s in b['sources'])
    bad = state('Stanford type B', 'ascending-aorta', occurrence('ascending-aorta', 'dissection'))
    assert render_descriptors(prior, bad)['valid'] and not render_descriptors(current,bad)['valid']


def test_browser_and_python_match_across_all_explicit_and_compatible_cases(catalog):
    form = catalog['forms'][GUIDE]
    e = next(r for r in form['investigations'] if r['id']==EXAM)
    grades = [None, UNRESOLVED, 'Stanford type A', 'Stanford type B', 'non-A non-B arch dissection', 'no dissection']
    observations = []
    for row in e['sections']:
        section=row['anatomy_id']
        for field in row['findings']:
            key=field['id'].split(':')[-1]
            if key in ('dissection','extension','ostium','imh','ulcer','obstruction','origin'):
                values=[slot['options'][0]['value'] for slot in field['slots']]
                observations.append((section,key,occurrence(section,key,values)))
        if section in ('ascending-aorta','aortic-annulus','sinuses-of-valsalva','left-renal-artery','aorta-at-diaphragm'):
            observations.extend([(section,'normal',{'normal':True}),(section,'not assessed',{'not_assessed':True})])
    assert sum(key=='dissection' for _,key,_ in observations)==12
    assert sum(key=='extension' for _,key,_ in observations)==9
    asc=next(s for s in e['sections'] if s['anatomy_id']=='ascending-aorta')
    assert asc['normal']['text']=='Ascending aorta: no focal dilatation, dissection or acute wall abnormality.'
    inputs=[];expected=[]
    for grade in grades:
        for section,key,selection in observations:
            case=state(grade, section, selection)
            before=copy.deepcopy(case)
            conflict=(grade=='no dissection' and key in ('dissection','extension','ostium')
                      or grade in ('Stanford type B','non-A non-B arch dissection') and section=='ascending-aorta' and key=='dissection'
                      or grade=='Stanford type A' and section=='ascending-aorta' and key=='normal')
            result=render_descriptors(form,case)
            assert result['valid'] == (not conflict), (grade,section,key,result)
            assert bool(result['text']) == (not conflict)
            assert case==before
            if conflict:
                issue,=result['issues']
                assert issue['code']=='conflicting_dissection_classification'
                assert issue['conflicting_finding_id']==EXAM+':'+section+':'+key
            inputs.append(case);expected.append([not conflict, bool(result['text']), conflict])
    script = """global.window={};require('./web/radiology-structured.js');const {form,inputs}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(inputs.map(s=>{const r=window.PrimerStructuredReporting.compose(form,s);return [r.complete,Boolean(r.text),r.missing.some(m=>m.code==='conflicting_dissection_classification')]})));"""
    node=subprocess.run(['node','-e',script],input=json.dumps({'form':form,'inputs':inputs}),text=True,capture_output=True,check=True,cwd=ROOT)
    assert json.loads(node.stdout)==expected


def test_bridge_preflights_exact_current_version_and_forwards_other_requests_unchanged(catalog, monkeypatch):
    async_client=httpx.AsyncClient
    forwarded=[]
    def upstream(request):
        assert request.url.path=='/v1/reports/structured'
        assert request.headers['authorization']=='Bearer synthetic'
        forwarded.append(json.loads(request.content))
        return httpx.Response(200,json={'upstream':True})
    monkeypatch.setattr(bridge.httpx,'AsyncClient',lambda **kw: async_client(transport=httpx.MockTransport(upstream),**kw))
    monkeypatch.setenv('REPORTING_SERVICE_URL','http://127.0.0.1:8770')
    monkeypatch.setenv('REPORTING_API_KEY','synthetic')
    form=catalog['forms'][GUIDE]
    app=FastAPI();app.include_router(bridge.router)
    path='/api/radiology/reporting/reports/structured'
    req={'guide_id':GUIDE,'snapshot_id':catalog['source_snapshot_id'],'template_id':form['template_id'],
         'form_version':bridge.structured_forms()['schema_hash'],'descriptor_version':form['schema_hash'],
         'include_calculations':False,'descriptor_state':state('Stanford type A','ascending-aorta',{'normal':True})}
    with TestClient(app) as client:
        blocked=client.post(path,json=req)
        assert blocked.status_code==422 and blocked.json()['error']['issues'][0]['code']=='conflicting_dissection_classification'
        assert forwarded==[]
        good = dict(req,descriptor_state=state('Stanford type B','ascending-aorta',{'normal':True}))
        for payload in (good,dict(req,descriptor_version=PREVIOUS),dict(req,descriptor_version='unknown'),
                        dict(req,snapshot_id='unmatched'),dict(req,answers={'legacy':True})):
            assert client.post(path,json=payload).json()=={'upstream':True}
            assert forwarded[-1]==payload
