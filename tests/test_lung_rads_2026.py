"""Synthetic review cases, version preservation, and production hold."""
import copy
import gzip
import json
import subprocess
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from primer import lung_rads as lr, report_templates as rt, reporting_bridge as bridge
from primer.descriptor_reporting import render_descriptors
from primer.prism_routing import route_title
from tools.authoring.lung_rads_2026 import build
from tools.authoring.radproof_export import export

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture
def review(monkeypatch):
    monkeypatch.setenv('PRIMER_LUNG_RADS_REVIEW', '2026')
    monkeypatch.setenv('VERCEL_ENV', 'preview')
    rt.library.cache_clear(); bridge.descriptor_forms.cache_clear()
    yield lr.review_form()
    rt.library.cache_clear(); bridge.descriptor_forms.cache_clear()


def exam(form):
    return next(i for i in form['investigations'] if i['id'] == lr.EXAM)


def state(form, category, measurements=None, context=None, management=None):
    rows = {r['anatomy_id']: r for r in exam(form)['sections']}
    chosen = {'lung-rads-category': {'slot-1': category}}
    if context: chosen['lung-rads-zero-reason'] = {'slot-1': context}
    if management: chosen['screen-management-' + ('12' if category in ('1','2') else '4B' if category=='4X' else category)] = {'slot-1': management}
    if measurements: chosen['screen-measurement'] = {'slot-1': 'Nodule', 'slot-2': measurements[0], 'slot-3': measurements[1]}
    return {'investigation_id': lr.EXAM, 'selections': {rows[k]['id']: {'findings': {rows[k]['findings'][0]['id']: v}} for k, v in chosen.items()}}


def test_production_always_retains_v2022(monkeypatch):
    for setting, environment in [('', 'preview'), ('2026', 'production'), ('', '')]:
        monkeypatch.setenv('PRIMER_LUNG_RADS_REVIEW', setting); monkeypatch.setenv('VERCEL_ENV', environment)
        rt.library.cache_clear(); bridge.descriptor_forms.cache_clear()
        assert 'v2022' in exam(bridge.descriptor_forms()['forms'][lr.GUIDE])['title']
        assert 'v2026' not in rt.quick_report(lr.EXAM)['dictation']['text']
    rt.library.cache_clear(); bridge.descriptor_forms.cache_clear()


@pytest.mark.parametrize('axes,expected', [((6.49,4.50),(6,5,6)), ((7.49,6.49),(7,6,7)), ((7.50,6.50),(8,7,8)), ((14.50,14.50),(15,15,15)), ((29.49,29.50),(29,30,30)), ((5.49,4.49),(5,4,5))])
def test_round_each_axis_then_mean(axes, expected):
    assert lr.rounded_measurement(*axes) == expected


@pytest.mark.parametrize('axes', [(None,4), (True,4), (-1,4), (float('nan'),4), (float('inf'),4)])
def test_invalid_measurements_rejected(axes):
    with pytest.raises(ValueError): lr.rounded_measurement(*axes)


# The category is the radiologist's reviewed answer, never an algorithm's default.
# These fixtures exercise the real renderer at clinical boundaries in the ACR table.
@pytest.mark.parametrize('axes,category', [((5,5),'2'),((6,6),'3'),((7,7),'3'),((8,8),'4A'),((14,14),'4A'),((15,15),'4B'),((7.5,6.5),'4A')])
def test_baseline_solid_size_boundary_reports_match_browser(review, axes, category):
    case = state(review, category, axes)
    before = copy.deepcopy(case)
    rendered = render_descriptors(review, case)
    assert rendered['valid'] and case == before
    assert f'v2026 category is {category}.' in rendered['text']
    assert f'mean diameter {lr.rounded_measurement(*axes)[2]} mm.' in rendered['text']
    script = "global.window={};require('./web/radiology-structured.js');const {form,state}=JSON.parse(require('fs').readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(window.PrimerStructuredReporting.compose(form,state)));"
    browser = json.loads(subprocess.check_output(['node','-e',script],cwd=ROOT,input=json.dumps({'form':review,'state':case}).encode()))
    assert browser['complete'] and browser['text'] == rendered['text']


def test_category_choices_and_fast_dictation_no_default(review):
    rows = {r['anatomy_id']: r for r in exam(review)['sections']}
    row = rows['lung-rads-category']; assert row['normal'] is None and row['exclude_from_bulk_normal']
    assert [v['value'] for v in row['findings'][0]['slots'][0]['options']] == ['0','1','2','3','4A','4B','4X']
    assert render_descriptors(review, {'investigation_id':lr.EXAM,'selections':{}})['text'] == ''
    report = rt.quick_report(lr.EXAM)
    assert 'Lung-RADS v2026 category = [].' in report['dictation']['text']
    assert 'v2026 category 1: negative.' in report['normal']
    for dictation in (False, True):
        screening = next(v for v in export(dictation=dictation) if v['id'] == lr.EXAM)
        assert 'v2026' in screening['text']
        if dictation: assert 'category = [].' in screening['text'] and 'category 1:' not in screening['text']
        else: assert '12 months' in screening['text']
        assert all('screening' in t.lower() for t in screening['names'])


