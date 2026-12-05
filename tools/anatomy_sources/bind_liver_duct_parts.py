"""Bind the two duct parts of BodyParts3D 4.3 object FJ3079 in the liver investigations.

On 2026-11-30 the project owner asked for the biliary reader to be linked from the liver investigations
(``ra.liver-masses`` and ``ra.liver-lirads``). Both investigations require the common hepatic duct and the common bile duct
as named parts of their biliary anatomy. With the reader shown there, the rules of the body-reader pass
(tools/anatomy_sources/bind_body_reader_models.py) let both parts bind:

- the upper part, which the source's own label "Common hepatic duct" fits, gains the common hepatic duct requirement of each
  liver investigation. Its record of 2026-11-24 is replaced, where it stands, by one that carries all three bindings;
- the lower part gets a record and binds the common bile duct requirement of each liver investigation. The source does not
  label it: the name comes from this project's division of the object (docs/bp3d-biliary-duct-partition-20261124). The
  project owner asked for it to be bound on that basis, and the record says so in its basis and keeps the source's own label.

The row checks are the body-reader pass's own. Coverage is partial. Nothing here is a clinical approval: no radiologist has
reviewed the division or the bindings.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.anatomy_sources import bind_biliary_duct_part as first  # noqa: E402
from tools.anatomy_sources import bind_body_reader_models as body  # noqa: E402
from tools.anatomy_sources import bind_stored_caption_assets_pass2 as second  # noqa: E402

EVIDENCE = body.EVIDENCE
DOCS = ROOT / 'docs/liver-duct-part-bindings-20261130'
REVIEW, RECEIPT = DOCS / 'review.json', DOCS / 'inverse.json'
PARTITION = first.PARTITION
UPPER, LOWER = first.PART, 'bp3d-biliary-4.3/FJ3079-common-bile.mesh.gz'
SOURCE_LABEL = 'Common hepatic duct'
LOWER_SOURCE = 'Source label “Common bile duct” of the '
LOWER_BASIS = ('Label “Common bile duct”, given by this project to the part of source object FJ3079 below the cystic duct junction. '
               'The source labels the whole object “Common hepatic duct” and has no common bile duct object; the common bile duct is '
               'the duct below the union of the cystic duct and the common hepatic duct. Part of the ')
LOWER_DIVISION = (' This project divided the object at the cystic duct junction on 2026-11-24, to within about 3 mm, without changing '
                  'a triangle (%s). The project owner asked for this part to be bound on 2026-11-30. No radiologist has reviewed the '
                  'division.' % PARTITION)


def block(item):
    return ',\n    ' + json.dumps(item, indent=2, ensure_ascii=False).replace('\n', '\n    ')


def plan(raw=None):
    """The two records, checked by the body-reader pass's rules, and the record of 2026-11-24 that the upper one replaces."""
    from tools.check_msk_fidelity import inspect_binding, inspect_requirement_coverage
    raw = EVIDENCE.read_bytes() if raw is None else raw
    review = json.loads(REVIEW.read_text())
    if sorted({row['mesh'] for row in review['accepted']}) != [LOWER, UPPER]:
        raise ValueError('This pass binds the two duct parts')
    assets = json.loads(raw)['assets']
    old = [item for item in assets if item['id'] == body.asset_id(UPPER)]
    if len(old) != 1 or any(item['id'] == body.asset_id(LOWER) for item in assets):
        raise ValueError('The ledger does not hold exactly the record of 2026-11-24')
    # The body-reader rules refuse a mesh that already has a record, so they see the ledger without it.
    earlier = json.dumps(dict(json.loads(raw), assets=[item for item in assets if item is not old[0]])).encode()
    saved = body.REVIEW, body.EVIDENCE
    with tempfile.TemporaryDirectory() as folder:
        ledger = Path(folder) / 'evidence.json'
        ledger.write_bytes(earlier)
        body.REVIEW, body.EVIDENCE = REVIEW, ledger
        try:
            records = {item['local_path'].removeprefix('web/anatomy/'): item for item in body.plan()}
        finally:
            body.REVIEW, body.EVIDENCE = saved
    partition = json.loads((ROOT / PARTITION).read_text())
    for key, side in ((UPPER, 'above'), (LOWER, 'below')):
        item, part = records[key], partition['parts'][side]
        if item['local_path'] != 'web/anatomy/bp3d-biliary-4.3/' + part['file'] or item['sha256'] != part['delivered_file_sha256']:
            raise ValueError('The mesh is not the recorded part: ' + key)
        item['geometry']['source_object_part'] = dict(
            object='FJ3079', part=side + ' the cystic duct junction', source_object_sha256=partition['source']['mesh_sha256'],
            division_record=PARTITION, division_tolerance_mm=partition['tolerance_mm'],
            triangles_of_source_object=partition['source']['triangles'])
        for coverage in item['requirement_coverage'].values():
            if key == UPPER:
                coverage['basis'] += first.DIVISION
            else:
                if not coverage['basis'].startswith(LOWER_SOURCE):
                    raise ValueError('Unexpected basis')
                coverage['basis'] = LOWER_BASIS + coverage['basis'][len(LOWER_SOURCE):].replace(
                    'One source-labelled mesh;', 'One part of a source-labelled mesh;') + LOWER_DIVISION
    lower = records[LOWER]
    lower['geometry']['source_label'] = SOURCE_LABEL          # the source's own label for the object, not this project's name
    lower['geometry']['project_label'] = 'Common bile duct'
    lower['geometry']['label_basis'] = 'project_division_of_source_object'
    if records[UPPER]['requirement_coverage'][old[0]['structure_ids'][0]] != old[0]['requirement_coverage'][old[0]['structure_ids'][0]]:
        raise ValueError('The binding of 2026-11-24 changed')
    leaves = body.requirement_leaves()[0]
    for row in review['accepted']:
        for investigation in row['investigations']:
            requirement = leaves[row['structure_id']][investigation]
            item = records[row['mesh']]
            if inspect_binding(item, requirement) != [] or inspect_requirement_coverage(item, requirement) != ['requirement_coverage_partial']:
                raise ValueError('The checker refuses the binding: ' + row['structure_id'])
    return [records[UPPER], records[LOWER]], old[0]


