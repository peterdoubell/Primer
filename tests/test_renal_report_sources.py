"""C3N-03018 native samples/planes and the four clinical renal report link sets."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
from urllib.parse import parse_qs, urlsplit

import numpy as np
from PIL import Image
from pypdf import PdfReader
from pypdf.generic import IndirectObject

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / 'web/anatomy/cptac-renal-contours'
PUBLISHED = ROOT / 'docs/renal-report-source-study'
EXAMS = ['ra.solid-renal-masses', 'ra.renal-cysts-bosniak', 'mri.renal-mass', 'mri.renal-cyst']


def node(script, inputs=None):
    return json.loads(subprocess.run(['node','--input-type=module','--eval',script], input=json.dumps(inputs),
                                    text=True,cwd=ROOT,capture_output=True,check=True).stdout)


def test_source_panels_calibrated_to_original_figure_rectangles():
    source=json.loads((PUBLISHED/'source.json').read_bytes())
    article=ET.parse(PUBLISHED/'PMC9623058.1.xml')
    reader=ROOT/'web/radiology/renal-mass-comparison'
    archived=(PUBLISHED/'PMC9623058.1.pdf').read_bytes()
    assert hashlib.sha256(archived).hexdigest()==source['pdfSHA256']
    assert hashlib.sha256((reader/'sources.json').read_bytes()).hexdigest() in (reader/'lab.js').read_text()
    public = json.loads((reader/'sources.json').read_bytes())
    assert len(public['figures'])==3 and sum(len(f['panels']) for f in public['figures'])==10
    pdf = PdfReader(PUBLISHED/'PMC9623058.1.pdf')
    for fig,display in zip(source['figures'],public['figures']):
        assert fig['panels']==display['panels']
        caption=article.find(f'.//fig[@id="f{fig["figure"]}"]/caption')
        assert ''.join(caption.itertext())==fig['sourceCaption']
        path=ROOT/'web/reference-media/lesson-sources/renal-masses'/fig['file']
        payload=path.read_bytes()
        obj=pdf.get_object(IndirectObject(fig['sourceObject'],0,pdf))
        assert obj['/Filter']=='/DCTDecode' and obj._data==payload
        assert hashlib.sha256(payload).hexdigest()==fig['sha256']==display['sha256']
        small=PUBLISHED/'pmc-web'/fig['pmcThumbnail']
        assert hashlib.sha256(small.read_bytes()).hexdigest()==fig['pmcThumbnailSHA256']
        with Image.open(small) as repository_image, Image.open(path) as publisher_image:
            resize=publisher_image.convert('RGB').resize(repository_image.size,Image.Resampling.LANCZOS)
            error=np.array(resize,dtype=float)-np.array(repository_image.convert('RGB'),dtype=float)
            assert np.sqrt(np.mean(error**2))/255 < .025
        with Image.open(path) as im:
            assert list(im.size)==fig['size']
            for panel in fig['panels']:
                x,y,w,h=panel['bounds']
                assert 0<=x<x+w<=im.width and 0<=y<y+h<=im.height
                assert hashlib.sha256(im.convert('RGB').crop((x,y,x+w,y+h)).tobytes()).hexdigest()==panel['rgbSHA256']
    assert source['article']['license']=='CC BY 4.0' and 'doi.org/10.3389/fonc.2022.1004690' in (PUBLISHED/'README.md').read_text()


def test_all_ct_sections_and_all_original_annotation_areas():
    raw=(CASE/'case.json').read_bytes();case=json.loads(raw)
    assert hashlib.sha256(raw).hexdigest() in (CASE/'viewer.js').read_text()
    source=json.loads((ROOT/'docs/cptac-renal-source-review/volume-reference/original-source-polylines.json').read_bytes())
    ct=gzip.decompress((CASE/'ct.gz').read_bytes())
    assert source['source_volume_uncompressed_sha256']==case['source_ct_sha256']
    assert hashlib.sha256(ct).hexdigest()==case['ct_sha256']
    data=np.frombuffer(ct,dtype='<i2').reshape(tuple(reversed(case['shape'])))
    result=node("""
