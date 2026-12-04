# Bindings at the level the live audit counts (2026-12-04)

## The decision

On 2026-12-04 the project owner asked for iteration of all radiology modules to continue.

The live coverage audit (`tools/audit_structure_coverage.py`) counts a requirement at its leaves. A
structure that lists required parts is counted part by part, and a binding on the structure itself
counts for none of them. The figure and model passes of 2026-11-16 to 2026-11-19 bound 1,454 times
to a structure that lists parts. The live audit did not see any of those bindings.

This pass adds the leaf bindings that those earlier bindings already support, and binds four
peritoneal figure records for the first time. It changes no earlier binding.

## What was bound

1,230 partial leaf bindings on 494 figures and models, in 51 investigations:

| How the leaf was chosen | Bindings |
| --- | --- |
| Own body: the part that stands for the structure or finding itself | 1,146 |
| Listed part: the part the findings pass's quoted term is listed under | 74 |
| New: a part that a peritoneal figure's stored note names | 10 |

| Kind of asset | Bindings |
| --- | --- |
| Clinical image | 1,091 |
| 3D model | 105 |
| Schematic | 34 |

The 1,220 refined bindings come from 1,212 of the 1,454 parent-level bindings and reach 712
different leaves of 682 structures. No asset is anatomically approved, and no radiologist has
reviewed these bindings.

### What the live audit shows

| Representation | Leaf obligations with a candidate, before | After | Known obligations |
| --- | --- | --- | --- |
| Clinical image | 163 | 799 | 51,566 |
| Schematic | 82 | 111 | 51,566 |
| 3D model | 413 | 501 | 51,566 |

The audit calls these "unverified": a ledger binding exists and awaits review. Verified stays at 0
for all three. The older literal counter, which also counts structure-level bindings, goes from
1,440 to 2,151 of 57,985, and investigations without any binding go from 35 to 33.

### By investigation

| Investigation | Assets | Leaf bindings |
| --- | --- | --- |
| `ra.mri-endometrial-cancer` | 65 | 178 |
| `ra.mri-cervical-cancer` | 41 | 135 |
| `ra.mri-endometriosis` | 36 | 95 |
| `ra.hrct-lung` | 15 | 90 |
| `ra.mri-sinuses` | 33 | 82 |
| `ra.mri-sella` | 30 | 72 |
| `ra.ct-cardiovascular-pearls` | 25 | 55 |
| `ra.ct-traumatic-haemorrhage` | 4 | 47 |
| `ra.vascular-anomalies` | 19 | 41 |
| `ra.ct-temporal-bone` | 17 | 40 |
| `ra.ct-mri-eye` | 15 | 40 |
| `ra.esophagus` | 13 | 28 |
| `ra.cardiac-masses` | 23 | 24 |
| `ra.mri-neck-spaces` | 11 | 23 |
| `ra.mri-myelopathy` | 18 | 21 |
| `ra.tuberculosis` | 8 | 19 |
| `ra.cardiovascular-devices` | 13 | 17 |
| `ra.carotid-obstruction` | 6 | 17 |
| `ra.ct-bowel-ischaemia` | 6 | 15 |
| `ra.ct-small-bowel-tumours` | 9 | 15 |
| `ra.swallowing` | 5 | 13 |
| 28 more investigations, 1 to 12 bindings each | 104 | 153 |
| `ra.ct-peritoneum` (first bindings) | 2 | 5 |
| `ra.ct-peritoneal-carcinomatosis` (first bindings) | 2 | 5 |

## How a leaf was chosen

### Own body

Many part lists hold one part that stands for the structure or finding itself: "actual covered
identity and extent", "each actual lesion identity site and extent", "complete covered course",
"full resolved extent". The other parts of such a list name the structure's boundaries, its
neighbours, its measurement plane or what the source leaves unresolved.

The earlier pass established that the caption or label names the structure and that the figure or
model shows it. That is evidence for the own-body part, in part: one figure shows some of the
structure's extent. It is not evidence for the other parts, and none of them is bound.

This is the rule of the body-reader pass (`docs/body-reader-model-bindings-20261119`,
`body_parts`), applied to the figures and to the reader models bound on 2026-11-18.

The 815 structures that carried a parent-level binding have 266 different part lists. Each list was
read. 82 part names were taken as an own-body part; `review.json` lists them under
`own_body_parts`. A name was taken only where it names the structure's identity, extent, course or
whole body. The tool refuses a structure in which two parts qualify.

| Own-body part | Bindings |
| --- | --- |
| each actual lesion identity site and extent | 162 |
| actual covered identity and extent | 150 |
| actual covered identity and course | 62 |
| full actual acquired extent and unassessed limits | 47 |
| each actual site and obtained extent | 43 |
| complete covered course | 38 |
| each actual landmark and obtained extent | 35 |
| actual named site and extent | 34 |
| 74 other names | 575 |

Each new coverage entry keeps the earlier basis word for word and adds one sentence:

> This entry is for the part “actual covered identity and extent”, which stands for the structure or
> finding itself; the figure shows it in part and is not evidence for the other listed parts.

For a model the sentence says that the labelled model delineates the structure.

### Listed part

The findings pass of 2026-11-18 bound 66 figures because their caption uses a term that the
requirement lists among its parts: a caption that says "nodular hyperplasia" for the adrenal
requirement whose parts are lesion types. Its review rows already name those parts. Each figure is
now also bound to them, 74 parts in all. Such a figure is not bound to an own-body part as well: a
figure of one listed part is not a figure of the whole.

### New bindings of the peritoneal figures

