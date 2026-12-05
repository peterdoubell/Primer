# First figures for eight checklist-row modules (2026-12-05)

Status: source-reviewed, **not clinically approved**. No radiologist has reviewed these bindings.

## The decision

On 2026-12-05 the project owner asked for iteration of all radiology modules to continue.

Thirty-one investigations had nothing bound at all: no figure, no drawing and no model. Twenty-one
of them have an inventory with one requirement per row of the reporting checklist, and no part
lists. For nine of those the fidelity checker knows the modality. One of the nine, CT contrast
protocols, lists protocol and safety items and not anatomy. This pass reads the source articles of
the other eight, stores the figures that show a checklist row, and binds them.

The figures come from the Radiology Assistant, as in the passes of 2026-11-16 and 2026-11-17
(`docs/radiology-assistant-figure-bindings-20261116`). The owner directed then that these figures be
stored and bound, for personal use.

## What was bound

220 partial bindings on 126 stored figures. 77 of the 162 requirements of the eight investigations
now have a candidate. None had one before.

| Investigation | Requirements | With a candidate | Figures | Bindings |
| --- | --- | --- | --- | --- |
| `ra.ultrasound-ddh` | 10 | 8 | 8 | 28 |
| `ra.ultrasound-neonatal-spine` | 8 | 3 | 3 | 5 |
| `ra.ovarian-cysts` | 11 | 4 | 11 | 18 |
| `ra.paediatric-ultrasound-values` | 21 | 13 | 11 | 15 |
| `ra.mri-lumbar-disc` | 51 | 13 | 10 | 16 |
| `ra.cervical-spine-injury` | 26 | 14 | 25 | 41 |
| `ra.neonatal-chest-xray` | 18 | 10 | 41 | 75 |
| `ra.mri-cns-enhancement` | 17 | 12 | 17 | 22 |
| Total | 162 | 77 | 126 | 220 |

By modality the stored figures are 47 MRI, 41 radiographs, 27 ultrasound, 9 CT and 2 drawings. 102
are teaching cases that show disease at the named site, and 24 show normal anatomy or a measurement.
The record of each says which.

### What the live audit shows

| Representation | Leaf obligations with a candidate, before | After | Known obligations |
| --- | --- | --- | --- |
| Clinical image | 852 | 928 | 51,566 |
| Schematic | 121 | 123 | 51,566 |
| 3D model | 501 | 501 | 51,566 |

Verified stays at 0. The older literal counter goes from 2,205 to 2,282 of 57,985, and
investigations without any binding go from 31 to 23.

## How a figure was accepted

1. Every illustrated block of the investigation's source articles was read against its checklist
   rows: 504 blocks in eleven articles.
2. A figure was a candidate when a sentence of its own block names a row, or when its section
   heading is the row's name. 185 figures were candidates.
3. Each candidate was looked at with that sentence. It was accepted only where it shows or marks
   what the sentence names.
4. The fidelity checker must find no conflict. A clinical image must be in a modality the row
   allows.

59 candidates were rejected. `review.json` lists each with its reason.

| Reason | Figures |
| --- | --- |
| Modality the row does not allow (radiographs for the cervical spine, CT or MRI elsewhere) | 19 |
| Two modalities in one composite | 14 |
| The text names no row, or not the level or site that a row needs | 12 |
| Table, photograph, cartoon, drawing, or a subject that is not a row | 9 |
| The figure does not show what the sentence names | 5 |

### The quoted sentence

Each binding stores one sentence of the figure's block, word for word, and quotes it in its
coverage basis.

- **Own word (94 bindings).** The sentence uses the row's own word. Where the row names a
  vertebral level, the sentence must name the same level; "L4-5", "L4L5" and "L4–L5" count as one.
- **Other words (121 bindings).** The sentence uses other words. Each pairing is listed once in
  `review.json` under `kind_of_pairs`, with a reason: 32 groups. Removing a group makes the tool
  refuse its rows.
