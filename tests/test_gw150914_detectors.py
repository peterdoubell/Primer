"""Compare the interactive timing, spectra and 3-D direction solver to the published Figure 1 arrays."""
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / 'web/physics/gw150914-detectors'
SOURCE = ROOT / 'web/reference-media/lesson-sources/gw150914'
META = json.loads((READER / 'source.json').read_bytes())
WINDOWS = {'early': (.27, .33), 'chirp': (.34,.42), 'late': (.422,.447)}


@pytest.fixture(scope='module')
def calculations():
    script = """
import fs from 'node:fs';
import {parseTrace,lagScan,timeFrequency,timingRing,baseline,scoreWindows}
  from './web/physics/gw150914-detectors/model.mjs';
const manifest=JSON.parse(fs.readFileSync('web/physics/gw150914-detectors/source.json'));
const result={correlations:{},spectra:{},rings:{},baseline:baseline(manifest.verticesMetres)};
for(const [kind,sites] of Object.entries(manifest.waveforms)){
  const data={};
  for(const [site,record] of Object.entries(sites)){
    const text=fs.readFileSync('web/reference-media/lesson-sources/gw150914/'+record.file,'utf8');
    data[site]=parseTrace(text,record);
    for(const size of [256,512,1024])result.spectra[[kind,site,size]]=timeFrequency(data[site],size);
  }
  for(const [win,limits] of Object.entries(scoreWindows)){
    for(const invert of [true,false])result.correlations[[kind,win,invert]]=lagScan(data.H,data.L,limits,invert);
  }
}
for(const delay of [-10.2,-10,-6.9,0,6.9,10,10.2])result.rings[delay]=timingRing(manifest.verticesMetres,delay);
console.log(JSON.stringify(result));
"""
    return json.loads(subprocess.run(['node','--input-type=module','--eval',script],cwd=ROOT,
                                     check=True,capture_output=True,text=True).stdout)


def test_every_source_table_and_photograph_is_pinned_and_both_lessons_reach_the_study():
    assert hashlib.sha256((READER/'source.json').read_bytes()).hexdigest() in (READER/'lab.js').read_text()
    count = 0
    for kind, sites in META['waveforms'].items():
        for site, record in sites.items():
            path = SOURCE / record['file']
            assert hashlib.sha256(path.read_bytes()).hexdigest() == record['sha256']
            t, strain = np.loadtxt(path).T
            assert len(t) == record['samples'] and (t[0],t[-1]) == (record['first'],record['last'])
            assert record['url'] == f'https://gwosc.org/GW150914data/P150914/fig1-{kind}-{site}.txt'
            np.testing.assert_allclose(np.diff(t),1/16384,rtol=0,atol=1e-15)
            assert np.max(np.abs(strain)) < 1.5
            count += len(t)
    assert count == 20645
    for record in META['photos'].values():
        raw = (SOURCE/record['file']).read_bytes()
        assert len(raw)==record['bytes'] and hashlib.sha256(raw).hexdigest()==record['sha256']
    registry=json.loads((ROOT/'web/activities/registry.json').read_bytes())
    for lesson in ['phys.5.gr-cosmo','phys.4.experiment']:
        assert any(a['href']=='/app/physics/gw150914-detectors/index.html' for a in registry[lesson])


def test_delay_sign_and_all_paired_samples_against_native_arrays(calculations):
    for kind,sites in META['waveforms'].items():
        ht,h = np.loadtxt(SOURCE/sites['H']['file']).T
        lt,l = np.loadtxt(SOURCE/sites['L']['file']).T
        for period,(start,end) in WINDOWS.items():
            used=(lt>=start)&(lt<=end)
            t=lt[used]; y=l[used]
            for invert,sign in [('true',-1),('false',1)]:
                rows=calculations['correlations'][f'{kind},{period},{invert}']
                assert len(rows)==201
                for i,row in enumerate(rows):
                    assert row['ms']==(i-100)/10 and row['count']==len(t)
                    query=t+row['ms']/1000
                    assert min(query)>=min(ht) and max(query)<=max(ht)
                    x=sign*np.interp(query,ht,h)
                    assert abs(row['r']-np.corrcoef(x,y)[0,1])<1e-11
                    assert abs(row['rms']-np.sqrt(np.mean((x-y)**2)))<1e-11
    peak=max(calculations['correlations']['observed,chirp,true'],key=lambda p:p['r'])
    assert peak['ms']==7.4 and abs(peak['r']-.8746430850977673)<1e-11


def test_every_time_frequency_cell_against_numpy_hann_fft(calculations):
    for kind,sites in META['waveforms'].items():
        for site,record in sites.items():
            t,h=np.loadtxt(SOURCE/record['file']).T
            for size in [256,512,1024]:
                actual=calculations['spectra'][f'{kind},{site},{size}']
                hann=np.hanning(size)
                full=np.lib.stride_tricks.sliding_window_view(h,size)[::64]
                amplitude=2*np.abs(np.fft.rfft(full*hann,n=2048,axis=1)[:,5:45])/sum(hann)
                assert actual['frequencies']==list(range(40,353,8))
                np.testing.assert_allclose([r['amplitudes'] for r in actual['columns']],amplitude,rtol=1e-10,atol=1e-14)
                np.testing.assert_allclose([r['time'] for r in actual['columns']],t[:len(h)-size+1:64]+(size-1)/32768,rtol=0,atol=1e-15)
                assert abs(actual['peak']-amplitude.max())<1e-12


def test_ring_directions_satisfy_propagation_delay_in_metric_detector_coordinates(calculations):
    delta=np.array(META['verticesMetres']['H'])-np.array(META['verticesMetres']['L'])
    actual=calculations['baseline']
    np.testing.assert_array_equal(actual['delta'],delta)
    assert abs(actual['length']-np.linalg.norm(delta))<1e-8 and 10<actual['ms']<10.1
    for value,ring in calculations['rings'].items():
        delay=float(value)
        if abs(delay)>actual['ms']:
            assert not ring
            continue
        n=np.array(ring)
        assert n.shape==(361,3)
        np.testing.assert_allclose(np.linalg.norm(n,axis=1),1,atol=1e-14)
        np.testing.assert_allclose(-1000*n.dot(delta)/299792458,delay,atol=1e-13)
        np.testing.assert_allclose(n[0],n[-1],atol=1e-14)
