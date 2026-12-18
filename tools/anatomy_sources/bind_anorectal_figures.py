"""Lift the context-only restriction on the anorectal figures and bind them to what their published captions name.

Thirty stored figures of two open-access reviews (PMC9849549, PMC13512459) belong to ``ra.mri-rectal-cancer`` and
``ra.mri-perianal-fistula``. Their records marked every panel "source only case or illustration". That disagreed with the
figure-level state, so the fidelity checker refused every binding of them. The repair pass of 2026-11-18 and the leaf pass
of 2026-12-04 kept that restriction and left the decision to the project owner. On 2026-12-04 the owner decided: "lift the
restriction and bind them".

This pass does two things to those thirty records and nothing else.

1. It lifts the restriction. The state of each selected panel becomes the record's own figure-level state. Panels that are
   not selected (drawings, histology, a specimen photograph, a derived plot) keep the context-only mark and are still never
   credited. No other context value changes.
2. It binds each figure, under the rules of the unlocked-figures pass (bind_unlocked_figures.py), at leaf level:

   - a sentence of the figure's published caption names the structure or finding, in the requirement's own word or in a
     word that means it by definition (every such pair is listed with its reason in the review);
   - the sentence is about a selected panel;
   - the fidelity checker finds no modality, state or side conflict;
   - the figure was looked at and is consistent with the sentence.

   Every structure of these two inventories lists the same six parts. A figure is bound to the part that stands for the
   structure or finding itself, "complete actual source extent", which one figure shows in part. That is the own-body rule
   of the leaf pass (bind_leaf_requirements.py). No other part is bound.

A stated side binds that side, "both" or "bilateral" binds both, and an unstated side binds each side only where the two
sides are mirror images. Some panels carry "UB", which the legend spells out as urinary bladder; the row quotes the legend.

Coverage is always partial. Nothing here is a clinical approval, and no radiologist has reviewed the bindings.
"""
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources import bind_leaf_requirements as leafpass  # noqa: E402
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second  # noqa: E402
from tools.anatomy_sources import bind_unlocked_figures as unlocked  # noqa: E402

EVIDENCE = second.EVIDENCE
DOCS = ROOT / 'docs/anorectal-figure-bindings-20261204'
REVIEW, RECEIPT = DOCS / 'review.json', DOCS / 'inverse.json'
PREFIX = 'open-anorectal-'
INVESTIGATIONS = ('ra.mri-rectal-cancer', 'ra.mri-perianal-fistula')
CONTEXT_ONLY = 'source_only_case_or_illustration'
REFUSAL = 'source_context_selected_panel_state_mismatch'
OWN_BODY = 'complete_actual_source_extent'
SIDES = ('caption_states_side', 'side_not_stated', 'not_sided')
EVIDENCE_KINDS = ('own_word', 'kind_of')
SIDE_WORDS = {'left': r'\bleft\b', 'right': r'\bright\b'}
BOTH_WORDS = r'\b(both|bilateral(ly)?)\b'


def figures(assets):
    return [asset for asset in assets if asset['id'].startswith(PREFIX)]


def lifted(asset):
    """The record with the restriction lifted: each selected panel takes the record's figure-level state."""
    from tools.check_msk_fidelity import inspect_source_context
    context = asset['source_context']
    if set(context['panel_states'].values()) != {CONTEXT_ONLY} or inspect_source_context(asset, {}) != [REFUSAL]:
        raise ValueError('Record is not restricted to context in the way this pass lifts: ' + asset['id'])
    out = copy.deepcopy(asset)
    for panel in context['selected_panels']:
        out['source_context']['panel_states'][panel] = context['depicted_state']
    if inspect_source_context(out, {}):
        raise ValueError('Record is still refused after the restriction is lifted: ' + asset['id'])
    return out


def basis(row, part_name):
    """The caption sentence, as the unlocked-figures pass words it, and the sentence that says which part the entry is for."""
    return unlocked.basis(row) + leafpass.FIGURE_SENTENCE % part_name