@pytest.mark.parametrize('title,intent,expected', [('lung cancer screening CT',None,lr.EXAM),('LDCT chest screening',None,lr.EXAM),('LDCT chest','screening',lr.EXAM),('low-dose CT chest',None,None),('LDCT chest',None,None),('low-dose CT chest','diagnostic',None),('lung cancer screening CT','diagnostic',None),('CT pulmonary nodule','diagnostic','ra.ct-pulmonary-nodules')])
def test_order_intent(title,intent,expected):
    assert route_title(title,intent)==expected


def test_zero_reasons_have_distinct_management(review):
    for reason,management in [('awaiting prior CT comparison','comparison with prior CT then reassignment'),('segmental or lobar consolidation suspected infectious or inflammatory','LDCT in 1–3 months then reassignment')]:
        r=render_descriptors(review,state(review,'0',context=reason,management=management))
        assert r['valid'] and reason in r['text'] and management in r['text']
    guide=exam(review)['screening_guidance']
    assert 'ground-glass/part-solid' in guide['notes'][1] and 'consecutive' in guide['notes'][1]
    assert 'Multiple/tree-in-bud' in guide['notes'][1]


def test_growth_slow_growth_and_management_are_revised(review):
    guide=exam(review)['screening_guidance']; categories={r['category']:r for r in guide['categories']}
    assert '≥2 mm' in guide['growth'] and '1 mm' in guide['growth'] and 'crossing' in guide['growth']
    assert 'slow-growing' in ' '.join(categories['2']['criteria'])
    assert '≥8 mm' in ' '.join(categories['4B']['criteria'])
    assert 'PET' not in categories['4A']['management']
    assert 'PET/CT' in categories['4B']['management'] and '≥8 mm' in categories['4B']['management']
    assert 'bronchoscopy' in categories['4B']['management']
    assert 'pleural' in ' '.join(categories['1']['criteria'])
    assert 'Ground-glass nodule <6 mm' in ' '.join(categories['1']['criteria'])
    assert 'Ground glass ≥30 mm with growth' in ' '.join(categories['4B']['criteria'])
    for category in ['4A','4B']:
        text=render_descriptors(review,state(review,category))['text']
        assert f'v2026 category is {category}' in text


def test_historical_form_and_diagnostic_report_unchanged(review):
    original=json.loads(gzip.decompress((ROOT/'data/radiology/descriptor-reporting.json.gz').read_bytes()))['forms'][lr.GUIDE]
    templates={}
    for path in (ROOT/'data/radiology/report-templates').glob('*.json'): templates.update(json.loads(path.read_text())['templates'])
    for historical_exam in original['investigations']:
        acquisition=historical_exam.get('report_protocol');template=templates.get(historical_exam['id'],{})
        if acquisition and not acquisition.get('confirmed_only') and 'technique' in template: acquisition['standard_text']=template['technique']['normal']
    historical=review['historical_versions'][original['schema_hash']]
    assert historical == original
    sample={'investigation_id':lr.EXAM,'selections':{'anatomy-lung-rads-category':{'findings':{lr.EXAM+':lung-rads-category:assessment':{'slot-1':'4A'}}}}}
    assert render_descriptors(historical,sample) == render_descriptors(original,sample)
    assert 'v2022 category is 4A' in render_descriptors(historical,sample)['text']
    before={i['id']:i for i in original['investigations'] if i['id']!=lr.EXAM}
    after={i['id']:i for i in review['investigations'] if i['id']!=lr.EXAM}
    assert before==after


def test_review_api_pins_version_and_renders_synthetic_case(review):
    app=FastAPI();app.include_router(bridge.router);client=TestClient(app)
    result=client.get('/api/radiology/reporting/lung-rads-review'); assert result.status_code==200
    form=bridge.structured_forms();base=form['forms'][lr.GUIDE]
    payload={'guide_id':lr.GUIDE,'template_id':base['template_id'],'snapshot_id':review['source_snapshot_id'],
             'form_version':form.get('schema_hash',form.get('version')),'descriptor_version':review['schema_hash'],
             'descriptor_state':state(review,'4B',(15,15))}
    result=client.post('/api/radiology/reporting/reports/structured',json=payload).json()
    assert result['valid'] and result['descriptor_version']==review['schema_hash'] and 'v2026' in result['text']
    payload['snapshot_id']='stale'
    assert not client.post('/api/radiology/reporting/reports/structured',json=payload).json()['valid']


@pytest.mark.parametrize('previous,current,change,category', [
    (5,6,'increase of 1 mm within 12 months','3'),
    (5,7,'increase of at least 2 mm within 12 months','4A'),
    (7,8,'size-threshold crossing without growth criterion','4A'),
    (6,7,'slow growth over multiple screens without 2 mm in any 12 months','2'),
    (7,8,'slow growth over multiple screens without 2 mm in any 12 months','4B')])
