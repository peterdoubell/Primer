# Lung-RADS v2026 review — adoption pending

Source of truth: [ACR assessment table and companion notes, November 2026](https://edge.sitecorecloud.io/americancoldf5f-acrorgf92a-productioncb02-3650/media/ACR/Files/RADS/Lung-RADS/Lung-RADS-2026-Assessment-Categories.pdf). Review prepared 1 December 2026. No patient data is used.

## Production hold

Production stays on v2022. The original packed descriptor catalogue, its history archives, and the original chest templates remain unchanged in value. The new content is a separately compiled overlay. It requires `PRIMER_LUNG_RADS_REVIEW=2026`; `VERCEL_ENV=production` vetoes that setting. This PR is a draft. No production deployment, live RadProof template sync, or adoption setting is included.

Review page: `/app/lung-rads-review.html`. The usual screening examination also receives the overlay on the enabled preview. The diagnostic incidental-nodule examination is unchanged. Generic `low-dose CT chest` and `LDCT chest` are removed from screening's exported title aliases. Explicit screening names remain; the review route resolver also accepts a separately supplied screening intent and vetoes screening when intent is diagnostic. The actual Prism consumer must use these reviewed aliases / preserve the intent veto; a preview resolver test does not certify that external consumer's matching behavior.

## What changes

The review exam title, selectable category, fast dictation, normal preset and RadProof export all identify v2026. Category 0 is available. Fast dictation and an empty builder contain no selected category. A normal preset is an explicit user action and states category 1. Management controls are scoped to the selected category, so 4A cannot offer the 4B PET/CT option. Categories, S, and management remain clinician-selected; no finding automatically assigns a category or management plan.

The builder rounds each supplied nodule/component axis to whole mm, then rounds their mean to whole mm. It retains the originally entered values in saved state. Prior axes and solid-component axes use the same rule. Hand-edited dictation text is preserved verbatim; its measurement prompts require the rounded axes and mean. Free dictation is not parsed or automatically recategorized.

The read-only ACR reference covers revised infection criteria, the two separate Category 0 contexts, growth versus threshold crossing and serial slow growth, all main nodule types, airway persistence/growth, juxtapleural morphology, cyst morphology and stepped management. 4A has 3-month LDCT and/or referral; its reference has no PET/CT option. The 4B diagnostic pathway retains conditional PET/CT, biopsy/referral, patient factors and multidisciplinary review. These are reference aids; the clinician must check the complete source table.

Historical builder reopening resolves the saved screening schema before editing. The previous schema and its served acquisition wording are frozen in the overlay. Unknown saved screening versions fail closed rather than being interpreted with current descriptors. Saved/exported text is never migrated. Existing schema archives are untouched. The original diagnostic reports and descriptors are unchanged.

## Verification

Python 3.11 result: **467 passed, 2 deselected**, 6.76 s. A separate preservation suite adds 33 passing checks (500 Python checks across both runs). Existing reporting JavaScript unit suites add 48 passing checks. The only Python warning is the installed FastAPI/Starlette test client deprecation notice. Focused Lung-RADS cases are included in that count. `git diff --check` and JavaScript syntax checks pass.

Run focused synthetic cases:

```sh
python3 -m pytest tests/test_lung_rads_2026.py -q
```

Broader reporting regressions:

```sh
python3 -m pytest tests/test_fast_report_templates.py tests/test_report_style.py tests/test_descriptor_reporting.py tests/test_lung_rads_2026.py -q -k 'not every_served_examination and not module_responses'
```

The two excluded tests require the full teaching illustration tree omitted from the isolated sparse checkout. Earlier attempts failed in curriculum initialization because those images were absent; these were environment errors, not passing tests. All other failures found during verification were fixed. Tests preserve prior byte-level provenance via a pinned exact inverse; the previous evidence files are not rewritten.

Synthetic coverage includes axes 6.49/4.50 → 6/5 → mean 6, 7.49/6.49 → mean 7, 7.50/6.50 → mean 8, solid baseline means 5/6/7/8/14/15, and the 30 mm rounding boundary. Serial cases distinguish a 1 mm increase, a 2 mm increase, a 7→8 mm threshold crossing, and slow growth below/at 8 mm. Cases use radiologist-supplied expected categories; this is a reporting workflow, not an automated classification engine. Other cases cover awaiting priors versus infection, 4A/4B guidance, blank fast dictation, explicit normal, exact clipboard text/HTML, the production veto, unchanged diagnostic/historical forms, and explicit screening versus diagnostic low-dose routing.

Browser review exercised category 4A → save → clear → reopen, historical v2022 4A reopening, fast dictation with blank category, saved exported text, and a diagnostic low-dose control. Copy reported success, but the available browser's virtual clipboard did not expose the app-written payload for native paste. The software clipboard-format test checks exact plain-text and HTML payloads; native paste into Prism is still outstanding.

## Clinical and integration sign-off required

- Confirm practice adoption and effective date. Release requires a separate production implementation/adoption decision; the hard production veto is deliberate.
- Confirm measurement tie handling: ACR specifies nearest whole mm but does not state a tie convention; this implementation uses halves upward. Review serial measurement examples and free-dictation prompts.
- Review the full clinical reference against ACR, especially the narrowed infectious 0 pathway, slow-growth discretion, airway exceptions and cyst/stepped-management pathways. Confirm local referral/MDT arrangements, 4B PET-negative handling and patient-choice workflow.
- In an authorized non-production RadProof/Prism environment, import only the review screening export and confirm actual order matching (including diagnostic intent overriding a screening-looking title), edit → save → reopen → native copy/paste, and a saved historical v2022 report. The workstation was initially locked. After the user unlocked it, the existing RadProof practice site was located in Safari, but Peter’s session requires the M3GAN PIN and no Prism test window is running. An authenticated non-production test session is still required; the live practice library was not modified. This acceptance step is not claimed complete.
- Do not sync these review exports over the production practice library. External reporting-service deployment and a durable historical-schema distribution plan must be reviewed as part of eventual adoption; this preview uses a pinned local screening renderer and leaves all other report rendering on the existing service.

## Reproduction

```sh
python3 tools/authoring/lung_rads_2026.py
python3 tools/authoring/radproof_export.py --dictation --lung-rads-review
python3 tools/authoring/radproof_export.py --lung-rads-review
```

The authoring script rebuilds only the v2026 overlay. `tools/authoring/report_additions_20261026.py` remains the v2022 baseline. The complete review exports are not auto-uploaded anywhere; screening-only examples accompany this review.
