"""The anorectal figures' context-only restriction is lifted on the owner's decision, and the figures are bound at leaf level."""
import collections
import copy
import json
import re

import pytest

from tools.anatomy_sources import bind_anorectal_figures as tool
from tools.anatomy_sources import bind_leaf_requirements as leafpass
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second
from tools.anatomy_sources.bind_stored_caption_assets import only_caption_bindings
from tools.check_msk_fidelity import inspect_binding, inspect_requirement_coverage, inspect_source_context, requirements_for

PATH = 'data/radiology/radiology-asset-evidence.json'
STATE = 'source_anorectal_anatomy_pathology_or_postoperative_example'
_CACHE = {}


def ledgers():
    """The ledger before this pass and as this pass left it, whatever later passes have added."""
    if not _CACHE:
        before = tool.before_anorectal_figure_bindings(tool.EVIDENCE.read_bytes())
        states, bindings = tool.plan(before)
        after, edits = tool.apply(before, states, bindings)
        index = lambda data: {item['id']: item for item in json.loads(data)['assets']}  # noqa: E731
        _CACHE.update(before=before, after=after, edits=edits, states=states, bindings=bindings, was=index(before), now=index(after))
    return _CACHE


def review():
    return json.loads(tool.REVIEW.read_text())


def figure(row):
    return row['asset_id'].split('-pmc')[1]


def test_the_restriction_is_lifted_for_the_selected_panels_and_no_other_context_value_changes():
    record, state = review(), ledgers()
    assert '2026-12-04' in record['decision'] and 'lift the restriction and bind them' in record['decision']
    assert 'not a radiologist review' in record['reviewer'] and record['restriction']['records'] == 30
    assert record['restriction']['panel_state'] == tool.CONTEXT_ONLY and record['restriction']['checker_issue'] == tool.REFUSAL
    figures = [identifier for identifier in state['was'] if identifier.startswith(tool.PREFIX)]
    assert len(figures) == 30 == len(state['states'])
    kept = 0
    for identifier in figures:
        old, new = state['was'][identifier]['source_context'], state['now'][identifier]['source_context']
        assert old['depicted_state'] == new['depicted_state'] == STATE
        # Before: every panel is marked context only, and the checker refuses the figure for exactly that.
        assert set(old['panel_states'].values()) == {tool.CONTEXT_ONLY}
        assert inspect_source_context(state['was'][identifier], {}) == [tool.REFUSAL]
        # After: each selected panel has the figure's own state; a panel that is not selected keeps the mark.
        for panel, value in new['panel_states'].items():
            assert value == (STATE if panel in old['selected_panels'] else tool.CONTEXT_ONLY)
            kept += panel not in old['selected_panels']
        assert list(new['panel_states']) == list(old['panel_states'])
        assert inspect_source_context(state['now'][identifier], {}) == []
        assert {key: value for key, value in new.items() if key != 'panel_states'} == {
            key: value for key, value in old.items() if key != 'panel_states'}
    assert kept == 16                       # drawings, histology, the specimen photograph and the derived plot stay context only
    # The app's catalog keeps its own copy and is not part of this pass.
    assert 'not changed' in record['restriction']['catalog']


