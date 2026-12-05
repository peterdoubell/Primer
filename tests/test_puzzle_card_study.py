"""Exact counterfactual, assignment and randomization-test oracles for the classroom."""

import json
import math
import subprocess
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from primer.learning_games import authoring

ROOT = Path(__file__).resolve().parents[1]
NO_CARD = np.array([3, 5, 6, 6, 7, 9, 13, 15, 16, 16, 17, 19], dtype=np.int32)
EFFECT = np.array([4] * 6 + [2] * 6, dtype=np.int32)


@pytest.fixture(scope='module')
def result():
    script = """
import {possible, compare, observed, selectedByRule, distribution, draw} from './web/math/puzzle-card-study/model.mjs';
const out={rules:{},designs:{},sequences:{}};
for(const [id,mask] of Object.entries(selectedByRule))out.rules[id]=compare(mask);
for(const d of ['complete','blocked']){
 const masks=possible(d),ref=distribution(d,masks[0],'effects');
 out.designs[d]={masks,effects:Object.fromEntries(ref.counts),mean:ref.mean,sd:ref.sd,rows:masks.map(m=>{
   const t=distribution(d,m,'null'),c=compare(m);
   return [t.observedNumerator,t.extreme,t.p,c.standardized,t.mean,t.sd];
 }),example:Object.fromEntries(distribution(d,masks[0],'null').counts)};
}
for(const [seed,count] of [[27,924],[27,400],[4294967295,924],[93467,2147483649]]){
 let state=seed;const indices=[];
 for(let n=0;n<30;n++){const sample=draw(state,count);indices.push(sample.index);state=sample.state;}
 out.sequences[[seed,count]]=indices;
}
console.log(JSON.stringify(out));
"""
    return json.loads(
        subprocess.run(
            ['node', '--input-type=module', '--eval', script],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )


def test_comparing_like_with_like_can_succeed_or_fail(result):
    r = result['rules']['experience']
    g = r['groups']
    assert [(x['with'], x['without']) for x in g] == [(6, 6), (5, 1), (1, 5)]
    assert [x['difference'] for x in g] == pytest.approx([-3, 4, 2])
    assert r['standardized'] == 3
    r = result['rules']['baseline']
    assert [x['difference'] for x in r['groups']] == pytest.approx([-5, 0.4, -1.6])
    assert r['standardized'] == pytest.approx(-0.6)
    assert EFFECT.mean() == 3


@pytest.mark.parametrize('design,n', [('complete', 924), ('blocked', 400)])
def test_every_assignment_and_two_sided_sharp_null_tail(result, design, n):
    assignments = [
        s for s in combinations(range(12), 6) if design == 'complete' or sum(i < 6 for i in s) == 3
    ]
    masks = sorted(sum(1 << i for i in s) for s in assignments)
    assert len(masks) == n and masks == result['designs'][design]['masks']
    assign = np.array([[(mask >> i) & 1 for i in range(12)] for mask in masks], dtype=np.int32)
    signs = 2 * assign - 1
    scores = NO_CARD + assign * EFFECT
    actual = (signs * scores).sum(axis=1)
    # Each column is one realised set of fixed observed outcomes. Its rows
    # exhaust all allocations allowed by that experiment's original design.
    shuffled = signs @ scores.T
    reference = result['designs'][design]
    values, counts = np.unique(actual, return_counts=True)
    assert {int(k): v for k, v in reference['effects'].items()} == dict(zip(values, counts))
    assert reference['mean'] == EFFECT.mean() and reference['sd'] == pytest.approx(np.std(actual / 6))
    values, counts = np.unique(shuffled[:, 0], return_counts=True)
    assert {int(k): v for k, v in reference['example'].items()} == dict(zip(values, counts))
    for i, (observed, tail, p, standardized, null_mean, null_sd) in enumerate(reference['rows']):
        assert observed == actual[i]
        assert tail == np.sum(np.abs(shuffled[:, i]) >= abs(observed))
        assert p == pytest.approx(tail / n) and 0 < p <= 1
        assert null_mean == 0 and null_sd == pytest.approx(np.std(shuffled[:, i] / 6))
        within = []
        for start in (0, 6):
            received = assign[i, start : start + 6].astype(bool)
            if received.all() or not received.any():
                break
            group = scores[i, start : start + 6]
            within.append(group[received].mean() - group[~received].mean())
        if len(within) == 2:
            assert standardized == pytest.approx(sum(within) / 2)
        else:
            assert standardized is None
    assert sum(row[3] is None for row in reference['rows']) == (2 if design == 'complete' else 0)
    assert reference['rows'][0][1] == (4 if design == 'complete' else 344)


def test_seed_replay_and_signed_integer_rejection(result):
    maximum = 2**32 - 1
    for key, indices in result['sequences'].items():
        state, count = map(int, key.split(','))
        limit = maximum - maximum % count
        for index in indices:
            while True:
                state ^= (state << 13) & maximum
                state ^= state >> 17
                state ^= (state << 5) & maximum
                if state - 1 < limit:
                    break
            assert index == (state - 1) % count


def test_game_and_lesson_have_an_unambiguous_transfer():
    registry = json.loads((ROOT / 'web/activities/registry.json').read_bytes())
    assert any(r['href'] == '/app/math/puzzle-card-study/index.html' for r in registry['math.3.statistics'])
    game = ROOT / 'data/learning-games/mathematics-puzzle-card-study.lg'
    seq = authoring.parse(game.read_text(), game.name)[0]
    steps = [b for b in seq['beats'] if b['kind'] == 'step']
    assert steps[1]['answers'] == [['3', '+3']] and steps[-1]['transfer']
    assert str(math.comb(6, 3) ** 2) in steps[-1]['why']
