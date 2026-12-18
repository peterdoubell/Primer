import hashlib
import json
from pathlib import Path

from tools.aortic_classification_compatibility import before_aortic_classification_bytes
from tools.report_print_compatibility import PROOF, before_graz_row_link, before_report_print_bytes

ROOT = Path(__file__).resolve().parents[1]


def test_only_the_reviewed_print_action_is_reversed_for_historical_checks():
    files = json.loads(PROOF.read_text())
    assert set(files) == {'web/app.js', 'web/radiology-structured.js'}
    from tools.family_profiles_compatibility import before_family_profiles_bytes
    for path, record in files.items():
        # The newer family-profiles link is undone first, as the chain does.
        current = before_family_profiles_bytes(path, (ROOT / path).read_bytes())
        original = before_report_print_bytes(path, current)
        assert hashlib.sha256(before_graz_row_link(path, before_aortic_classification_bytes(path, current))).hexdigest() == record['after']
        assert hashlib.sha256(original).hexdigest() == record['before']
        assert before_report_print_bytes(path, original) == original
        assert before_report_print_bytes(path, current + b'\n') == current + b'\n'
