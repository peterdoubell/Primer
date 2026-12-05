"""Bind figures and models to requirement leaves, the level the live coverage audit counts.

The fidelity checker and the live audit (tools/audit_structure_coverage.py) count a requirement at its leaves. A structure
that lists required parts is counted part by part, and a binding on the structure itself counts for none of them: "a parent
label cannot stand in for separately reportable substructures". The figure and model passes of 2026-11-16 to 2026-11-19
bound 1,454 times to a structure that lists parts, so the live audit does not see those bindings. On 2026-12-04 the project
owner asked for iteration of all radiology modules to continue. This pass adds leaf bindings in three ways. It changes no
earlier binding.

1. Own body. Where a structure's part list holds one part that stands for the structure or finding itself (review
   ``own_body_parts``: "actual covered identity and extent", "complete covered course" and so on), each figure or model
   bound to the structure is also bound to that part. The earlier pass established that the caption or label names the
   structure and that the figure or model shows it. The part is the structure's own body, which a figure shows in part.
   This is the rule of the body-reader pass (bind_body_reader_models.py, ``body_parts``), applied to figures.
2. Listed part. Where the findings pass bound a figure because its caption uses a term that the requirement lists among its
   parts, the figure is also bound to those parts. The findings review already names them.
3. New. The stored figures of the six investigations that had figures but no binding were read again (review
   ``zero_coverage_figures``). Four peritoneal figure records are bound to the parts their stored notes name.

A leaf is bound only when the fidelity checker finds no modality, state or side conflict for it. A structure whose part
list has no own-body part (it lists subtypes, regions or aspects) is not refined: it needs a caption-by-caption pass. Every
parent-level binding that is not refined is listed in the review with its reason.

Coverage is always partial. Nothing here is a clinical approval, and no radiologist has reviewed the bindings.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources import bind_finding_figures as findings  # noqa: E402
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second  # noqa: E402
from tools.anatomy_sources import bind_unlocked_figures as unlocked  # noqa: E402

EVIDENCE = second.EVIDENCE
REQUIREMENTS = ROOT / 'data/radiology/non-msk-structure-requirements.json'
DOCS = ROOT / 'docs/leaf-requirement-bindings-20261204'
REVIEW, RECEIPT = DOCS / 'review.json', DOCS / 'inverse.json'
LEAF_BASES = ('own_body', 'listed_part')
FIGURE_SENTENCE = (' This entry is for the part “%s”, which stands for the structure or finding itself; the figure shows it in '
                   'part and is not evidence for the other listed parts.')
MODEL_SENTENCE = (' This entry is for the part “%s”, which stands for the structure itself as the labelled model delineates it; '
                  'the model is not evidence for the other listed parts.')
LISTED_SENTENCE = ' This entry is for the listed part “%s”.'


def inventory():
    """Structure id to (investigation, structure) and leaf id to (investigation, leaf requirement), non-MSK inventory."""
    from tools.check_msk_fidelity import requirements_for
    structures, leaves = {}, {}
    for investigation in json.loads(REQUIREMENTS.read_text())['investigations']:
        for structure in investigation['structures']:
            if structure['id'] in structures:
                raise ValueError('Structure id is used twice: ' + structure['id'])
            structures[structure['id']] = (investigation['investigation_id'], structure)
        for leaf in requirements_for(investigation):
            leaves[leaf['id']] = (investigation['investigation_id'], leaf)
    return structures, leaves


def own_body(structure, review):
    """The one part of a structure that stands for the structure itself, or None."""
    if structure['id'] in review['excluded_structures']:
        return None
    found = [part for part in structure.get('required_parts') or [] if part['name'].lower() in review['own_body_parts']]
    if len(found) > 1:
        raise ValueError('More than one own-body part: ' + structure['id'])
    return found[0] if found else None


def listed_parts():
    """(asset, structure) to the part names under which the findings pass found the caption's term listed."""
    return {(row['asset_id'], row['structure_id']): row['listed_parts']
            for row in json.loads(findings.REVIEW.read_text())['accepted'] if row.get('listed_parts')}


