"""Restore the exact pre-handheld shell for prior release checks."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/handheld-controls/runtime-inverse.json'
PIN = '85775e3d7d722feacc13b3c789aafc87ae275dd9778d64b86d5a4feab362972a'


def before_handheld_bytes(path, raw):
    if str(path) not in {'web/app.js', 'web/index.html', 'primer/server.py'}:
        return raw
    from tools.ipad_layout_compatibility import before_ipad_layout_bytes
    raw = before_ipad_layout_bytes(path, raw)
    return _restore(path, raw, PROOF, PIN)
