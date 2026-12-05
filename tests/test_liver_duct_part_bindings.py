"""The biliary reader is shown in the liver investigations, and both duct parts of FJ3079 are bound there."""
import json
import re
from pathlib import Path

import pytest

from tools.anatomy_sources import bind_biliary_duct_part as first
from tools.anatomy_sources import bind_body_reader_models as body
from tools.anatomy_sources import bind_liver_duct_parts as tool
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second

ROOT = Path(__file__).resolve().parents[1]
PATH = 'data/radiology/radiology-asset-evidence.json'
LIVER = ['ra.liver-lirads', 'ra.liver-masses']


def ledger():
    return {item['id']: item for item in json.loads(tool.EVIDENCE.read_text())['assets']}


def test_the_app_shows_the_reader_in_every_investigation_the_review_records():
    review = json.loads(tool.REVIEW.read_text())
    script = (ROOT / 'web/app.js').read_text()
    listed = re.search(r"function renderBiliaryAtlasStudy\(nodeId\) \{\n  if \(!\[([^\]]+)\]\.includes\(nodeId\)\) return null;", script)
    shown = {item.strip().strip("'") for item in listed.group(1).split(',')}
    assert shown - {'rad.5.biliary'} == set(review['readers']['bp3d-biliary-4.3']['investigations']) >= set(LIVER)
    navigation = (ROOT / 'web/anatomy/bp3d-biliary-4.3/navigation.js').read_text()
    assert all("'%s'" % investigation in navigation for investigation in LIVER)
    from tools.liver_biliary_link_compatibility import PROOF, before_liver_biliary_link_bytes
    from tools.report_print_compatibility import before_report_print_bytes
    current = (ROOT / 'web/app.js').read_bytes()
    record = json.loads(PROOF.read_text())['web/app.js']
    historical = before_report_print_bytes('web/app.js', current)
    before = before_liver_biliary_link_bytes('web/app.js', current)
    assert second.sha(historical) == record['after'] and second.sha(before) == record['before']
    assert b"'ra.liver-masses', 'ra.liver-lirads'].includes(nodeId)) return null;\n  return el('section', {class:'card', 'aria-label':'Biliary source atlas'}" not in before
    assert before_liver_biliary_link_bytes('web/app.js', current + b'\n') == current + b'\n'
    assert before_liver_biliary_link_bytes('other', current) == current


def test_both_parts_are_bound_in_the_liver_investigations_and_say_what_their_labels_rest_on():
    review = json.loads(tool.REVIEW.read_text())
    assets = ledger()
    upper, lower = assets[body.asset_id(tool.UPPER)], assets[body.asset_id(tool.LOWER)]
    assert upper['structure_ids'] == ['gallbladder.ducts.common_hepatic_duct', 'liver_mass.biliary_anatomy.common_hepatic_duct',
                                      'lirads.biliary_anatomy.common_hepatic_duct']
    assert lower['structure_ids'] == ['liver_mass.biliary_anatomy.common_bile_duct', 'lirads.biliary_anatomy.common_bile_duct']
    assert lower['investigation_ids'] == LIVER and upper['investigation_ids'] == LIVER + ['ra.ultrasound-gallbladder']
    assert [(row['mesh'], row['structure_id']) for row in review['accepted']] == [
        (tool.UPPER, structure) for structure in upper['structure_ids']] + [(tool.LOWER, structure) for structure in lower['structure_ids']]
    # The source's own label stays on both records; the lower part's name is marked as this project's.
    assert upper['geometry']['source_label'] == lower['geometry']['source_label'] == 'Common hepatic duct'
    assert lower['geometry']['project_label'] == 'Common bile duct' == lower['name']
    assert lower['geometry']['label_basis'] == 'project_division_of_source_object' and 'project_label' not in upper['geometry']
    for coverage in lower['requirement_coverage'].values():
        basis = coverage['basis']
        assert coverage['extent'] == 'partial' and basis.startswith(tool.LOWER_BASIS) and basis.endswith(tool.LOWER_DIVISION)
        assert 'Source label “Common bile duct”' not in basis and 'has no common bile duct object' in basis
        assert 'No radiologist has reviewed the division' in basis and 'project owner asked' in basis
    for coverage in upper['requirement_coverage'].values():
        assert coverage['extent'] == 'partial' and coverage['basis'].endswith(first.DIVISION)
    partition = json.loads((ROOT / tool.PARTITION).read_text())
    for item, side in ((upper, 'above'), (lower, 'below')):
        assert item['sha256'] == partition['parts'][side]['delivered_file_sha256'] == item['visual_review']['sha256']
        assert item['geometry']['source_object_part']['part'] == side + ' the cystic duct junction'
        assert item['anatomical_review']['status'] == 'pending'
    assert 'not a radiologist review' in review['reviewer'] and review['lower_part_label']
    assert set(review['not_recorded']) | {tool.UPPER, tool.LOWER} == set(body.inventory(review))


