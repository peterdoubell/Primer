"""The iPad Pro layout is distinct from the handheld evidence before it."""
import hashlib
import json
from pathlib import Path

from tools.handheld_compatibility import PROOF as HANDHELD_PROOF, before_handheld_bytes
from tools.ipad_layout_compatibility import PROOF, before_ipad_layout_bytes

ROOT = Path(__file__).resolve().parents[1]


def test_ipad_layout_restores_exactly_and_rejects_unrelated_edits():
    files = json.loads(PROOF.read_bytes())
    assert set(files) == {'web/app.js'}
    row = files['web/app.js']
    current = (ROOT / 'web/app.js').read_bytes()
    assert hashlib.sha256(current).hexdigest() == row['after']
    previous = before_ipad_layout_bytes('web/app.js', current)
    assert hashlib.sha256(previous).hexdigest() == row['before']
    assert before_ipad_layout_bytes('web/app.js', previous) == previous
    assert before_ipad_layout_bytes('web/app.js', current + b'foreign') == current + b'foreign'
    assert before_ipad_layout_bytes('web/index.html', current) == current
    # Earlier release checks reach the shell before both changes in one step.
    handheld = json.loads(HANDHELD_PROOF.read_bytes())['web/app.js']
    assert row['before'] == handheld['after']
    assert hashlib.sha256(before_handheld_bytes('web/app.js', current)).hexdigest() == handheld['before']


def test_ipad_layout_is_offered_and_styled():
    app = (ROOT / 'web/app.js').read_text(encoding='utf-8')
    css = (ROOT / 'web/handheld.css').read_text(encoding='utf-8')
    assert "['ipad-pro-12', 'iPad Pro · 12.9″ second screen']" in app
    assert "'ipad-pro-12': 1366" in app
    assert 'html[data-handheld="ipad-pro-12"]' in css
