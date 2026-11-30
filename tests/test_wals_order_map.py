"""Compare each delivered language point and classification to the released WALS tables."""
from collections import Counter
import csv
import gzip
import hashlib
import io
import json
import subprocess
from pathlib import Path

from tools.language_sources import build_wals_order_map as package

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'docs/wals-order-map'
DATA = ROOT/'web/reference-media/lesson-sources/wals-order-map'
READER = ROOT/'web/language/wals-order-map'


def original(name):
    return csv.DictReader(io.StringIO(gzip.decompress((SOURCE/'sources'/(name+'.csv.gz')).read_bytes()).decode('utf-8-sig')))


def test_all_source_ids_values_geographic_positions_and_classifications_survive():
    raw = (DATA/'atlas.json').read_bytes()
    atlas = json.loads(raw)
    assert atlas == package.build(ROOT)
    assert hashlib.sha256(raw).hexdigest() in (READER/'lab.js').read_text()
    languages = {row['ID']:row for row in original('languages')}
    expected = {(row['Language_ID'],row['Parameter_ID']):row for row in original('values') if row['Parameter_ID'] in ('81A','85A')}
    current = {row['id']:row for row in atlas['languages']}
    assert len(current)==len(atlas['languages'])==1532
    assert set(current)=={key[0] for key in expected} and len(expected)==2560
    assert sum(len(row['values'])==2 for row in current.values())==1028
    for id,row in current.items():
        l=languages[id]
        assert (row['name'],row['lat'],row['lon'],row['family'],row['genus'],row['area'])==(
            l['Name'],float(l['Latitude']),float(l['Longitude']),l['Family'],l['Genus'],l['Macroarea'])
        assert (row['s100'],row['s200'])==(l['Samples_100']=='true',l['Samples_200']=='true')
        for feature in ('81A','85A'):
            v=expected.get((id,feature))
            if v:
                assert row['values'][feature]=={'code':int(v['Value']),'id':v['ID'],'source':v['Source'],'comment':v['Comment']}
            else: assert feature not in row['values']
    counts=Counter(row['values']['81A']['code'] for row in current.values() if '81A' in row['values'])
    assert [counts[k] for k in range(1,8)]==[564,488,95,25,11,4,189]
    assert current['eng']['values']['81A']['code']==2


def test_published_photo_and_original_land_are_pinned_and_live_readers_link_here():
    receipt=json.loads((SOURCE/'provenance.json').read_bytes())
    license_bytes = gzip.decompress((SOURCE/'sources/WALS-LICENSE.txt.gz').read_bytes())
    assert hashlib.sha256(license_bytes).hexdigest() == receipt['sources']['WALS-LICENSE.txt']['sha256']
    photo=receipt['satellite']
    image=(DATA/photo['file']).read_bytes()
    assert len(image)==photo['bytes'] and hashlib.sha256(image).hexdigest()==photo['sha256']
    assert photo['sha256'] in (READER/'lab.js').read_text()
    assert len(package.build(ROOT)['land'])==127
    registry=json.loads((ROOT/'web/activities/registry.json').read_bytes())
    for lesson in ['lang.2.grammar','lang.3.linguistics-intro','lang.4.linguistics']:
        assert any(x['href']=='/app/language/wals-order-map/index.html' for x in registry[lesson])
        assert f'href="/app/#/node/{lesson}"' in (READER/'index.html').read_text()


def test_browser_model_reproduces_every_contingency_cell_and_spherical_roundtrip():
    script="""
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {crossTable,scopeRows,mapRows,project,globeLocation,wrap,orderClues} from './web/language/wals-order-map/model.mjs';
const d=JSON.parse(fs.readFileSync('./web/reference-media/lesson-sources/wals-order-map/atlas.json')).languages;
let projections=0;
for(const [lon,lat] of [[0,0],[179,25],[-160,-55],[70,88]])
 for(const l of d){
  const [x,y,front]=project(l.lon,l.lat,{lon,lat,projection:'globe',zoom:1},800,400);
  if(!front) continue;
  const xy=globeLocation((x-400)/184,(200-y)/184,lon,lat);
  assert.ok(Math.abs(wrap(xy[0]-l.lon))<1e-5 && Math.abs(xy[1]-l.lat)<1e-5);
  projections++;
 }
const scopes=[{}, {sample:'s100'}, {sample:'s200'},{area:'Africa'},{family:'Indo-European'}];
for(const s of scopes){
 const rows=scopeRows(d,s),{cells,paired}=crossTable(rows);
 assert.equal(cells.flat().reduce((a,b)=>a+b,0),paired);
 for(let a=1;a<=7;a++) for(let b=1;b<=5;b++){
  const ids=rows.filter(l=>l.values['81A']?.code===a && l.values['85A']?.code===b).map(r=>r.id);
  assert.equal(cells[a-1][b-1],ids.length);
  for(const feature of ['81A','85A'])assert.deepEqual(mapRows(rows,feature,0,[a,b]).map(r=>r.id),ids);
 }
}
assert.throws(()=>orderClues('No dominant order'));assert.ok(projections>2000);
console.log(JSON.stringify(crossTable(d)));
"""
    output=subprocess.run(['node','--input-type=module','--eval',script],cwd=ROOT,capture_output=True,text=True,check=True)
    table=json.loads(output.stdout)
    assert table['paired']==1028 and sum(table['counts']['85A'])==1184