def test_the_records_are_what_the_tool_plans_and_the_checker_accepts_each_binding():
    from tools.check_msk_fidelity import inspect_binding, inspect_requirement_coverage
    raw = tool.before_liver_duct_part_bindings(tool.EVIDENCE.read_bytes())
    records, old = tool.plan(raw)
    assets = ledger()
    assert records == [assets[body.asset_id(tool.UPPER)], assets[body.asset_id(tool.LOWER)]]
    # The binding of 2026-11-24 is carried over unchanged.
    structure, = old['structure_ids']
    assert records[0]['requirement_coverage'][structure] == old['requirement_coverage'][structure]
    assert {key: value for key, value in records[0]['geometry'].items()} == old['geometry']
    leaves = body.requirement_leaves()[0]
    for item in records:
        for structure in item['structure_ids']:
            for investigation, requirement in leaves[structure].items():
                assert investigation in item['investigation_ids']
                assert inspect_binding(item, requirement) == []
                assert inspect_requirement_coverage(item, requirement) == ['requirement_coverage_partial']


def test_the_change_has_an_exact_inverse_and_older_links_peel_it_first():
    from tools.acute_abdomen_panels_compatibility import PROOF, before_acute_panel_evidence
    from tools.anatomy_sources.bind_liver_biliary_meshes import before_liver_biliary_mesh_bindings
    receipt = json.loads(tool.RECEIPT.read_text())
    raw = before_liver_biliary_mesh_bindings(tool.EVIDENCE.read_bytes())   # the pass of 2026-12-04 is newer and is peeled first
    assert second.sha(raw) == receipt['after_sha256'] and receipt['path'] == PATH and len(receipt['edits']) == 2
    before = tool.before_liver_duct_part_bindings(raw)
    assert second.sha(before) == receipt['before_sha256'] == json.loads(PROOF.read_text())[PATH]['after']
    assert tool.before_liver_duct_part_bindings(before) == before
    assert tool.before_liver_duct_part_bindings(raw + b'\n') == raw + b'\n'
    old, new = json.loads(before), json.loads(raw)
    assert {k: v for k, v in old.items() if k != 'assets'} == {k: v for k, v in new.items() if k != 'assets'}
    assert [item['id'] for item in new['assets']] == [item['id'] for item in old['assets']] + [body.asset_id(tool.LOWER)]
    changed = [item['id'] for item, earlier in zip(new['assets'], old['assets']) if item != earlier]
    assert changed == [body.asset_id(tool.UPPER)]
    assert receipt['clinical_approval'] is False and receipt['extends_historical_approval'] is False
    # The older links peel this one first, so they still reach their own recorded states.
    assert before_acute_panel_evidence(raw) == before_acute_panel_evidence(before)
    assert second.sha(before_acute_panel_evidence(raw)) == json.loads(first.RECEIPT.read_text())['after_sha256']
    assert body.before_body_reader_model_records(raw) == body.before_body_reader_model_records(before)


def test_the_tool_refuses_a_lumen_a_wrong_label_and_an_investigation_without_the_reader(tmp_path, monkeypatch):
    review = json.loads(tool.REVIEW.read_text())
    raw = tool.before_liver_duct_part_bindings(tool.EVIDENCE.read_bytes())
    document = tmp_path / 'review.json'
    monkeypatch.setattr(tool, 'REVIEW', document)
    rows = review['accepted']
    lower = next(row for row in rows if row['mesh'] == tool.LOWER)
    cases = [
        [dict(lower, structure_id='biliary.duct_supraduodenal_common_bile.complete_lumen',
              name='Complete supraduodenal_common_bile source anatomy: complete lumen', leaf_basis='body_part',
              investigations=['ra.biliary-duct-pathology']) if row is lower else row for row in rows],
        [dict(row, quote='Common hepatic duct') if row is lower else row for row in rows],
        [dict(row, investigations=['ra.ct-pancreatitis']) if row is lower else row for row in rows],
    ]
    for case in cases:
        document.write_text(json.dumps(dict(review, accepted=case)))
        with pytest.raises(ValueError):
            tool.plan(raw)
    document.write_text(json.dumps(dict(review, accepted=[row for row in rows if row['mesh'] == tool.UPPER])))
    with pytest.raises(ValueError, match='This pass binds the two duct parts'):
        tool.plan(raw)
    reduced = dict(review, readers=dict(review['readers'], **{'bp3d-biliary-4.3': dict(
        review['readers']['bp3d-biliary-4.3'], investigations=['ra.biliary-duct-pathology', 'ra.ultrasound-gallbladder'])}))
    document.write_text(json.dumps(reduced))
    with pytest.raises(ValueError, match='not in an investigation whose reader shows the mesh'):
        tool.plan(raw)
