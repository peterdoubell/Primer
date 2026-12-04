"""Figures and models bound to a structure that lists parts are also bound to the leaf that stands for the structure."""
import collections
import json
from pathlib import Path

from tools.anatomy_sources import bind_finding_figures as findings
from tools.anatomy_sources import bind_leaf_requirements as tool
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second
from tools.check_msk_fidelity import inspect_binding, inspect_requirement_coverage, inspect_source_context, requirements_for

ROOT = Path(__file__).resolve().parents[1]
PATH = 'data/radiology/radiology-asset-evidence.json'
SIX = ['ra.mri-rectal-cancer', 'ra.mri-perianal-fistula', 'ra.ct-peritoneum', 'ra.ct-peritoneal-carcinomatosis', 'ra.ct-mediastinum',
       'ra.male-breast']
_CACHE = {}


def ledgers():
    """The ledger before this pass and as this pass left it, whatever later passes have added."""
    if not _CACHE:
        before = tool.before_leaf_requirement_bindings(tool.EVIDENCE.read_bytes())
        changes = tool.plan(before)
        after, edits = second.apply(before, changes)
        index = lambda data: {item['id']: item for item in json.loads(data)['assets']}  # noqa: E731
        _CACHE.update(before=before, after=after, edits=edits, changes=changes, was=index(before), now=index(after))
    return _CACHE


def review():
    return json.loads(tool.REVIEW.read_text())


def parent_pairs(assets, structures):
    return {(asset['id'], structure) for asset in assets.values() for structure in asset['structure_ids']
            if structures.get(structure, (None, {}))[1].get('required_parts')}


def test_every_refined_leaf_is_the_own_body_or_a_listed_part_of_a_structure_bound_before():
    record, state = review(), ledgers()
    structures, leaves = tool.inventory()
    listed = {(row['asset_id'], row['structure_id']): row['listed_parts']
              for row in json.loads(findings.REVIEW.read_text())['accepted'] if row.get('listed_parts')}
    assert len(record['refined']) == 1220 and len({(row['asset_id'], row['leaf_id']) for row in record['refined']}) == 1220
    assert collections.Counter(row['leaf_basis'] for row in record['refined']) == {'own_body': 1146, 'listed_part': 74}
    for row in record['refined']:
        old, new = state['was'][row['asset_id']], state['now'][row['asset_id']]
        investigation, structure = structures[row['structure_id']]
        part = next(part for part in structure['required_parts'] if part['id'] == row['leaf_id'])
        assert row['structure_id'] in old['structure_ids'] and investigation in old['investigation_ids']
        assert row['leaf_id'] not in old['structure_ids'] and row['leaf_id'] in new['structure_ids']
        if row['leaf_basis'] == 'own_body':
            assert part['name'].lower() in record['own_body_parts'] and (row['asset_id'], row['structure_id']) not in listed
            assert sum(other['name'].lower() in record['own_body_parts'] for other in structure['required_parts']) == 1
            sentence = (tool.MODEL_SENTENCE if old['kind'] == 'model' else tool.FIGURE_SENTENCE) % part['name']
        else:
            assert part['name'] in listed[(row['asset_id'], row['structure_id'])]
            sentence = tool.LISTED_SENTENCE % part['name']
        # The earlier basis is kept word for word, and one sentence says which part the entry is for.
        assert new['requirement_coverage'][row['leaf_id']] == {
            'extent': 'partial', 'basis': old['requirement_coverage'][row['structure_id']]['basis'] + sentence}
    # A figure bound for a listed term gets every part the findings pass named, and never the own-body part as well.
    for (asset, structure), names in listed.items():
        got = {row['leaf_id'] for row in record['refined'] if (row['asset_id'], row['structure_id']) == (asset, structure)}
        assert got == {part['id'] for part in structures[structure][1]['required_parts'] if part['name'] in names} and len(got) == len(names)


