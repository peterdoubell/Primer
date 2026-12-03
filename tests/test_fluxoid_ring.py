"""Independent high-precision quantum, circuit branches and authentic curriculum entry."""

from decimal import Decimal, localcontext
import json
from pathlib import Path
import subprocess

import pytest

from primer.curriculum import Curriculum
from primer.learning_games.catalog import Catalog

ROOT = Path(__file__).resolve().parents[1]
PATH = '/app/physics/fluxoid-ring/index.html'
NODE = 'phys.5.condensed'


def js(source, data=None):
    proc = subprocess.run(
        [
            'node',
            '--input-type=module',
            '-e',
            """
        import {branch,lowestWindings,PHI0,chartWindow} from './web/physics/fluxoid-ring/model.mjs';
        import fs from 'node:fs';
      """
            + source,
        ],
        input=json.dumps(data),
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=True,
    )
    return json.loads(proc.stdout)


def test_shipped_branches_against_independent_decimal_equations():
    states = [
        [n, f, k]
        for n in [-5, -3, 0, 2, 3, 5]
        for f in [-5, -2.5, -0.51, -0.5, 0, 0.49, 0.5, 0.51, 1, 2.25, 2.5, 5]
        for k in [0, 5, 50, 200]
    ]
    values = js(
        'console.log(JSON.stringify(JSON.parse(fs.readFileSync(0)).map(([n,f,k])=>branch(n,f,k*1e-12))));',
        states,
    )
    with localcontext() as ctx:
        ctx.prec = 64
        q = Decimal('6.62607015e-34') / (2 * Decimal('1.602176634e-19'))
        for (n, f, k), row in zip(states, values):
            phi = Decimal(str(f)) * q
            lg = Decimal('50e-12')
            lk = Decimal(k) * Decimal('1e-12')
            current = (Decimal(n) * q - phi) / (lg + lk)
            mag = (lg * Decimal(n) * q + lk * phi) / (lg + lk)
            for key, expected in {
                'current': current,
                'magnetic': mag,
                'kineticFlux': lk * current,
                'fluxoid': n * q,
                'energy': (n * q - phi) ** 2 / (2 * (lg + lk)),
                'magneticEnergy': lg * current**2 / 2,
                'kineticEnergy': lk * current**2 / 2,
            }.items():
                assert row[key] == pytest.approx(
                    float(expected),
                    rel=2e-13,
                    abs=1e-29 if key in ('magnetic', 'fluxoid', 'kineticFlux') else 1e-35,
                )
            assert row['magnetic'] + row['kineticFlux'] == pytest.approx(row['fluxoid'], abs=1e-29)
            assert row['field'] == pytest.approx(float(phi) / 3.141592653589793e-10, abs=1e-19)


def test_equilibrium_ties_periodic_energy_and_current_sign():
    result = js("""
      const biases=[-2.5,-.50001,-.5,-.49999,0,.49999,.5,.50001,2.5];
      const periodic=[],step=1e-5;
      for(const f of biases)for(const n of [-3,0,3]){
        const x=branch(n,f,50e-12),y=branch(n+1,f+1,50e-12);
        const derivative=(branch(n,f+step,50e-12).energy-branch(n,f-step,50e-12).energy)/(2*step*PHI0);
        periodic.push([x.current,y.current,-derivative,x.energy,y.energy]);
      }
      console.log(JSON.stringify({nearest:biases.map(lowestWindings),periodic,three:branch(3,0,0),five:branch(5,0,0),zero:branch(4,4,150e-12),tie:[branch(2,2.5,50e-12),branch(3,2.5,50e-12)]}));
    """)
    assert result['nearest'] == [[-3, -2], [-1], [-1, 0], [0], [0], [0], [0, 1], [1], [2, 3]]
    for i, j, slope, f, g in result['periodic']:
        assert i == pytest.approx(j, abs=1e-18) and i == pytest.approx(slope, abs=2e-14)
        assert f == pytest.approx(g, abs=1e-32)
    assert result['zero']['current'] == result['zero']['energy'] == 0
    assert result['three']['magnetic'] * 1e15 == pytest.approx(6.203501545)
    assert result['five']['magnetic'] * 1e15 == pytest.approx(10.339169242)
    a, b = result['tie']
    assert a['current'] == -b['current'] and a['energy'] == b['energy']


def test_ring_is_available_from_both_lesson_and_learning_sequence():
    c = Curriculum()
    links = json.loads((ROOT / 'web/activities/registry.json').read_bytes())[NODE]
    assert [r['href'] for r in links].count(PATH) == 1
    returned = Catalog(c.nodes).existing_activities(c.node(NODE))
    assert any(x['kind'] == 'activity' and x.get('href') == PATH for x in returned)
