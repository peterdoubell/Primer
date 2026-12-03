"""Keep scope-dependent report obligations separate from the examples the CT reader can show."""

from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
from urllib.parse import urlsplit
import json
import subprocess

import pytest

from tools.anatomy_sources import build_lumbar_ct_inventory as ct
from primer.descriptor_reporting import section_scope_active


@pytest.fixture(scope='module')
def inventory():
    return ct.read(ct.ROOT, ct.OUTPUTS[ct.EXAM])


def test_current_inventory_accounts_for_every_exact_field_and_quick_statement(inventory):
    assert ct.references(inventory) == inventory['partial_source_links']
    authored, compiled, quick = ct.reports(ct.ROOT)
    a = {s['id']: s for s in authored['sections']}
    c = {s['anatomy_id']: s for s in compiled['sections']}
    assert len(a) == len(c) == len(inventory['sections']) == 80 and list(a) != list(c)
    fields = {f['id']: f for s in c.values() for f in [s['normal'], *s['findings']] if f}
    records = inventory['evidence_requirements']
    assert Counter(r['report_provenance']['format'] for r in records) == {
        'descriptor': 271,
        'quick': 28,
        'dictation': 12,
    }
    assert {
        r['report_provenance']['compiled_field_id']
        for r in records
        if r['report_provenance']['format'] == 'descriptor'
    } == set(fields)
    quick_sources = set()
    for r in records:
        src = r['report_provenance']
        assert (
            r['requires_current_patient_evidence']
            and not r['required_representations']
            and not r['clinical_approval']
        )
        if src['format'] == 'descriptor':
            f = fields[src['compiled_field_id']]
            assert f['text'] == src['statement'] and ct.digest(f) == src['compiled_field_sha256']
            assert (
                f.get('requires_any', []) == r['requires_any']
                and f.get('invalidates_normal', []) == r['invalidates_normal']
            )
        else:
            value = quick
            for key in src['pointer'].strip('/').split('/'):
                value = value[int(key)] if isinstance(value, list) else value[key]
            if 'line_index' in src:
                value = value.splitlines()[src['line_index']]
            assert value == src['statement']
            quick_sources.add((src['pointer'], src.get('line_index')))
    assert len(quick_sources) == 40
    assert len(inventory['quick_report_sections']) == 8
    assert inventory['source_report']['dictation_free_text_marker'] == '[]'
    assert inventory['source_report']['fast_report_sha256'] == ct.digest(quick)
    assert len({t['id'] for t in inventory['anatomical_requirements']}) == 165
    assert not inventory['patient_evidence_provided'] and not inventory['representation_completion_claim']


def test_all_five_numbering_conventions_agree_with_the_actual_runtime(inventory):
    _, compiled, _ = ct.reports(ct.ROOT)
    by_id = {s['anatomy_id']: s for s in compiled['sections']}
    for choice in ct.SCHEMES + [ct.UNKNOWN]:
        selection = {
            'anatomy-numbering': {'findings': {ct.EXAM + ':numbering:convention': {'slot-1': choice}}}
        }
        recorded = {
            r['id']
            for r in inventory['sections']
            if not r['numbering_scope'] or choice in r['numbering_scope']['values']
        }
        actual = {key for key, s in by_id.items() if section_scope_active(s, selection)}
        assert recorded == actual
    record = {r['id'].split('.evidence.')[-1]: r for r in inventory['evidence_requirements']}
    relative = record['relative-vertebral-body.fracture']
    assert not relative['level'] and [o['value'] for o in relative['slots'][1]['options']] == [
        'first',
        'second',
        'third',
        'fourth',
        'fifth',
        'sixth',
    ]
    assert record['relative-vertebral-body.height']['slots'][1]['unit'] == '%'
    assert record['relative-vertebral-body.retropulsion']['requires_any'] == [
        ct.EXAM + ':relative-vertebral-body:fracture'
    ]
    assert record['relative-vertebral-body.retropulsion']['slots'][0]['unit'] == 'mm'
    assert record['s1-body.fracture']['invalidates_normal'] == ['anatomy-sacrum-and-sacroiliac-joints']
    assert set(record['relative-level.site']['alternative_evidence'].values()) == {
        'narrowing',
        'disc',
        'alignment',
    }
    assert {s['id'] for s in inventory['sections'] if s['repeatable']} == {
        'relative-level',
        'relative-vertebral-body',
    }


