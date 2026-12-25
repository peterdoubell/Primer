import copy
import json
import re

import pytest

from tools.anatomy_sources import package_radiology_assistant_checklist_figures as tool
from tools.check_msk_fidelity import inspect_binding, inspect_requirement_coverage, requirements_for, side_unstated
from tools.msk_runtime_rights import license_issues

INVESTIGATIONS = ['ra.ultrasound-ddh', 'ra.ultrasound-neonatal-spine', 'ra.ovarian-cysts', 'ra.paediatric-ultrasound-values',
                  'ra.mri-lumbar-disc', 'ra.cervical-spine-injury', 'ra.neonatal-chest-xray', 'ra.mri-cns-enhancement']


def review():
    return json.loads(tool.REVIEW.read_text())


def test_checklist_figures_are_stored_quoted_partial_and_unapproved():
    data, required = review(), tool.inventory()
    assets = {item['id']: item for item in json.loads(tool.EVIDENCE.read_bytes())['assets']}
    made = tool.records()
    assert data['investigations'] == INVESTIGATIONS and 'not a radiologist review' in data['reviewer']
    assert len(made) == data['accepted_figures'] == 126 and len(data['accepted']) == 220
    assert data['candidate_figures'] == 126 + len({row['figure'] for row in data['rejected']}) == 185
    rows = {(row['figure'], row['structure_id']): row for row in data['accepted']}
    assert len(rows) == 220 and len({row['structure_id'] for row in data['accepted']}) == 77
    for asset in made:
        assert assets[asset['id']] == asset
        assert tool.sha((tool.ROOT / asset['local_path']).read_bytes()) == asset['sha256'] == asset['visual_review']['sha256']
        assert asset['anatomical_review']['status'] == 'pending' and asset['source_context']['laterality'] == 'not_reported'
        assert asset['source']['license']['commercial_use'] is False
        assert license_issues(asset, tool.ROOT) == ['commercial_rights_unverified']
        assert len(asset['investigation_ids']) == 1 and asset['investigation_ids'][0] in INVESTIGATIONS
        assert asset['source']['license']['attribution'].startswith(data['article_credits'][asset['source']['url']]['authors'])
        assert set(asset['requirement_coverage']) == set(asset['structure_ids'])
        for identifier in asset['structure_ids']:
            row = rows[(asset['source']['asset_url'], identifier)]
            investigation, requirement = required[identifier]
            assert investigation == asset['investigation_ids'][0] == row['investigation_id']
            coverage = asset['requirement_coverage'][identifier]
            assert coverage == {'extent': 'partial', 'basis': tool.basis(row)} and row['seen'] in coverage['basis']
            assert row['quote'] is None or '“%s”' % row['quote'] in coverage['basis']
            assert inspect_binding(asset, requirement) == []
            assert inspect_requirement_coverage(asset, requirement) == ['requirement_coverage_partial']
            assert side_unstated(asset, requirement) == (requirement['laterality'] in ('left', 'right'))
            assert ('assumption that the paired structure is a mirror image' in coverage['basis']) == (row['side'] == 'side_not_stated')


def test_each_modality_is_one_the_requirement_allows_and_composites_are_rejected():
    data, required = review(), tool.inventory()
    for row in data['accepted']:
        scope = required[row['structure_id']][1]['modality_scope']
        assert row['kind'] == 'schematic' and row['modality'] == 'Schematic' or row['modality'] in scope
    assert [row['structure_id'] for row in data['accepted'] if row['kind'] == 'schematic'] == [
        'cervical_spine_injury.c1', 'cervical_spine_injury.craniocervical_alignment']
    accepted = {row['figure'] for row in data['accepted']}
    for row in data['rejected']:
        assert row['reason'].strip() and row['figure'] not in accepted and row['investigation_id'] in INVESTIGATIONS
        article = row['url'].split('#')[0]
        assert not (tool.FIGURES / (tool.stem(row['figure'], article) + '.' + row['figure'].rsplit('.', 1)[1].lower())).exists()
    reasons = ' '.join(row['reason'] for row in data['rejected'])
    assert 'in one composite' in reasons and 'radiograph; the requirements are for CT and MRI' in reasons