- **Heading (5 bindings).** The section heading is the row's name, and the sentence, if there is
  one, describes the figure.

The larger groups of other words:

| The article says | The row names | Why |
| --- | --- | --- |
| umbilical vein line, umbilical venous line | umbilical venous catheter | the article's name for the same catheter |
| umbilical artery line, umbilical arterial line | umbilical arterial catheter | the article's name for the same catheter |
| gastric tube, nasogastric tube, NG tube | enteric tube | a gastric tube is an enteric tube |
| pneumothorax, pneumomediastinum, PIE | extra-alveolar air | each is air outside the alveoli |
| pneumothorax, pleural fluid | pleura | both lie in the pleural space |
| heart, thymus, cardiac silhouette | cardiothymic silhouette | on a neonatal radiograph the two form that silhouette |
| hyperinflation | lung inflation | a state of inflation |
| spinal cord, cord | cervical cord | the cord in a cervical spine study |
| disc herniation, disruption or rupture after trauma | traumatic disc injury | each is an injury of the disc |
| odontoid | C2 | the odontoid process is part of C2 |
| L5 nerve, S1 nerve, L3 nerve | L5 root, S1 root, L3 root | the article calls a nerve root a nerve |
| ovarian lesion, mass in the ovary | adnexal lesion | the ovary is part of the adnexa |
| lining or wall of the lateral ventricle, subependymal | ependyma | the ependyma lines the ventricle |

### Sides

142 bindings are to rows without a side.

- **Stated side (17).** The sentence states the side, and the figure is bound to that side only.
- **Both sides stated (6).** The sentence says both sides are shown: "the right and left ovary",
  "pleural fluid on both sides", "bilateral pneumothorax".
- **No side stated (54).** The figure is bound to each side, and only for one of 13 listed
  mirror-image pairs: four rows of the infant hip, the ovaries (in two modules), the kidneys, the
  testes, three lumbar recess and foramen pairs, the cerebral cortex and the ependyma. Each such
  basis says that the side is an assumption.
- **Side fixed by anatomy (1).** The liver length is measured in the midclavicular line, which
  crosses the right lobe. The row is "Right liver lobe length". The liver is not one of a pair, so
  this is not a mirror-image assumption, and the basis says so.

Every record keeps `laterality: not_reported`, as in the sided pass of 2026-11-17. The checker
therefore treats each sided binding as partial at most.

## What has no figure yet

85 rows of the eight investigations stay unbound.

| Investigation | Unbound rows | Why |
| --- | --- | --- |
| `ra.ultrasound-ddh` | Dynamic stability, each side | The article shows no stress view. The bound rows include "Standard plane / measurements", which the inventory classes as a reporting item and not as anatomy. |
| `ra.ultrasound-neonatal-spine` | Cauda equina motion; thecal sac; posterior elements; cutaneous tract; paraspinal soft tissues | A still image cannot show motion. The other rows are named only on MRI figures or in labels that the text does not repeat. |
| `ra.ovarian-cysts` | Uterine position; myometrium; endometrium; cervix; both tubes; extraluminal gas | The articles are about the ovary. The tube appears only on CT. |
| `ra.paediatric-ultrasound-values` | Renal pelvic diameter, each side; gallbladder wall; both pyloric rows; reference context; age; height | Tables only, or no section. Three rows are not anatomy. |
| `ra.mri-lumbar-disc` | 38 rows, among them every vertebral body, the L1–L2 and L2–L3 rows, and most facet joints | The article names few levels. Where a sentence names a root but not the recess or the foramen, the figure was not bound. |
| `ra.cervical-spine-injury` | C3, C6, C7; five ligaments; tectorial membrane; canal compromise; neurological status | Named only on radiographs, in drawings of mechanisms, or not at all. |
| `ra.neonatal-chest-xray` | The six lung zones; included abdomen; pattern synthesis | The article describes lobes. A lobe is not a radiographic zone, so no zone was bound. |
| `ra.mri-cns-enhancement` | Right convexity dura; falx; skull base dura; the cerebral sulci, each side | The dural figures do not say which part of the dura, or mix CT with MRI. |

