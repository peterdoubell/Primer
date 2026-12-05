"""Bind the biliary reader's other meshes in the liver investigations.

Since 2026-11-30 the pages of ``ra.liver-masses`` and ``ra.liver-lirads`` show the biliary reader. On 2026-12-04 the project
owner asked for the reader's other meshes to be bound there too. Twelve meshes bind, under the unchanged rules of the
body-reader pass (tools/anatomy_sources/bind_body_reader_models.py):

- the right and left hepatic ducts and the gallbladder, each to the part of the liver investigations' biliary anatomy that
  its own source label names;
- the seven segmental tributaries of the left hepatic duct, each as one member of the left segmental ducts;
- the two caudate lobe tributaries, each as one member of the caudate ducts.

The meshes already have records. Each record is replaced where it stands by one that also carries the new bindings; its
earlier bindings, bases and geometry are unchanged, and this tool refuses if they are not.

Not bound: the tributaries of the right hepatic duct (the requirements name the right anterior and posterior sector ducts,
which the tributaries join to form; a branch is not the duct it drains into), the cystic ducts (the requirement names a
relationship) and every per-segment drainage relationship. The review lists them with reasons.

Coverage is partial. Nothing here is a clinical approval: no radiologist has reviewed the bindings.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources import bind_body_reader_models as body  # noqa: E402
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second  # noqa: E402

EVIDENCE = body.EVIDENCE
DOCS = ROOT / 'docs/liver-biliary-mesh-bindings-20261204'
REVIEW, RECEIPT = DOCS / 'review.json', DOCS / 'inverse.json'
LIVER = ('ra.liver-lirads', 'ra.liver-masses')
KEPT = ('id', 'kind', 'name', 'local_path', 'sha256', 'regions', 'source_context', 'source', 'geometry', 'visual_review', 'anatomical_review')


def block(item):
    return ',\n    ' + json.dumps(item, indent=2, ensure_ascii=False).replace('\n', '\n    ')


def plan(raw=None):
    """Pairs of (earlier record, record with the liver bindings added), checked by the body-reader pass's rules."""
    raw = EVIDENCE.read_bytes() if raw is None else raw
    review = json.loads(REVIEW.read_text())
    meshes = sorted({row['mesh'] for row in review['accepted']})
    identifiers = {body.asset_id(mesh) for mesh in meshes}
    assets = json.loads(raw)['assets']
    earlier = {item['id']: item for item in assets if item['id'] in identifiers}
    if set(earlier) != identifiers:
        raise ValueError('Every mesh of this pass must already have a record')
    saved = body.REVIEW, body.EVIDENCE
    with tempfile.TemporaryDirectory() as folder:
        ledger = Path(folder) / 'evidence.json'
        # The body-reader rules refuse a mesh that already has a record, so they see the ledger without these records.
        ledger.write_text(json.dumps(dict(json.loads(raw), assets=[item for item in assets if item['id'] not in identifiers])))
        body.REVIEW, body.EVIDENCE = REVIEW, ledger
        try:
            records = {item['id']: item for item in body.plan()}
        finally:
            body.REVIEW, body.EVIDENCE = saved
    pairs = []
    for identifier in sorted(identifiers):
        old, new = earlier[identifier], records[identifier]
        count = len(old['structure_ids'])
        added = new['structure_ids'][count:]
        if (any(old[field] != new[field] for field in KEPT) or set(old) != set(new) or new['structure_ids'][:count] != old['structure_ids']
                or any(new['requirement_coverage'][structure] != coverage for structure, coverage in old['requirement_coverage'].items())
                or not added or set(new['investigation_ids']) != set(old['investigation_ids']) | set(LIVER)
                or not all(structure.split('.')[0] in ('liver_mass', 'lirads') for structure in added)):
            raise ValueError('An earlier binding, basis or geometry would change: ' + identifier)
        pairs.append((old, new))
    return pairs


def apply(raw, pairs):
    """Replace each record where it stands."""
    text = raw.decode('utf-8')
    edits = []
    for old, new in pairs:
        before, after = block(old), block(new)
        if text.count(before) != 1:
            raise ValueError('A record is not in the ledger as written: ' + old['id'])
        edits.append([len(text[:text.index(before)].encode('utf-8')), before, after])
    edits.sort()
    out, at = [], 0
    data = raw
    for start, before, after in edits:
        if data[start:start + len(before.encode())] != before.encode() or start < at:
            raise ValueError('Record positions overlap')
        out.append(data[at:start] + after.encode())
        at = start + len(before.encode())
    return b''.join(out) + data[at:], edits


def bind():
    raw = EVIDENCE.read_bytes()
    pairs = plan(raw)
    after, edits = apply(raw, pairs)
    replaced = {old['id']: new for old, new in pairs}
    was, now = json.loads(raw), json.loads(after)
    if (now['assets'] != [replaced.get(item['id'], item) for item in was['assets']]
            or {k: v for k, v in was.items() if k != 'assets'} != {k: v for k, v in now.items() if k != 'assets'}):
        raise ValueError('Unintended change to the evidence file')
    RECEIPT.write_text(json.dumps({
        'path': 'data/radiology/radiology-asset-evidence.json', 'before_sha256': second.sha(raw), 'after_sha256': second.sha(after),
        'edits': edits, 'clinical_approval': False, 'extends_historical_approval': False}, indent=1, ensure_ascii=False) + '\n')
    EVIDENCE.write_bytes(after)
    return [new for _, new in pairs]


def before_liver_biliary_mesh_bindings(raw):
    """Exact earlier bytes of the evidence file; any other state is returned unchanged."""
    # The leaf bindings of 2026-12-04 came later, so they are undone first.
    from tools.anatomy_sources.bind_leaf_requirements import before_leaf_requirement_bindings
    raw = before_leaf_requirement_bindings(raw)
    receipt = json.loads(RECEIPT.read_text())
    if second.sha(raw) != receipt['after_sha256']:
        return raw
    shift = sum(len(new.encode()) - len(old.encode()) for _, old, new in receipt['edits'])
    for start, old, new in sorted(receipt['edits'], reverse=True):
        shift -= len(new.encode()) - len(old.encode())
        at = start + shift
        if raw[at:at + len(new.encode())] != new.encode():
            raise ValueError('Liver biliary mesh record literal changed')
        raw = raw[:at] + old.encode() + raw[at + len(new.encode()):]
    if second.sha(raw) != receipt['before_sha256']:
        raise ValueError('Liver biliary mesh inverse changed unrelated bytes')
    return raw


if __name__ == '__main__':
    made = bind()
    print(len(made), 'records')