Two figures of the peritoneal pictorial review (PMC8589944), each stored once for
`ra.ct-peritoneum` and once for `ra.ct-peritoneal-carcinomatosis`:

| Figure | Stored note | Parts bound |
| --- | --- | --- |
| Fig. 3, CT panel A | "Source hepatoduodenal-ligament and hepatorenal-recess observations on CT A, …" | hepatorenal recess (compartment map); hepatoduodenal (ligaments); hepatoduodenal ligament (critical sites) |
| Fig. 9, CT panel A | "Source CT-enteroclysis bowel-serosal/loop changes A with operative deposits B." | bowel serosa (surfaces); serosal margin (bowel) |

Each part is named in the note's own words, the note is about the selected CT panel, the checker
finds no conflict, and the figure was looked at: the arrows of Fig. 3 lie at the porta hepatis and
between the liver and the right kidney, and the ring of Fig. 9 encloses the bowel loops. These are
anatomy requirements. The figures show disease at those sites, which the quoted note says.

## What was left alone

242 parent-level bindings are not refined. `review.json` lists each under `not_refined`.

- **No own-body part (236).** The structure's list names subtypes, regions, limits or aspects:
  the aortic segments (proximal limit, distal limit, centreline, outer wall contour), the bowel
  wall observations, the hippocampus (head, body, tail), the coronary branches. No part stands for
  the structure itself. These need a caption-by-caption pass that asks which part each sentence
  names.
- **Excluded structures (6).** Three vessel origins, whose lists name the origin and the course as
  separate parts; two stylomastoid foramina and one Meckel cave, whose only extent part names an
  origin and a course that a foramen or a recess does not have.

The MSK ledger is not part of this pass.

## The six investigations that had figures but no binding

48 stored figures belong to six investigations in which nothing was bound. Each was read against
its inventory's leaves and looked at. `review.json` lists all 48 under `zero_coverage_figures`.

| Investigation | Figures | Outcome |
| --- | --- | --- |
| `ra.mri-rectal-cancer` | 15 | Context only; restriction kept |
| `ra.mri-perianal-fistula` | 15 | Context only; restriction kept |
| `ra.ct-peritoneum` | 7 | 2 bound; 5 name no requirement the checker accepts |
| `ra.ct-peritoneal-carcinomatosis` | 7 | 2 bound; 5 name no requirement the checker accepts |
| `ra.ct-mediastinum` | 3 | The notes say the label numbers are not nodal stations |
| `ra.male-breast` | 1 | The caption names an ingrown hair and abscess; the inventory lists neither |

The five unbound peritoneal figures: the pouch-of-Douglas mass (the stored description does not
state the patient's sex, so neither pelvic pouch part is bound), the omental cake (the note does not
say greater or lesser omentum), the mesenteric fat change, the retracted mesentery and the
scalloping. Their disease parts ask for a depiction state that these records do not claim.

### A decision for the project owner

The 30 anorectal figure records mark every panel "source only case or illustration". That
disagrees with their figure-level state, so the fidelity checker refuses every binding of them. The
repair pass of 2026-11-18 met this on one of them and kept the restriction on purpose
(`docs/source-context-code-repairs-20261118`, "Context-only panels"). This pass keeps it on all 30.

Their captions name many requirements in their own words: the mesorectal fascia, the anterior
peritoneal reflection, the superior rectal vessels, the sphincters, the fistula tracts and openings,
the pelvic node stations. By this pass's reading of those captions, lifting the restriction would
allow about 100 leaf bindings in the two investigations. That is the owner's decision, not this
pass's.

The owner decided the same day to lift the restriction and bind the figures. That pass is
`docs/anorectal-figure-bindings-20261204`.

## Inverse and tests

`inverse.json` holds the 988 literal edits of the ledger. `before_leaf_requirement_bindings`
restores the earlier bytes exactly, and `before_liver_biliary_mesh_bindings` undoes this pass first,
so every earlier receipt still reads the ledger as its pass left it.

`tests/test_leaf_requirement_bindings.py` checks that:

- every refined leaf is the own-body part or a listed part of a structure the asset was bound to;
- the review lists exactly the refinements its rules give, and every parent-level binding is either
  refined or listed with a reason;
- the checker accepts every new leaf and all coverage is partial;
- the peritoneal rows quote the stored notes;
- all 48 figures are accounted for, and the 30 context-only records are unchanged and still refused;
- the pass changes only `structure_ids` and `requirement_coverage`, and only by adding;
- 753 more leaf obligations have a candidate.

Earlier tests that this pass touches:

- `only_caption_bindings` (`tools/anatomy_sources/bind_stored_caption_assets.py`), the helper with which
  57 source tests check that an asset carries exactly its reviewed bindings, now also counts this
  pass's rows.
- `tests/test_liver_biliary_mesh_bindings.py` and `tests/test_radiology_assistant_sided_figures.py`
  read the ledger as their pass left it.
- `tests/test_peritoneal_published_figures.py` pinned the peritoneal figures as unbound. It now
  checks that state before this pass, and that today's bindings are partial and unapproved.
- Three tests pinned "no obligation has a candidate" for one investigation each
  (`test_myelopathy_source_integration.py`, `test_traumatic_haemorrhage_integration.py`,
  `test_graz_aortic_lumen_links.py`). They now check that nothing is verified and that every
  candidate is partial.

## Limits

- Nothing here is a clinical approval. Every binding is partial and awaits review.
- An own-body binding rests on the earlier pass's reading of the caption or label. This pass did not
  look at those figures again.
- One figure shows part of a structure. It does not show its boundaries, its neighbours or its full
  extent, and it is bound to none of those parts.