## A decision for the project owner

Twelve more checklist-row investigations have nothing bound and could be treated the same way:
child abuse imaging, craniosynostosis, necrotising enterocolitis, the neonatal acute abdomen, the
three paediatric abdominal mass modules, the paediatric hip, the paediatric mediastinum, paediatric
neck masses, RECIST and thoracolumbar injury. Their rows give the modality as "as acquired". The
fidelity checker treats that as unknown and reports an issue for every clinical image, so this pass
bound none of them. `ra.dynamic-rectal-examination` is blocked in the same way by "Fluoroscopy",
which the checker does not list.

Two ways forward, both the owner's to choose:

1. Name the modalities row by row. Each module's source article shows which are used: radiography
   and ultrasound for necrotising enterocolitis, for example. This changes 13 requirement
   inventories and their fingerprints.
2. Let the checker accept "as acquired" for a clinical image of any modality. This is one change to
   the checker, and it is weaker: a CT figure could then be bound to a row that a report describes
   on radiographs.

This pass recommends the first.

## Licence

The publisher's disclaimer permits reproduction "for educational purposes with due credit being given
to the original author and the Radiology Assistant"
(`docs/radiology-assistant-figure-bindings-20261116/publisher-reuse-terms.txt`). This is not a
commercial licence. Every asset records `commercial_use: false`, keeps the checker's
`commercial_rights_unverified` issue, and cannot be rated clinical or commercial grade. Each asset
credits the article's authors, the article title, the Radiology Assistant and the article address.
All ten articles whose figures are stored name their authors.

## Where the figures are stored

The 126 files are in `figures/` beside this README, 7.8 MB in all. The app shows none of them: it
does not read the ledger.

The earlier passes stored their 116 figures under `web/reference-media/radiology-assistant/`. That
folder is deployed with the app. The hosted function is within about 0.5 MB of its 225 MB limit, and
with these 126 files under `web/` its build failed. Nothing under `docs/` is deployed, so the files
are kept here, with the rest of this pass's review evidence.

## Inverse and tests

`inverse.json` records the span of bytes added to `data/radiology/radiology-asset-evidence.json`.
`before_radiology_assistant_checklist_figures` removes it exactly. The anorectal link of 2026-12-04
undoes this pass first, so every earlier receipt still reads the ledger as its pass left it.

`tests/test_radiology_assistant_checklist_figures.py` checks that:

- every record equals what the tool builds from `review.json`, its file matches its hash, its
  licence is educational only, and its review is pending;
- every binding is partial, quotes its sentence, and passes the checker;
- every modality is one the row allows, the two drawings are the only schematics, and no rejected
  figure is stored;
- the stored files are exactly the records' files, and they are under `docs/`, outside the deployed
  bundle;
- stated sides are in the sentence, unstated sides are bound in listed pairs only, and removing a
  pair makes the tool refuse;
- every pairing of other words is used, has a reason, and is required;
- the eight investigations had no candidate before and have 76 image and 2 schematic candidates now;
- the inverse is exact, and the older links still reach their own states.

Rebuild from the earlier ledger with
`python tools/anatomy_sources/package_radiology_assistant_checklist_figures.py`.

## Limits

- Nothing here is a clinical approval. Every binding is partial and awaits review.
- The figures were looked at at reduced size, to check each against its sentence. That is not a
  radiologist's reading.
- Most figures are teaching cases. They show disease at the named site, not normal anatomy.
- A binding on an unstated side is an assumption, and the basis says so.
- Some figures are the first frame of a scrollable series. Only that frame is stored.
- A row with many figures is not better covered than a row with one: the audit counts a row once.