def test_growth_synthetic_cases_keep_clinician_category(review,previous,current,change,category):
    case=state(review,category,(current,current))
    case['report_fields']={'comparison':f'Synthetic prior mean {previous} mm; current {current} mm. Prior screens reviewed.'}
    row=next(r for r in exam(review)['sections'] if r['anatomy_id']=='screen-growth')
    case['selections'][row['id']]={'findings':{row['findings'][0]['id']:{'slot-1':change}}}
    result=render_descriptors(review,case)
    assert result['valid'] and change in result['text'] and f'category is {category}.' in result['text']


def test_review_inverse_restores_every_changed_shared_file():
    import hashlib
    from tools.lung_rads_review_compatibility import PROOF, before_lung_rads_review_bytes
    for path,row in json.loads(PROOF.read_text()).items():
        current=(ROOT/path).read_bytes()
        assert hashlib.sha256(current).hexdigest()==row['after']
        assert hashlib.sha256(before_lung_rads_review_bytes(path,current)).hexdigest()==row['before']
        assert before_lung_rads_review_bytes(path,current+b'\n')==current+b'\n'


def test_clipboard_formats_keep_exact_category_and_version(review):
    text=render_descriptors(review,state(review,'4B',(15,15)))['text']
    script="""global.window={};let captured;
    Object.defineProperty(global,'navigator',{value:{clipboard:{write:async items=>{captured=items}}},configurable:true});
    global.ClipboardItem=class{constructor(values){this.values=values}};
    require('./web/radiology-structured.js');
    const text=JSON.parse(require('fs').readFileSync(0,'utf8'));
    (async()=>{await window.PrimerStructuredReporting.copyReport(text);
    process.stdout.write(JSON.stringify({plain:await captured[0].values['text/plain'].text(),html:await captured[0].values['text/html'].text()}));})();"""
    values=json.loads(subprocess.check_output(['node','-e',script],cwd=ROOT,input=json.dumps(text).encode()))
    assert values['plain']==text
    assert 'Lung-RADS v2026 category is 4B.' in values['html']


@pytest.mark.parametrize('kind,axes,feature,value,category', [
    ('ground-glass',(5,5),None,None,'1'),('ground-glass',(6,6),None,None,'2'),
    ('ground-glass',(29,29),None,None,'2'),('ground-glass',(30,30),None,None,'3'),
    ('ground-glass',(30,30),'growth','increased','4B'),
    ('solid',(9,9),'juxtapleural','visceral-pleural contact with smooth oval lentiform or triangular solid morphology and no tenting or tethering','1'),
    ('solid',(10,10),'juxtapleural','visceral-pleural contact with smooth oval lentiform or triangular solid morphology and no tenting or tethering','4A'),
    ('solid',(6,6),'airway-change','baseline or new','4A'),
    ('solid',(6,6),'airway-change','segmental or proximal persisting at 3 months','4B'),
    ('solid',(6,6),'airway-change','stable subsegmental','2'),
    ('solid',(6,6),'airway-change','growing subsegmental','4B'),
    ('cyst-associated',(12,12),'cyst-type','multilocular without solid tissue','3'),
    ('cyst-associated',(12,12),'cyst-type','multilocular with solid tissue','4B'),
    ('cyst-associated',(12,12),'cyst-type','thick wall at least 2 mm','4A')])
def test_reviewed_special_morphology_cases_survive_serialization(review,kind,axes,feature,value,category):
    case=state(review,category)
    row=next(r for r in exam(review)['sections'] if r['anatomy_id']=='pulmonary-lesion')
    selected={lr.EXAM+':pulmonary-lesion:present':{'slot-1':kind},
              lr.EXAM+':pulmonary-lesion:size':{'slot-1':axes[0],'slot-2':axes[1]}}
    if feature: selected[lr.EXAM+':pulmonary-lesion:'+feature]={'slot-1':value}
    case['selections'][row['id']]={'instances':[{'findings':selected}]}
    result=render_descriptors(review,json.loads(json.dumps(case)))
    assert result['valid'] and f'v2026 category is {category}.' in result['text']
    if feature: assert value in result['text']


def test_category_4a_cannot_select_4b_pet_management(review):
    rows={r['anatomy_id']:r for r in exam(review)['sections']}
    assert 'PET' not in rows['screen-management-4A']['findings'][0]['text']
    case=state(review,'4B',management='diagnostic evaluation with PET/CT if solid nodule or component is at least 8 mm and/or tissue sampling and/or referral')
    assert render_descriptors(review,case)['valid']
    case['selections'][rows['lung-rads-category']['id']]['findings'][rows['lung-rads-category']['findings'][0]['id']]['slot-1']='4A'
    assert not render_descriptors(review,case)['valid']
