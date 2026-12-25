"""Store reviewed Radiology Assistant figures for eight checklist-row inventories and bind them.

Eight investigations have an inventory with one requirement per reporting-checklist row and a
modality the fidelity checker knows. None had any figure, drawing or model bound. The project owner
asked on 2026-12-05 for iteration of all radiology modules to continue, so every illustrated block
of their source articles was read against those rows.

A figure is bound only when a sentence of its own block, or its section heading, names the
requirement, the figure was looked at and shows or marks it, and the fidelity checker finds no
conflict. The sentence may use the requirement's own word or other words; other words are listed
with a reason in the review record, and a row whose pair is not listed is refused. A stated side
binds that side. Where the sentence states no side, the figure is bound to each side, and only for a
listed mirror-image pair. Tables, photographs, drawings that name nothing, and composites that mix
modalities were rejected, as were figures in a modality the requirement does not allow.

The licence is educational only, so every asset keeps the commercial-rights issue. Coverage is
always partial. Nothing here is a clinical approval, and no radiologist has reviewed the bindings.

The figures are stored beside the review record, under docs/, and not under web/ as the earlier
passes' figures are. They are review evidence that the app never shows, and nothing under docs/ is
deployed: with them under web/ the hosted function exceeded its size limit.
"""
import functools
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources.package_radiology_assistant_figures import (  # noqa: E402
    EVIDENCE, LIST_END, TERMS, block, download, sha)

REQUIREMENTS = ROOT / 'data/radiology/non-msk-structure-requirements.json'
DOCS = ROOT / 'docs/radiology-assistant-checklist-figures-20261205'
REVIEW, RECEIPT, FIGURES = DOCS / 'review.json', DOCS / 'inverse.json', DOCS / 'figures'
SCOPE = 'reporting_checklist_rows_without_sub_part_expansion'
KINDS = {'clinical_image': ('CT', 'MRI', 'Radiography', 'Ultrasound'), 'schematic': ('Schematic',)}
STATES = ('published_teaching_figure', 'published_case_example')
SIDE_TEXT = {
    'not_sided': '',
    'caption_states_side': ' The text states the side.',
    'caption_states_both': ' The text states that both sides are shown.',
    'side_not_stated': (' The text states no side; the figure is used for this side on the assumption that the '
                        'paired structure is a mirror image.'),
    'side_fixed_by_anatomy': ' The text states no side; this structure is not one of a pair and lies on one side by anatomy.',
}
SIDE_WORDS = {'left': r'\bleft\b', 'right': r'\bright\b'}
BOTH_WORDS = r'\b(both|bilateral(ly)?)\b'
LEVEL = re.compile(r'\b([CTLS])(\d{1,2})(?:\s*[-–/]?\s*([CTLS])?(\d{1,2}))?\b')
IGNORED_WORDS = {'right', 'left', 'with', 'from', 'and'}


def inventory():
    """Requirement id -> (investigation id, requirement) for the reviewed investigations."""
    from tools.check_msk_fidelity import requirements_for
    wanted = json.loads(REVIEW.read_text())['investigations']
    found = {}
    for investigation in json.loads(REQUIREMENTS.read_text())['investigations']:
        if investigation['investigation_id'] in wanted:
            if investigation.get('scope_type') != SCOPE or any(item.get('required_parts') for item in investigation['structures']):
                raise ValueError('Not a checklist-row inventory: ' + investigation['investigation_id'])
            for requirement in requirements_for(investigation):
                found[requirement['id']] = (investigation['investigation_id'], requirement)
    if {item for item, _ in found.values()} != set(wanted):
        raise ValueError('A reviewed investigation has no inventory')
    return found


def levels(text):
    """Vertebral levels a text names: 'L4-5', 'L4L5' and 'L4–L5' are one level; 'C5' is one vertebra."""
    found = set()
    for region, first, other, second in LEVEL.findall(text):
        found.add((region + first + ((other or region) + second if second else '')).upper())
    return found


def naming_words(name):
    return [word for word in re.findall(r'[A-Za-z]{4,}', LEVEL.sub(' ', name)) if word.lower() not in IGNORED_WORDS]


def shares_word(name, quote):
    """True when the quote uses a word of the requirement's name, allowing an inflected ending."""
    spoken = [word.lower() for word in re.findall(r'[A-Za-z]{4,}', quote)]
    return any(word.startswith(part.lower()[:4]) for part in naming_words(name) for word in spoken)


def basis(row):
    head = 'Publisher figure in the article section headed “%s”' % row['heading']
    if row['evidence'] == 'heading':
        text = head + ', which names the requirement.' + (' Its text says: “%s”' % row['quote'] if row['quote'] else '')
    elif row['evidence'] == 'own_word':
        text = head + ', whose text names the requirement: “%s”' % row['quote']
    else:
        pair = row['kind_of']
        text = head + ', whose text names “%s”, which this requirement covers under “%s”: “%s”' % (
            pair['caption_word'], pair['requirement_word'], row['quote'])
    return text + ' ' + row['seen'] + SIDE_TEXT[row['side']] + ' One teaching figure; the full extent is not demonstrated.'


