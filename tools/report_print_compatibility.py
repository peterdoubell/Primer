"""Remove the report-only print controls from the exact reviewed reader revisions."""
import hashlib
from pathlib import Path
from tools.colonvessels_compatibility import _restore
from tools.aortic_classification_compatibility import before_aortic_classification_bytes

PROOF = Path(__file__).resolve().parents[1] / 'docs/report-print/runtime-inverse.json'
PIN = '5bd3fcf1d0cb00995814359794217b994ad9e23a6567c1f1b6273d10f5c8adc5'


def before_graz_row_link(path, raw):
    if str(path) == 'web/radiology-structured.js' and hashlib.sha256(raw).hexdigest() == 'e74ab813a4f05200432f1575a5c54d8e2e6e4cc0d34632928db3011c8f4016eb':
        raw = raw.replace(b" 'ra.thoracic-aorta-measurement',", b'', 1)
    if str(path) != 'web/radiology-structured.js' or hashlib.sha256(raw).hexdigest() != 'ea40f5a14943b46bd01862fe1052d440edd09b4d05a7dab1482fb35fdcbdc905':
        return raw
    restored = raw.replace(b" 'ra.ct-acute-aortic-syndrome',", b'', 1)
    if hashlib.sha256(restored).hexdigest() != '6e577be520db3eb347b460ec3d9a7c5174b2fb672f96b8c1a1610d06a6cecc89':
        raise ValueError('Aortic report registration changed unrelated editor code')
    return restored


def before_report_print_bytes(path, raw):
    # Newer link for the front end: family profiles (2026-12-17).
    from tools.family_profiles_compatibility import before_family_profiles_bytes
    raw = before_family_profiles_bytes(path, raw)
    if str(path) not in {'web/app.js', 'web/radiology-structured.js'}:
        return raw
    if str(path) == 'web/radiology-structured.js':
        raw = before_aortic_classification_bytes(path, raw)
        raw = before_graz_row_link(path, raw)
    return _restore(path, raw, PROOF, PIN)
