"""Recover the reviewed paste, working-editor handoff and blank-label formatting changes."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/report-working-draft/runtime-inverse.json'
PIN = '25373a93bae4478439941d17774930c145e94c4a6cf02dc77907d203d3a85cf6'


def before_gallbladder_panel_links(path, raw):
    from tools.lung_rads_review_compatibility import before_lung_rads_review_bytes
    raw = before_lung_rads_review_bytes(path, raw)
    if str(path) != 'web/radiology-structured.js':
        return raw
    proof = PROOF.parent.parent / 'gallbladder-report-panels/runtime-inverse.json'
    return _restore(path, raw, proof, '345c80a083bb366ebf563fa3052ed067e24e07702a950b6bcc26de1424d8bb51')


def before_working_draft_bytes(path, raw):
    from tools.lung_rads_review_compatibility import before_lung_rads_review_bytes
    raw = before_lung_rads_review_bytes(path, raw)
    from tools.liver_biliary_link_compatibility import before_liver_biliary_link_bytes
    raw = before_liver_biliary_link_bytes(path, raw)  # the newer link is peeled first
    raw = before_gallbladder_panel_links(path, raw)
    if str(path) not in {'web/app.js', 'web/radiology-structured.js'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
