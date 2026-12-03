"""The editor checks the argument as a whole against a bounded empirical source."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from primer.learning_games import authoring

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / 'web/language/evidence-paragraph'
FACTS = json.loads((LAB / 'source.json').read_bytes())


@pytest.fixture(scope='module')
def grades():
    script = """
import fs from 'node:fs';
import {assignments, measures, review, roles} from './web/language/evidence-paragraph/model.mjs';
const facts=JSON.parse(fs.readFileSync('web/language/evidence-paragraph/source.json'));
const cases=assignments(facts);
const result={measurements:measures(facts), cases:{}};
for(const [id,a] of Object.entries(cases)){
  const reviewed=[];
  function walk(picks, index){
    if(index===roles.length){
      reviewed.push([roles.map(([k])=>picks[k]),review(a,picks).map(issue=>issue.role)]);
      return;
    }
    const role=roles[index][0];
    for(const [choice] of a.choices[role])walk({...picks,[role]:choice},index+1);
  }
  walk({},0);
  let invalid=false;
  try{review(a,{...a.initial,warrant:'foreign-sentence'});}catch{invalid=true;}
  result.cases[id]={reviewed,invalid,initial:review(a,a.initial)};
}
console.log(JSON.stringify(result));
"""
    return json.loads(
        subprocess.run(
            ['node', '--input-type=module', '--eval', script],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )


def test_rounding_units_denominators_and_clock_change(grades):
    # Numbers independently reproduced by the source verifier from 178 cohort
    # rows and the investigators' annual schoolwide attendance analysis.
    assert grades['measurements'] == dict(
        startDifference=55,
        sleepBefore=410,
        sleepAfter=444,
        sleepDifference=34,
        gradePoints=4.5,
        changes=[1.9, 0.1],
    )
    assert [r['students'] for r in FACTS['cohorts']] == [94, 84]
    assert [r['earlierTotal'] for r in FACTS['tardies']] == [8591, 6199]
    assert [r['laterTotal'] for r in FACTS['tardies']] == [5992, 6088]
    assert hashlib.sha256((LAB / 'source.json').read_bytes()).hexdigest() in (LAB / 'lab.js').read_text()


def test_all_paragraphs_and_dependencies(grades):
    sleep = grades['cases']['sleep']
    attendance = grades['cases']['attendance']
    assert all(
        case['invalid'] and case['initial'] and len(case['reviewed']) == 243 for case in (sleep, attendance)
    )
    expected_sleep = {
        (claim, 'medians', 'difference', objection, reply)
        for claim in ['bounded', 'association']
        for objection, reply in [('cohorts', 'design'), ('measurement', 'device')]
    }
    expected_attendance = {
        (claim, evidence, warrant, objection, reply)
        for claim, evidence, warrant in [
            ('one', 'one', 'rate'),
            ('one', 'both', 'rate'),
            ('both', 'both', 'scope'),
        ]
        for objection, reply in [('time', 'design'), ('enrolment', 'rate')]
    }
    for case, expected in [(sleep, expected_sleep), (attendance, expected_attendance)]:
        assert {tuple(ids) for ids, problems in case['reviewed'] if not problems} == expected
        assert len({tuple(ids) for ids, _ in case['reviewed']}) == 243
    failed = {tuple(ids): set(notes) for ids, notes in attendance['reviewed']}
    assert 'evidence' in failed['both', 'one', 'scope', 'time', 'design']
    assert 'reply' in failed['one', 'one', 'rate', 'time', 'rate']
    assert 'warrant' in failed['one', 'one', 'scope', 'time', 'design']


def test_reader_entry_and_assessed_transfer_reference_actual_records():
    j = json.loads((ROOT / 'web/activities/registry.json').read_bytes())
    assert any(a['href'] == '/app/language/evidence-paragraph/index.html' for a in j['lang.3.essays'])
    assert 'href="/app/#/node/lang.3.essays"' in (LAB / 'index.html').read_text()
    path = ROOT / 'data/learning-games/language-evidence-paragraph.lg'
    seq = authoring.parse(path.read_text(), path.name)[0]
    steps = [beat for beat in seq['beats'] if beat['kind'] == 'step']
    assert [step['type'] for step in steps] == ['compare', 'predict', 'predict']
    transfer = steps[-1]
    assert transfer['transfer']
    for r in FACTS['tardies']:
        assert (
            str(r['earlierPerStudent']) in transfer['prompt']
            and str(r['laterPerStudent']) in transfer['prompt']
        )