def checked(assets, review):
    """The review's rows, each checked. ``assets`` are the records with the restriction lifted."""
    from tools.check_msk_fidelity import inspect_binding, side_unstated
    structures, leaves = leafpass.inventory()
    described = second.captions()
    seen = set()
    for row in review['accepted']:
        where = '%s -> %s' % (row['asset_id'], row['leaf_id'])
        if (row['asset_id'], row['leaf_id']) in seen:
            raise ValueError('Repeated row: ' + where)
        seen.add((row['asset_id'], row['leaf_id']))
        asset = assets[row['asset_id']]
        if asset['kind'] == 'model' or asset['structure_ids'] or asset['requirement_coverage']:
            raise ValueError('Not an anorectal figure without bindings: ' + where)
        if row['leaf_id'] != '%s.%s' % (row['structure_id'], OWN_BODY):
            raise ValueError('The leaf is not the own-body part of its structure: ' + where)
        investigation, leaf = leaves[row['leaf_id']]
        structure = structures[row['structure_id']][1]
        purposes = {entry.get('purpose') for entry in leaf['context_requirements']}
        if investigation not in asset['investigation_ids'] or row['name'] != structure['name'] \
                or row['kind'] != ('finding' if 'pathology_example' in purposes else 'structure'):
            raise ValueError('Row does not name its requirement: ' + where)
        text = second.descriptions(described[row['asset_id']]).get(row['field'], '')
        if row['field'] not in second.PUBLISHED_FIELDS or text.count(row['quote']) != 1 or len(row['quote']) < 8:
            raise ValueError('Quote is not one passage of the published caption: ' + where)
        if row.get('label') is not None and row['label'].lower() not in row['quote'].lower():
            raise ValueError('The quoted legend does not spell out the label: ' + where)
        selected = {str(panel) for panel in asset['source_context']['selected_panels']}
        if not row['panels'] or not set(row['panels']) <= selected or len(set(row['panels'])) != len(row['panels']):
            raise ValueError('Sentence is not about a selected panel: ' + where)
        probe = dict(asset, structure_ids=[row['leaf_id']])
        if inspect_binding(probe, leaf):
            raise ValueError('Binding conflict: ' + where)
        if row['evidence'] not in EVIDENCE_KINDS or ('kind_of' in row) != (row['evidence'] == 'kind_of') \
                or not unlocked.evidence_fits(row, [{'name': structure['name']}], review['kind_of_pairs']):
            raise ValueError('The quote does not name the requirement as recorded: ' + where)
        side = leaf['laterality'] if leaf['laterality'] in ('left', 'right') else None
        if row['side'] not in SIDES or (row['side'] == 'not_sided') != (side is None) or bool(side) != side_unstated(probe, leaf):
            raise ValueError('Side label does not fit the requirement and record: ' + where)
        if row['side'] == 'caption_states_side' and not (
                re.search(SIDE_WORDS[side], row['quote'], re.I) or re.search(BOTH_WORDS, row['quote'], re.I)):
            raise ValueError('Quote does not state the side: ' + where)
    return review['accepted']


def plan(raw=None):
    """Per figure: its panel states after the restriction is lifted, and the leaf ids and coverage entries to add."""
    raw = EVIDENCE.read_bytes() if raw is None else raw
    review = json.loads(REVIEW.read_text())
    stored = {asset['id']: asset for asset in figures(json.loads(raw)['assets'])}
    if len(stored) != 30 or any(not set(asset['investigation_ids']) <= set(INVESTIGATIONS) for asset in stored.values()):
        raise ValueError('The anorectal figures are not the thirty records this pass was reviewed for')
    assets = {identifier: lifted(asset) for identifier, asset in stored.items()}
    states = {identifier: asset['source_context']['panel_states'] for identifier, asset in assets.items()}
    _, leaves = leafpass.inventory()
    bindings = {}
    for row in checked(assets, review):
        entry = bindings.setdefault(row['asset_id'], {'structure_ids': [], 'requirement_coverage': {}, 'corrected': {}})
        entry['structure_ids'].append(row['leaf_id'])
        entry['requirement_coverage'][row['leaf_id']] = {'extent': 'partial', 'basis': basis(row, leaves[row['leaf_id']][1]['name'])}
    if set(bindings) | {row['asset_id'] for row in review['not_bound']} != set(stored) \
            or set(bindings) & {row['asset_id'] for row in review['not_bound']}:
        raise ValueError('Every figure must be bound or listed as not bound, and not both')
    return states, bindings


