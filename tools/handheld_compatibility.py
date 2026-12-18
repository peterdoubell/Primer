"""Restore the exact pre-handheld shell for prior release checks."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/handheld-controls/runtime-inverse.json'
PIN = '0610829fd8b8241acb70dc50d5c31cdc2024a37ef0d03c32edfb9ff566f3c448'


def before_handheld_bytes(path, raw):
    if str(path) not in {'web/app.js', 'web/index.html', 'primer/server.py'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
