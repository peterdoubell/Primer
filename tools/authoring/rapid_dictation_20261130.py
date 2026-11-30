"""Peter's rapid-reporting text for ultrasound abdomen, abdomen and pelvis, kidneys and bladder, pelvis, scrotum, soft tissue neck, shoulder, knee, thyroid and breast in the dictation layout (2026-11-30).

Peter pointed to his existing (old) templates for these two studies "for rapid reporting": the normal report
is already written, with a blank only where a measurement or a finding goes, so a normal study needs a few
numbers and no dictated sentences. The uniform dictation layout lists headings with a blank each, which
leaves every sentence to dictate. So these two studies carry his text as their dictation lines, through the
template's ``dictation`` field, as the prostate department's draft and the densitometry lines do. The
sentences are his, word for word. The layout around them stays the house one: clinical history, comparison,
the study name, impression and recommendation.

Usage: python3 tools/authoring/rapid_dictation_20261130.py   (idempotent)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from primer import report_templates as rt  # noqa: E402
import radproof_export  # noqa: E402

LIBRARY = ROOT / 'data' / 'radiology' / 'report-templates'
TEXT = {
    'us.abdomen': [
        'No focal liver lesion or contour irregularity.',
        'No intra or extrahepatic biliary dilatation. CBD = [] mm. Normal gallbladder.',
        'Patent portal vein with hepatopetal flow. Portal vein diameter = [] mm.',
        'The visualised pancreas and spleen are normal.',
        'The right kidney measures [] mm, the left [] mm in bipolar length.',
        'Normal corticomedullary differentiation. No hydronephrosis.',
        'Normal urinary bladder.',
        '[]',
        'No abdominopelvic adenopathy visualised.',
        'No ascites.',
    ],
    'ra.ultrasound-thyroid': [
        'Homogeneous echotexture.',
        'No focal lesion. Normal vascularity.',
        'The right lobe measures [] x [] x [] mm.',
        'The left lobe measures [] x [] x [] mm.',
        'The isthmus measures [] mm.',
        '[]',
    ],
}
# Breast (Peter, 2026-11-30: "add rapid text for ultrasound breast"): he showed no template of his own for it,
# so the sentences are authored here in the style of his other two. One template serves right, left or both.
TEXT['ra.ultrasound-breast'] = [
    'Normal fibroglandular tissue.',
    'No focal lesion.',
    'No duct dilatation or skin thickening.',
    'No suspicious axillary lymph nodes.',
    '[]',
    'BI-RADS = [].',
]
# Kidneys and bladder (Peter, 2026-11-30: "add rapid text for ultrasound kidneys and bladder"): his own kidney
# and bladder sentences from the abdomen, with its free line.
TEXT['us.renal-bladder'] = [
    'The right kidney measures [] mm, the left [] mm in bipolar length.',
    'Normal corticomedullary differentiation. No hydronephrosis.',
    'Normal urinary bladder.',
    '[]',
]
assert set(TEXT['us.renal-bladder']) < set(TEXT['us.abdomen'])
# Abdomen and pelvis takes the abdomen's text (Peter, 2026-11-30) with fixed sentences for the pelvic organs after
# the bladder, which he asked for; their wording is authored here in his style, not taken from a template of his.
PELVIS = {
    'us.abdomen-pelvis-female': ['Normal uterus. Endometrial thickness = [] mm.', 'Normal ovaries.'],
    'us.abdomen-pelvis-male': ['Normal prostate. Prostate volume = [] mL.'],
}
# Pelvis (Peter, 2026-11-30: "add rapid text for ultrasound pelvis"): he showed no template of his own for it,
# so it is authored here: the uterus and ovaries sentences of the abdomen and pelvis text, then the adnexa.
TEXT['ra.ultrasound-acute-gynaecology'] = [
    *PELVIS['us.abdomen-pelvis-female'],
    'No adnexal mass. No free fluid.',
    'Normal urinary bladder.',
    '[]',
]
# Scrotum (Peter, 2026-11-30: "add rapid text for ultrasound scrotum"): he showed no template of his own for it,
# so it is authored here in the style of his thyroid text.
TEXT['us.scrotum-adult'] = [
    'The right testis measures [] x [] x [] mm, the left [] x [] x [] mm.',
    'Homogeneous echotexture. No focal lesion. Normal vascularity.',
    'Normal epididymides.',
    'No hydrocele or varicocele.',
    '[]',
]
# Soft tissue neck (Peter, 2026-11-30: "add rapid text for ultrasound soft tissue neck"): he showed no template
# of his own for it, so it is authored here from the template's own normal lines.
TEXT['us.soft-tissue-neck'] = [
    'Area of concern = [].',
    'Normal parotid and submandibular glands.',
    'Normal thyroid gland.',
    'No cervical lymphadenopathy.',
    'Patent carotid arteries and internal jugular veins.',
    'Normal muscles and soft tissues.',
    '[]',
]
# Shoulder (Peter, 2026-11-30: "add rapid text for ultrasound shoulder"): he showed no template of his own for
# it, so it is authored here from the template's own normal lines. Prism's title supplies the side.
TEXT['ra.ultrasound-shoulder'] = [
    'Normal long head of biceps tendon in the bicipital groove.',
    'Intact subscapularis, supraspinatus, infraspinatus and teres minor tendons.',
    'No subacromial-subdeltoid bursitis. No impingement on dynamic assessment.',
    'Normal acromioclavicular joint.',
    'No glenohumeral effusion.',
    'No rotator cuff muscle atrophy.',
    '[]',
]
# Knee (Peter, 2026-11-30: "add rapid text for ultrasound knee"): he showed no template of his own for it, so
# it is authored here from the template's own normal lines. Prism's title supplies the side.
TEXT['msk.ultrasound-knee'] = [
    'Normal quadriceps and patellar tendons.',
    'No knee effusion or synovitis.',
    'No prepatellar or infrapatellar bursitis.',
    'Normal medial and lateral collateral ligaments.',
    'No meniscal extrusion or parameniscal cyst.',
    'Normal pes anserine tendons, iliotibial band and biceps femoris tendon.',
    "No Baker's cyst. Normal popliteal vessels.",
    '[]',
]
# Early pregnancy, renal Doppler and carotid duplex (Peter, 2026-11-30: "add measurement blanks to early pregnancy,
# renal doppler and carotid"): the template's normal report with a blank for each measurement the study reports.
# The wording is authored here; the kidney lines are his own.
TEXT['us.early-pregnancy'] = [
    'Single intrauterine gestational sac with a yolk sac. Mean sac diameter = [] mm.',
    'Single embryo with cardiac activity. Crown-rump length = [] mm. Heart rate = [] bpm.',
    'Gestational age by crown-rump length = [] weeks [] days. Estimated date of delivery = [].',
    'No subchorionic haematoma.',
    'Closed cervix.',
    'Normal ovaries.',
    'No free fluid.',
    '[]',
]
TEXT['us.renal-doppler'] = [
    *TEXT['us.renal-bladder'][:2],
    'Normal calibre abdominal aorta. Aortic peak systolic velocity = [] cm/s.',
    'Right renal artery: patent. Peak systolic velocity = [] cm/s. Renal-aortic ratio = [].',
    'Left renal artery: patent. Peak systolic velocity = [] cm/s. Renal-aortic ratio = [].',
    'Normal intrarenal waveforms. Resistive index = [] on the right, [] on the left.',
    'Patent renal veins.',
    '[]',
]
TEXT['ra.carotid-obstruction'] = [
    'Right common carotid artery: no plaque. Peak systolic velocity = [] cm/s.',
    'Right internal carotid artery: no plaque or stenosis. Peak systolic velocity = [] cm/s. End-diastolic velocity = [] cm/s.',
    'Right ICA/CCA ratio = [].',
    'Left common carotid artery: no plaque. Peak systolic velocity = [] cm/s.',
    'Left internal carotid artery: no plaque or stenosis. Peak systolic velocity = [] cm/s. End-diastolic velocity = [] cm/s.',
    'Left ICA/CCA ratio = [].',
    'Antegrade flow in both vertebral arteries.',
    'Normal triphasic subclavian waveforms.',
    '[]',
]
# Infant hips (Peter, 2026-11-30: "add measurement blanks to infant hips"): authored here, a blank for each Graf
# measurement.
TEXT['ra.ultrasound-ddh'] = [
    'Right hip: stable. Alpha angle = [] degrees. Beta angle = [] degrees. Femoral head coverage = [] %. Graf type = [].',
    'Left hip: stable. Alpha angle = [] degrees. Beta angle = [] degrees. Femoral head coverage = [] %. Graf type = [].',
    'No effusion.',
    'Normal proximal femora.',
    '[]',
]
# Transcranial Doppler (Peter, 2026-11-30: "add measurement blanks to transcranial doppler"): authored here, a
# blank for each mean flow velocity.
TEXT['us.transcranial-doppler'] = [
    'Adequate temporal and suboccipital windows.',
    'Middle cerebral arteries: mean flow velocity = [] cm/s on the right, [] cm/s on the left. Pulsatility index = [] on the right, [] on the left.',
    'Anterior cerebral arteries: mean flow velocity = [] cm/s on the right, [] cm/s on the left.',
    'Terminal internal carotid arteries: mean flow velocity = [] cm/s on the right, [] cm/s on the left.',
    'Posterior cerebral arteries: mean flow velocity = [] cm/s on the right, [] cm/s on the left.',
    'Vertebral arteries: antegrade flow. Mean flow velocity = [] cm/s on the right, [] cm/s on the left.',
    'Basilar artery: mean flow velocity = [] cm/s.',
    'Lindegaard ratio = [] on the right, [] on the left.',
    '[]',
]
BLADDER = TEXT['us.abdomen'].index('Normal urinary bladder.') + 1
TEXT.update({identifier: [*TEXT['us.abdomen'][:BLADDER], *lines, *TEXT['us.abdomen'][BLADDER:]] for identifier, lines in PELVIS.items()})

# The remaining ultrasound studies (Peter, 2026-11-30: "do the remaining ultrasound templates in one pass"). He has
# no template of his own for these, so each takes the normal report Primer already holds for it: the template's own
# normal lines, one sentence to a line as the normal-report export writes them, then a free line.
REMAINING = '''
    ra.ultrasound-acute-abdomen ra.transvaginal-nongynaecology ra.appendicitis ra.ultrasound-bile-duct-stones
    ra.ultrasound-gallbladder ra.ultrasound-gi-tract ra.ultrasound-ibd us.breast-implants us.male-breast
    us.abdominal-wall us.lower-limb-veins-bilateral
    us.venous-duplex-lower-limb us.venous-duplex-upper-limb us.venous-insufficiency
    ra.thoracic-ultrasound ra.ultrasound-paediatric-scrotum ra.ovarian-cysts us.adnexal-orads msk.ultrasound-ankle
    msk.ultrasound-foot msk.ultrasound-hip msk.ultrasound-nerves-lower-limb msk.ultrasound-elbow msk.ultrasound-wrist
    msk.ultrasound-hand msk.ultrasound-nerves-upper-limb msk.ultrasound-soft-tissue-mass ra.cervical-lymph-nodes
    ra.ultrasound-neonatal-brain ra.paediatric-neck-masses ra.paediatric-cystic-abdominal-masses
    ra.paediatric-solid-abdominal-masses ra.ultrasound-neonatal-spine'''.split()
# Measurement blanks for the remaining studies (Peter, 2026-11-30: "add measurement blanks to ... every other
# template"): where a study routinely reports a measurement, the normal line that covers it gains a blank, or
# gives way to a line with one (None drops a line the new one makes redundant). Studies of compressibility,
# continuity or absence (the venous duplex studies, hernias, tendons, implants) report no routine measurement
# and stay as they are.
KIDNEYS = 'The right kidney measures [] mm, the left [] mm in bipolar length.'
MEASURES = {
    'ra.ultrasound-acute-abdomen': [('Patent portal vein with hepatopetal flow.', 'Patent portal vein with hepatopetal flow. Portal vein diameter = [] mm.'),
                                    ('No biliary dilatation.', 'No biliary dilatation. CBD = [] mm.'),
                                    ('Normal right kidney.', KIDNEYS), ('Normal left kidney.', None)],
    'ra.appendicitis': [('Normal compressible appendix, under 6 mm in diameter.', 'Normal compressible appendix. Diameter = [] mm.')],
    'ra.ultrasound-bile-duct-stones': [('Normal calibre common bile duct.', 'Normal calibre common bile duct. CBD = [] mm.')],
    'ra.ultrasound-gallbladder': [('Normal gallbladder wall thickness.', 'Gallbladder wall thickness = [] mm.'),
                                  ('No biliary dilatation.', 'No biliary dilatation. CBD = [] mm.')],
    'ra.ultrasound-gi-tract': [('Normal small bowel wall thickness and peristalsis.', 'Normal small bowel peristalsis. Wall thickness = [] mm.')],
    'ra.ultrasound-ibd': [('Normal terminal ileal wall thickness and stratification.', 'Normal terminal ileal stratification. Wall thickness = [] mm.')],
    'us.venous-insufficiency': [('Competent saphenofemoral junction and great saphenous vein.',
                                 'Competent saphenofemoral junction and great saphenous vein. Diameter = [] mm. Reflux time = [] s.'),
                                ('Competent saphenopopliteal junction and small saphenous vein.',
                                 'Competent saphenopopliteal junction and small saphenous vein. Diameter = [] mm. Reflux time = [] s.')],
    'ra.ultrasound-paediatric-scrotum': [('Normal size, echotexture and position of the right testis.', 'Normal echotexture and position of the right testis. Volume = [] mL.'),
                                         ('Normal size, echotexture and position of the left testis.', 'Normal echotexture and position of the left testis. Volume = [] mL.')],
    'ra.ovarian-cysts': [('Normal uterus and endometrium.', 'Normal uterus and endometrium. Endometrial thickness = [] mm.'),
                         ('Normal right ovary.', 'Normal right ovary. Volume = [] mL.'), ('Normal left ovary.', 'Normal left ovary. Volume = [] mL.')],
    'msk.ultrasound-ankle': [('Intact Achilles tendon.', 'Intact Achilles tendon. Thickness = [] mm.'),
                             ('Normal plantar fascia.', 'Normal plantar fascia. Thickness = [] mm.')],
    'msk.ultrasound-foot': [('Normal plantar fascia thickness.', 'Plantar fascia thickness = [] mm.')],
    'msk.ultrasound-elbow': [('Normal ulnar nerve in the cubital tunnel, without subluxation.',
                              'Normal ulnar nerve in the cubital tunnel, without subluxation. Cross-sectional area = [] mm².')],
    'msk.ultrasound-wrist': [('Normal median nerve calibre and echotexture at the carpal tunnel.',
                              'Normal median nerve echotexture at the carpal tunnel. Cross-sectional area = [] mm².')],
    'msk.ultrasound-nerves-upper-limb': [('Normal median nerve calibre and echotexture at the carpal tunnel and forearm.',
                                          'Normal median nerve echotexture. Cross-sectional area = [] mm² at the carpal tunnel.'),
                                         ('Normal ulnar nerve at the elbow and wrist.', 'Normal ulnar nerve. Cross-sectional area = [] mm² at the elbow.')],
    'ra.ultrasound-neonatal-brain': [('Normal ventricular size.', 'Normal ventricular size. Ventricular index = [] mm on the right, [] mm on the left.')],
    'ra.paediatric-cystic-abdominal-masses': [('Normal kidneys and bladder.', 'Normal kidneys and bladder. ' + KIDNEYS)],
    'ra.paediatric-solid-abdominal-masses': [('Normal kidneys and adrenal glands.', 'Normal kidneys and adrenal glands. ' + KIDNEYS)],
    'ra.ultrasound-neonatal-spine': [('Conus terminates above the L2-3 disc with normal pulsation.', 'Conus terminates at [] with normal pulsation.'),
                                     ('Normal filum terminale.', 'Normal filum terminale. Thickness = [] mm.')],
}
assert set(MEASURES) <= set(REMAINING)
IDENTIFIERS = [*TEXT, *REMAINING]
# Radiographs and every other modality (Peter, 2026-11-30: "add rapid text for the radiograph templates and all
# other modalities"): each performed study takes its own normal report and a free line, as the remaining
# ultrasound studies do; a CT or an MRI keeps its Technique or Protocol and Findings above it. Not included: the
# densitometry lines, which their own script writes, and the worksheets that are not performed studies.
# CT and MRI (Peter, 2026-11-30: "add measurement blanks to CT and MRI templates"): a normal line about something
# a CT or an MRI report routinely measures gains a blank, in whichever study it stands. Liver and heart size
# are judged, not measured, and stay as they are.
AORTA = ' Maximum diameter = [] mm.'
CT_MRI_MEASURES = {
    'Normal calibre aorta.': 'Normal calibre aorta.' + AORTA,
    'Normal calibre abdominal aorta.': 'Normal calibre abdominal aorta.' + AORTA,
    'Normal calibre thoracic aorta.': 'Normal calibre thoracic aorta.' + AORTA,
    'Normal aortic calibre.': 'Normal aortic calibre.' + AORTA,
    'Normal calibre aorta without dissection or mural thrombus.': 'Normal calibre aorta without dissection or mural thrombus.' + AORTA,
    'Normal calibre thoracic aorta and pulmonary arteries.':
        'Normal calibre thoracic aorta and pulmonary arteries. Ascending aorta = [] mm. Main pulmonary artery = [] mm.',
    'Normal calibre aorta and pulmonary arteries.':
        'Normal calibre aorta and pulmonary arteries. Ascending aorta = [] mm. Main pulmonary artery = [] mm.',
    'Normal calibre visualised aorta and pulmonary arteries.':
        'Normal calibre visualised aorta and pulmonary arteries. Ascending aorta = [] mm. Main pulmonary artery = [] mm.',
    'Normal pulmonary artery calibre.': 'Normal pulmonary artery calibre. Main pulmonary artery = [] mm.',
    'Normal calibre aortic annulus and sinuses of Valsalva.': 'Aortic annulus = [] mm. Sinuses of Valsalva = [] mm.',
    'Normal calibre sinotubular junction.': 'Sinotubular junction = [] mm.',
    'Normal calibre ascending aorta.': 'Ascending aorta = [] mm.',
    'Normal calibre aortic arch.': 'Aortic arch = [] mm.',
    'Normal calibre descending thoracic aorta.': 'Descending thoracic aorta = [] mm.',
    'Normal calibre right common, internal and external iliac arteries.':
        'Normal calibre right common, internal and external iliac arteries. Common iliac artery = [] mm.',
    'Normal calibre left common, internal and external iliac arteries.':
        'Normal calibre left common, internal and external iliac arteries. Common iliac artery = [] mm.',
    'Adequate sinus dimensions and coronary heights.':
        'Sinuses of Valsalva = [] mm. Left coronary height = [] mm. Right coronary height = [] mm.',
    'Normal calibre common hepatic and common bile ducts.': 'Normal calibre common hepatic and common bile ducts. CBD = [] mm.',
    'Normal calibre main pancreatic duct.': 'Normal calibre main pancreatic duct. Diameter = [] mm.',
    'Normal appendix, under 6 mm in diameter.': 'Normal appendix. Diameter = [] mm.',
    'Normal calibre small bowel.': 'Normal calibre small bowel. Maximum diameter = [] mm.',
    'Normal calibre large bowel.': 'Normal calibre large bowel. Maximum diameter = [] mm.',
    'Agatston score 0.': 'Agatston score = [].',
    'Agatston calcium score 0.': 'Agatston calcium score = [].',
    'Bern score 0.': 'Bern score = [].',
    'Normal Böhler angle.': 'Böhler angle = [] degrees.',
    'Normal uterine size and zonal anatomy.': 'Normal zonal anatomy. Uterus = [] x [] x [] mm.',
    'Normal endometrial thickness and signal.': 'Normal endometrial signal. Endometrial thickness = [] mm.',
    'Normal right renal size and signal.': 'Normal right renal signal. Length = [] mm.',
    'Normal left renal size and signal.': 'Normal left renal signal. Length = [] mm.',
    'Normal pituitary size, signal and enhancement.': 'Normal pituitary signal and enhancement. Height = [] mm.',
    'Normal left ventricular size, wall thickness and systolic function.':
        'Normal left ventricular size, wall thickness and systolic function. Ejection fraction = [] %.',
    'Normal right ventricular size and systolic function.': 'Normal right ventricular size and systolic function. Ejection fraction = [] %.',
    'Normal biventricular size and function.': 'Normal biventricular size and function. Left ventricular ejection fraction = [] %.',
}
# Spine MRI (Peter, 2026-11-30: "add measurement blanks to spine MRI templates"): the routine studies give each
# disc level its own line with the canal's diameter to fill, and the conus its level; the myelopathy study
# gives the narrowest canal diameter.
LEVEL = '{}: no disc herniation or foraminal stenosis. Canal AP diameter = [] mm.'
SPINE = {
    'ra.mri-lumbar-disc': [('Lumbar discs: no disc herniation, canal stenosis or foraminal stenosis.',
                            [LEVEL.format(level) for level in ('T12-L1', 'L1-2', 'L2-3', 'L3-4', 'L4-5', 'L5-S1')]),
                           ('Normal conus position and signal.', ['Normal conus signal. Conus terminates at [].'])],
    'neuro.mri-spine-cervical': [('Cervical discs: no disc herniation, canal stenosis or foraminal stenosis.',
                                  [LEVEL.format(level) for level in ('C2-3', 'C3-4', 'C4-5', 'C5-6', 'C6-7', 'C7-T1')])],
    'neuro.mri-spine-thoracic': [('Normal conus position and signal.', ['Normal conus signal. Conus terminates at [].'])],
    'ra.mri-myelopathy': [('No cord compression.', ['No cord compression. Narrowest canal AP diameter = [] mm at [].'])],
}
# Radiographs (Peter, 2026-11-30: "add measurement blanks to the radiograph templates"): a normal line about an
# angle, an interval or a length the report gives gains a blank, in whichever radiograph it stands. Joint spaces
# and alignment are judged, not measured, and stay as they are.
XR_MEASURES = {
    'Bone age within two standard deviations of chronological age (Greulich and Pyle).': 'Chronological age = []. Bone age = [] (Greulich and Pyle).',
    'No abnormal talar tilt on inversion stress.': 'Talar tilt on inversion stress = [] degrees.',
    'Normal atlantodental interval in flexion.': 'Atlantodental interval in flexion = [] mm.',
    'Normal medial clear space and tibiofibular overlap.': 'Medial clear space = [] mm. Tibiofibular overlap = [] mm.',
    'Normal Böhler angle.': 'Böhler angle = [] degrees.',
    'Neutral mechanical alignment.': 'Hip-knee-ankle angle = [] degrees.',
    'Equal leg lengths.': 'Leg length discrepancy = [] mm.',
    'Normal mechanical lateral distal femoral and medial proximal tibial angles.':
        'Mechanical lateral distal femoral angle = [] degrees. Medial proximal tibial angle = [] degrees.',
    'Normal acromiohumeral interval.': 'Acromiohumeral interval = [] mm.',
    'Normal scapholunate and lunotriquetral intervals.': 'Scapholunate interval = [] mm. Normal lunotriquetral interval.',
    'Normal scapholunate and capitolunate angles.': 'Scapholunate angle = [] degrees. Capitolunate angle = [] degrees.',
    'No scoliosis.': 'Cobb angle = [] degrees.',
    # Peter, 2026-11-30: "add a cardiothoracic ratio blank to the chest radiographs".
    'Normal heart size and mediastinal contours.': 'Normal heart size and mediastinal contours. Cardiothoracic ratio = [].',
    'Normal acetabular coverage and version.': 'Lateral centre-edge angle = [] degrees. Alpha angle = [] degrees.',
}
# Echocardiogram (Peter, 2026-11-30: "add measurement blanks to the echocardiogram template"): its normal lines
# with a blank for each measurement an echocardiogram reports. The added wording is authored here.
ECHO = {
    'Normal left ventricular size, wall thickness and systolic function.':
        ['Normal left ventricular size, wall thickness and systolic function.',
         'LVEDD = [] mm. LVESD = [] mm. IVSd = [] mm. LVPWd = [] mm. Ejection fraction = [] %.'],
    'Normal diastolic function.': ["Normal diastolic function. E/A = []. E/e' = []."],
    'Normal right ventricular size and systolic function.': ['Normal right ventricular size and systolic function. TAPSE = [] mm.'],
    'Normal left atrial size.': ['Normal left atrial size. Left atrial volume index = [] mL/m².'],
    'Trileaflet aortic valve without stenosis or regurgitation.':
        ['Trileaflet aortic valve without stenosis or regurgitation. Peak velocity = [] m/s. Mean gradient = [] mmHg.'],
    'Normal mitral leaflets without stenosis or regurgitation.':
        ['Normal mitral leaflets without stenosis or regurgitation. E velocity = [] m/s. Mean gradient = [] mmHg.'],
    'Normal tricuspid valve without significant regurgitation.':
        ['Normal tricuspid valve without significant regurgitation. Tricuspid regurgitation velocity = [] m/s.'],
    'Normal pulmonary valve without significant regurgitation.':
        ['Normal pulmonary valve without significant regurgitation. Peak velocity = [] m/s.'],
    'Normal calibre aortic root and ascending aorta.': ['Normal calibre aortic root and ascending aorta. Aortic root = [] mm. Ascending aorta = [] mm.'],
    'Normal IVC size with normal respiratory variation.': ['Normal IVC size with normal respiratory variation. IVC = [] mm.'],
    'Normal estimated pulmonary artery systolic pressure.': ['Estimated pulmonary artery systolic pressure = [] mmHg.'],
}
SPINE['cardiology.echocardiography'] = list(ECHO.items())
# CT angiograms (Peter, 2026-11-30: "add measurement blanks to the CT angiogram templates"): the aortic and
# pulmonary artery diameters above already apply; these add the stenosis, the CAD-RADS category and the RV/LV ratio.
SPINE['ct.angiogram-carotids'] = [
    ('Right carotid: no plaque or stenosis.', ['Right carotid: no plaque or stenosis. Internal carotid stenosis = [] % (NASCET).']),
    ('Left carotid: no plaque or stenosis.', ['Left carotid: no plaque or stenosis. Internal carotid stenosis = [] % (NASCET).'])]
SPINE['mri.angiogram-carotids'] = SPINE['ct.angiogram-carotids']  # Peter, the same day: the MR angiograms too
SPINE['ra.ct-coronary'] = [('Coronary arteries: no plaque or stenosis.', ['Coronary arteries: no plaque or stenosis. CAD-RADS = [].'])]
SPINE['ra.pulmonary-hypertension'] = [('Normal right heart size.', ['Normal right heart size. RV/LV ratio = [].'])]
# Fluoroscopy and the remaining studies (Peter, 2026-11-30: "add measurement blanks to the fluoroscopy templates
# and all others"): the same rule for a study that is neither a radiograph nor a CT or an MRI.
OTHER_MEASURES = {
    'Normal anorectal angle at rest and squeeze.': 'Anorectal angle = [] degrees at rest, [] degrees on squeeze.',
    'Normal pelvic floor descent.': 'Pelvic floor descent = [] mm.',
    'No penetration or aspiration (PAS 1).': 'No penetration or aspiration. Penetration-aspiration scale = [].',
    'Normal bladder filling and outline.': 'Normal bladder filling and outline. Bladder capacity = [] mL.',
    'Normal bladder outline.': 'Normal bladder outline. Bladder capacity = [] mL.',
    'Complete bladder emptying.': 'Complete bladder emptying. Post-void residual = [] mL.',
    'Normal small bowel transit.': 'Normal small bowel transit. Transit time to the caecum = [] min.',
    'Quantitative values within normal limits.': 'Quantitative value = [].',
}

# One format for every rapid text (Peter, the same day: "bring uniformity in standard and format to all
# templates"), which tests/test_report_structures.py holds every study to:
#   - sentences, one to a line, each ending in a full stop;
#   - a measurement reads "<what> = [] <unit>." (his kidney and lobe sentences, "measures [] mm", are the one other form);
#   - negatives in the singular ("No focal lesion"), millilitres as mL;
#   - a whole-body study names each region on a line of its own, ending in a colon;
#   - one free line, a lone [], and it is the last line.


def uniform(text):
    """The lines with the free line last; a region of a whole-body study, which is not a sentence, ends in a colon."""
    return [line if line.endswith('.') else line + ':' for line in text if line != '[]'] + ['[]']


# Procedures (Peter, 2026-11-30: "bring uniformity to the procedure templates too"): a procedure's note in the same
# format, its routine record already written, with a blank for what is counted or measured.
PROCEDURE_MEASURES = {
    'Specimens sent for histology.': 'Needle gauge = []. Number of specimens = []. Specimens sent for histology.',
    'Straw-coloured ascites drained and sent for analysis.': 'Straw-coloured ascites drained and sent for analysis. Volume drained = [] mL.',
    'Clear CSF obtained and sent for analysis.': 'Clear CSF obtained and sent for analysis. Opening pressure = [] cm H2O.',
}
# MRI prostate (Peter, 2026-11-30: "bring uniformity to mri prostate and bone densitometry too"): the department's
# own draft gives way to the one format; its volume, PSA density and PI-RADS category are blanks.
SPINE['ra.mri-prostate'] = [('Normal prostate size.', ['Prostate volume = [] mL. PSA density = [] ng/mL².']),
                            ('Normal bladder and rectum.', ['Normal bladder and rectum.', 'PI-RADS = [].'])]
OWN_TEXT = {'dxa.bone-densitometry'}  # written in the same format by densitometry_dictation_20261120.py
NOT_PERFORMED = set(json.loads((ROOT / 'data' / 'radiology' / 'prism-titles.json').read_text())['not_performed_studies'])


def rapid(identifier, item):
    """Whether the study's dictation lines are rapid text written by this script."""
    return identifier in IDENTIFIERS or (identifier not in OWN_TEXT and identifier not in NOT_PERFORMED)