def state_edits(raw, states):
    """Literal edits that rewrite only the lifted panel states, in each figure's own record."""
    text, edits = raw.decode('utf-8'), []
    for identifier, wanted in states.items():
        marker = '"id": "%s"' % identifier
        if text.count(marker) != 1:
            raise ValueError('Asset record not found exactly once: ' + identifier)
        begin, end = second.value_span(text, text.index(marker), 'panel_states')
        old = text[begin:end]
        new = old
        for panel, state in wanted.items():
            if json.loads(old)[panel] != state:
                new, count = re.subn(r'(%s\s*:\s*)"%s"' % (re.escape(json.dumps(panel)), CONTEXT_ONLY), lambda found: '%s"%s"' % (found.group(1), state), new)
                if count != 1:
                    raise ValueError('Panel state literal not found exactly once: %s %s' % (identifier, panel))
        if json.loads(new) != wanted:
            raise ValueError('Panel states would not be as planned: ' + identifier)
        if new != old:
            edits.append([len(text[:begin].encode('utf-8')), old, new])
    return edits


def rebuilt(raw, edits, forward=True):
    """The file with every edit applied (or, backwards, undone) in one pass. Offsets are byte positions in the earlier file."""
    pieces, done, shift = [], 0, 0
    for start, old, new in sorted(edits):
        old, new = old.encode(), new.encode()
        find, put = (old, new) if forward else (new, old)
        at = start if forward else start + shift
        if raw[at:at + len(find)] != find or at < done:
            raise ValueError('Anorectal figure literal changed or edits overlap')
        pieces += [raw[done:at], put]
        done, shift = at + len(find), shift + len(new) - len(old)
    return b''.join(pieces + [raw[done:]])


def apply(raw, states, bindings):
    """New bytes and the literal edits: the lifted panel states and the extended binding fields."""
    _, binding_edits = second.apply(raw, bindings)
    edits = sorted(state_edits(raw, states) + [list(edit) for edit in binding_edits])
    return rebuilt(raw, edits), edits


def bind():
    raw = EVIDENCE.read_bytes()
    states, bindings = plan(raw)
    after, edits = apply(raw, states, bindings)
    for old, new in zip(json.loads(raw)['assets'], json.loads(after)['assets']):
        expected = old
        if old['id'] in states:
            expected = copy.deepcopy(old)
            expected['source_context']['panel_states'] = states[old['id']]
            if old['id'] in bindings:
                expected.update(second.merged(old, bindings[old['id']]))
        if new != expected:
            raise ValueError('Unintended change in ' + old['id'])
    if {key: value for key, value in json.loads(raw).items() if key != 'assets'} != \
            {key: value for key, value in json.loads(after).items() if key != 'assets'}:
        raise ValueError('Unintended change outside the asset list')
    RECEIPT.write_text(json.dumps({
        'path': 'data/radiology/radiology-asset-evidence.json', 'before_sha256': second.sha(raw),
        'after_sha256': second.sha(after), 'edits': edits, 'clinical_approval': False,
        'extends_historical_approval': False}, indent=1, ensure_ascii=False) + '\n')
    EVIDENCE.write_bytes(after)
    return states, bindings


_RECEIPT = {}


def receipt():
    """The parsed receipt, read again only when the file changes: every dated test that reads the ledger walks this link."""
    stamp = (RECEIPT.stat().st_mtime_ns, RECEIPT.stat().st_size)
    if _RECEIPT.get('stamp') != stamp:
        _RECEIPT.update(stamp=stamp, value=json.loads(RECEIPT.read_text()))
    return _RECEIPT['value']


def before_anorectal_figure_bindings(raw):
    """Exact earlier bytes of the evidence file; any other state is returned unchanged."""
    # The checklist-row figures of 2026-12-05 came later, so they are undone first.
    from tools.anatomy_sources.package_radiology_assistant_checklist_figures import before_radiology_assistant_checklist_figures
    raw = before_radiology_assistant_checklist_figures(raw)
    record = receipt()
    if second.sha(raw) != record['after_sha256']:
        return raw
    before = rebuilt(raw, record['edits'], forward=False)
    if second.sha(before) != record['before_sha256']:
        raise ValueError('Anorectal figure inverse changed unrelated bytes')
    return before


if __name__ == '__main__':
    lifted_states, made = bind()
    print(len(lifted_states), 'records lifted;', len(made), 'figures bound;', sum(len(item['structure_ids']) for item in made.values()), 'leaf bindings')
