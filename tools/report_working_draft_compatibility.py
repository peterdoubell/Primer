"""Recover the reviewed paste, working-editor handoff and blank-label formatting changes."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore
from tools.aortic_classification_compatibility import before_aortic_classification_bytes
from tools.report_print_compatibility import before_report_print_bytes

PROOF = Path(__file__).resolve().parents[1] / 'docs/report-working-draft/runtime-inverse.json'
PIN = '25373a93bae4478439941d17774930c145e94c4a6cf02dc77907d203d3a85cf6'


def before_lumbar_mri_contrast_bytes(path, raw):
    if str(path) not in {'web/radiology-structured.js', 'primer/descriptor_reporting.py', 'data/radiology/anatomic-neuro.json'}:
        return raw
    if str(path) == 'primer/descriptor_reporting.py':
        raw = before_aortic_classification_bytes(path, raw)
    proof = PROOF.parent.parent / 'lumbar-mri-reporting-requirements/contrast-inverse.json'
    return _restore(path, raw, proof, '7d05e458125fa3f3485586a9bb55b4d3b4e17831646ddc7a6ed913a95463f229')


def before_additional_report_row_sources(path, raw):
    if str(path) == 'web/radiology-structured.js':
        raw = before_report_print_bytes(path, raw)
    raw = before_lumbar_mri_contrast_bytes(path, raw)
    if str(path) in {'web/radiology-structured.js', 'primer/descriptor_reporting.py'}:
        proof = PROOF.parent.parent / 'lumbar-ct-report/runtime-inverse.json'
        raw = _restore(path, raw, proof, 'd4d90f230dff010e7cbcd281884d1727e9dd77695b674aa8a02a95b742f020f3')
    if str(path) != 'web/radiology-structured.js':
        return raw
    proof = PROOF.parent.parent / 'renal-report-sources/runtime-inverse.json'
    return _restore(path, raw, proof, 'ee4ead8a59e30f00763b97f57ca85886cca3d332ab3cfd650972bddddb1a0c1c')


def before_gallbladder_panel_links(path, raw):
    raw = before_additional_report_row_sources(path, raw)
    if str(path) != 'web/radiology-structured.js':
        return raw
    proof = PROOF.parent.parent / 'gallbladder-report-panels/runtime-inverse.json'
    return _restore(path, raw, proof, '345c80a083bb366ebf563fa3052ed067e24e07702a950b6bcc26de1424d8bb51')


def before_working_draft_bytes(path, raw):
    from tools.liver_biliary_link_compatibility import before_liver_biliary_link_bytes
    raw = before_liver_biliary_link_bytes(path, raw)  # the newer link is peeled first
    raw = before_gallbladder_panel_links(path, raw)
    if str(path) not in {'web/app.js', 'web/radiology-structured.js'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