def checked(review=None):
    """The review's accepted rows, each checked against the rules, grouped by figure."""
    review = review or json.loads(REVIEW.read_text())
    required = inventory()
    pairs = {entry['requirement_word']: entry for entry in review['kind_of_pairs']}
    mirror = {identifier: tuple(pair) for pair in review['mirror_image_pairs'] for identifier in pair}
    by_figure, seen = {}, set()
    for row in review['accepted']:
        where = '%s -> %s' % (row['figure'], row['structure_id'])
        investigation, requirement = required[row['structure_id']]
        key = (row['figure'], row['structure_id'])
        if key in seen or investigation != row['investigation_id'] or requirement['name'] != row['name']:
            raise ValueError('Row repeated or not of its investigation: ' + where)
        seen.add(key)
        article = row['url'].split('#')[0]
        if (not row['figure'].startswith('https://radiologyassistant.nl/assets/') or '#' not in row['url']
                or article not in review['article_credits'] or not review['article_credits'][article]['authors'].strip()):
            raise ValueError('Figure, section or author credit missing: ' + where)
        if row['modality'] not in KINDS.get(row['kind'], ()) or row['depicted_state'] not in STATES or not row['seen'].strip():
            raise ValueError('Kind, modality, state or observation invalid: ' + where)
        quote, name = row['quote'], requirement['name']
        if row['evidence'] == 'heading':
            if row['heading'].lower() not in name.lower() or (quote is not None and not quote.strip()):
                raise ValueError('Heading is not the requirement’s name: ' + where)
        elif row['evidence'] == 'own_word':
            if not quote or not (shares_word(name, quote) or (not naming_words(name) and levels(name))):
                raise ValueError('Quote does not use the requirement’s word: ' + where)
            if not levels(name) <= levels(quote):
                raise ValueError('Quote does not name the level: ' + where)
        elif row['evidence'] == 'kind_of':
            pair = row['kind_of']
            listed = pairs.get(pair['requirement_word'])
            if (not quote or not listed or not listed['reason'].strip()
                    or pair['caption_word'].lower() not in [word.lower() for word in listed['caption_words']]
                    or pair['caption_word'].lower() not in quote.lower()
                    or any(word.lower() not in name.lower() for word in pair['requirement_word'].split())):
                raise ValueError('Pair is not listed, not in the quote or not in the requirement: ' + where)
            if not levels(name) <= levels(quote) | levels(pair['requirement_word']):
                raise ValueError('Quote does not name the level: ' + where)
        else:
            raise ValueError('Unknown evidence: ' + where)
        side = requirement['laterality']
        if side not in ('left', 'right'):
            if row['side'] != 'not_sided':
                raise ValueError('Side given for an unsided requirement: ' + where)
        elif row['side'] == 'caption_states_side':
            if not re.search(SIDE_WORDS[side], quote or '', re.I):
                raise ValueError('Quote does not state the side: ' + where)
        elif row['side'] == 'caption_states_both':
            if not re.search(BOTH_WORDS, quote or '', re.I):
                raise ValueError('Quote does not state both sides: ' + where)
        elif row['side'] == 'side_not_stated':
            if row['structure_id'] not in mirror or re.search('|'.join((BOTH_WORDS, *SIDE_WORDS.values())), quote or '', re.I):
                raise ValueError('Not a listed mirror-image pair, or the quote states a side: ' + where)
        elif row['side'] != 'side_fixed_by_anatomy' or row['structure_id'] not in review['sides_fixed_by_anatomy']:
            raise ValueError('Side not accounted for: ' + where)
        by_figure.setdefault(row['figure'], []).append(row)
    for figure, rows in by_figure.items():
        if len({(row['kind'], row['modality'], row['depicted_state'], row['seen'], row['heading'], row['url']) for row in rows}) != 1:
            raise ValueError('Rows of one figure disagree: ' + figure)
        bound = {(row['structure_id'], row['quote']) for row in rows}
        for row in rows:  # A pair bound for both sides rests on one sentence for both.
            if row['side'] in ('side_not_stated', 'caption_states_both'):
                other = [identifier for identifier, (_, item) in required.items()
                         if item['name'].replace('Left', 'Right') == row['name'].replace('Left', 'Right') and identifier != row['structure_id']
                         and required[identifier][0] == row['investigation_id']]
                if len(other) != 1 or (other[0], row['quote']) not in bound:
                    raise ValueError('Other side is not bound from the same sentence: %s -> %s' % (figure, row['structure_id']))
    return by_figure


def stem(figure, article):
    name = figure.split('/assets/')[1].rsplit('.', 1)[0]
    if '/' not in name:  # The publisher keeps some figures outside a folder, under names such as "-1.jpg".
        name = article.rstrip('/').rsplit('/', 1)[1] + '/' + name
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:80]


