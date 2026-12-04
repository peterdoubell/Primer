# The biliary reader's other meshes, bound in the liver investigations (2026-12-04)

## The decision

The project owner asked for the biliary reader's other meshes to be bound in the liver investigations. Since 2026-11-30
the pages of `ra.liver-masses` and `ra.liver-lirads` show that reader, and its two duct parts are bound there.

Twelve more meshes bind, 24 bindings in all (12 in each investigation). The rules are those of the body-reader pass of
2026-11-19, unchanged. Coverage is partial, and nothing is anatomically approved. **No radiologist has reviewed these
bindings.**

| Meshes | Requirement in each liver investigation | How the label names it |
| --- | --- | --- |
| Right hepatic duct (FJ3123) | `biliary_anatomy.right_duct` | its own words |
| Left hepatic duct (FJ3096) | `biliary_anatomy.left_duct` | its own words |
| Gallbladder (FJ2817) | `biliary_anatomy.gallbladder` | its own words |
| Lateral superior, lateral inferior, medial superior and medial inferior tributaries of the left hepatic duct (7 objects) | `biliary_anatomy.left_segmental_ducts` | one member of the group |
| Caudate lobe tributaries (2 objects) | `biliary_anatomy.caudate_ducts` | one member of the group |

In the coverage audit (`tools/audit_structure_coverage.py`), model obligations with an unverified binding go from 405 to
413, and missing ones from 51,004 to 50,996, of 51,566. The count rises by 8 and not by 24: several objects bind the same
requirement, and the gallbladder requirement of each liver investigation already had a bound model.

## The group bindings rest on a stated reason each

- A lateral superior tributary drains segment II, a lateral inferior one segment III, and the medial ones the superior
  and inferior parts of segment IV. Each is therefore one of the left segmental ducts.
- The source labels two objects caudate lobe tributaries of the biliary tree. Each is one of the caudate ducts.

`review.json` lists every pair with its reason, and the tool refuses a row whose pair is not listed.

## Not bound

- **The five tributaries of the right hepatic duct.** The liver investigations name the right anterior and right
  posterior sector ducts. The tributaries join to form them; a branch is not the duct it drains into, and the source has
  no sector duct object.
- **The two cystic ducts.** The requirement names the cystic duct relationship, not the duct.
- **Per-segment drainage relationships, the duct confluence, walls and lumens, and variants.** No mesh label names them.

## The evidence file

Every one of the twelve meshes already had a record. Each record is replaced where it stands by one that also carries
the liver bindings. The tool refuses unless the earlier bindings, their bases, the geometry and every other field stay
the same, and a test checks it again. `inverse.json` restores the exact earlier bytes; this is the newest link of the
evidence file's history chain, and the link of 2026-11-30 peels it first.

## Files

- `tools/anatomy_sources/bind_liver_biliary_meshes.py`, `review.json`, `inverse.json`.
- `data/radiology/radiology-asset-evidence.json`: twelve records extended.
- `tests/test_liver_biliary_mesh_bindings.py`.