def test_the_own_body_list_is_used_in_full_and_a_structure_without_such_a_part_is_left_alone():
    record, state = review(), ledgers()
    structures, _ = tool.inventory()
    pairs = parent_pairs(state['was'], structures)
    assert len(pairs) == 1454
    refined = {(row['asset_id'], row['structure_id']) for row in record['refined']}
    left = {(row['asset_id'], row['structure_id']): row for row in record['not_refined']}
    assert refined | set(left) == pairs and not refined & set(left) and len(refined) == 1212 and len(left) == 242
    assert collections.Counter(row['reason'] for row in left.values()) == {'no_own_body_part': 236, 'excluded_structure': 6}
    assert set(record['not_refined_reasons']) >= {row['reason'] for row in left.values()}
    for (asset, structure), row in left.items():
        parts = structures[structure][1]['required_parts']
        own = [part for part in parts if part['name'].lower() in record['own_body_parts']]
        assert (row['reason'] == 'excluded_structure') == (structure in record['excluded_structures']) == bool(own)
    used = {structures[row['structure_id']][1]['id'] for row in left.values() if row['reason'] == 'excluded_structure'}
    assert used == set(record['excluded_structures']) and all(len(reason) > 60 for reason in record['excluded_structures'].values())
    names = record['own_body_parts']
    assert len(names) == len(set(names)) == 82 and all(name == name.lower() for name in names)
    by_leaf = {part['id']: part['name'].lower() for _, structure in structures.values() for part in structure.get('required_parts') or []}
    assert {by_leaf[row['leaf_id']] for row in record['refined'] if row['leaf_basis'] == 'own_body'} == set(names)
    # An own-body part names the whole of the structure: its extent, course or body, never one end and never what is missing.
    for name in names:
        words = name.replace('-', ' ').split()
        assert set(words) & {'extent', 'course', 'body', 'geometry', 'region', 'lesion', 'boundary', 'lumen', 'pool', 'component'}, name
        assert not set(words) & {'unresolved', 'uncovered', 'unacquired', 'proximal', 'distal', 'circumferential', 'longitudinal'} \
            or name == 'complete covered longitudinal extent', name


def test_the_checker_accepts_every_new_leaf_and_all_coverage_stays_partial():
    state = ledgers()
    _, leaves = tool.inventory()
    count = 0
    for identifier, change in state['changes'].items():
        asset = state['now'][identifier]
        assert asset['anatomical_review'].get('status') != 'approved'
        for leaf_id in change['structure_ids']:
            investigation, leaf = leaves[leaf_id]
            assert investigation in asset['investigation_ids']
            assert inspect_binding(asset, leaf) == []
            assert inspect_requirement_coverage(asset, leaf) == ['requirement_coverage_partial']
            count += 1
    assert count == 1230 and len(state['changes']) == 494


def test_the_peritoneal_figures_are_bound_to_the_parts_their_stored_notes_name():
    record, state = review(), ledgers()
    structures, leaves = tool.inventory()
    described = second.captions()
    rows = record['accepted']
    assert len(rows) == 10 and collections.Counter(row['asset_id'].split('-')[2] for row in rows) == {'anatomy': 5, 'metastatic': 5}
    for row in rows:
        old, new = state['was'][row['asset_id']], state['now'][row['asset_id']]
        investigation, leaf = leaves[row['structure_id']]
        assert old['structure_ids'] == [] and old['requirement_coverage'] == {} and old['investigation_ids'] == [investigation]
        assert row['quote'] in described[row['asset_id']]['caption'] and row['panels'] == ['a'] == old['source_context']['selected_panels']
        assert old['source_context']['panel_types']['a'] == 'CT' == old['modality']
        assert leaf['parent_id'] != leaf['id'] and leaf['context_requirements'] == [{'purpose': 'anatomical_reference'}]
        assert row['name'] == '%s: %s' % (structures[leaf['parent_id']][1]['name'], leaf['name'])
        # The note uses the part's own words.
        assert all(word.rstrip('al') in row['quote'].lower() for word in leaf['name'].split() if word not in ('margin',))
        assert new['requirement_coverage'][row['structure_id']] == {'extent': 'partial', 'basis': tool.new_basis(row)}
        assert 'stored source note' in tool.new_basis(row) and new['anatomical_review']['status'] == 'pending'
    bound = {row['asset_id'] for row in rows}
    assert {identifier: state['now'][identifier]['structure_ids'] for identifier in bound} == {
        identifier: [row['structure_id'] for row in rows if row['asset_id'] == identifier] for identifier in bound}
    # The same figure file is bound to the same parts in both investigations.
    assert {row['structure_id'].split('.', 1)[1] for row in rows if 'anatomy' in row['asset_id']} == {
        row['structure_id'].split('.', 1)[1] for row in rows if 'metastatic' in row['asset_id']}