def apply(raw, records, old):
    """Replace the upper part's record where it stands, and add the lower part's record at the end of the assets."""
    text = raw.decode('utf-8')
    upper, lower = records
    before, after, added = block(old), block(upper), block(lower)
    if text.count(before) != 1:
        raise ValueError('The record of 2026-11-24 is not in the ledger as written')
    at, end = text.index(before), text.index(body.INSERT_BEFORE)
    if not at < end:
        raise ValueError('Unexpected ledger layout')
    edits = [[len(text[:at].encode('utf-8')), before, after], [len(text[:end].encode('utf-8')), '', added]]
    return (text[:at] + after + text[at + len(before):end] + added + text[end:]).encode('utf-8'), edits


def bind():
    raw = EVIDENCE.read_bytes()
    records, old = plan(raw)
    after, edits = apply(raw, records, old)
    was, now = json.loads(raw), json.loads(after)
    expected = [records[0] if item['id'] == old['id'] else item for item in was['assets']] + [records[1]]
    if now['assets'] != expected or {k: v for k, v in was.items() if k != 'assets'} != {k: v for k, v in now.items() if k != 'assets'}:
        raise ValueError('Unintended change to the evidence file')
    RECEIPT.write_text(json.dumps({
        'path': 'data/radiology/radiology-asset-evidence.json', 'before_sha256': second.sha(raw), 'after_sha256': second.sha(after),
        'edits': edits, 'clinical_approval': False, 'extends_historical_approval': False}, indent=1, ensure_ascii=False) + '\n')
    EVIDENCE.write_bytes(after)
    return records


def before_liver_duct_part_bindings(raw):
    """Exact earlier bytes of the evidence file; any other state is returned unchanged."""
    from tools.anatomy_sources.bind_liver_biliary_meshes import before_liver_biliary_mesh_bindings
    raw = before_liver_biliary_mesh_bindings(raw)  # the newer link (2026-12-04) is peeled first
    receipt = json.loads(RECEIPT.read_text())
    if second.sha(raw) != receipt['after_sha256']:
        return raw
    shift = sum(len(new.encode()) - len(old.encode()) for _, old, new in receipt['edits'])
    for start, old, new in sorted(receipt['edits'], reverse=True):
        shift -= len(new.encode()) - len(old.encode())
        at = start + shift
        if raw[at:at + len(new.encode())] != new.encode():
            raise ValueError('Liver duct part record literal changed')
        raw = raw[:at] + old.encode() + raw[at + len(new.encode()):]
    if second.sha(raw) != receipt['before_sha256']:
        raise ValueError('Liver duct part inverse changed unrelated bytes')
    return raw


if __name__ == '__main__':
    made = bind()
    print(len(made), 'records;', sum(len(item['structure_ids']) for item in made), 'bindings')