def test_all_links_match_actual_exam_router_and_independent_figure_controls(inventory):
    script = """
import fs from 'node:fs';
import {lumbarCTSources} from './web/radiology/lumbar-ct-report-sources.mjs';
const inv=JSON.parse(fs.readFileSync('docs/lumbar-ct-reporting-requirements/ct.spine-lumbar.json'));
const rows={};
for(const section of inv.sections){const s=lumbarCTSources('ct.spine-lumbar',section.id);if(s)rows[section.id]=s.links.map(x=>x.href);}
console.log(JSON.stringify(rows));
"""
    router = json.loads(
        subprocess.run(
            ['node', '--input-type=module', '--eval', script],
            cwd=ct.ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )
    assert {k: set(v) for k, v in router.items()} == {
        k: set(v) for k, v in inventory['report_source_links'].items()
    }
    assert router.pop('numbering') == ['/app/radiology/vertebral-numbering/index.html?from=ct.spine-lumbar']
    assert len(router) == 10 and sum(map(len, router.values())) == 31
    links = inventory['partial_source_links']
    assert all(
        r['status'] == 'partial'
        and not r['current_patient_registration']
        and not r['clinical_approval']
        and not r['complete_extent']
        for r in links
    )
    atlas = [r for r in links if r['source_id'] == 'ct-torso-s0028']
    assert Counter(r['representation'] for r in atlas) == {'clinical_image': 10, 'schematic': 10, 'model': 10}
    assert {r['source_label'] for r in atlas if r['source_grid_faces']} == {
        'autochthon_left',
        'autochthon_right',
    }
    assert all(r['source_grid_faces'] == [[2, 'max']] for r in atlas if r['reaches_grid_edge'])
    assert {r['source_label'] for r in atlas if r['requirement_id'].endswith('-vertebra')} == {
        'vertebrae_L1',
        'vertebrae_L2',
        'vertebrae_L3',
        'vertebrae_L4',
        'vertebrae_L5',
    }
    panels = [r for r in links if r not in atlas]
    assert len(panels) == 12 and all(
        r['representation'] == 'clinical_image' and r['source_level'] == 'L5' for r in panels
    )
    assert {
        (r['source_figure'], r['source_panel'], r['source_side'])
        for r in panels
        if r['source_id'] == 'PMC5168473.1'
    } == {
        (fig, letter, side)
        for fig in ['fig1', 'fig2']
        for letter, side in [('a', 'right'), ('b', 'left'), ('c', 'right'), ('c', 'left')]
    }
    assert {
        (r['source_panel'], r['requirement_id'].split('.anatomy.')[-1])
        for r in panels
        if r['source_id'] == 'PMC13110099.1'
    } == {(letter, target) for letter in ('C', 'D') for target in ('left-pars', 'left-pedicle')}
    assert all(r['panel_comparison']['panel'] == r['source_panel'] for r in panels)

    class PlaneControls(HTMLParser):
        def __init__(self):
            super().__init__()
            self.planes = set()

        def handle_starttag(self, tag, attrs):
            props = dict(attrs)
            if tag == 'input' and props.get('type') == 'radio':
                self.planes.add((props.get('name'), props.get('value')))

    controls = PlaneControls()
    controls.feed((ct.ROOT / 'web/radiology/lumbar-pars-ct/index.html').read_text())
    assert all(
        (urlsplit(r['href']).fragment + '-plane', r['viewer_plane_control']) in controls.planes
        for r in panels
    )
    assert all(not r['representation_credit'] for r in inventory['source_contexts'])
    target_ids = {r['requirement_id'].split('.anatomy.')[-1] for r in links}
    assert (
        not {'s1-body', 'l3-body', 'l6-vertebra', 'right-psoas', 'left-sacroiliac-joint', 'relative-body'}
        & target_ids
    )


def test_inventory_rejects_clinical_or_anatomic_overclaims(inventory):
    bad = deepcopy(inventory)
    bad['partial_source_links'][0]['clinical_approval'] = True
    with pytest.raises(ValueError, match='exact report'):
        ct.references(bad)
