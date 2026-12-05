# Acute aortic dissection classification

This check applies to the structured CT acute aortic syndrome report. Stanford A involves the ascending aorta, irrespective of the origin of the tear. Stanford B spares the ascending aorta. The additional non-A/non-B category describes a dissection whose proximal flap begins in the arch. [2022 ACC/AHA aortic disease guideline, §2.4.1.2 and Figure 7](https://doi.org/10.1016/j.jacc.2022.08.004)

| Selected classification | Conflicting explicit observation |
| --- | --- |
| No dissection | A flap in a named aortic segment, dissection extending into a named branch, or dissection extending into the coronary ostia |
| Stanford B or non-A/non-B arch dissection | A flap in the ascending aorta |
| Stanford A | The selected ascending-aorta normal, which explicitly excludes ascending dissection |

The reader keeps both selections, identifies the conflicting row, and withholds the draft, copy and print until a clinician resolves the conflict. Classification is optional. An indeterminate extent, an unassessed ascending segment and isolated intramural haematoma or penetrating ulcer remain reportable. A root, arch or branch observation alone does not assign a Stanford type.

## API versioning

The Primer reader composes the draft locally. Its calculator requests use the reporting gateway. API clients can separately submit a structured report to `/api/radiology/reporting/reports/structured`. The gateway rejects a conflicting current aortic request with HTTP 422 and the code `conflicting_dissection_classification`. It forwards valid requests, other studies and requests naming earlier descriptor versions to the reporting service with their existing state and calculation fields.

The new aortic guide version is `6f0123132935d33edd26882daff54ff647edfc68856bf4d9485502829aad0bdd`. An independently deployed reporting service must receive the matching compiled catalogue and renderer to render valid submissions for that version and enforce the rule for its own direct clients. The companion service at commit `7053856d49a504a68324d26b8d1cfdd0377a1186` accepts the prior aortic guide version `652d9732e44f5cea9c8859ccbceaa9f2d4e6a46cbb8ec2bc3b5d6087c13ca5c9` and returns HTTP 409 for the new version. The archived Primer catalogue retains its prior selections and wording. [Reporting service](https://github.com/peterdoubell/radiology-reporting-api)
