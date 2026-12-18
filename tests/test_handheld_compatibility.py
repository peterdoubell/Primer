"""Handheld layout and input changes are distinct from previous evidence."""
import hashlib
import json
from pathlib import Path

from tools.handheld_compatibility import PROOF, before_handheld_bytes


def test_handheld_changes_restore_exactly_and_reject_unrelated_edits():
    files = json.loads(PROOF.read_bytes())
    assert set(files) == {'web/app.js', 'web/index.html', 'primer/server.py'}
    for path, row in files.items():
        current = (Path(__file__).resolve().parents[1] / path).read_bytes()
        assert hashlib.sha256(current).hexdigest() == row['after']
        previous = before_handheld_bytes(path, current)
        assert hashlib.sha256(previous).hexdigest() == row['before']
        assert before_handheld_bytes(path, previous) == previous
        assert before_handheld_bytes(path, current + b'foreign') == current + b'foreign'
