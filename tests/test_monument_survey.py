"""Independent checks of the NOAA controls, local projection and right triangle."""
import hashlib
import json
import math
import subprocess
from pathlib import Path

import pytest

from primer.learning_games import authoring

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'web/math/monument-survey'
SOURCE = json.loads((STUDY / 'survey.json').read_text())
# Inverse geodesics from NOAA tables 14–15, calculated separately with
# GeographicLib 2.1 Geodesic(6378137, 1/298.257222101).Inverse (GRS 80).
# Each row gives geodesic length, initial azimuth, mark height, instrument height.
REFERENCE = {
    'UA0024': (119.2208810711, -71.7327446967, -5.193, 1.4413),
    'AI4421': (363.4477713201, -97.9976437407, -10.099, 1.6529),
    'DL6618': (337.5519537216, 115.6349123746, -.686, 1.1135),
    'HV1846': (508.8055940292, -12.8450903951, -7.010, 1.7113),
    'HV1847': (636.3398336391, -10.2719338635, -3.832, .3300),
}


@pytest.fixture(scope='module')
def results():
    js = """
import fs from 'node:fs';
import {surveyStations,monument,sight} from './web/math/monument-survey/model.mjs';
const source=JSON.parse(fs.readFileSync('web/math/monument-survey/survey.json'));
const stations=surveyStations(source).map(s=>{
  const angles=Array.from({length:701},(_,i)=>Math.floor(s.targetAngle)-3+i/100);
  angles.push(s.targetAngle);
  return {...s,readings:angles.map(a=>[a,sight(s,a,source.peak.reflectorM)])};
});
console.log(JSON.stringify({stations,corners:monument(source)}));
"""
    return json.loads(subprocess.run(['node','--input-type=module','--eval',js], cwd=ROOT,
                                     capture_output=True, text=True, check=True).stdout)


def test_geodetic_controls_and_native_field_photo():
    assert SOURCE['peak']['heightM'] == 169.046
    assert SOURCE['peak']['standardDeviationM'] == .001
    assert SOURCE['peak']['reflectorM'] == .3723
    assert hashlib.sha256((STUDY/'survey.json').read_bytes()).hexdigest() in (STUDY/'lab.js').read_text()
    photo = ROOT / 'web/reference-media/lesson-sources/monument-survey' / SOURCE['photo']['file']
    assert hashlib.sha256(photo.read_bytes()).hexdigest() == SOURCE['photo']['sha256']
    assert SOURCE['photo']['sha256'] == 'd5da9c4389da19c9c988a68bb49690e17d59a169fec70a085eff04b4ef09a2ca'


def test_all_positions_and_sight_angles_against_independent_geodesics(results):
    assert {s['pid'] for s in results['stations']} == set(REFERENCE)
    for s in results['stations']:
        distance, azimuth, mark, offset = REFERENCE[s['pid']]
        assert abs(s['horizontal'] - distance) < 2e-6
        assert abs(math.degrees(math.atan2(s['east'], s['north'])) - azimuth) < 2e-8
        assert (s['markM'], s['instrumentM']) == (mark, offset)
        assert s['targetAngle'] == pytest.approx(math.degrees(math.atan2(169.4183-mark-offset,distance)), abs=1e-7)
        for angle, reading in s['readings']:
            # Derive the rise independently via the slope and its vertical projection.
            slant = distance / math.cos(math.radians(angle))
            rise = slant * math.sin(math.radians(angle))
            assert reading['slope'] == pytest.approx(slant, abs=2e-6)
            assert reading['rise'] == pytest.approx(rise, abs=2e-6)
            assert reading['peak'] == pytest.approx(mark+offset+rise-.3723, abs=2e-6)
            assert reading['miss'] == pytest.approx(reading['peak']-169.046, abs=1e-10)
        assert s['readings'][-1][1]['peak'] == pytest.approx(169.046, abs=1e-10)


def test_schematic_dimensions_and_lesson_game_sources(results):
    base, top = results['corners'][:4], results['corners'][4:8]
    assert max(p[0] for p in base)-min(p[0] for p in base) == pytest.approx((55+1.5/12)*.3048)
    assert max(p[0] for p in top)-min(p[0] for p in top) == pytest.approx((34+5.5/12)*.3048)
    assert all(p[2] == 152.4 for p in top)
    assert results['corners'][-1] == [0,0,169.046]
    reg=json.loads((ROOT/'web/activities/registry.json').read_text())
    assert any(a['href']=='/app/math/monument-survey/index.html' for a in reg['math.3.trig'])
    path=ROOT/'data/learning-games/mathematics-monument-survey.lg'
    game=authoring.parse(path.read_text(),path.name)[0]
    steps=[b for b in game['beats'] if b['kind']=='step']
    assert steps[1]['answers']==[['169.4183']]
    assert steps[-1]['transfer'] and '0.4275' in steps[-1]['prompt']
