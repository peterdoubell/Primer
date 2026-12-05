"""Recover the app script from before the biliary reader was linked from the liver investigations (2026-11-30).

The link adds ``ra.liver-masses`` and ``ra.liver-lirads`` to the investigations whose page shows the biliary reader's
card. Older compatibility checks restore historical bytes of ``web/app.js``. This link runs first and removes exactly
the recorded lines, and only from the exact bytes recorded in the receipt. Any other change leaves the file untouched
here, so it still fails the checks further down the chain.
"""
from pathlib import Path

from tools.colonvessels_compatibility import _restore
from tools.report_print_compatibility import before_report_print_bytes

PROOF = Path(__file__).resolve().parents[1] / 'docs/liver-biliary-reader-link-20261130/runtime-inverse.json'
PIN = '6e7b38675d5bab25447e1000a67e8067b9bc7ed7e0c6a1c26968ffa29b610290'


def before_liver_biliary_link_bytes(path, raw):
    if str(path) != 'web/app.js':
        return raw
    return _restore(path, before_report_print_bytes(path, raw), PROOF, PIN)
