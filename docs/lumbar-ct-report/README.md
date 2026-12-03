# Lumbar CT reporting evidence

The structured examination reports CT-visible bone and soft tissue. The lowest mobile disc designation controls which named vertebrae and disc spaces can appear. If the designation is indeterminate, the reader can describe a vertebral fracture or disc finding by its position relative to the lowest mobile disc. The report records the numbering basis separately. [Whole-spine MRI study](https://doi.org/10.1007/s13244-016-0468-7)

A normal foraminal entry describes the osseous foramen. The thecal sac has separate choices for visible effacement and limited root detail. A routine CT does not establish normal intrathecal root distribution. [CT and MRI comparison](https://pmc.ncbi.nlm.nih.gov/articles/PMC7963836/)

The lumbar report links to source CT, selected section masks and surfaces for the five labelled lumbar vertebrae, sacrum, two intrinsic back muscle groups and two iliopsoas muscles in s0028. The vertebral masks include both the body and posterior elements. Both intrinsic back muscle masks reach the superior boundary. The L6 class is empty. The adjacent pars and pedicle teaching cases supply author-annotated diagnostic images from other patients. [Native CT acquisition and reproduction](../ct-torso-s0028/README.md) · [Published fracture cases](../lumbar-pars-ct/README.md)

The source comparison records all 35,223,994 stored CT samples, the ten nonempty masks, source-plane checksums, surface edge crossings and grid-boundary contact. A separate browser check matched the original NIfTI-derived raw and mask pixels in axial, coronal and sagittal views for each of the ten structures. These checks establish correspondence with the research data. Independent clinical approval is outstanding. [Source comparison](s0028-source-comparison.json)

## Reporting inventory

The inventory joins the 80 authored rows to their compiled anatomy IDs, including eight possible named disc spaces and both repeatable relative-location rows. It traces 271 structured statements, 28 rapid-report entries and 12 dictation entries to their source text. The dictation free-text marker remains a placeholder. [Typed reporting inventory](../lumbar-ct-reporting-requirements/ct.spine-lumbar.json)

The 165 anatomical targets each carry image, schematic and model requirements. Thirteen targets have partial CT image links. Ten have partial label maps and surfaces. The published L5 pars and pedicle panels retain their side, plane and time point. The s0028 atlas depicts different anatomy in a different patient. Its vertebral masks combine body and posterior elements, and both intrinsic back muscle groups reach the superior grid boundary. Clinical approval remains outstanding.

Run `python tools/anatomy_sources/build_lumbar_ct_inventory.py` to check the recorded inventory against the current report and its source comparisons. The global reporting count is available through `python tools/audit_structure_coverage.py --json`.
