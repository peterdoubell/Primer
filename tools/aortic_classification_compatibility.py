"""Restore the exact runtime predating the acute-aortic classification check."""
from pathlib import Path

from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/acute-aortic-classification/runtime-inverse.json'
PIN = '3179d4ca2397ce7aafe23f5631d0fc55ced4811bcd53f2d7eb9816382f9b68ac'


def before_aortic_classification_bytes(path, raw):
    if str(path) not in {'web/radiology-structured.js', 'primer/descriptor_reporting.py', 'primer/reporting_bridge.py'}:
        return raw
    return _restore(path, raw, PROOF, PIN)
