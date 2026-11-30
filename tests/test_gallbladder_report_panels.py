"""Verify publication pixels, crop bounds, source selection and return paths from the report rows."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import parse_qs, urlsplit

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
READER=ROOT/'web/radiology/gallbladder-panels'
AREA=['gallbladder-lumen','gallbladder-wall','pericholecystic']
EXAMS=['ct.liver-mass','ct.liver-lirads','ct.liver-lirads-calculated','ra.liver-masses','ra.liver-lirads',
       'liver.lirads-calculated','ra.ct-pancreatitis','ra.ct-pancreatic-cancer','ra.pancreatic-cysts','ra.ultrasound-gallbladder']


def test_manifest_preserves_full_source_pixels_and_each_named_panel():
    raw=(READER/'manifest.json').read_bytes()
    data=json.loads(raw)
    assert hashlib.sha256(raw).hexdigest() in (READER/'lab.js').read_text()
    rows=data['figures']
    assert len({r['id'] for r in rows})==len(rows)
    assert {r['article'] for r in rows}==set(data['articles'])
    assert all(article['license']=='CC BY 4.0' and article['authors'] and article['doi'] for article in data['articles'].values())
    scope=Counter()
    for row in rows:
        source=row['src']
        if source.startswith('/app/reference-media/radiology-open/'):
            path=ROOT/'web/reference-media/radiology-open'/source.rsplit('/',1)[1]
        else:
            assert source.startswith('/source-media/reference-media/lesson-sources/gallstone-imaging/')
            path=ROOT/'web/reference-media/lesson-sources/gallstone-imaging'/source.rsplit('/',1)[1]
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
        with Image.open(path) as image:
            assert (image.width,image.height,image.mode)==(row['width'],row['height'],row['mode'])
            assert len({p['id'] for p in row['panels']})==len(row['panels'])
            for panel in row['panels']:
                x,y,w,h=panel['bounds']
                assert 0<=x<x+w<=image.width and 0<=y<y+h<=image.height
                cropped=image.crop((x,y,x+w,y+h))
                assert hashlib.sha256(cropped.tobytes()).hexdigest()==panel['pixel_sha256']
                scope[row['article'],panel['modality']]+=1
        assert row['caption'] and set(row['areas']) <= set(AREA)
    assert scope['PMC5359147','CT']==1 and scope['PMC12181115','CT']==3
    assert scope['PMC12181115','Radiography']==1
    assert len(rows)==17 and sum(scope.values())==29
    assert scope['PMC7002643','CT']==6 and scope['PMC7002643','MRI']==1 and scope['PMC7002643','Ultrasound']==2
    peer=json.loads((ROOT/'docs/gallstone-attention-source/figures.json').read_bytes())
    by_id={r['id']:r for r in rows}
    for published in peer['figures']:
        row=by_id['pmc7002643-fig'+str(published['figure'])]
        assert row['caption']==published['caption'] and row['sha256']==published['sha256']
        assert [p['bounds'] for p in row['panels']]==[p['rectXYWH'] for p in published['panels']]
    assert by_id['pmc7002643-fig3']['panels'][0]['modality']==by_id['pmc7002643-fig4']['panels'][0]['modality']=='CT'


def test_report_sources_open_only_the_anatomy_and_investigation_requested():
    src="""
import fs from 'node:fs';
import {sourcesFor} from './web/radiology/liver-report-sources.mjs';
const rows=JSON.parse(fs.readFileSync(0));
console.log(JSON.stringify(rows.map(([id,key])=>sourcesFor(id,key)?.links.filter(l=>l.href.includes('/gallbladder-panels/'))||[])));
"""
    cases=[(exam,key) for exam in EXAMS for key in AREA]+[('ct.chest-abdomen-pelvis','gallbladder-pancreas-and-spleen')]
    unrelated=[('ra.ultrasound-gallbladder','common-bile-duct'),('ct.chest-abdomen-pelvis','liver'),('ct.trauma-panscan','gallbladder-wall')]
    rows=json.loads(subprocess.run(['node','--input-type=module','--eval',src],input=json.dumps(cases+unrelated),text=True,
                                   capture_output=True,cwd=ROOT,check=True).stdout)
    for (exam,key),links in zip(cases,rows):
        entry,=links
        url=urlsplit(entry['href'])
        area='gallbladder-wall' if exam=='ct.chest-abdomen-pelvis' else key
        assert url.path=='/app/radiology/gallbladder-panels/index.html'
        assert parse_qs(url.query)=={'from':[exam],'area':[area]}
    assert rows[len(cases):]==[[],[],[]]


def test_separate_atlas_uses_published_gallbladder_cystic_and_extrahepatic_geometry():
    atlas=ROOT/'web/anatomy/bp3d-biliary-4.3'
    source_ids=['FJ2817','FJ3080','FJ4526','FJ3079-common-hepatic','FJ3079-common-bile']
    surfaces={r['file'].removesuffix('.mesh.gz'):r for r in json.loads((atlas/'surfaces.json').read_bytes())}
    assert [surfaces[s]['name'].split(' · ')[0] for s in source_ids]==[
        'Gallbladder','Cystic duct','Cystic duct','Common hepatic duct','Common bile duct']
    assert repr(source_ids) in (atlas/'surface-viewer.js').read_text()
    assert 'group=gallbladder-outflow' in (READER/'index.html').read_text()