def test_every_binding_quotes_one_passage_of_the_published_caption_about_a_selected_panel():
    record, state = review(), ledgers()
    structures, leaves = leafpass.inventory()
    described = second.captions()
    rows = record['accepted']
    assert len(rows) == 108 and len({(row['asset_id'], row['leaf_id']) for row in rows}) == 108
    assert collections.Counter(row['asset_id'].rsplit('-mri-', 1)[1] for row in rows) == {'rectal-cancer': 46, 'perianal-fistula': 62}
    assert collections.Counter(row['kind'] for row in rows) == {'structure': 70, 'finding': 38}
    assert collections.Counter(row['evidence'] for row in rows) == {'own_word': 97, 'kind_of': 11}
    assert collections.Counter(row['side'] for row in rows) == {'not_sided': 64, 'side_not_stated': 32, 'caption_states_side': 12}
    assert len({row['asset_id'] for row in rows}) == 28 == len(state['bindings'])
    for row in rows:
        old, new = state['was'][row['asset_id']], state['now'][row['asset_id']]
        investigation, leaf = leaves[row['leaf_id']]
        structure = structures[row['structure_id']][1]
        caption = ' '.join(described[row['asset_id']]['source_caption_full'].split())
        assert row['field'] == 'source_caption_full' and caption.count(row['quote']) == 1
        assert caption == ' '.join(old['pixel_provenance']['source_caption_full'].split())          # the ledger holds the same caption
        assert set(row['panels']) <= set(old['source_context']['selected_panels']) and row['panels']
        assert all(old['source_context']['panel_types'][panel] == old['modality'] for panel in row['panels'])
        # The leaf is the part that stands for the structure itself, of a structure in the figure's own investigation.
        assert row['leaf_id'] == row['structure_id'] + '.' + tool.OWN_BODY and leaf['name'] == record['own_body_part']
        assert leaf['parent_id'] == row['structure_id'] and row['name'] == structure['name'] and old['investigation_ids'] == [investigation]
        purposes = {entry.get('purpose') for entry in leaf['context_requirements']}
        assert (row['kind'] == 'finding') == ('pathology_example' in purposes)
        assert old['structure_ids'] == [] and old['requirement_coverage'] == {}
        assert new['requirement_coverage'][row['leaf_id']] == {'extent': 'partial', 'basis': tool.basis(row, leaf['name'])}
        assert row['quote'] in tool.basis(row, leaf['name']) and tool.basis(row, leaf['name']).endswith('not evidence for the other listed parts.')
        assert inspect_binding(new, leaf) == [] and inspect_requirement_coverage(new, leaf) == ['requirement_coverage_partial']
        assert inspect_binding(dict(old, structure_ids=[row['leaf_id']]), leaf) == [tool.REFUSAL]    # refused until the restriction was lifted
    for identifier, change in state['bindings'].items():
        asset = state['now'][identifier]
        assert asset['structure_ids'] == change['structure_ids'] == [row['leaf_id'] for row in rows if row['asset_id'] == identifier]
        assert asset['anatomical_review']['status'] == 'pending' and only_caption_bindings(asset)


def test_a_stated_side_binds_that_side_and_an_unstated_side_binds_both_only_where_the_sides_mirror():
    record = review()
    rows = record['accepted']
    stated = {(figure(row), row['structure_id'].split('.', 1)[1].split('_', 1)[0], row['structure_id'].split('.', 1)[1].split('_', 1)[1].split('_and_')[0])
              for row in rows if row['side'] == 'caption_states_side'}
    assert stated == {
        # "invades the right internal anal sphincter"; "the internal sphincter on both sides and ... on the left side"
        ('9849549-fig5-mri-rectal-cancer', 'right', 'internal_anal_sphincter'), ('9849549-fig5-mri-rectal-cancer', 'left', 'internal_anal_sphincter'),
        ('9849549-fig5-mri-rectal-cancer', 'left', 'external_anal_sphincter'), ('9849549-fig5-mri-rectal-cancer', 'left', 'puborectalis'),
        ('9849549-fig5-mri-perianal-fistula', 'right', 'internal_anal_sphincter'), ('9849549-fig5-mri-perianal-fistula', 'left', 'internal_anal_sphincter'),
        ('9849549-fig5-mri-perianal-fistula', 'left', 'external_anal_sphincter'), ('9849549-fig5-mri-perianal-fistula', 'left', 'puborectalis'),
        # "invasion of the left external anal sphincter"; "the sacral nerve plexus ... on the left side"
        ('9849549-fig9-mri-rectal-cancer', 'left', 'external_anal_sphincter'), ('9849549-fig9-mri-rectal-cancer', 'left', 'sacral_or_sciatic_nerve_interface_when_reported'),
        # "bilateral ischiorectal fossae"
        ('13512459-fig2-mri-perianal-fistula', 'left', 'ischioanal_fossa'), ('13512459-fig2-mri-perianal-fistula', 'right', 'ischioanal_fossa')}
    for row in rows:
        side = row['structure_id'].split('.', 1)[1].split('_', 1)[0]
        assert (row['side'] == 'not_sided') == (side not in ('left', 'right'))
        if row['side'] == 'caption_states_side':
            assert re.search(tool.SIDE_WORDS[side], row['quote'], re.I) or re.search(tool.BOTH_WORDS, row['quote'], re.I)
    # The caption of Fig. 5 states the left side for the external sphincter and the puborectalis, so the right ones are not bound.
    fig5 = {row['structure_id'].split('.', 1)[1] for row in rows if '9849549-fig5' in row['asset_id']}
    assert not {key for key in fig5 if key.startswith('right_') and ('external' in key or 'puborectalis' in key)}
    # An unstated side is bound as a left and right pair from the same sentence, and only in the mirror-image regions.
    unstated = collections.defaultdict(set)
    for row in rows:
        if row['side'] == 'side_not_stated':
            side, stem = row['structure_id'].split('.', 1)[1].split('_', 1)
            unstated[(row['asset_id'], stem, row['quote'])].add(side)
            assert 'mirror images' in tool.basis(row, record['own_body_part'])
    assert len(unstated) == 16 and all(sides == {'left', 'right'} for sides in unstated.values())
    stems = {stem for _, stem, _ in unstated}
    assert stems == {
        'internal_anal_sphincter_and_smooth_muscle_continuity', 'external_anal_sphincter_and_each_source_resolved_component',
        'puborectalis_and_anorectal_sling', 'ischioanal_fossa_and_fat', 'obturator_compartment_and_muscle',
        'vagina_cervix_uterus_or_adnexal_interface_when_present', 'mesorectal_and_superior_rectal_route_each_actual_node_and_vessel_interface',
        'obturator_each_actual_node_and_vessel_interface', 'internal_iliac_each_actual_node_and_vessel_interface',
        'external_iliac_each_actual_node_and_vessel_interface'}
    for word in ('sphincters', 'puborectalis', 'ischioanal', 'obturator', 'vaginal', 'node stations'):
        assert word in record['mirror_image_regions']


