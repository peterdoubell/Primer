"""Restore the exact pre-handheld shell for prior release checks."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/handheld-controls/runtime-inverse.json'
PIN = '793e3f00f3b2ba47949d432c88a81cd52eebc5c57242f044a4f8413ec8645a61'


def before_handheld_bytes(path, raw):
    if str(path) not in {'web/app.js', 'web/index.html', 'primer/server.py'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
