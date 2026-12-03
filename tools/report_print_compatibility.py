"""Remove the report-only print controls from the exact reviewed reader revisions."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/report-print/runtime-inverse.json'
PIN = '5bd3fcf1d0cb00995814359794217b994ad9e23a6567c1f1b6273d10f5c8adc5'


def before_report_print_bytes(path, raw):
    if str(path) not in {'web/app.js', 'web/radiology-structured.js'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