def test_every_stored_figure_of_the_six_investigations_is_accounted_for():
    record, state = review(), ledgers()
    figures = {row['asset_id']: row for row in record['zero_coverage_figures']}
    stored = {identifier: asset for identifier, asset in state['was'].items()
              if asset['kind'] != 'model' and set(asset['investigation_ids']) & set(SIX)}
    assert set(figures) == set(stored) and len(figures) == len(record['zero_coverage_figures']) == 48
    assert all(asset['structure_ids'] == [] for asset in stored.values())
    assert collections.Counter(row['outcome'] for row in figures.values()) == {
        'context_only_restriction_kept': 30, 'names_no_requirement': 14, 'bound': 4}
    assert set(record['zero_coverage_outcomes']) == {row['outcome'] for row in figures.values()}
    for identifier, row in figures.items():
        asset = state['now'][identifier]
        assert row['investigation_id'] in asset['investigation_ids'] and len(row['reason']) > 80
        assert bool(asset['structure_ids']) == (row['outcome'] == 'bound') == any(new['asset_id'] == identifier for new in record['accepted'])
        # A context-only figure is refused by the checker for exactly that reason, and this pass leaves the restriction in place.
        restricted = inspect_source_context(asset, {}) == ['source_context_selected_panel_state_mismatch']
        assert restricted == (row['outcome'] == 'context_only_restriction_kept') == ('anorectal' in identifier)
        if restricted:
            assert set(asset['source_context']['panel_states'].values()) == {'source_only_case_or_illustration'}
            assert asset == state['was'][identifier]


def test_the_pass_has_an_exact_inverse_and_changes_only_the_binding_fields():
    state = ledgers()
    receipt = json.loads(tool.RECEIPT.read_text())
    assert receipt['path'] == PATH and receipt['clinical_approval'] is False and receipt['extends_historical_approval'] is False
    assert second.sha(state['before']) == receipt['before_sha256'] and second.sha(state['after']) == receipt['after_sha256']
    assert json.loads(json.dumps(state['edits'])) == receipt['edits']
    assert tool.before_leaf_requirement_bindings(state['after']) == state['before']
    assert tool.before_leaf_requirement_bindings(state['before']) == state['before']
    assert list(state['now']) == list(state['was'])
    for identifier, new in state['now'].items():
        old = state['was'][identifier]
        if identifier not in state['changes']:
            assert new == old
            continue
        assert {key: value for key, value in new.items() if key not in ('structure_ids', 'requirement_coverage')} == {
            key: value for key, value in old.items() if key not in ('structure_ids', 'requirement_coverage')}
        count = len(old['structure_ids'])
        assert new['structure_ids'][:count] == old['structure_ids'] and len(set(new['structure_ids'])) == len(new['structure_ids'])
        assert new['structure_ids'][count:] == state['changes'][identifier]['structure_ids']
        assert all(new['requirement_coverage'][structure] == coverage for structure, coverage in old['requirement_coverage'].items())
        assert set(new['requirement_coverage']) == set(old['requirement_coverage']) | set(new['structure_ids'][count:])
    raw, after = json.loads(state['before']), json.loads(state['after'])
    assert {key: value for key, value in raw.items() if key != 'assets'} == {key: value for key, value in after.items() if key != 'assets'}


def test_the_audit_now_finds_a_candidate_for_753_more_leaf_obligations():
    state = ledgers()
    inventory = json.loads(tool.REQUIREMENTS.read_text())['investigations']

    def candidates(assets):
        bound = collections.defaultdict(set)
        for asset in assets.values():
            for investigation in asset['investigation_ids']:
                bound[(asset['kind'], investigation)].update(asset['structure_ids'])
        return collections.Counter(kind for item in inventory for leaf in requirements_for(item) for kind in ('clinical_image', 'schematic', 'model')
                                   if leaf['id'] in bound[(kind, item['investigation_id'])])
    before, after = candidates(state['was']), candidates(state['now'])
    assert {kind: after[kind] - before[kind] for kind in after} == {'clinical_image': 636, 'schematic': 29, 'model': 88}
    # Two investigations get their first bindings; the other four of the six stay without any.
    first = {row['investigation_id'] for row in review()['zero_coverage_figures'] if row['outcome'] == 'bound'}
    assert first == {'ra.ct-peritoneum', 'ra.ct-peritoneal-carcinomatosis'}
