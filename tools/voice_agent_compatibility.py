"""Remove only the voice-agent additions: two router lines in server.py and
the static delivery of its vendored browser client in vercel.json (2026-12-18)."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/voice-agent/runtime-inverse.json'
PATHS = frozenset(['primer/server.py', 'vercel.json'])
PIN = '2c4b54ada45b2cde878f8cb7248fcf9f5c428b6393bda75570e4138678d82e8a'


def before_voice_agent_bytes(path, raw):
    from tools.handheld_compatibility import before_handheld_bytes
    raw = before_handheld_bytes(path, raw)
    if str(path) not in PATHS:
        return raw
    return _restore(path, raw, PROOF, PIN)
