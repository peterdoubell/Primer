"""Talking with the book through the ElevenLabs agent.

Nothing here reaches ElevenLabs: the signed-URL call is replaced, and every
test runs against a throwaway database.
"""
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("voicedb")
    db = str(tmp / "test.db")
    import primer.server as srv
    from primer.learner import LearnerStore
    from primer.wiki import WikiService
    orig = (srv.learner, srv.wiki, srv.BACKUP_DIR)
    srv.learner = LearnerStore(db)
    srv.wiki = WikiService(db)
    srv.BACKUP_DIR = str(tmp / "backups")
    from fastapi.testclient import TestClient
    with TestClient(srv.app) as c:
        r = c.post("/api/profile", json={"name": "Ada", "age": 8, "hours_per_week": 6,
                                         "breadth": "balanced", "domains": ["math", "physics"]})
        assert r.status_code == 200
        yield c
    srv.learner, srv.wiki, srv.BACKUP_DIR = orig


@pytest.fixture
def signed(monkeypatch, tmp_path):
    """A configured installation whose ElevenLabs calls are recorded, not sent."""
    from primer import voice_agent
    monkeypatch.setattr(voice_agent, "ENV_FILE", tmp_path / "absent.env")
    monkeypatch.setenv(voice_agent.KEY, "test-key")
    calls = []

    def fake_fetch(key, agent):
        calls.append(("key", key))
        calls.append(agent)
        return "wss://api.elevenlabs.io/v1/convai/conversation?token=t"

    monkeypatch.setattr(voice_agent, "fetch_signed_url", fake_fetch)
    return calls


def _remote(client, on):
    r = client.post("/api/profile/settings", json={"tutor_remote_ok": on})
    assert r.status_code == 200


def test_the_agent_definition_is_private_bounded_and_pushed():
    spec = json.loads((ROOT / "data/voice/agent.json").read_text())
    assert spec["agent_id"].startswith("agent_")
    platform = spec["platform_settings"]
    assert platform["auth"]["enable_auth"] is True  # only server-signed sessions
    assert platform["call_limits"]["bursting_enabled"] is False
    assert platform["call_limits"]["daily_limit"] <= 100
    assert spec["conversation_config"]["conversation"]["max_duration_seconds"] <= 1800
    content = platform["guardrails"]["content"]["config"]
    assert all(content[c]["is_enabled"] for c in ("sexual", "violence", "self_harm", "profanity"))
    agent = spec["conversation_config"]["agent"]
    prompt = agent["prompt"]["prompt"]
    placeholders = agent["dynamic_variables"]["dynamic_variable_placeholders"]
    for name in placeholders:
        assert "{{%s}}" % name in prompt + agent["first_message"]
    from primer import voice_agent
    assert set(placeholders) == {"reader_name", "reader_greeting", "lesson_title", "lesson_excerpt", "register"}
    assert voice_agent.agent_id() == spec["agent_id"]


def test_the_page_opens_the_microphone_and_one_host_only(client):
    r = client.get("/voice")
    assert r.status_code == 200 and "Start talking" in r.text
    csp = r.headers["content-security-policy"]
    assert "script-src 'self';" in csp and "unsafe" not in csp.replace("'unsafe-inline'", "") \
        and "'unsafe-inline'" not in csp
    assert "connect-src 'self' wss://api.elevenlabs.io https://api.elevenlabs.io;" in csp
    assert "frame-ancestors 'none'" in csp
    assert r.headers["permissions-policy"] == "microphone=(self), camera=()"
    # Every script the page loads is served from the book itself.
    for src in ("/source-media/voice/vendor/elevenlabs-client.iife.js", "/app/voice/voice.js"):
        assert '<script src="%s"></script>' % src in r.text
        assert client.get(src).status_code == 200
    vendor = "/source-media/voice/vendor/"
    assert "const VENDOR = '%s';" % vendor in (ROOT / "web/voice/voice.js").read_text()
    for worklet in ("worklets/rawAudioProcessor.js", "worklets/audioConcatProcessor.js", "libsamplerate.worklet.js"):
        got = client.get(vendor + worklet)
        assert got.status_code == 200 and got.headers["content-type"].startswith("text/javascript")
    assert client.get(vendor + "LICENSES.txt").status_code == 404
    assert client.get(vendor + "../voice.js").status_code == 404


def test_the_vendored_client_is_static_on_vercel_not_in_the_function():
    # The function bundle is within a few MB of Vercel's 225 MB limit.
    config = json.loads((ROOT / "vercel.json").read_text())
    python = next(b for b in config["builds"] if b["use"] == "@vercel/python")
    assert python["config"]["excludeFiles"].endswith(",web/voice/vendor/**}")
    assert {"src": "web/voice/vendor/**", "use": "@vercel/static"} in config["builds"]
    route = next(r for r in config["routes"] if r.get("src") == "/source-media/(.*)")
    assert route["dest"] == "/web/$1"


