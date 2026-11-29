# CT liver reporting requirements

The three inventories cover the focal-lesion, HCC surveillance and calculated LI-RADS v2018 CT reports. Each inventory follows the 31 structured sections, their selectable findings, dependencies and source hashes. The quick report adds anatomical regions and observations, including pancreatic ducts, renal collecting systems, adrenals, pleural spaces and lung bases. Its acquisition wording, individual options, impression and any recommendation are traced separately.

The three menus have different scopes. Classification eligibility and treatment status are recorded where the source form asks for them. Phase-dependent characterisation requires the appropriate patient acquisitions. Interval change and threshold growth require comparable prior observations. The ACR CT/MRI v2018 Core and Liver Anatomy chapter are linked in each inventory for review.

Each anatomical target carries three learning requirements. The source links cover 18 clinical-image targets, 18 schematic targets and 19 model targets per exam, all partially. The nine original MedSeg CT labels distinguish IVa and IVb. Seven other segments also have an individually labelled MRI comparison. The external common bile duct has a separate atlas model. Context links show the whole MRI segment IV, venous systems and duct tributaries where their boundaries differ from the named target.

Run `python tools/anatomy_sources/build_ct_liver_inventories.py` to compare these files with their sources. Use `--write` after reviewing a changed report definition. `python tools/audit_structure_coverage.py --json` reports these examinations within the full investigation index. Independent clinical review and completion of the missing representations remain open.
