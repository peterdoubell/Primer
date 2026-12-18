"""Talk with the book: a spoken conversation through an ElevenLabs agent.

The agent itself is defined in data/voice/agent.json and pushed to ElevenLabs
with tools/push_voice_agent.py. It only accepts sessions signed with this
server's ELEVENLABS_API_KEY, so the key never reaches JavaScript: the page asks
POST /api/voice/session for a short-lived signed URL and the page's context,
then talks to ElevenLabs directly over that one WebSocket.

What leaves the machine, and the page says so before the microphone opens: the
reader's voice and the conversation, the title and a passage of the page, the
reader's first name and their reading level. Nothing from the learning record.
It is gated on the same reader-owned switch as the remote tutor
(``tutor_remote_ok``): a key in the environment is not a child's consent.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
AGENT_FILE = ROOT / "data" / "voice" / "agent.json"
PAGE = ROOT / "web" / "voice" / "index.html"
ENV_FILE = ROOT / ".env"
KEY = "ELEVENLABS_API_KEY"
SIGNED_URL_ENDPOINT = "https://api.elevenlabs.io/v1/convai/conversation/get-signed-url"

# The page's own policy: the app's CSP plus the one host the conversation uses.
# Audio worklets are served from /source-media/voice/vendor, so script-src stays 'self'.
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self' wss://api.elevenlabs.io https://api.elevenlabs.io; "
    "media-src 'self' blob:; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'self'"
)

DISCLOSURE = ("Talking sends your voice and this conversation to ElevenLabs, with the "
              "page's title and a passage from it, your first name and your reading "
              "level. Nothing from your learning record is sent.")

router = APIRouter()


def _host():
    from . import server
    return server


def api_key() -> str:
    """The key from the environment, else from the project's .env file.

    Read on demand rather than loaded into os.environ, so a local .env cannot
    change how anything else in the process behaves.
    """
    value = os.environ.get(KEY, "")
    if not value and ENV_FILE.is_file():
        from dotenv import dotenv_values
        value = dotenv_values(ENV_FILE).get(KEY) or ""
    return value.strip()


def agent_id() -> str:
    try:
        return json.loads(AGENT_FILE.read_text()).get("agent_id") or ""
    except (OSError, ValueError):
        return ""


def _flat(text: str, limit: int) -> str:
    """Reader- or page-supplied text as one bounded line of data."""
    text = "".join(ch if ch.isprintable() else " " for ch in (text or ""))
    return " ".join(text.split())[:limit].strip()


def register_for(prof: Optional[dict]) -> str:
    """How to speak to this reader: by their age when known, never by stage alone.

    A new reader is stage 0 at any age until placement, so stage says what they
    have shown, not how old they are.
    """
    from .tutor import REGISTERS
    age = (prof or {}).get("age")
    if isinstance(age, (int, float)) and age > 0:
        index = 0 if age < 6 else 1 if age < 10 else 2 if age < 14 else 3 if age < 18 else 4
    else:
        index = min(max(int((prof or {}).get("stage") or 2), 0), 5)
    return REGISTERS[index]


def fetch_signed_url(key: str, agent: str) -> str:
    """Ask ElevenLabs for a short-lived session URL for the agent.

    One HTTPS GET with the standard library: the ElevenLabs SDK would add about
    45 MB to a function bundle that is already near Vercel's size limit.
    """
    import urllib.parse
    import urllib.request

    url = SIGNED_URL_ENDPOINT + "?" + urllib.parse.urlencode({"agent_id": agent})
    req = urllib.request.Request(url, headers={"xi-api-key": key, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 - fixed https endpoint
        signed = json.loads(resp.read().decode("utf-8")).get("signed_url")
    parts = urllib.parse.urlsplit(signed or "")
    if parts.scheme != "wss" or parts.hostname != "api.elevenlabs.io":
        raise ValueError("unexpected signed URL from ElevenLabs")
    return signed


def page_context(node: str, title: str) -> tuple:
    """The page's title and a passage from it, looked up on the server."""
    srv = _host()
    if node:
        n = srv.curr.node(node)
        if n:
            text = n.get("kid_text") or ""
            articles = n.get("articles") or []
            if not text and articles:
                text = (srv.wiki.get_summary(articles[0]) or {}).get("extract", "")
            goal = n.get("goal") or ""
            return n.get("title") or node, " ".join(p for p in (goal, text) if p)
    if title:
        summary = srv.wiki.get_summary(title) or {}
        return title, summary.get("extract", "")
    return "", ""


class SessionIn(BaseModel):
    node: str = Field("", max_length=120)
    title: str = Field("", max_length=300)


@router.get("/voice", include_in_schema=False)
def voice_page():
    return FileResponse(PAGE, media_type="text/html", headers={
        "Content-Security-Policy": CSP,
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        # The page asks for the microphone; nothing else may.
        "Permissions-Policy": "microphone=(self), camera=()",
    })


VENDOR_DIR = ROOT / "web/voice/vendor"
VENDOR_FILES = frozenset({
    "elevenlabs-client.iife.js",
    "libsamplerate.worklet.js",
    "worklets/audioConcatProcessor.js",
    "worklets/rawAudioProcessor.js",
})


@router.get("/source-media/voice/vendor/{asset:path}", include_in_schema=False)
def voice_vendor(asset: str):
    """The vendored browser client, for local runs.

    On Vercel these files are static assets (vercel.json) and never reach the
    function, which is close to its 225 MB size limit.
    """
    if asset not in VENDOR_FILES:
        return JSONResponse({"detail": "Not found"}, status_code=404)
    return FileResponse(VENDOR_DIR / asset, media_type="text/javascript", headers={
        "Cache-Control": "public, max-age=3600",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/api/voice/session")
def voice_session(body: SessionIn, request: Request) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    key, agent = api_key(), agent_id()
    if not key or not agent:
        return JSONResponse({"error": "voice is not set up on this installation"},
                            status_code=503, headers=headers)
    srv = _host()
    prof = srv.learner.get_profile(reader_id=srv.current_reader(request))
    if not prof:
        return JSONResponse({"error": "no profile"}, status_code=400, headers=headers)
    if not srv._tutor_remote_allowed(prof):
        return JSONResponse({"error": "remote help is switched off", "disclosure": DISCLOSURE},
                            status_code=403, headers=headers)

    lesson_title, excerpt = page_context(body.node.strip(), body.title.strip())
    name = _flat(prof.get("name") or "", 60)
    variables = {
        "reader_name": name,
        "reader_greeting": (", " + name) if name else "",
        "lesson_title": _flat(lesson_title, 300) or "this page",
        "lesson_excerpt": _flat(excerpt, 2500) or "(none)",
        "register": register_for(prof),
    }

    try:
        signed_url = fetch_signed_url(key, agent)
    except Exception:
        srv.log.exception("ElevenLabs signed URL request failed")
        return JSONResponse({"error": "could not reach ElevenLabs"}, status_code=502, headers=headers)
    return JSONResponse({"signed_url": signed_url, "dynamic_variables": variables,
                         "disclosure": DISCLOSURE}, headers=headers)