def refinements(assets, review):
    """Leaf rows for the ledger's parent-level bindings, and the parent-level bindings left alone, each with its reason."""
    from tools.check_msk_fidelity import inspect_binding
    structures, leaves = inventory()
    listed = listed_parts()
    rows, left = [], []
    for asset in assets:
        for structure_id in asset.get('structure_ids') or []:
            investigation, structure = structures.get(structure_id, (None, {}))
            parts = structure.get('required_parts') or []
            if not parts:
                continue                                     # another ledger's requirement, or already a leaf
            where = {'asset_id': asset['id'], 'structure_id': structure_id}
            if investigation not in asset['investigation_ids'] or structure_id not in asset['requirement_coverage']:
                raise ValueError('Parent-level binding without its investigation or coverage entry: %(asset_id)s -> %(structure_id)s' % where)
            if (asset['id'], structure_id) in listed:
                names = listed[(asset['id'], structure_id)]
                chosen = [(part, 'listed_part') for part in parts if part['name'] in names]
                if len(chosen) != len(names):
                    raise ValueError('A listed part is no longer a part: %(asset_id)s -> %(structure_id)s' % where)
            else:
                part = own_body(structure, review)
                chosen = [(part, 'own_body')] if part else []
            if not chosen:
                left.append(dict(where, reason='excluded_structure' if structure_id in review['excluded_structures'] else 'no_own_body_part'))
            for part, basis in chosen:
                issues = inspect_binding(dict(asset, structure_ids=[part['id']]), leaves[part['id']][1])
                if part['id'] in asset['structure_ids'] or part['id'] in asset['requirement_coverage']:
                    left.append(dict(where, leaf_id=part['id'], reason='leaf_already_bound'))
                elif issues:
                    left.append(dict(where, leaf_id=part['id'], reason='checker_refuses', issues=issues))
                else:
                    rows.append(dict(where, leaf_id=part['id'], leaf_basis=basis))
    return rows, left


def leaf_basis(asset, row, part_name):
    """The earlier basis, word for word, and one sentence that says which part this entry is for."""
    earlier = asset['requirement_coverage'][row['structure_id']]['basis']
    if row['leaf_basis'] == 'listed_part':
        return earlier + LISTED_SENTENCE % part_name
    return earlier + (MODEL_SENTENCE if asset['kind'] == 'model' else FIGURE_SENTENCE) % part_name


def new_basis(row):
    source = 'published caption' if row['field'] in second.PUBLISHED_FIELDS else 'stored source note'
    return 'The %s of this figure names this part: “%s” One published figure; the full extent is not demonstrated.' % (source, row['quote'])


def new_bindings(assets, review):
    """Rows that bind a figure for the first time, each checked by the rules of the unlocked-figures pass at leaf level."""
    from tools.check_msk_fidelity import inspect_binding
    structures, leaves = inventory()
    described = second.captions()
    figures = {row['asset_id']: row for row in review['zero_coverage_figures']}
    out, seen = [], set()
    for row in review['accepted']:
        asset, where = assets[row['asset_id']], '%s -> %s' % (row['asset_id'], row['structure_id'])
        if (row['asset_id'], row['structure_id']) in seen:
            raise ValueError('Repeated row: ' + where)
        seen.add((row['asset_id'], row['structure_id']))
        if asset['kind'] == 'model' or asset['structure_ids'] or asset['requirement_coverage'] \
                or figures.get(row['asset_id'], {}).get('outcome') != 'bound':
            raise ValueError('Not a reviewed figure without bindings: ' + where)
        investigation, leaf = leaves[row['structure_id']]
        parent = structures[leaf['parent_id']][1]
        if investigation not in asset['investigation_ids'] or not parent.get('required_parts'):
            raise ValueError('Not a part of a structure in an investigation of the figure: ' + where)
        if row['name'] != '%s: %s' % (parent['name'], leaf['name']) or row['kind'] != 'structure':
            raise ValueError('Row does not name its requirement: ' + where)
        text = second.descriptions(described[row['asset_id']]).get(row['field'], '')
        if text.count(row['quote']) < 1 or len(row['quote']) < 8:
            raise ValueError('Quote is not in the stored description: ' + where)
        selected = {str(panel).lower() for panel in asset['source_context']['selected_panels']}
        if not row['panels'] or any(str(panel).lower() not in selected for panel in row['panels']):
            raise ValueError('Sentence is not about a selected panel: ' + where)
        if inspect_binding(dict(asset, structure_ids=[row['structure_id']]), leaf):
            raise ValueError('Binding conflict: ' + where)
        if row['evidence'] != 'own_word' or not unlocked.evidence_fits(row, [leaf], []):
            raise ValueError('The quote does not name the part in its own words: ' + where)
        if leaf['laterality'] in ('left', 'right', 'bilateral') or row['side'] != 'not_sided':
            raise ValueError('This pass binds no sided requirement for the first time: ' + where)
        out.append(row)
    return out