def test_every_other_word_for_a_requirement_is_listed_with_its_reason_and_the_tool_refuses_without_it():
    record, state = review(), ledgers()
    pairs = record['kind_of_pairs']
    used = [row['kind_of'] for row in record['accepted'] if row['evidence'] == 'kind_of']
    assert len(pairs) == 7 and all(pair in pairs for pair in used) and all(pair in used for pair in pairs)
    assert set(record['kind_of_reasons']) == {'%s>%s' % (pair['caption_word'], pair['requirement_word']) for pair in pairs}
    assert all(len(reason) > 40 for reason in record['kind_of_reasons'].values())
    for row in record['accepted']:
        assert ('kind_of' in row) == (row['evidence'] == 'kind_of')
        if 'kind_of' in row:
            assert row['kind_of']['caption_word'].lower() in row['quote'].lower()
            assert 'which this requirement covers under' in tool.basis(row, record['own_body_part'])
    assets = {identifier: tool.lifted(asset) for identifier, asset in state['was'].items() if identifier.startswith(tool.PREFIX)}
    assert tool.checked(assets, record) == record['accepted']
    without = dict(record, kind_of_pairs=[pair for pair in pairs if pair['caption_word'] != 'EMVI'])
    with pytest.raises(ValueError, match='does not name the requirement'):
        tool.checked(assets, without)
    # A quote that is not in the caption, a panel that is not selected and a wrong side are each refused.
    for change, message in (({'quote': 'The tumour is shown on every panel.'}, 'Quote is not one passage'),
                            ({'panels': ['z']}, 'not about a selected panel'), ({'side': 'caption_states_side'}, 'Side label')):
        broken = copy.deepcopy(record)
        broken['accepted'][0].update(change)
        with pytest.raises(ValueError, match=message):
            tool.checked(assets, broken)
    # A record that is not restricted in this way cannot be lifted.
    with pytest.raises(ValueError, match='not restricted'):
        tool.lifted(state['now'][record['accepted'][0]['asset_id']])


def test_the_bladder_is_bound_only_where_a_selected_panel_carries_the_letters_the_legend_spells_out():
    record = review()
    labelled = [row for row in record['accepted'] if 'label' in row]
    assert {(figure(row), tuple(row['panels'])) for row in labelled} == {
        ('13512459-fig2-mri-perianal-fistula', ('C',)), ('13512459-fig22-mri-perianal-fistula', ('B',)),
        ('13512459-fig24-mri-perianal-fistula', ('C',)), ('13512459-fig25-mri-perianal-fistula', ('B', 'C')),
        ('13512459-fig26-mri-perianal-fistula', ('B', 'B+'))}
    for row in labelled:
        assert row['label'] == 'UB' and row['quote'] == 'UB: Urinary bladder.' and row['name'] == 'Urinary bladder wall lumen and trigone'
        assert 'The selected panels label it “UB”.' in tool.basis(row, record['own_body_part'])