def test_figures_are_review_evidence_outside_the_deployed_bundle():
    made = tool.records()
    assert all(item['local_path'].startswith('docs/radiology-assistant-checklist-figures-20261205/figures/') for item in made)
    stored = list(tool.FIGURES.iterdir())
    assert {path.name for path in stored} == {item['local_path'].rsplit('/', 1)[1] for item in made}
    # Nothing under docs/ is deployed. Under web/ these 7.8 MB took the hosted function over its size limit.
    assert 'docs/*' in (tool.ROOT / '.vercelignore').read_text().splitlines()
    assert 7_800_000 < sum(path.stat().st_size for path in stored) < 7_900_000
    earlier = tool.ROOT / 'web/reference-media/radiology-assistant'
    assert len(list(earlier.iterdir())) == 116 and not {path.name for path in stored} & {path.name for path in earlier.iterdir()}


def test_sides_follow_the_quoted_sentence():
    data, required = review(), tool.inventory()
    counts = {}
    for row in data['accepted']:
        counts[row['side']] = counts.get(row['side'], 0) + 1
        side = required[row['structure_id']][1]['laterality']
        assert (row['side'] == 'not_sided') == (side not in ('left', 'right'))
        if row['side'] == 'caption_states_side':
            assert re.search(r'\b%s\b' % side, row['quote'], re.I)
        if row['side'] == 'side_not_stated':
            assert not re.search(r'\b(left|right|both|bilateral)\b', row['quote'], re.I)
    assert counts == {'not_sided': 142, 'side_not_stated': 54, 'caption_states_side': 17, 'caption_states_both': 6,
                      'side_fixed_by_anatomy': 1}
    # An unstated side binds both sides, and only for a listed pair whose two names differ in the side alone.
    assert len(data['mirror_image_pairs']) == 13
    for right, left in data['mirror_image_pairs']:
        assert required[right][1]['laterality'] == 'right' and required[left][1]['laterality'] == 'left'
        assert required[right][1]['name'].replace('Right', 'Left') == required[left][1]['name']
    unstated = [row for row in data['accepted'] if row['side'] == 'side_not_stated']
    assert {row['structure_id'] for row in unstated} <= {item for pair in data['mirror_image_pairs'] for item in pair}
    for row in unstated:
        pair = next(pair for pair in data['mirror_image_pairs'] if row['structure_id'] in pair)
        assert all(any(other['figure'] == row['figure'] and other['structure_id'] == item and other['quote'] == row['quote']
                       for other in unstated) for item in pair)
    assert data['sides_fixed_by_anatomy'].keys() == {'paediatric_ultrasound_values.liver'}
    moved = copy.deepcopy(data)
    moved['mirror_image_pairs'] = [pair for pair in moved['mirror_image_pairs'] if 'ultrasound_ddh.right_bony_roof' not in pair]
    with pytest.raises(ValueError, match='mirror-image pair'):
        tool.checked(moved)


