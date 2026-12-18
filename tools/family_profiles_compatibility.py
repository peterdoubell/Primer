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
PIN = "c5c545f37011fa1b874ab57e84067f03a1f4cd5ad15141808015373544d4762e"
PATHS = frozenset(["primer/server.py", "web/app.js", "tests/test_api.py",
                   "tests/test_hosted_safety.py"])


def before_family_profiles_bytes(path, raw):
    from tools.handheld_compatibility import before_handheld_bytes
    raw = before_handheld_bytes(path, raw)
    if str(path) == 'primer/server.py':
        from tools.voice_agent_compatibility import before_voice_agent_bytes
        raw = before_voice_agent_bytes(path, raw)
    if str(path) not in PATHS:
        return raw
    return _restore(path, raw, PROOF, PIN)
