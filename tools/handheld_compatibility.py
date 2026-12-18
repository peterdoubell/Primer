"""Restore the exact pre-handheld shell for prior release checks."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/handheld-controls/runtime-inverse.json'
PIN = 'a7cd55a299381bb4153ae9ed8de7276b859bfff62ce051afb9f303b875567fc4'


def before_handheld_bytes(path, raw):
    if str(path) not in {'web/app.js', 'web/index.html', 'primer/server.py'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