import fs from 'node:fs'; import zlib from 'node:zlib';import crypto from 'node:crypto';
import {planes, sectionImage, cutContour, outlineArea} from './web/anatomy/cptac-renal-contours/geometry.mjs';
const root='web/anatomy/cptac-renal-contours/',s=JSON.parse(fs.readFileSync(root+'case.json')),ct=new Int16Array(Uint8Array.from(zlib.gunzipSync(fs.readFileSync(root+'ct.gz'))).buffer);
const sets={};
for(const [key,axes] of Object.entries(planes)){
  sets[key]=[];
  for(let k=0;k<s.shape[axes.n];k++){
    const selected=[0,0,0];selected[axes.n]=k;
    const rgba=sectionImage(ct,s.shape,axes,selected,50,400);
    sets[key].push(crypto.createHash('sha256').update(rgba.filter((v,i)=>i%4===0)).digest('hex'));
  }
}
const contours=s.contours.map(row=>{const coords=row.coordinates.map(Number), points=[];
for(let i=0;i<coords.length;i+=3)points.push(coords.slice(i,i+3));
return {area:outlineArea(points), hits:cutContour(points,1,60.5).hits};});
console.log(JSON.stringify({sets,contours}));
""")
    for key, sections in [('axial',list(data)),('coronal',[data[:,j,:][::-1] for j in range(data.shape[1])]),
                          ('sagittal',[data[:,:,i][::-1] for i in range(data.shape[2])])]:
        assert [hashlib.sha256(np.rint(np.clip(255*((p.astype(float)-50)/400+.5),0,255)).astype('u1').tobytes()).hexdigest()
                for p in sections]==result['sets'][key]
    assert len(source['contours'])==len(case['contours'])==75
    for contour,native,actual in zip(case['contours'],source['contours'],result['contours']):
        assert contour['plane']==native['native_acquisition1_plane_index']
        assert contour['coordinates']==native['source_decimal_lps_xyz_mm']
        p=np.asarray(contour['coordinates'],dtype=float).reshape(-1,3)
        a,b=p,np.roll(p,-1,axis=0)
        area=abs(float(np.sum(a[:,0]*b[:,1]-a[:,1]*b[:,0])))/2
        assert abs(actual['area']-area)<1e-7
        hits=[]
        for u,v in zip(a,b):
            if min(u[1],v[1])<60.5<max(u[1],v[1]):
                hits.append(u+(v-u)*((60.5-u[1])/(v[1]-u[1])))
        assert len(hits)==len(actual['hits'])
        if hits: assert np.allclose(hits,actual['hits'],rtol=0,atol=1e-8)


def test_renal_sources_are_matching_side_and_role_on_the_original_four_form_ids():
    forms=json.loads((ROOT/'data/radiology/descriptor-reporting.json').read_bytes())['forms']
    inputs={e['id']:[s['anatomy_id'] for s in e['sections']] for e in forms['rad.4.kidney']['investigations'] if e['id'] in EXAMS}
    result=node("""
import fs from 'node:fs';import {renalSourcesFor} from './web/radiology/renal-report-sources.mjs';
const items=JSON.parse(fs.readFileSync(0));
console.log(JSON.stringify(Object.fromEntries(Object.entries(items).map(([exam,rows])=>[exam,Object.fromEntries(rows.map(r=>[r,renalSourcesFor(exam,r)]))]))));
""",inputs)
    torso={l['sourceLabel']:l for l in json.loads((ROOT/'web/anatomy/ct-torso-s0028/manifest.json').read_bytes())['labels']}
    bp=json.loads((ROOT/'web/anatomy/bp3d-renal-4.3/surfaces.json').read_bytes())
    for exam, rows in result.items():
        assert len(rows)==19
        assert {k for k,v in rows.items() if not v}=={'left-collecting-system','nodes-right-hilar','nodes-left-hilar','nodes-paracaval','nodes-para-aortic','free-fluid','free-gas'}
        for key, entry in rows.items():
            if not entry:continue
            for link in entry['links']:
                url=urlsplit(link['href']);q=parse_qs(url.query);assert (ROOT/'web'/url.path.removeprefix('/app/')).is_file()
                assert q['from']==[exam] and not url.netloc
                if 'ct-torso-s0028' in url.path:
                    code=q['label'][0];assert torso[code]['voxelCount']>0
                    if key.startswith(('left-','right-')):assert code.endswith(key.split('-')[0])
                if 'bp3d-renal' in url.path:
                    label={r['name'].lower() for r in bp if r['source_fma']==q['group'][0]}
                    assert label=={key.replace('-',' ')}
        comparison=rows['renal-lesion']['links'][1]['href']
        if 'cyst' in exam:assert 'kidney_cyst_left' in comparison
        else:assert 'cptac-renal-contours' in comparison