def lines(identifier, item):
    """The study's rapid text: his own, or for the remaining studies the template's normal report and a free line."""
    if identifier in TEXT:
        return uniform(TEXT[identifier])
    normal = radproof_export.findings(item, identifier in radproof_export.MULTI_REGION)
    for old, new in MEASURES.get(identifier, []):
        normal[normal.index(old):normal.index(old) + 1] = [new] if new else []  # a missing line is an error
    if rt.acquisition_heading(identifier, item):
        normal = [CT_MRI_MEASURES.get(line, line) for line in normal]
    if item['radiograph']:
        normal = [XR_MEASURES.get(line, line) for line in normal]
    elif not rt.acquisition_heading(identifier, item):
        normal = [OTHER_MEASURES.get(line, line) for line in normal]
    normal = [PROCEDURE_MEASURES.get(line, line) for line in normal]
    for old, new in SPINE.get(identifier, []):
        normal[normal.index(old):normal.index(old) + 1] = new
    return uniform(normal)


def draft(identifier, item):
    """His lines as one paragraph under the study name."""
    # A draft needs an acquisition line; only a CT or an MRI prints it, and a radiograph has none of its own.
    return {'title': item['title'], 'technique': item.get('technique', {}).get('normal', 'Radiograph.'),
            'findings': ['\n'.join(lines(identifier, item))]}


