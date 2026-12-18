"""Restore the exact pre-handheld shell for prior release checks."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/handheld-controls/runtime-inverse.json'
PIN = '18c6d826df76977ec4f9ef33df9d8f9d095529edfd67997474885e518ca23302'


def before_handheld_bytes(path, raw):
    if str(path) not in {'web/app.js', 'web/index.html', 'primer/server.py'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
