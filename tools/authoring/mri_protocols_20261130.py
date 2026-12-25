"""Fuller MRI protocols (Peter, 2026-11-30: "add protocol and findings subheadings to all MRIs (with international
standard protocols detailed)").

Every MRI already printed Protocol and Findings; the protocol was one terse line. Each performed MRI now states its
sequences plane by plane, with the slice thickness, b-values, contrast timing and coverage that the consensus
protocol for the study gives, written as sentences the way Peter's own cervical spine protocol is. That protocol
is his, word for word, and is not touched. The wording is authored here from published consensus recommendations
(named beside each group); it is the routine protocol to edit, not a record of what a given scanner ran.

Usage: python3 tools/authoring/mri_protocols_20261130.py, then python3 tools/authoring/rapid_dictation_20261130.py   (idempotent)
"""
import json
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[2] / 'data' / 'radiology' / 'report-templates'
UNCHANGED = {'neuro.mri-spine-cervical'}  # Peter's own protocol (2026-11-19: "keep protocol unchanged")
# Peter's own MRI brain and lumbar spine protocols as he types them (2026-12-10), and his MRI knee protocol (2026-12-17),
# outside the house wording of the others ("DWI with ADC", "after gadolinium").
OWN = {'neuro.mri-brain-routine', 'mri.brain-contrast', 'ra.mri-lumbar-disc', 'ra.mri-knee'}

BRAIN = 'Sagittal T1. Axial T2, FLAIR and T1, 5 mm. Axial DWI with ADC (b 0 and 1000). Axial SWI. Coronal T2.'
BRAIN_OWN = ('Brain: Axial T2 FLAIR fat-sat, axial DWI and SWI, sagittal T1 FLAIR, axial and coronal T2. Axial T1. '
             'Orbits: Axial and coronal T1 fat-sat. '
             'Internal auditory meatus: 3D axial T2 CUBE (0.6 mm slice thickness).')
BRAIN_OWN_CONTRAST = ('Brain: Axial T2 FLAIR fat-sat, axial DWI and SWI, sagittal T1 FLAIR, axial and coronal T2. Axial T1. Axial and '
                      'coronal T1 postcontrast, 3D axial T1 MP-RAGE. '
                      'Orbits: Axial and coronal T1 fat-sat pre and postcontrast. '
                      'Internal auditory meatus: 3D axial T2 CUBE (0.6 mm slice thickness).')
NECK = ('Axial and coronal T1 and T2 fat-sat, 3 to 4 mm, skull base to thoracic inlet. Axial DWI with ADC (b 0 and 1000). '
        'Axial and coronal T1 fat-sat after gadolinium.')
LIVER = ('Axial and coronal T2 single-shot, axial T2 fat-sat. Axial in and opposed phase T1. Axial DWI with ADC (b 50, 400 and 800). '
         'Dynamic 3D T1 fat-sat before gadolinium and in the late arterial, portal venous (70 s) and delayed (2 to 5 min) phases. '
         # Guideline review 2026-12-06, LI-RADS CT/MRI v2018 Core (ACR), pages 13 and 19: the delayed phase is typically at
         # 2 to 5 minutes; with gadoxetate the required images are a transitional and a hepatobiliary phase instead.
         'With gadoxetate, a transitional phase (2 to 5 min) in place of the delayed phase and a hepatobiliary phase at about 20 minutes.')
RENAL = ('Axial and coronal T2 single-shot. Axial in and opposed phase T1. Axial DWI with ADC (b 50, 400 and 800). Dynamic 3D T1 fat-sat '
         'before gadolinium and in the corticomedullary, nephrographic and excretory phases, with subtraction.')
PAEDIATRIC_ABDOMEN = ('Coronal and axial T2 with and without fat-sat, diaphragm to pelvic floor. Axial T1. Axial DWI with ADC (b 0, 400 and 800). '
                      'Axial and coronal T1 fat-sat before and after gadolinium.')