def plan(raw=None):
    """Per asset: the leaf ids and coverage entries to add. The review's rows must be exactly what the rules give."""
    raw = EVIDENCE.read_bytes() if raw is None else raw
    review = json.loads(REVIEW.read_text())
    listing = json.loads(raw)['assets']
    assets = {item['id']: item for item in listing}
    structures, leaves = inventory()
    rows, left = refinements(listing, review)
    key = lambda row: json.dumps(row, sort_keys=True)  # noqa: E731
    if sorted(map(key, rows)) != sorted(map(key, review['refined'])) or sorted(map(key, left)) != sorted(map(key, review['not_refined'])):
        raise ValueError('The review does not list the refinements that its rules give for this ledger')
    if any(row['leaf_basis'] not in LEAF_BASES for row in rows) or len({(row['asset_id'], row['leaf_id']) for row in rows}) != len(rows):
        raise ValueError('A refinement is repeated or has no basis')
    out = {}
    for row in rows:
        entry = out.setdefault(row['asset_id'], {'structure_ids': [], 'requirement_coverage': {}, 'corrected': {}})
        entry['structure_ids'].append(row['leaf_id'])
        entry['requirement_coverage'][row['leaf_id']] = {
            'extent': 'partial', 'basis': leaf_basis(assets[row['asset_id']], row, leaves[row['leaf_id']][1]['name'])}
    for row in new_bindings(assets, review):
        entry = out.setdefault(row['asset_id'], {'structure_ids': [], 'requirement_coverage': {}, 'corrected': {}})
        entry['structure_ids'].append(row['structure_id'])
        entry['requirement_coverage'][row['structure_id']] = {'extent': 'partial', 'basis': new_basis(row)}
    return out


def bind():
    raw = EVIDENCE.read_bytes()
    changes = plan(raw)
    after, edits = second.apply(raw, changes)
    for old, new in zip(json.loads(raw)['assets'], json.loads(after)['assets']):
        if new != (dict(old, **second.merged(old, changes[old['id']])) if old['id'] in changes else old):
            raise ValueError('Unintended change in ' + old['id'])
    if {key: value for key, value in json.loads(raw).items() if key != 'assets'} != \
            {key: value for key, value in json.loads(after).items() if key != 'assets'}:
        raise ValueError('Unintended change outside the asset list')
    RECEIPT.write_text(json.dumps({
        'path': 'data/radiology/radiology-asset-evidence.json', 'before_sha256': second.sha(raw),
        'after_sha256': second.sha(after), 'edits': edits, 'clinical_approval': False,
        'extends_historical_approval': False}, indent=1, ensure_ascii=False) + '\n')
    EVIDENCE.write_bytes(after)
    return changes


_RECEIPT = {}


def receipt():
    """The parsed receipt, read again only when the file changes: every dated test that reads the ledger walks this link."""
    stamp = (RECEIPT.stat().st_mtime_ns, RECEIPT.stat().st_size)
    if _RECEIPT.get('stamp') != stamp:
        _RECEIPT.update(stamp=stamp, value=json.loads(RECEIPT.read_text()))
    return _RECEIPT['value']


def before_leaf_requirement_bindings(raw):
    """Exact earlier bytes of the evidence file; any other state is returned unchanged."""
    # The anorectal figure bindings of 2026-12-04 came later, so they are undone first.
    from tools.anatomy_sources.bind_anorectal_figures import before_anorectal_figure_bindings
    raw = before_anorectal_figure_bindings(raw)
    record = receipt()
    if second.sha(raw) != record['after_sha256']:
        return raw
    # Offsets are byte positions in the earlier file. The file is rebuilt in one pass: copying it once per edit made every
    # walk of the receipt chain a second slower.
    pieces, done, shift = [], 0, 0
    for start, old, new in sorted(record['edits']):
        old, new = old.encode(), new.encode()
        at = start + shift
        if raw[at:at + len(new)] != new:
            raise ValueError('Leaf binding literal changed')
        pieces += [raw[done:at], old]
        done, shift = at + len(new), shift + len(new) - len(old)
    before = b''.join(pieces + [raw[done:]])
    if second.sha(before) != record['before_sha256']:
        raise ValueError('Leaf binding inverse changed unrelated bytes')
    return before


if __name__ == '__main__':
    made = bind()
    print(len(made), 'assets;', sum(len(item['structure_ids']) for item in made.values()), 'leaf bindings')