def test_other_words_are_listed_with_a_reason_and_required():
    data, required = review(), tool.inventory()
    kinds = {}
    for row in data['accepted']:
        kinds[row['evidence']] = kinds.get(row['evidence'], 0) + 1
    assert kinds == {'kind_of': 121, 'own_word': 94, 'heading': 5}
    used = {(row['kind_of']['requirement_word'], row['kind_of']['caption_word'].lower())
            for row in data['accepted'] if row['evidence'] == 'kind_of'}
    listed = {(entry['requirement_word'], word.lower()) for entry in data['kind_of_pairs'] for word in entry['caption_words']}
    assert used == listed and len(data['kind_of_pairs']) == 32 and all(entry['reason'].strip() for entry in data['kind_of_pairs'])
    for row in data['accepted']:
        name = required[row['structure_id']][1]['name']
        if row['evidence'] == 'kind_of':
            assert row['kind_of']['caption_word'].lower() in row['quote'].lower()
            assert all(word.lower() in name.lower() for word in row['kind_of']['requirement_word'].split())
        elif row['evidence'] == 'heading':
            assert row['heading'].lower() in name.lower()
        else:
            assert 'kind_of' not in row and tool.levels(name) <= tool.levels(row['quote'])
    for index in range(len(data['kind_of_pairs'])):  # Removing any pair makes the tool refuse its rows.
        fewer = copy.deepcopy(data)
        del fewer['kind_of_pairs'][index]
        with pytest.raises(ValueError, match='Pair is not listed'):
            tool.checked(fewer)
    assert tool.levels('L4-5 and L5S1, C5-6, L3L4') == {'L4L5', 'L5S1', 'C5C6', 'L3L4'} and tool.levels('T2-weighted T1W') == {'T2'}


def test_eight_investigations_get_their_first_candidates():
    inventory = {item['investigation_id']: item for item in json.loads(tool.REQUIREMENTS.read_text())['investigations']}
    assert all(inventory[item]['scope_type'] == tool.SCOPE for item in INVESTIGATIONS)
    leaves = {item: requirements_for(inventory[item]) for item in INVESTIGATIONS}
    assert sum(map(len, leaves.values())) == 162
    raw = tool.EVIDENCE.read_bytes()

    def candidates(assets):
        found = {}
        for investigation in INVESTIGATIONS:
            bound = {}
            for asset in assets:
                if investigation in asset['investigation_ids']:
                    assert asset['anatomical_review']['status'] == 'pending'
                    bound.setdefault(asset['kind'], set()).update(asset['structure_ids'])
            counts = {kind: sum(leaf['id'] in ids for leaf in leaves[investigation]) for kind, ids in bound.items()}
            if counts:
                found[investigation] = counts
        return found

    # None of the eight had a figure, a drawing or a model bound.
    assert candidates(json.loads(tool.before_radiology_assistant_checklist_figures(raw))['assets']) == {}
    assert candidates(json.loads(raw)['assets']) == {
        'ra.ultrasound-ddh': {'clinical_image': 8}, 'ra.ultrasound-neonatal-spine': {'clinical_image': 3},
        'ra.ovarian-cysts': {'clinical_image': 4}, 'ra.paediatric-ultrasound-values': {'clinical_image': 13},
        'ra.mri-lumbar-disc': {'clinical_image': 13}, 'ra.cervical-spine-injury': {'clinical_image': 13, 'schematic': 2},
        'ra.neonatal-chest-xray': {'clinical_image': 10}, 'ra.mri-cns-enhancement': {'clinical_image': 12}}


def test_checklist_figures_have_an_exact_inverse():
    receipt = json.loads(tool.RECEIPT.read_text())
    raw = tool.EVIDENCE.read_bytes()
    assert tool.sha(raw) == receipt['after_sha256']
    before = tool.before_radiology_assistant_checklist_figures(raw)
    assert tool.sha(before) == receipt['before_sha256'] and tool.before_radiology_assistant_checklist_figures(before) == before
    assert receipt['clinical_approval'] is False and receipt['extends_historical_approval'] is False
    earlier, later = json.loads(before)['assets'], json.loads(raw)['assets']
    assert len(later) - len(earlier) == 126 and later[:len(earlier)] == earlier
    assert all(item['id'].startswith('ra-figure-') for item in later[len(earlier):])
    # The older links undo this pass first, so every earlier receipt still reads the ledger as its pass left it.
    from tools.anatomy_sources.bind_anorectal_figures import RECEIPT as ANORECTAL, before_anorectal_figure_bindings
    assert tool.sha(before_anorectal_figure_bindings(raw)) == json.loads(ANORECTAL.read_text())['before_sha256']
