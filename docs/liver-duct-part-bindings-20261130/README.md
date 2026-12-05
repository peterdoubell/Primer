# The biliary reader in the liver investigations, and both duct parts bound there (2026-11-30)

## The decision

The project owner asked for the biliary reader to be linked from the liver investigations, `ra.liver-masses` and
`ra.liver-lirads`. The pass of 2026-11-24 had found that the common bile duct part of the reader could bind only there
(`docs/biliary-duct-part-binding-20261124`).

- The page of each liver investigation now shows the card "Biliary ducts and gallbladder in 3D", and the reader's
  return link leads back to it. The CT liver report rows already opened the reader.
- Both duct parts of BodyParts3D 4.3 object FJ3079 are bound to the liver investigations' requirements.

| Part | Bound to |
| --- | --- |
| Common hepatic duct (above the cystic duct) | `liver_mass.biliary_anatomy.common_hepatic_duct`, `lirads.biliary_anatomy.common_hepatic_duct`, and as before `gallbladder.ducts.common_hepatic_duct` |
| Common bile duct (below the cystic duct) | `liver_mass.biliary_anatomy.common_bile_duct`, `lirads.biliary_anatomy.common_bile_duct` |

Four new bindings. In the coverage audit (`tools/audit_structure_coverage.py`), model obligations with an unverified
binding go from 401 to 405, and missing ones from 50,649 to 50,645, of 51,192. Coverage is partial, and nothing is
anatomically approved. **No radiologist has reviewed the division of the object or these bindings.**

## The lower part's label is this project's, not the source's

The source labels the whole object "Common hepatic duct" and has no common bile duct object. "Common bile duct" is the
name this project gave the part below the cystic duct junction on 2026-11-24. The body-reader rule asks for a mesh's own
source label to name the requirement. The project owner asked for this part to be bound on the division's basis.

The record therefore:

- keeps the source's own label ("Common hepatic duct") as `source_label`, and gives this project's name as
  `project_label` with `label_basis: project_division_of_source_object`;
- says in each binding's basis that the label is this project's, why the part is common bile duct (it lies below the union
  of the cystic duct and the common hepatic duct), where the division is recorded, and that it is unreviewed.

All other row checks are the body-reader pass's own: the reader is shown in the investigation, the leaf is a named part,
the requirement is anatomy and not a lumen, the population fits, and the fidelity checker finds no conflict.

## Not bound here

- The reader's other meshes (right and left hepatic ducts, gallbladder, cystic ducts, tributaries) are now shown in the
  liver investigations too. Their records are unchanged. Binding them to the liver requirements is a separate pass.
- The hepatic duct confluence, the cystic duct relationship and the duct walls and lumens: a part's label names none of them.

## The evidence file

- The upper part's record of 2026-11-24 is replaced where it stands by a record with all three bindings. Its earlier
  binding and basis are unchanged.
- The lower part's record is added at the end.
- `inverse.json` restores the exact earlier bytes. This is the newest link of the evidence file's history chain: the acute
  panel link peels it first.

## Files

- `web/app.js`: the two liver investigations in the reader card's list. `docs/liver-biliary-reader-link-20261130/`
  holds the exact inverse, and `tools/liver_biliary_link_compatibility.py` is the newest link for the app script.
- `web/anatomy/bp3d-biliary-4.3/navigation.js` and `delivery.json`: the return link.
- `tools/anatomy_sources/bind_liver_duct_parts.py`, `review.json`, `inverse.json`.
- `tests/test_liver_duct_part_bindings.py`.

## Later

On 2026-12-04 the reader's other meshes were bound in the liver investigations
(`docs/liver-biliary-mesh-bindings-20261204`).
