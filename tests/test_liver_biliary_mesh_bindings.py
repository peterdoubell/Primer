"""Twelve more meshes of the biliary reader are bound in the liver investigations; their earlier bindings are unchanged."""
import json
from pathlib import Path

import pytest

from tools.anatomy_sources import bind_body_reader_models as body
from tools.anatomy_sources import bind_leaf_requirements as leaf
from tools.anatomy_sources import bind_liver_biliary_meshes as tool
from tools.anatomy_sources import bind_liver_duct_parts as ducts
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second

ROOT = Path(__file__).resolve().parents[1]
PATH = 'data/radiology/radiology-asset-evidence.json'
LIVER = {'ra.liver-lirads', 'ra.liver-masses'}


def ledgers():
    raw = leaf.before_leaf_requirement_bindings(tool.EVIDENCE.read_bytes())    # the ledger as this pass left it
    before = tool.before_liver_biliary_mesh_bindings(raw)
    index = lambda data: {item['id']: item for item in json.loads(data)['assets']}  # noqa: E731
    return raw, before, index(raw), index(before)


def test_each_new_binding_is_added_to_an_existing_record_and_nothing_else_changes():
    review = json.loads(tool.REVIEW.read_text())
    raw, before, now, was = ledgers()
    assert list(now) == list(was)
    changed = sorted(identifier for identifier in now if now[identifier] != was[identifier])
    assert changed == sorted({row['asset_id'] for row in review['accepted']}) and len(changed) == 12
    added = 0
    for identifier in changed:
        old, new = was[identifier], now[identifier]
        count = len(old['structure_ids'])
        assert new['structure_ids'][:count] == old['structure_ids']
        assert all(new['requirement_coverage'][structure] == coverage for structure, coverage in old['requirement_coverage'].items())
        assert {key: value for key, value in new.items() if key not in ('structure_ids', 'investigation_ids', 'requirement_coverage')} == {
            key: value for key, value in old.items() if key not in ('structure_ids', 'investigation_ids', 'requirement_coverage')}
        extra = new['structure_ids'][count:]
        assert len(extra) == 2 and {structure.split('.')[0] for structure in extra} == {'liver_mass', 'lirads'}
        assert len({structure.split('.', 1)[1] for structure in extra}) == 1          # the same leaf in both investigations
        assert set(new['investigation_ids']) == set(old['investigation_ids']) | LIVER
        assert all(new['requirement_coverage'][structure]['extent'] == 'partial' for structure in extra)
        assert new['anatomical_review']['status'] == 'pending'
        added += len(extra)
    assert added == 24 and 'not a radiologist review' in review['reviewer']


def test_each_label_names_its_requirement_and_the_checker_accepts_it():
    from tools.check_msk_fidelity import inspect_binding, inspect_requirement_coverage
    review = json.loads(tool.REVIEW.read_text())
    _, _, now, was = ledgers()
    leaves, names, _ = body.requirement_leaves()
    new_rows = [row for row in review['accepted'] if row['structure_id'].split('.')[0] in ('liver_mass', 'lirads')]
    assert len(new_rows) == 24
    wanted = {'Right hepatic duct': 'right_duct', 'Left hepatic duct': 'left_duct', 'Gallbladder': 'gallbladder'}
    for row in new_rows:
        item = now[row['asset_id']]
        assert item['geometry']['source_label'] == row['quote'] == item['name']
        leaf = row['structure_id'].split('.')[-1]
        if row['evidence'] == 'own_word':
            assert leaf == wanted[row['quote']] and row['leaf_basis'] == 'named_part'
            assert row['term'] in names[row['structure_id']].lower()
        else:
            pair = row['kind_of']
            assert row['evidence'] == 'kind_of' and row['leaf_basis'] == 'group_member'
            assert pair['label_word'] == row['quote'].lower() and pair['requirement_word'] in names[row['structure_id']].lower()
            assert leaf == ('caudate_ducts' if 'caudate' in row['quote'].lower() else 'left_segmental_ducts')
            assert 'left hepatic biliary tree' in row['quote'] and 'right' not in row['quote'].lower()
        investigation, = row['investigations']
        requirement = leaves[row['structure_id']][investigation]
        assert inspect_binding(item, requirement) == []
        assert inspect_requirement_coverage(item, requirement) == ['requirement_coverage_partial']
    # The earlier rows of the same meshes are repeated unchanged from the reviews that made them.
    earlier = json.loads(body.REVIEW.read_text())['accepted']
    kept = [row for row in review['accepted'] if row not in new_rows]
    assert kept == [row for row in earlier if row['asset_id'] in {item['asset_id'] for item in new_rows}]


