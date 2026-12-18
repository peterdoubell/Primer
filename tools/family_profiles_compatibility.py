"""Recover the exact front end and backend from before family profiles (2026-12-17).

Family profiles replace the password door and Google sign-in in
``primer/server.py`` and the Account page's identity card in ``web/app.js``,
and change the tests of that door in ``tests/test_hosted_safety.py`` and
``tests/test_api.py``. The family tiers that follow (the owner reads the
whole book, other adults all but radiology plus a Feedback page, children
the modules for ages 3 to 13) change the same two runtime files and are
undone by the same proof.
Older compatibility checks restore historical bytes of both files, so this
link undoes exactly those changes, and only from the exact current bytes
recorded in ``docs/family-profiles/runtime-inverse.json``. Any other change to
either file leaves it untouched here, so it still fails the checks further
down the chain. It is applied first by the newest link of each file
(``before_report_print_bytes``, ``before_medseg_liver_bytes`` and
``before_glioblastoma_bytes``, which the language-computation link calls
first for the two test files).
"""
from pathlib import Path

from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / "docs/family-profiles/runtime-inverse.json"
PIN = "3c326864ec60876233cc59b502988f74b29d4abbe063299e13f312131bdbbc41"
PATHS = frozenset(["primer/server.py", "web/app.js", "tests/test_api.py",
                   "tests/test_hosted_safety.py"])


def before_family_profiles_bytes(path, raw):
    if str(path) not in PATHS:
        return raw
    return _restore(path, raw, PROOF, PIN)
