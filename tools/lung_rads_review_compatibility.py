"""Recover only the exact reviewed Lung-RADS changes for older provenance checks."""
import hashlib
import json
from pathlib import Path
PROOF = Path(__file__).resolve().parents[1] / 'docs/lung-rads-2026/runtime-inverse.json'
PIN = '83df7f36936cb6e6674a55e1a97839aae0dd5bfb2c24a1246ffaf601b15c86dc'

def before_lung_rads_review_bytes(path, raw):
    proof = PROOF.read_bytes()
    if hashlib.sha256(proof).hexdigest() != PIN:
        raise ValueError('Lung-RADS review inverse changed')
    record = json.loads(proof).get(str(path))
    if not record or hashlib.sha256(raw).hexdigest() != record['after']:
        return raw
    lines = raw.decode().splitlines(keepends=True)
    for change in reversed(record['changes']):
        start, end = change['start'], change['end']
        if ''.join(lines[start:end]) != change['after']:
            raise ValueError('Lung-RADS review inverse mismatch')
        lines[start:end] = change['before'].splitlines(keepends=True)
    restored = ''.join(lines).encode()
    if hashlib.sha256(restored).hexdigest() != record['before']:
        raise ValueError('Lung-RADS review changed unrelated bytes')
    return restored