def test_figures_and_candidates_that_are_not_bound_are_listed_with_reasons():
    record, state = review(), ledgers()
    unbound = {row['asset_id']: row['reason'] for row in record['not_bound']}
    assert set(unbound) == {'open-anorectal-pmc9849549-fig2-mri-perianal-fistula', 'open-anorectal-pmc13512459-fig21-mri-perianal-fistula'}
    assert set(unbound) | set(state['bindings']) == set(state['states']) and all(len(reason) > 80 for reason in unbound.values())
    for identifier in unbound:
        assert state['now'][identifier]['structure_ids'] == [] and state['now'][identifier]['requirement_coverage'] == {}
    assert len(record['not_bound_candidates']) == 9 and all(len(row['reason']) > 60 for row in record['not_bound_candidates'])
    bound = {row['structure_id'].split('.', 1)[1] for row in record['accepted']}
    # A whole is not bound to requirements that name its components, and catch-alls and acquisition descriptors are not bound.
    for word in ('levator_ani', 'outer_longitudinal', 'rectal_mucosa', 'rectal_submucosa', 'T2_diffusion', 'movement_distortion',
                 'clinical_endoscopic', 'satellite', 'collection_wall', 'seton', 'Waldeyer', 'seminal_vesicle', 'bone_cortex'):
        assert not any(word in key for key in bound), word
    # The dentate line is bound only from the drawing that names it, never from an MRI panel.
    dentate = [row for row in record['accepted'] if 'dentate' in row['structure_id']]
    assert [state['was'][row['asset_id']]['kind'] for row in dentate] == ['schematic']


def test_the_pass_has_an_exact_inverse_and_changes_only_panel_states_and_binding_fields():
    state = ledgers()
    receipt = json.loads(tool.RECEIPT.read_text())
    assert receipt['path'] == PATH and receipt['clinical_approval'] is False and receipt['extends_historical_approval'] is False
    assert second.sha(state['before']) == receipt['before_sha256'] and second.sha(state['after']) == receipt['after_sha256']
    assert state['edits'] == receipt['edits'] and len(receipt['edits']) == 30 + 2 * 28
    assert tool.before_anorectal_figure_bindings(state['after']) == state['before']
    assert tool.before_anorectal_figure_bindings(state['before']) == state['before']
    assert tool.before_anorectal_figure_bindings(state['after'] + b'\n') == state['after'] + b'\n'
    # The leaf pass's link undoes this pass first, so every earlier receipt still reads the ledger as its pass left it.
    leaf_receipt = json.loads(leafpass.RECEIPT.read_text())
    assert receipt['before_sha256'] == leaf_receipt['after_sha256']
    assert second.sha(leafpass.before_leaf_requirement_bindings(state['after'])) == leaf_receipt['before_sha256']
    assert list(state['now']) == list(state['was'])
    for identifier, new in state['now'].items():
        old = state['was'][identifier]
        if identifier not in state['states']:
            assert new == old
            continue
        assert {key: value for key, value in new.items() if key not in ('structure_ids', 'requirement_coverage', 'source_context')} == {
            key: value for key, value in old.items() if key not in ('structure_ids', 'requirement_coverage', 'source_context')}
    raw, after = json.loads(state['before']), json.loads(state['after'])
    assert {key: value for key, value in raw.items() if key != 'assets'} == {key: value for key, value in after.items() if key != 'assets'}


def test_both_investigations_get_their_first_candidates():
    state = ledgers()
    inventory = {item['investigation_id']: item for item in json.loads(leafpass.REQUIREMENTS.read_text())['investigations']}

    def candidates(assets, investigation):
        bound = collections.defaultdict(set)
        for asset in assets.values():
            if investigation in asset['investigation_ids']:
                bound[asset['kind']].update(asset['structure_ids'])
        return {kind: sum(leaf['id'] in bound[kind] for leaf in requirements_for(inventory[investigation])) for kind in ('clinical_image', 'schematic', 'model')}
    assert [candidates(state['was'], investigation) for investigation in tool.INVESTIGATIONS] == [{'clinical_image': 0, 'schematic': 0, 'model': 0}] * 2
    assert candidates(state['now'], 'ra.mri-rectal-cancer') == {'clinical_image': 31, 'schematic': 0, 'model': 0}
    assert candidates(state['now'], 'ra.mri-perianal-fistula') == {'clinical_image': 22, 'schematic': 10, 'model': 0}