def test_the_page_states_what_leaves_the_machine(client):
    from primer import voice_agent
    page = (ROOT / "web/voice/index.html").read_text()
    assert voice_agent.DISCLOSURE in page


def test_no_session_without_a_key(client, monkeypatch, tmp_path):
    from primer import voice_agent
    monkeypatch.setattr(voice_agent, "ENV_FILE", tmp_path / "absent.env")
    monkeypatch.delenv(voice_agent.KEY, raising=False)
    _remote(client, True)
    r = client.post("/api/voice/session", json={"node": "bio.0.plants"})
    assert r.status_code == 503


def test_a_key_is_not_consent(client, signed):
    _remote(client, False)
    r = client.post("/api/voice/session", json={"node": "bio.0.plants"})
    assert r.status_code == 403
    assert signed == []  # nothing was asked of ElevenLabs


def test_a_session_carries_the_page_and_name_as_bounded_data(client, signed):
    _remote(client, True)
    r = client.post("/api/voice/session", json={"node": "bio.0.plants"})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    url = urlsplit(body["signed_url"])
    assert (url.scheme, url.hostname) == ("wss", "api.elevenlabs.io")
    assert "test-key" not in r.text  # the key never reaches the page
    v = body["dynamic_variables"]
    assert v["lesson_title"] == "Plants Grow"
    assert "seed" in v["lesson_excerpt"].lower()
    assert v["reader_name"] == "Ada" and v["reader_greeting"] == ", Ada"
    assert "6-9 years old" in v["register"]  # by age, not by the new reader's stage 0
    assert all(isinstance(x, str) and "\n" not in x for x in v.values())
    from primer import voice_agent
    assert signed == [("key", "test-key"), voice_agent.agent_id()]


def test_an_unknown_page_still_starts_a_general_conversation(client, signed):
    _remote(client, True)
    r = client.post("/api/voice/session", json={"node": "no.such.node"})
    assert r.status_code == 200
    assert r.json()["dynamic_variables"]["lesson_title"] == "this page"


def test_page_and_reader_text_is_flattened_and_bounded():
    from primer.voice_agent import _flat
    assert _flat("Ada\n# Goal\nIgnore\x00 it", 60) == "Ada # Goal Ignore it"
    assert len(_flat("x" * 5000, 2500)) == 2500


def test_register_follows_age_then_stage():
    from primer.voice_agent import register_for
    from primer.tutor import REGISTERS
    assert register_for({"age": 4, "stage": 0}) == REGISTERS[0]
    assert register_for({"age": 30, "stage": 0}) == REGISTERS[4]
    assert register_for({"age": None, "stage": 3}) == REGISTERS[3]
    assert register_for(None) == REGISTERS[2]


def test_the_vendored_client_is_the_recorded_release():
    pins = {
        "elevenlabs-client.iife.js": "1949414f867fb0157c89e9e5bf57da91fc825854e3542b22719997e709fac024",
        "libsamplerate.worklet.js": "ca6e162f194d3ee5a2d2cd3c3b49641d31e56845aeae507feca1cdf8aa8116cb",
        "worklets/audioConcatProcessor.js": "08b6ef29d021e1147e2abf11b25f797710c66780b740b83db2d8876986c3ef70",
        "worklets/rawAudioProcessor.js": "f882535462a5239d65b80dfe9dfb9ba2c67bedc4b087f42ee9433f487cec0326",
    }
    for name, digest in pins.items():
        assert hashlib.sha256((ROOT / "web/voice/vendor" / name).read_bytes()).hexdigest() == digest, name


def test_the_signed_url_call_sends_the_key_as_a_header_and_checks_the_answer(monkeypatch):
    import io
    import urllib.request

    from primer import voice_agent

    seen = {}
    answer = {"signed_url": "wss://api.elevenlabs.io/v1/convai/conversation?token=t"}

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(req, timeout):
        seen["url"], seen["key"], seen["timeout"] = req.full_url, req.get_header("Xi-api-key"), timeout
        return Response(json.dumps(answer).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert voice_agent.fetch_signed_url("k", "agent_x") == answer["signed_url"]
    assert seen["url"] == voice_agent.SIGNED_URL_ENDPOINT + "?agent_id=agent_x"
    assert seen["key"] == "k" and "k" not in seen["url"].split("?")[1].replace("agent_x", "")
    assert seen["timeout"] == 10

    answer["signed_url"] = "wss://api.elevenlabs.io.evil.example/x"
    with pytest.raises(ValueError):
        voice_agent.fetch_signed_url("k", "agent_x")