def records(fetch=False):
    from tools.check_msk_fidelity import inspect_binding
    review, required = json.loads(REVIEW.read_text()), inventory()
    terms_sha = sha(TERMS.read_bytes())
    out = []
    for figure, rows in sorted(checked(review).items()):
        first = rows[0]
        article = first['url'].split('#')[0]
        credit = review['article_credits'][article]
        name = stem(figure, article)
        path = FIGURES / (name + '.' + figure.rsplit('.', 1)[1].lower())
        if not path.is_file():
            if not fetch:
                raise ValueError('Stored figure missing: ' + path.name)
            FIGURES.mkdir(exist_ok=True)
            path.write_bytes(download(figure))
        asset = {
            'id': 'ra-figure-' + name, 'kind': first['kind'],
            'name': '%s: %s' % (credit['title'], first['heading']),
            'local_path': str(path.relative_to(ROOT)), 'sha256': sha(path.read_bytes()), 'modality': first['modality'],
            'investigation_ids': [], 'structure_ids': [], 'requirement_coverage': {},
            'source_context': {'setting': 'conceptual' if first['kind'] == 'schematic' else 'in_vivo',
                               'laterality': 'not_reported', 'population': {'life_stage': 'not_reported'},
                               'extent': 'local', 'depicted_state': first['depicted_state']},
            'source': {'url': article, 'section_url': first['url'], 'asset_url': figure,
                       'license': {'name': 'Radiology Assistant: reproduction for educational purposes with credit',
                                   'url': 'https://radiologyassistant.nl/disclaimer',
                                   'commercial_use': False, 'redistribution': False, 'educational_reproduction': True,
                                   'review_status': 'verified',
                                   'evidence_path': str(TERMS.relative_to(ROOT)), 'evidence_sha256': terms_sha,
                                   'attribution': '%s. %s. The Radiology Assistant. %s' % (credit['authors'], credit['title'], article),
                                   'reviewed_at': review['reviewed_at']}},
            'pixel_provenance': {'source_pixels_changed': False, 'highest_resolution_acquired_master_verified': False},
            'fidelity': 'source_reviewed_not_clinically_approved',
            'anatomical_review': {'status': 'pending',
                                  'reason': 'One published teaching figure; no radiologist has reviewed the binding.'},
            'visual_review': {'status': 'source_checked', 'reviewer': review['reviewer'], 'reviewed_at': review['reviewed_at'],
                              'sha256': sha(path.read_bytes()), 'evidence_path': str(REVIEW.relative_to(ROOT)),
                              'observation': first['seen']},
        }
        for row in rows:
            investigation, requirement = required[row['structure_id']]
            if inspect_binding(asset, requirement):
                raise ValueError('Binding conflict: %s -> %s' % (figure, row['structure_id']))
            if investigation not in asset['investigation_ids']:
                asset['investigation_ids'].append(investigation)
            asset['structure_ids'].append(row['structure_id'])
            asset['requirement_coverage'][row['structure_id']] = {'extent': 'partial', 'basis': basis(row)}
        out.append(asset)
    if len({item['id'] for item in out}) != len(out) or len({item['local_path'] for item in out}) != len(out):
        raise ValueError('Two figures share a stored name')
    return out


def insert():
    raw = EVIDENCE.read_bytes()
    made = records(fetch=True)
    if raw.count(LIST_END) != 1 or any(('"id": "%s"' % item['id']).encode() in raw for item in made):
        raise ValueError('Evidence file is not in the expected state')
    added = block(made)
    start = raw.index(LIST_END)
    after = raw[:start] + added + raw[start:]
    json.loads(after)
    RECEIPT.write_text(json.dumps({
        'path': 'data/radiology/radiology-asset-evidence.json', 'before_sha256': sha(raw), 'after_sha256': sha(after),
        'removed_range': [start, start + len(added)], 'removed_sha256': sha(added),
        'clinical_approval': False, 'extends_historical_approval': False}, indent=2) + '\n')
    EVIDENCE.write_bytes(after)
    return made


@functools.lru_cache(maxsize=2)
def _receipt(stamp):
    return json.loads(RECEIPT.read_text())


def receipt():
    status = RECEIPT.stat()
    return _receipt((status.st_mtime_ns, status.st_size))


def before_radiology_assistant_checklist_figures(raw):
    """Exact earlier bytes of the evidence file; any other state is returned unchanged."""
    record = receipt()
    start, end = record['removed_range']
    # The removed span is hashed first: it is small, and a ledger without it is not this pass's state.
    if len(raw) < end or sha(raw[start:end]) != record['removed_sha256'] or sha(raw) != record['after_sha256']:
        return raw
    restored = raw[:start] + raw[end:]
    if sha(restored) != record['before_sha256']:
        raise ValueError('Checklist-row figure inverse changed unrelated bytes')
    return restored


if __name__ == '__main__':
    done = insert()
    print(len(done), 'figures;', sum(len(item['structure_ids']) for item in done), 'bindings')
