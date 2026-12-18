"""Remove only the voice-agent additions: two router lines in server.py and
the static delivery of its vendored browser client in vercel.json (2026-12-18)."""
from pathlib import Path
from tools.colonvessels_compatibility import _restore

PROOF = Path(__file__).resolve().parents[1] / 'docs/voice-agent/runtime-inverse.json'
PATHS = frozenset(['primer/server.py', 'vercel.json'])
PIN = '64035f482f3cc57fea7320bdb4be172e460e9f13731ac35e68915cd491f8753e'


def before_voice_agent_bytes(path, raw):
    if str(path) not in PATHS:
        return raw
    return _restore(path, raw, PROOF, PIN)
