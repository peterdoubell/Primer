# Anorectal figures: restriction lifted, figures bound (2026-12-04)

## The decision

Thirty stored figures of two open-access reviews belong to `ra.mri-rectal-cancer` and
`ra.mri-perianal-fistula`: PMC9849549 (MRI anatomy of the rectum) and PMC13512459 (perianal fistula
imaging maps). Their records marked every panel "source only case or illustration". That disagreed
with the figure-level state, so the fidelity checker refused every binding of them.

Two earlier passes met the restriction and kept it: the repair pass of 2026-11-18
(`docs/source-context-code-repairs-20261118`, on one of the records) and the leaf pass of 2026-12-04
(`docs/leaf-requirement-bindings-20261204`, on all 30). The leaf pass put the decision to the project
owner. On 2026-12-04 the owner decided: "lift the restriction and bind them".

## What changed in the records

Each selected panel now carries the record's own figure-level state,
`source_anorectal_anatomy_pathology_or_postoperative_example`, in place of the context-only mark.
Nothing else in the context changes.

- 30 records are lifted, 15 in each investigation.
- 16 panels are not selected and keep the mark: the drawings, the histology panel, the specimen
  photograph and the derived plot. They are still never credited.
- The app's catalog (`data/radiology/radiology-open-images.json`) is not changed. The app does not
  read panel states.

The new state names no finding and no anatomy. It only stops the record from saying that its
selected panels are context. What each figure is bound to rests on its caption, row by row.

## What was bound

108 partial leaf bindings on 28 of the 30 figures: 46 in `ra.mri-rectal-cancer` and 62 in
`ra.mri-perianal-fistula`. 70 are bindings to anatomy and 38 to findings. Both investigations had no
binding before. No asset is anatomically approved, and no radiologist has reviewed these bindings.

Every structure of these two inventories lists the same six parts. Each figure is bound to the part
that stands for the structure or finding itself, "complete actual source extent", which one figure
shows in part. That is the own-body rule of the leaf pass. No other part is bound.

### ra.mri-rectal-cancer

| Figure | Bindings | Bound to |
| --- | --- | --- |
| PMC9849549 Fig. 1 | 3 | primary tumour; MRF, peritoneal or adjacent extension; mesorectal fat and fascia |
| PMC9849549 Fig. 2 | 1 | primary tumour |
| PMC9849549 Fig. 3 | 2 | sigmoid take-off; anorectal junction |
| PMC9849549 Fig. 4 | 2 | anorectal junction; anal verge |
| PMC9849549 Fig. 5 | 5 | primary tumour; right internal anal sphincter (panel b); left internal anal sphincter, left external anal sphincter and left puborectalis (panel c) |
| PMC9849549 Fig. 6 | 1 | mesorectal fat and fascia |
| PMC9849549 Fig. 7 | 1 | anterior peritoneal reflection |
| PMC9849549 Fig. 8 | 2 | MRF, peritoneal or adjacent extension; anterior peritoneal reflection |
| PMC9849549 Fig. 9 | 8 | primary tumour; left external anal sphincter; obturator compartment (each side, side not stated); vagina (each side, side not stated); left sacral nerve interface; MRF, peritoneal or adjacent extension |
| PMC9849549 Fig. 10 | 3 | superior rectal artery; superior rectal vein; presacral venous plexus |
| PMC9849549 Fig. 11 | 2 | primary tumour; extramural venous invasion |
| PMC9849549 Fig. 12 | 8 | mesorectal, obturator, internal iliac and external iliac nodes (each side, side not stated) |
| PMC9849549 Fig. 13 | 4 | primary tumour; treated tumour bed and fibrosis; urinary bladder; MRF, peritoneal or adjacent extension |
| PMC9849549 Fig. 14 | 2 | resection, anastomosis or flap; treated tumour bed and fibrosis |
| PMC9849549 Fig. 15 | 2 | resection, anastomosis or flap; treated tumour bed and fibrosis |

### ra.mri-perianal-fistula

| Figure | Bindings | Bound to |
| --- | --- | --- |
| PMC9849549 Fig. 4 | 2 | anorectal junction; anal verge |
| PMC9849549 Fig. 5 | 4 | right internal anal sphincter (panel b); left internal anal sphincter, left external anal sphincter and left puborectalis (panel c) |
| PMC9849549 Fig. 6 | 1 | mesorectal fat and fascia |
| PMC13512459 Fig. 1 (drawing) | 10 | anal verge; dentate line; anorectal junction; internal anal sphincter, external anal sphincter and puborectalis (each side, side not stated); primary tract |
| PMC13512459 Fig. 2 | 11 | ischioanal fossa (both sides stated); internal anal sphincter, external anal sphincter and puborectalis (each side, side not stated); inner circular muscularis propria; intersphincteric plane; urinary bladder |
| PMC13512459 Fig. 3 | 7 | internal anal sphincter, external anal sphincter and ischioanal fossa (each side, side not stated); intersphincteric plane |
| PMC13512459 Fig. 22 | 4 | internal opening; primary tract; external opening; urinary bladder |
| PMC13512459 Fig. 23 | 3 | internal opening; primary tract; external opening |
| PMC13512459 Fig. 24 | 5 | internal opening; primary tract; external opening; secondary branch; urinary bladder |
| PMC13512459 Fig. 25 | 4 | internal opening; primary tract; external opening; urinary bladder |
| PMC13512459 Fig. 26 | 4 | horseshoe extension; primary tract; skin change; urinary bladder |
| PMC13512459 Fig. 27 | 1 | sinus |
| PMC13512459 Fig. 28 | 6 | internal opening; primary tract; secondary branch; puborectalis (each side, side not stated); supralevator extension |

### What the live audit shows

