"""Reconstruct every delivered MRI/label cell and check the source ordinal report links."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import parse_qs,urlsplit

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
READER=ROOT/'web/radiology/lumbar-source-mri'
MEDIA=ROOT/'web/reference-media/lesson-sources/spider-lumbar-011'
PROOF=ROOT/'docs/spider-lumbar-011'


def test_clinical_volume_transport_restores_both_original_arrays_and_surface_files():
    raw=(READER/'manifest.json').read_bytes()
    m=json.loads(raw)
    assert hashlib.sha256(raw).hexdigest() in (READER/'lab.js').read_text()
    dims=tuple(m['shape'])
    assert dims==(126,512,675)
    image=np.empty(dims,dtype='<i2',order='F')
    labels=np.full(dims,255,dtype=np.uint8,order='F')
    for tile in m['bricks']:
        packed=(MEDIA/tile['file']).read_bytes()
        assert len(packed)==tile['bytes'] and hashlib.sha256(packed).hexdigest()==tile['sha256']
        buf=gzip.decompress(packed)
        assert hashlib.sha256(buf).hexdigest()==tile['decodedSHA256']
        cells=np.frombuffer(buf,dtype=np.uint8).reshape(-1,4)
        s=tuple(slice(v,v+n) for v,n in zip(tile['start'],tile['size']))
        assert np.all(labels[s]==255) and not cells[:,3].any()
        image[s]=cells[:,:2].copy().view('<i2').reshape(tile['size'],order='F')
        labels[s]=cells[:,2].reshape(tile['size'],order='F')
    assert hashlib.sha256(image[::-1,::-1,:].tobytes(order='F')).hexdigest()==m['originalImageSHA256']
    assert hashlib.sha256(labels[::-1,::-1,:].astype('<i2').tobytes(order='F')).hexdigest()==m['originalMaskSHA256']
    assert len(m['bricks'])==176 and len(m['labels'])==17
    assert sum(r['mesh']['triangles'] for r in m['labels'])==1173268
    counts=np.bincount(labels.ravel())
    for r in m['labels']:
        code=r['code'];mesh=r['mesh']
        assert counts[code]==r['voxelCount'] and labels[tuple(r['focus'])]==code
        payload=(MEDIA/mesh['file']).read_bytes()
        decoded=gzip.decompress(payload)
        assert hashlib.sha256(payload).hexdigest()==mesh['sha256']
        assert len(decoded)==12*(mesh['vertices']+mesh['triangles'])
        assert hashlib.sha256(decoded).hexdigest()==mesh['decodedSHA256']
    assert sorted(int(g['IVD label']) for g in m['grades'])==list(range(1,9))


def test_links_distinguish_source_numbering_from_clinical_levels_and_postoperative_findings():
    script="""
import {sourcesFor} from './web/radiology/spine-report-sources.mjs';
import fs from 'node:fs';
console.log(JSON.stringify(JSON.parse(fs.readFileSync(0)).map(args=>sourcesFor(...args))));
"""
    cases=[('ra.mri-lumbar-disc','numbering','vertebra'),('ra.mri-lumbar-disc','l4-l5-disc','disc'),
           ('mri.spine-lumbar-contrast','l3-l4-canal','canal'),('msk.mri-spine-lumbar-postoperative','l5-s1-disc-operative-bed','disc'),
           ('ra.thoracolumbar-injury','coverage','vertebra'),('mri.thoracolumbar-trauma','canal','canal'),
           ('ra.mri-lumbar-disc','l5-s1-right-foramen',None),('mri.thoracolumbar-trauma','cord',None),
           ('msk.mri-lumbosacral-plexus','right-l1-root',None),('ct.chest-abdomen-pelvis','numbering',None)]
    inp=json.dumps([[e,k] for e,k,_ in cases])
    rows=json.loads(subprocess.run(['node','--input-type=module','--eval',script],input=inp,capture_output=True,text=True,cwd=ROOT,check=True).stdout)
    for (exam,key,group),row in zip(cases,rows):
        if group is None:
            assert row is None
            continue
        assert 'independent numbering evidence' in row['note']
        if key=='numbering' and exam in {'ra.mri-lumbar-disc','mri.spine-lumbar-contrast'}:
            assert len(row['links'])==3
            context=urlsplit(row['links'][2]['href'])
            assert (context.path,parse_qs(context.query),context.netloc,context.fragment)==(
                '/app/radiology/vertebral-numbering/index.html',{'from':[exam]},'','')
        else:
            assert len(row['links'])==2
        for i,link in enumerate(row['links'][:2]):
            u=urlsplit(link['href']);p=parse_qs(u.query)
            assert u.path=='/app/radiology/lumbar-source-mri/index.html' and not u.netloc
            assert p==({'from':[exam],'group':[group],'view':['model']} if i else {'from':[exam],'group':[group]})
            assert u.fragment==('model' if i else '')
