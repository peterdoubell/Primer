"""Restore the exact shell before the iPad Pro layout for prior release checks."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/ipad-layout/runtime-inverse.json'
PIN = 'a9ff768eb3c16c9eebc8f8deec0376668c1347c3267445d9ab04811f2c3c4df8'


def before_ipad_layout_bytes(path, raw):
    if str(path) != 'web/app.js':
        return raw
    return _restore(path, raw, PROOF, PIN)