| Representation | Leaf obligations with a candidate, before | After | Known obligations |
| --- | --- | --- | --- |
| Clinical image | 799 | 852 | 51,566 |
| Schematic | 111 | 121 | 51,566 |
| 3D model | 501 | 501 | 51,566 |

Verified stays at 0. The rectal cancer investigation has a candidate for 31 of its 474 image
obligations, and the perianal fistula investigation for 22 of its 492 image obligations and 10 of its
schematic obligations. The older literal counter goes from 2,151 to 2,205 of 57,985, and
investigations without any binding go from 33 to 31.

## How a pair was accepted

The rules are those of the unlocked-figures pass (`docs/unlocked-figure-bindings-20261118`), applied at
leaf level.

1. A sentence of the figure's published caption names the structure or finding. The passage is
   stored verbatim in `review.json`, occurs once in the caption, and is quoted in the coverage basis.
2. The sentence is about a selected panel.
3. The fidelity checker finds no modality, state or side conflict.
4. The figure was looked at with its caption and is consistent with it.

97 bindings use the requirement's own word. The other 11 rest on seven pairs in which the caption's
word differs from the requirement's. Removing a pair from `review.json` makes the tool refuse its
bindings.

| Caption says | Requirement names | Why |
| --- | --- | --- |
| MRF | mesorectal fascia | the abbreviation, which the same article spells out |
| EMVI | extramural venous invasion | the abbreviation |
| ischiorectal fossae | ischioanal fossa | the older name of the same fossa |
| invasion of compartment outside the mesorectum | adjacent extension | tumour in such a compartment has extended into an adjacent structure |
| invading the dorsal bladder wall | adjacent extension | tumour in the bladder wall has extended into an adjacent organ |
| fistula | primary tract | the main channel of a perianal fistula is its primary tract |
| extends superiorly through the levator ani muscle | supralevator extension | a tract that passes up through the levator extends above it |

### Sides

64 bindings are to requirements without a side. 12 follow a side that the caption states. 32 are
16 left and right pairs for which the caption states no side.

- A stated side binds that side. Fig. 5 of PMC9849549 says that the tumour of panel c invades the
  internal sphincter on both sides and the external sphincter and puborectalis on the left. The right
  external sphincter and the right puborectalis are not bound from it.
- An unstated side binds each side only where the two sides are mirror images: the anal sphincters,
  the puborectalis, the ischioanal fossae, the obturator compartments, the vaginal walls and the
  pelvic node stations. Each such basis says that the side is an assumption.

### Labels

Five figures mark the bladder with "UB", which the legend spells out ("UB: Urinary bladder."). The
bladder is bound only on the selected panels that carry those letters.

## What was not bound

Two figures name no requirement of their inventory:

- PMC9849549 Fig. 2, as stored for the fistula module, shows the layered rectal wall and a polypoid
  tumour. The fistula inventory has no tumour requirement, and the caption names no wall layer on an
  MRI panel.
- PMC13512459 Fig. 21 shows the clock-face convention around the anal canal.

Candidates that were read and left out (`review.json`, `not_bound_candidates`):

| Candidate | Why it is not bound |
| --- | --- |
| Levator ani | The inventories name its pubococcygeal and iliococcygeal components; the captions name the levator or the pelvic floor as a whole. |
| Muscularis propria | The inventories name the inner circular and outer longitudinal layers; three captions name the muscularis as a whole. PMC13512459 Fig. 2 names the inner circular layer and is bound. |
| Rectal mucosa and submucosa | Named only in legends printed on the panels of Fig. 2, not in its caption. |
| Landmarks named in passing | Seminal vesicles, pouch of Douglas, fascia of Waldeyer, sacrum and pubic bone give the level of something else and are not marked. The anal verge in the fistula captions is the origin of a distance. |
| Dentate line and anal margin on MRI | They are on the drawing of Fig. 4, which is not a selected panel. |
| Anal canal, rectum, sigmoid | The inventories have no requirement for these organs as a whole. |
| Tumour in the fistula module | No tumour requirement there. Fig. 5 is bound in that module for its sphincters only. |
| Branching, abscess, collection | The captions say that none is identified. |
| Sequence frames, movement, clinical correspondence | Acquisition descriptors and catch-all requirements are not bound. |

## Inverse and tests

`inverse.json` holds 86 literal edits of the ledger: the panel states of the 30 records, and the two
binding fields of the 28 bound ones. `before_anorectal_figure_bindings` restores the earlier bytes
exactly. The leaf pass's link undoes this pass first, so every earlier receipt still reads the ledger
as its pass left it.

`tests/test_anorectal_figure_bindings.py` checks that:

- the restriction is lifted for the selected panels only, and no other context value changes;
- every quote is one passage of the published caption about a selected panel, and the checker, which
  refused each binding before, accepts it now;
- stated sides, unstated pairs and the mirror-image regions are as described above;
- each of the seven pairs is used, has a reason, and is required;
- the bladder is bound only on panels that carry the label;
- the two unbound figures and the nine candidates have reasons;
- the pass changes only panel states and binding fields, and its inverse is exact.

Earlier tests that this pass touches:

- `tests/test_rectal_fistula_published_sources.py` pinned the 30 records as unbound. It now checks
  that state before this pass, and that today's bindings are partial and unapproved.
- `only_caption_bindings`, the helper with which the source tests check that an asset carries exactly
  its reviewed bindings, also counts this pass's rows.

## Limits

- Nothing here is a clinical approval. Every binding is partial and awaits review.
- The figures were looked at at reduced size, to check each against its caption. That is not a
  radiologist's reading.
- A binding on an unstated side is an assumption, and the basis says so.
- The node station figure shows station territories on MRI, not individual nodes.