LIMB = ('Axial T1 and T2 fat-sat, joint above to joint below. Coronal and sagittal STIR along the long axis. Skin marker at the site of symptoms. '
        'T1 fat-sat before and after gadolinium for a mass or infection.')
SPINE_POSTOPERATIVE = ('Sagittal T1, T2 and STIR, 3 to 4 mm. Axial T2 and T1 through the operated and adjacent levels. Metal artefact reduction '
                       'around hardware.')
BREAST = ('Prone, dedicated breast coil. Axial T2 or STIR. Axial DWI with ADC (b 0 and 800). Dynamic axial 3D T1 fat-sat before gadolinium and at '
          'least three times after it, to 6 minutes, with subtraction, MIP and kinetic curves.')
KNEE = ('Sagittal PD fat-sat and sagittal T2, 3 mm. Coronal T1 and coronal PD fat-sat or STIR. Axial PD fat-sat through the patellofemoral joint. '
        'Sagittal 3D PD fat-sat for cartilage.')
SHOULDER = ('Axial PD fat-sat, acromioclavicular joint to axillary recess. Oblique coronal T1, PD fat-sat and T2 parallel to the supraspinatus tendon. '
            'Oblique sagittal T1 and T2 fat-sat to the medial scapular notch.')

PROTOCOLS = {
    # Brain: ACR-ASNR-SPR practice parameter for MRI of the brain; indication protocols as named.
    # Peter's own MRI brain protocol (his typed report, 2026-12-10), brain, orbits and internal auditory meatus each named
    # (the RadProof export puts each name on a line of its own); the unenhanced study leaves out what follows gadolinium.
    'neuro.mri-brain-routine': BRAIN_OWN,
    'mri.brain-contrast': BRAIN_OWN_CONTRAST,
    'mri.brain-stroke': ('Axial DWI with ADC (b 0 and 1000), FLAIR, T2 and SWI. 3D time-of-flight MR angiogram of the circle of Willis. '
                         'Contrast-enhanced MR angiogram of the neck vessels and perfusion where they change treatment.'),
    'mri.brain-haemorrhage': ('Sagittal T1. Axial T1, T2, FLAIR, DWI with ADC (b 0 and 1000) and SWI. 3D time-of-flight MR angiogram of the '
                              'circle of Willis. T1 after gadolinium and MR venogram where a cause is sought.'),
    'mri.venogram': ('Sagittal T1. Axial T2, FLAIR, DWI with ADC (b 0 and 1000) and SWI. Contrast-enhanced 3D MR venogram after gadolinium, '
                     'vertex to C2, with MIP. Phase-contrast venogram where gadolinium is withheld.'),
    # Consensus brain tumour imaging protocol (BTIP).
    'ra.mri-brain-tumours': ('3D T1 before gadolinium, 1 mm isotropic. Axial FLAIR. Axial DWI with ADC (b 0, 500 and 1000). Axial T2 after '
                             'injection. 3D T1 after gadolinium, 1 mm isotropic. SWI. Dynamic susceptibility contrast perfusion.'),
    'ra.mri-cns-enhancement': ('3D T1 before gadolinium, 1 mm isotropic. Axial T2 and FLAIR. Axial DWI with ADC (b 0 and 1000). SWI. 3D T1 '
                               'and axial FLAIR after gadolinium.'),
    'ra.mri-dementia': ('Sagittal 3D T1, 1 mm isotropic, with coronal reformats perpendicular to the hippocampus. Axial FLAIR and T2. '
                        'Axial DWI with ADC (b 0 and 1000). Axial SWI.'),
    # ILAE HARNESS-MRI.
    'ra.mri-epilepsy': ('3D T1 and 3D FLAIR, 1 mm isotropic. Coronal T2, 2 mm, perpendicular to the hippocampus. Axial T2. Axial DWI with ADC '
                        '(b 0 and 1000). Axial SWI.'),
    # MAGNIMS-CMSC-NAIMS 2021.
    'ra.mri-ms': ('Sagittal 3D FLAIR, 1 mm isotropic. Axial T2, 3 mm. Axial DWI with ADC (b 0 and 1000). SWI. 3D T1 at least 5 minutes after '
                  'gadolinium at diagnosis, or when new activity must be shown.'),
    'ra.intracranial-hypotension': ('Brain: sagittal T1, axial T2 and FLAIR, axial and coronal T1 after gadolinium. Whole spine: sagittal T2 and '
                                    'heavily T2-weighted 3D fat-sat for epidural fluid, axial T2 through any collection.'),
    'ra.mri-sella': ('Coronal and sagittal T1 and coronal T2 through the sella, 2 to 3 mm. Dynamic coronal T1 during the gadolinium injection. '
                     'Coronal and sagittal T1 after gadolinium. Axial FLAIR of the whole brain.'),
    'ra.mri-trigeminal': ('3D heavily T2-weighted, 0.5 mm, and 3D time-of-flight through the root entry zones. Axial and coronal T1 fat-sat '
                          'after gadolinium, pons to the mandible. Axial FLAIR and DWI with ADC of the whole brain.'),
    'ra.tinnitus': ('3D heavily T2-weighted, 0.5 mm, through the internal auditory meati and cerebellopontine angles. Axial and coronal T1, 2 mm, '
                    'before and after gadolinium. Axial FLAIR and DWI with ADC of the whole brain.'),
    'mri.orbits': ('Axial and coronal T1, 3 mm, without fat-sat. Coronal STIR or T2 fat-sat, globe to chiasm. Axial DWI with ADC (b 0 and 1000). '
                   'Axial and coronal T1 fat-sat after gadolinium. Axial FLAIR of the whole brain.'),
    'mri.angiogram-brain': ('3D time-of-flight MR angiogram, foramen magnum to above the circle of Willis, 0.6 mm or less. Source images and '
                            'rotating MIP reformats of the anterior and posterior circulation.'),
    'mri.angiogram-carotids': ('Contrast-enhanced 3D MR angiogram with gadolinium, aortic arch to the circle of Willis, with subtraction and MIP. '
                               '3D time-of-flight through the bifurcations. Axial T1 fat-sat where dissection is suspected.'),
    # Head and neck.
    'ra.mri-sinuses': ('Axial and coronal T1 and T2 fat-sat, 3 mm, hard palate to above the frontal sinuses. Axial DWI with ADC (b 0 and 1000). '
                       'Axial and coronal T1 fat-sat after gadolinium, including the orbits and anterior cranial fossa.'),
    'ra.mri-neck-spaces': NECK, 'neck.mri-post-treatment': NECK, 'mri.neck-tumour': NECK,
    # Spine: ACR-ASNR-SCBT-MR-SSR practice parameter for MRI of the adult spine.
    # Peter's own lumbar spine protocol (his typed report, 2026-12-10).
    'ra.mri-lumbar-disc': 'Axial and sagittal T1 and T2 weighted sequences.',
    'mri.spine-lumbar-contrast': ('Sagittal T1, T2 and STIR, 4 mm, T12 to the sacrum. Axial T2 and T1 through the abnormal levels. Sagittal and '
                                  'axial T1 fat-sat after gadolinium.'),
    'msk.mri-spine-lumbar-postoperative': ('Sagittal T1, T2 and STIR, 4 mm. Axial T2 and T1 through the operated and adjacent levels. Sagittal '
                                           'and axial T1 after gadolinium, without fat-sat beside hardware. Metal artefact reduction.'),
    'neuro.mri-spine-thoracic': ('Sagittal T1, T2 and STIR, 3 to 4 mm, with a counting localiser from C2. Axial T2 through the abnormal levels. '
                                 'T1 after gadolinium for tumour, infection or inflammation.'),
    'ra.mri-myelopathy': ('Sagittal T1, T2 and STIR, 3 mm, through the whole cord. Axial T2 and T2* through the abnormal levels. Sagittal and '
                          'axial T1 after gadolinium unless the cause is plainly compressive.'),
    'mri.thoracolumbar-trauma': ('Sagittal T1, T2 and STIR, 3 to 4 mm, T1 to the sacrum. Axial T2 and T2* through the injured levels. '
                                 'STIR is read for the posterior ligamentous complex.'),
    'mri.cervical-spine-trauma': ('Sagittal T1, T2 and STIR, 3 mm, skull base to T2. Axial T2 and T2* through the injured levels. '
                                  'Axial T1 fat-sat of the neck where vertebral artery dissection is suspected.'),
    'msk.mri-spine-cervical-postoperative': SPINE_POSTOPERATIVE, 'msk.mri-spine-thoracic-postoperative': SPINE_POSTOPERATIVE,
    'msk.mri-lumbosacral-plexus': ('Coronal T1 and 3D STIR of the plexus, L2 to the ischial tuberosities. Axial T1 and T2 fat-sat, 4 mm, both '
                                   'sides for comparison. DWI neurography with MIP. T1 fat-sat after gadolinium for a mass.'),
    'msk.mri-brachial-plexus': ('Coronal T1 and 3D STIR, C4 to T2, both sides. Sagittal T2 fat-sat from the roots to the axilla on the '
                                'symptomatic side. Axial T1 and T2 fat-sat. DWI neurography with MIP. T1 fat-sat after gadolinium for a mass.'),
    # Liver and pancreas: LI-RADS v2018 technical recommendations; ESGAR consensus for the liver.
    'ra.liver-masses': LIVER, 'ra.liver-lirads': LIVER, 'liver.lirads-calculated': LIVER,
    'ra.biliary-duct-pathology': ('Axial and coronal T2 single-shot. Thick-slab 2D MRCP in radial projections. Respiratory-triggered 3D heavily '
                                  'T2-weighted MRCP with MIP. Axial in and opposed phase T1. After a 4-hour fast.'),
    'ra.pancreatic-cysts': ('Axial and coronal T2 single-shot, axial T2 fat-sat. Thick-slab 2D and 3D MRCP. Axial DWI with ADC (b 50, 400 and '
                            '800). Dynamic 3D T1 fat-sat before gadolinium and in the pancreatic, portal venous and delayed phases.'),
    # Bowel: ESGAR-ESPR consensus (enterography); ESGAR 2016 (rectum).
    'ra.mri-crohn': ('1 to 1.5 L of oral contrast over 45 minutes and an antiperistaltic agent. Coronal and axial T2 single-shot with and '
                     'without fat-sat. Coronal balanced SSFP and cine. Axial DWI with ADC (b 0 and 800). Coronal 3D T1 fat-sat before and '
                     '70 s after gadolinium.'),
    'ra.mri-perianal-fistula': ('Sagittal T2 to plan. Oblique axial and oblique coronal T2 with and without fat-sat, 3 mm, perpendicular and '
                                'parallel to the anal canal, levators to perineum. Oblique axial DWI with ADC. T1 fat-sat after gadolinium '
                                'for an abscess.'),
    'ra.mri-rectal-cancer': ('Sagittal T2. Large-field axial T2, aortic bifurcation to anal verge. High-resolution T2, 3 mm, field of view 16 to '
                             '20 cm, oblique axial perpendicular and oblique coronal parallel to the tumour. Axial DWI with ADC (b 0 and 800 '
                             'or more). No fat-sat, no gadolinium.'),
    'ra.mri-anal-cancer': ('Sagittal T2. High-resolution oblique axial and oblique coronal T2, 3 mm, aligned to the anal canal. Large-field '
                           'axial T2 and T1 including the inguinal and iliac nodes. Axial DWI with ADC (b 0 and 800).'),
    # Kidneys, adrenals, bladder and prostate: PI-RADS v2.1 and VI-RADS technical specifications.
    'mri.kidneys': RENAL, 'mri.renal-cyst': RENAL, 'mri.renal-mass': RENAL,
    'mri.adrenals': ('Axial in and opposed phase T1 with chemical shift measured. Axial and coronal T2 single-shot. Axial DWI with ADC (b 50, '
                     '400 and 800). Dynamic T1 fat-sat after gadolinium where chemical shift is indeterminate.'),
    'ra.mri-bladder': ('Bladder moderately distended (about 300 mL). T2 in three planes, 3 to 4 mm, without fat-sat. Axial DWI with ADC (b 0, '
                       '800 and 1000). Dynamic 3D T1 fat-sat before gadolinium and every 30 s after it.'),
    'ra.mri-prostate': ('T2 in axial, sagittal and coronal planes, 3 mm, no gap. Axial DWI with ADC and a high b-value image (b 1400 or more). '
                        'Dynamic contrast-enhanced T1 with gadolinium, temporal resolution 15 s or less, for 2 minutes. Large-field T1 or '
                        'DWI with ADC to the aortic bifurcation for nodes and bone.'),
    'mri.paediatric-abdomen-cystic': PAEDIATRIC_ABDOMEN.replace(' Axial and coronal T1 fat-sat before and after gadolinium.',
                                                               ' T1 fat-sat after gadolinium for a wall or a solid component.'),
    'mri.paediatric-abdomen-solid': PAEDIATRIC_ABDOMEN, 'mri.paediatric-renal-tumour': PAEDIATRIC_ABDOMEN,
    # Female pelvis: ESUR guidelines (endometriosis, endometrial and cervical cancer, Mullerian anomalies); O-RADS MRI.
    'mri.female-pelvis': ('Sagittal T2. Axial and coronal T2, 4 mm, oblique to the uterus where it is the question. Axial T1 with and without '
                          'fat-sat. Axial DWI with ADC (b 0 and 1000). T1 fat-sat after gadolinium for a mass. Antiperistaltic agent.'),
    'mri.adnexal-mass': ('Sagittal and axial T2, 4 mm. Axial T1 with and without fat-sat. Axial DWI with ADC (b 0 and 1000 or more). Dynamic '
                         'axial 3D T1 fat-sat before gadolinium and every 15 s after it for 3 minutes, with time-intensity curves.'),
    'ra.mri-endometriosis': ('Moderately full bladder and an antiperistaltic agent. Sagittal, axial and oblique axial T2, 3 to 4 mm, without '
                             'fat-sat. Axial T1 with and without fat-sat. Coronal T2 including the kidneys. Vaginal and rectal gel and T1 '
                             'fat-sat after gadolinium where they help.'),
    'ra.mri-cervical-cancer': ('Sagittal T2. High-resolution oblique axial T2, 3 to 4 mm, perpendicular to the cervical canal. Axial DWI with '
                               'ADC (b 0 and 1000). Large-field axial T2 or T1, renal hila to symphysis, for nodes and hydronephrosis. '
                               'Antiperistaltic agent.'),
    'ra.mri-endometrial-cancer': ('Sagittal T2. Oblique axial T2, 3 to 4 mm, perpendicular to the endometrial cavity. Axial DWI with ADC (b 0 '
                                  'and 1000). Sagittal and oblique axial T1 fat-sat before and 2.5 minutes after gadolinium. Large-field axial '
                                  'T2, renal hila to symphysis.'),
    'ra.mullerian-anomalies': ('Sagittal T2. Oblique coronal T2 along the long axis of the uterus for the external fundal contour, 3 mm or 3D. '
                               'Oblique axial T2 through the cervix and vagina. Axial T1 fat-sat. Coronal T2 including the kidneys.'),
    # Breast: EUSOBI recommendations.
    'ra.mri-breast': BREAST, 'ra.breast-cancer-staging': BREAST + ' Both axillae and the internal mammary chains included.',
    'ra.breast-implants': ('Prone, dedicated breast coil. Axial T2. Axial and sagittal silicone-only (water-suppressed STIR) and '
                           'silicone-suppressed sequences. T1 fat-sat before and after gadolinium only where a breast lesion is the question.'),
    # Heart and vessels: SCMR standardised protocols.
    'ra.mri-cardiomyopathy': ('Cine SSFP in two, three and four-chamber views and a short-axis stack, base to apex. Native T1 and T2 mapping. '
                              'Late gadolinium enhancement 10 minutes after injection in the same planes. Post-contrast T1 mapping for '
                              'extracellular volume.'),
    'ra.cardiac-masses': ('Cine SSFP through the mass in two planes. T1 and T2 with and without fat-sat. First-pass perfusion with gadolinium. '
                          'Early gadolinium enhancement with a long inversion time for thrombus. Late gadolinium enhancement.'),
    'ra.mra-peripheral-vessels': ('Contrast-enhanced three-station 3D MR angiogram with gadolinium, aorta to feet, with subtraction and MIP. '
                                  'Time-resolved MR angiogram of the calves and feet first, to avoid venous contamination.'),
    'mri.thymus': ('Axial T1 and T2 fat-sat, 3 to 4 mm. Axial in and opposed phase T1 with the chemical shift ratio measured. Axial DWI with ADC '
                   '(b 0 and 800). Axial T1 fat-sat before and after gadolinium.'),
    'mri.paediatric-mediastinum': ('Respiratory and cardiac gating. Axial and coronal T2 fat-sat, thoracic inlet to diaphragm. Axial T1. Axial '
                                   'DWI with ADC (b 0 and 800). Axial and coronal T1 fat-sat after gadolinium. Sagittal T2 of the spine for '
                                   'a posterior mass.'),
    'mri.whole-body': ('Coronal T1 and STIR, vertex to toes, in stations. Axial DWI with ADC (b 50 and 900), vertex to mid-thigh, with inverted '
                       'MIP. Sagittal T1 and STIR of the whole spine. Dixon T1 for fat fraction where marrow disease is the question.'),
    # Joints and limbs: ESSR recommended protocols.
    # Peter's own MRI knee protocol (his typed report, 2026-12-17); the postoperative knee keeps the ESSR protocol.
    'ra.mri-knee': 'Coronal T1 and STIR, sagittal 3D PD fat-sat, axial PD fat-sat, sagittal T2.',
    'msk.mri-knee-postoperative': KNEE + ' Metal artefact reduction around hardware.',
    'ra.mri-shoulder': SHOULDER, 'msk.mri-shoulder-postoperative': SHOULDER + ' Metal artefact reduction around anchors.',
    'ra.mri-elbow': ('Axial T1 and PD fat-sat, distal humerus to radial tuberosity. Coronal T1 and PD fat-sat parallel to the epicondyles. '
                     'Sagittal PD fat-sat. 3 mm slices.'),
    'msk.mri-wrist': ('Coronal T1, PD fat-sat and 3D gradient echo, 2 mm or less, for the ligaments and the triangular fibrocartilage. Axial T1 '
                      'and PD fat-sat, distal radioulnar joint to metacarpal bases. Sagittal PD fat-sat.'),
    'msk.mri-hand': ('Coronal T1 and STIR of the hand. Axial T1 and PD fat-sat. Sagittal PD fat-sat of the symptomatic ray, 2 mm. T1 fat-sat '
                     'after gadolinium for synovitis or infection.'),
    'msk.mri-hip': ('Coronal T1 and STIR of the whole pelvis. Coronal and sagittal PD fat-sat of the hip, 3 mm. Oblique axial PD along the '
                    'femoral neck for cam morphology. Axial T1.'),
    'mri.both-hips': ('Coronal T1 and STIR of the whole pelvis. Axial T2 fat-sat and T1. Sagittal PD of each femoral head for the extent of '
                      'avascular necrosis.'),
    'mri.bony-pelvis': ('Coronal T1 and STIR, iliac crests to the lesser trochanters. Axial T1 and T2 fat-sat. Oblique coronal or sagittal T2 '
                        'fat-sat through the sacrum. T1 fat-sat after gadolinium for a mass or infection.'),
    # Guideline review 2026-12-06, ASAS-SPARTAN image acquisition protocol (Lambert et al., Ann Rheum Dis 2024;83:1628): four
    # sequences at least, three semicoronal parallel to the dorsal cortex of S2, one of them erosion-sensitive (thin-slice
    # 3D T1 gradient echo strongly recommended), and one semiaxial for inflammation.
    'msk.mri-sacroiliac': ('Oblique coronal T1 and STIR, 4 mm, parallel to the dorsal cortex of S2, through both sacroiliac joints. Oblique '
                           'coronal thin-slice 3D T1 gradient echo for erosions. Oblique axial T2 fat-sat perpendicular to them. Sagittal '
                           'STIR of the lumbar spine for axial spondyloarthritis.'),
    'ra.mri-ankle': ('Axial T1 and PD fat-sat, distal tibia to the plantar fascia. Coronal PD fat-sat. Sagittal T1 and STIR. 3 mm slices, foot '
                     'at 90 degrees.'),
    'msk.mri-foot': ('Short-axis T1 and T2 fat-sat perpendicular to the metatarsals. Long-axis T1 and STIR. Sagittal STIR. 3 mm slices, a marker '
                     'at the site of symptoms.'),
    'ra.mri-diabetic-foot': ('T1 and STIR in the short and long axis and sagittal plane, centred on the ulcer, with a skin marker. T1 fat-sat '
                             'before and after gadolinium in two planes, with subtraction.'),
    'ra.mri-hamstring': ('Coronal T1 and STIR of the pelvis and both thighs. Axial T1 and T2 fat-sat from the ischial tuberosities through the '
                         'injury, both sides. Sagittal T2 fat-sat of the injured side.'),
    'mri.thigh': LIMB, 'mri.lower-leg': LIMB, 'mri.forearm': LIMB,
    'ra.mri-muscle-injury': ('Axial T1 and T2 fat-sat through the injury, both sides for comparison. Long-axis STIR along the muscle, origin to '
                             'insertion. Skin marker at the site of symptoms.'),
    'ra.mri-muscle-disease': ('Axial T1 and STIR of the pelvis, thighs and calves, both sides, 5 to 8 mm. Coronal T1 and STIR. T1 shows fatty '
                              'replacement; STIR shows oedema and guides biopsy.'),
    'ra.stress-fractures': ('T1 and STIR in two planes through the symptomatic bone, including the nearest joint. The opposite side in the '
                            'same field where it fits.'),
    'ra.bone-tumours': ('T1 and STIR along the whole bone for skip lesions. Axial T1 and T2 fat-sat through the lesion. DWI with ADC. T1 '
                        'fat-sat before and after gadolinium in two planes. Correlated with radiographs.'),
    'ra.cartilage-tumours': ('Long-axis T1 and STIR of the whole bone. Axial T1 and T2 fat-sat through the lesion. T1 fat-sat before and after '
                             'gadolinium. Correlated with radiographs.'),
    'msk.mri-soft-tissue-mass': ('Skin marker over the mass. Axial T1 and T2 fat-sat. Long-axis T1 and STIR, with the whole compartment. Axial '
                                 'DWI with ADC (b 0 and 800). T1 fat-sat before and after gadolinium in two planes.'),
}


def rewrite(text):
    """A library file with the protocol of each of its MRI studies above written in."""
    templates = json.loads(text)['templates']
    for identifier, item in templates.items():
        protocol = PROTOCOLS.get(identifier)
        if protocol is None or item['technique']['normal'] == protocol:
            continue
        start = text.index(f'    "{identifier}": {{\n')
        old = '"normal": ' + json.dumps(item['technique']['normal'], ensure_ascii=False)
        at = text.index('"technique": {', start)
        at = text.index(old, at)
        text = text[:at] + '"normal": ' + json.dumps(protocol, ensure_ascii=False) + text[at + len(old):]
    return text


def main():
    changed = 0
    for path in sorted(LIBRARY.glob('*.json')):
        before = path.read_text(encoding='utf-8')
        after = rewrite(before)
        if after != before:
            path.write_text(after, encoding='utf-8')
            changed += 1
    print(f'{changed} library files rewritten')


if __name__ == '__main__':
    main()