def test_the_right_tributaries_the_cystic_ducts_and_the_relationships_stay_unbound_here():
    review = json.loads(tool.REVIEW.read_text())
    _, _, now, _ = ledgers()
    for code in ('FJ3071', 'FJ3072', 'FJ3108', 'FJ3109', 'FJ3110'):
        assert 'sector duct' in review['not_recorded']['bp3d-biliary-4.3/%s.mesh.gz' % code]
        assert not LIVER & set(now['bp3d-biliary-4.3-' + code]['investigation_ids'])
    for code in ('FJ3080', 'FJ4526'):
        assert 'relationship' in review['not_recorded']['bp3d-biliary-4.3/%s.mesh.gz' % code]
        assert not LIVER & set(now['bp3d-biliary-4.3-' + code]['investigation_ids'])
    bound = {structure for item in now.values() for structure in item['structure_ids']}
    for prefix in ('liver_mass', 'lirads'):
        assert not any(structure.startswith(prefix + '.segment_') and structure.endswith('.biliary_drainage') for structure in bound)
        for leaf in ('right_anterior_duct', 'right_posterior_duct', 'duct_confluence', 'cystic_duct_relationship', 'duct_wall_lumen'):
            assert '%s.biliary_anatomy.%s' % (prefix, leaf) not in bound
    assert set(review['not_recorded']) | {row['mesh'] for row in review['accepted']} == set(body.inventory(review))


def test_the_change_has_an_exact_inverse_and_is_the_newest_link():
    receipt = json.loads(tool.RECEIPT.read_text())
    raw, before, _, _ = ledgers()
    assert second.sha(raw) == receipt['after_sha256'] and receipt['path'] == PATH and len(receipt['edits']) == 12
    assert second.sha(before) == receipt['before_sha256'] == json.loads(ducts.RECEIPT.read_text())['after_sha256']
    assert tool.before_liver_biliary_mesh_bindings(before) == before
    assert tool.before_liver_biliary_mesh_bindings(raw + b'\n') == raw + b'\n'
    assert receipt['clinical_approval'] is False and receipt['extends_historical_approval'] is False
    # Older links peel this one first.
    assert ducts.before_liver_duct_part_bindings(raw) == ducts.before_liver_duct_part_bindings(before)
    assert body.before_body_reader_model_records(raw) == body.before_body_reader_model_records(before)
    made = [new for _, new in tool.plan(before)]
    now = {item['id']: item for item in json.loads(raw)['assets']}
    assert made == [now[item['id']] for item in made]


def test_the_tool_refuses_an_unlisted_pair_a_right_tributary_and_a_changed_earlier_row(tmp_path, monkeypatch):
    review = json.loads(tool.REVIEW.read_text())
    _, before, _, _ = ledgers()
    document = tmp_path / 'review.json'
    monkeypatch.setattr(tool, 'REVIEW', document)
    rows = review['accepted']
    caudate = next(row for row in rows if row['structure_id'] == 'liver_mass.biliary_anatomy.caudate_ducts')
    cases = [
        dict(review, kind_of_reasons={key: value for key, value in review['kind_of_reasons'].items() if 'caudate ducts' not in key}),
        dict(review, accepted=[dict(row, structure_id='liver_mass.biliary_anatomy.left_segmental_ducts',
                                    name='Biliary anatomy and continuity: Actual left segmental ducts') if row is caudate else row for row in rows]),
        dict(review, accepted=[dict(row, structure_id='liver_mass.biliary_anatomy.duct_wall_lumen',
                                    name='Biliary anatomy and continuity: Visible duct walls/lumens') if row is caudate else row for row in rows]),
        dict(review, accepted=[row for row in rows if row['structure_id'] != 'gallbladder.ducts.left_hepatic_duct']),
    ]
    for case in cases:
        document.write_text(json.dumps(case))
        with pytest.raises(ValueError):
            tool.plan(before)
    document.write_text(json.dumps(review))
    assert len(tool.plan(before)) == 12