def block(value):
    findings = ',\n'.join('          ' + json.dumps(line, ensure_ascii=False) for line in value['findings'])
    return ('      "dictation": {\n'
            f'        "title": {json.dumps(value["title"], ensure_ascii=False)},\n'
            f'        "technique": {json.dumps(value["technique"], ensure_ascii=False)},\n'
            '        "findings": [\n' + findings + '\n        ]\n      },\n')


def rewrite(text):
    """A library file with the dictation text of each of its studies above written in."""
    templates = json.loads(text)['templates']
    for identifier, item in templates.items():
        if not rapid(identifier, item):
            continue
        opening = f'    "{identifier}": {{\n'
        start = text.index(opening) + len(opening)
        # The template's own title line, at its indent: an earlier draft, if any, lies before it and is replaced.
        title = text.index('\n      "title": ', start - 1) + 1
        text = text[:start] + block(draft(identifier, templates[identifier])) + text[title:]
    return text


def main():
    changed = 0
    for path in sorted(LIBRARY.glob('*.json')):
        before = path.read_text(encoding='utf-8')
        after = rewrite(before)
        for identifier, item in json.loads(after)['templates'].items():
            rt.validate(identifier, item)
        if after != before:
            path.write_text(after, encoding='utf-8')
            changed += 1
    print(f'{changed} library files rewritten')


if __name__ == '__main__':
    main()
