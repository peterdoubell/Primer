"""Remove only the two lines that register the voice-agent router (2026-12-17)."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/voice-agent/runtime-inverse.json'
PIN = 'c5ad18c2ae54c78be357c69406c5df24d98ec47498b9fe638a81f91cefaa572b'


def before_voice_agent_bytes(path, raw):
    if str(path) != 'primer/server.py':
        return raw
    return _restore(path, raw, PROOF, PIN)
