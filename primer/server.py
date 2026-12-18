"""The Primer server: one FastAPI app binding content, curriculum, learner,
practice, quizzes, tutor and pacing into a single interactive book.
"""

import asyncio
import base64
import binascii
import contextvars
import datetime
import hashlib
import hmac
import json
import logging
import math
import os
import random
import re
import secrets
import threading
import time
import urllib.parse
import uuid
from contextlib import asynccontextmanager
from html import escape as _escape
from typing import Dict, List, Literal, Optional

import httpx
from fastapi import FastAPI, Body, Request
from fastapi.responses import (JSONResponse, Response, FileResponse, HTMLResponse,
                               RedirectResponse)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import access, library, practice, quiz, store, tutor
from . import profiles as profiles_mod
from . import sittings as sittings_mod
from . import story as story_mod
from .curriculum import Curriculum, framework_digest
from .learner import (LearnerStore, STAGE_NAMES, STAGE_SPAN, STAGE_TITLES,
                      _end_of_tomorrow, _local_day, _remove_backup,
                      usable_reading_seconds)
from .pacing import roadmap, instructional_rate
from .render import rewrite_article
from .wiki import WikiService, ROOT

# A single-user app rarely needs to untangle interleaved requests, but this
# one runs under asyncio with more than one browser tab open at once being
# the normal case (roadmap open in one, quiz in another) — two requests'
# logs can and do interleave. A short id carried through every log line let
# in one request separates from every other without threading it through
# each call site by hand.
_request_id_var = contextvars.ContextVar("request_id", default="-")


class _RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = _request_id_var.get()
        return True


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s [%(request_id)s]: %(message)s",
    handlers=[logging.StreamHandler()],
)
for _h in logging.getLogger().handlers:
    _h.addFilter(_RequestIdFilter())
log = logging.getLogger("primer.server")

# Importing this module attaches to a real reader's record. PRIMER_DB makes
# isolation the easy thing to ask for: set it and the whole process — store,
# wiki cache, backups — lands somewhere disposable.
DB_PATH = os.environ.get("PRIMER_DB") or os.path.join(ROOT, "content", "primer.db")
BACKUP_DIR = os.environ.get("PRIMER_BACKUP_DIR") or (
    os.path.join(os.path.dirname(DB_PATH), "backups")
    if os.environ.get("PRIMER_DB") else os.path.join(ROOT, "content", "backups"))
WEB_DIR = os.path.join(ROOT, "web")
STORY_PATH = os.path.join(ROOT, "data", "story", "frame.json")

app = FastAPI(title="The Primer")
from .reporting_bridge import router as reporting_router
app.include_router(reporting_router)
from .learning_games import router as learning_games_router
app.include_router(learning_games_router)
from .voice_agent import router as voice_router
app.include_router(voice_router)


def init_services(db_path: str = None):
    """(Re)build the module's service graph against one database path.

    The factory exists so isolation is structural rather than conventional:
    tests (and any embedder) call `init_services(tmp_db)` instead of knowing
    to rebind `srv.learner` and `srv.wiki` by hand. Module-level singletons
    remain — every route reads them — but they are only ever assigned here.
    """
    global wiki, learner, curr, STORY
    db_path = db_path or DB_PATH
    wiki = WikiService(db_path)
    # Each request sees only the curriculum its reader may (primer/access.py).
    curr = access.TieredCurriculum(Curriculum())
    learner = LearnerStore(db_path)
    with open(STORY_PATH) as f:
        STORY = json.load(f)
    return wiki, curr, learner, STORY


wiki, curr, learner, STORY = init_services()


# ---------------- maintenance (backup + retention) ----------------

def _prune_backups(dest_dir: str):
    """Long-horizon retention: ~5 daily, 4 weekly, 12 monthly generations.

    Five same-week dailies protect against yesterday's mistake but not against
    a corruption noticed a month later — by then every surviving copy had
    inherited it. Grandfathered tiers keep the horizon long while the count
    stays small. This is still same-disk retention by default: a dead drive
    takes the backups with the record, and the off-disk answer remains the
    reader's own PRIMER_BACKUP_DIR choice (point it at removable or synced
    storage) — deliberately theirs to make, not the book's.
    """
    files = sorted((f for f in os.listdir(dest_dir)
                    if f.startswith("primer-") and f.endswith(".db")), reverse=True)
    # Newest copy per calendar day; same-day extras are pure redundancy.
    by_day = {}
    for f in files:
        by_day.setdefault(f[7:15], f)          # "YYYYMMDD" from primer-YYYYMMDD-HHMMSS.db
    days = sorted(by_day, reverse=True)
    keep = set(by_day[d] for d in days[:5])    # daily tier
    weekly, monthly = {}, {}
    for d in days[5:]:
        try:
            iso = time.strptime(d, "%Y%m%d")
        except ValueError:
            keep.add(by_day[d])                # unparseable: never delete blind
            continue
        week = "{}-{:02d}".format(*datetime.date(
            iso.tm_year, iso.tm_mon, iso.tm_mday).isocalendar()[:2])
        month = d[:6]
        # Newest day wins each bucket — days iterate newest-first, so first in.
        weekly.setdefault(week, by_day[d])
        monthly.setdefault(month, by_day[d])
    keep.update(list(weekly.values())[:4])
    keep.update(list(monthly.values())[:12])
    for f in files:
        if f not in keep:
            # Sidecar-aware: this removed only the `.db` and left the -wal/-shm
            # beside it, so every rotated-out generation leaked two files that
            # nothing would ever collect.
            _remove_backup(os.path.join(dest_dir, f))


def backup_status() -> dict:
    """Where the backups are, and whether they would survive this disk dying.

    The retention policy above is careful and the off-disk escape hatch exists,
    but PRIMER_BACKUP_DIR only helps a reader who already knows to look for it
    — which is nobody who has not read the source. So the same-disk fact is
    reported: once in the startup log, and as a field on /api/state that a UI
    can surface without asking the server anything new.

    "Off-disk" is decided by comparing filesystem device ids, not by whether
    the env var is set. Pointing PRIMER_BACKUP_DIR at another folder on the
    same drive is exactly the move that feels like safety and is not, and a
    check that congratulated it would be worse than no check.
    """
    if store.using_turso():
        return {
            "dir": None,
            "copies": 0,
            "configured_by_env": bool(os.environ.get("PRIMER_BACKUP_DIR")),
            "off_disk": True,
            "env_var": "PRIMER_BACKUP_DIR",
            "mode": "managed_remote",
            "advice": (
                "The learner record is stored remotely in Turso; local file "
                "backups do not apply. Use Turso recovery or exports for an "
                "independent copy."
            ),
        }

    dest = os.path.abspath(BACKUP_DIR)
    configured = bool(os.environ.get("PRIMER_BACKUP_DIR"))
    off_disk = None                      # unknown until both paths exist
    try:
        db_dev = os.stat(os.path.dirname(os.path.abspath(DB_PATH)) or ".").st_dev
        probe = dest if os.path.isdir(dest) else (os.path.dirname(dest) or ".")
        off_disk = os.stat(probe).st_dev != db_dev
    except OSError:
        pass
    try:
        copies = len([f for f in os.listdir(dest)
                      if f.startswith("primer-") and f.endswith(".db")])
    except OSError:
        copies = 0
    return {
        "dir": dest,
        "copies": copies,
        "configured_by_env": configured,
        "off_disk": off_disk,
        "env_var": "PRIMER_BACKUP_DIR",
        "mode": "local_file",
        # Plain sentence, written once, so the log line, the API and any UI
        # that renders it all say the same thing.
        "advice": (
            "Backups are on the same drive as the learner record — a failed "
            "drive loses both. Set PRIMER_BACKUP_DIR to a path on removable "
            "or synced storage to keep a copy off this disk."
            if off_disk is False else
            "Backups are on a different drive from the learner record."
            if off_disk else
            "Backup location could not be checked against the record's drive."
        ),
    }


def _run_maintenance_once(learner_store=None, backup_dir=None):
    """Run one retention pass, using only operations the backend supports."""
    # A lifespan binds its own store and directory. A finishing backup must
    # not follow later module-global replacements into a different database.
    active_learner = learner if learner_store is None else learner_store
    active_dir = BACKUP_DIR if backup_dir is None else backup_dir
    if active_learner.get_profile() is None:
        return
    dest = None
    if not store.using_turso():
        # Retention is ours, not the store's flat "newest N": pass a keep the
        # rotation can never hit, then apply the tiered policy in
        # _prune_backups. Remote Turso databases cannot use sqlite's local
        # online-backup API.
        dest = active_learner.backup(active_dir, keep=10 ** 6)
        if os.path.isdir(active_dir):
            _prune_backups(active_dir)
    active_learner.prune()
    if dest:
        log.info("backed up learner record to %s", os.path.basename(dest))


def _maintenance_loop(shutdown, learner_store, backup_dir):
    """Back up the irreplaceable learner record and prune old logs — at
    startup and then daily. The whole multi-year history lives in one file."""
    while not shutdown.is_set():
        try:
            _run_maintenance_once(learner_store, backup_dir)
        except Exception as exc:  # never let maintenance crash the app
            log.warning("maintenance failed: %s", exc)
        # Wait on an Event rather than sleeping: a bare sleep(24h) cannot be
        # interrupted at shutdown, and a laptop suspended overnight wakes with
        # the timer still counting down the hours it slept through, silently
        # skipping a backup day. Waking hourly and checking the clock means a
        # missed day is noticed as soon as the machine is awake again.
        target = time.time() + 24 * 3600
        while not shutdown.is_set() and time.time() < target:
            if shutdown.wait(min(3600.0, max(1.0, target - time.time()))):
                return


@asynccontextmanager
async def _lifespan(_app):
    # First-run nudge. Logged at startup rather than on the first backup so a
    # reader who has not onboarded yet — the one who can still choose where the
    # record will live — sees it too. WARNING when same-disk: this is the one
    # thing in the maintenance story that the book cannot fix for them.
    bk = backup_status()
    if bk["mode"] == "managed_remote":
        log.info("learner record -> Turso | %s", bk["advice"])
    else:
        (log.warning if bk["off_disk"] is False else log.info)(
            "backups -> %s (%d kept) | %s",
            bk["dir"], bk["copies"], bk["advice"])
    shutdown = threading.Event()
    worker = threading.Thread(target=_maintenance_loop,
                              args=(shutdown, learner, BACKUP_DIR),
                              name="primer-maintenance", daemon=True)
    worker.start()
    try:
        yield
    finally:
        shutdown.set()
        # Wake a waiting worker and allow an in-flight pass to finish, without
        # blocking the event loop or hanging server shutdown on a stuck backend.
        await asyncio.to_thread(worker.join, 5.0)
        if worker.is_alive():
            log.warning("maintenance pass still finishing after shutdown grace period")


app.router.lifespan_context = _lifespan


# A hosted book is reached by anyone who finds its URL, so every page and API
# route sits behind a profile: a name and a four-digit PIN (see "family
# profiles" below and primer/profiles.py). The setup code
# (PRIMER_ACCESS_PASSWORD) creates a hosted copy's first parent, and still
# answers as Basic auth for the deployment's own health checks, curl and CI.
# Health and the brand assets remain public and contain no reader data.
ACCESS_PASSWORD_ENV = "PRIMER_ACCESS_PASSWORD"
ACCESS_USERNAME_ENV = "PRIMER_ACCESS_USERNAME"


# The cookie the old password door set. Nothing reads it any more; signing
# out still deletes it so it does not linger in browsers that have it.
ACCESS_COOKIE = "primer_access"
SIGN_IN_PATH = "/sign-in"
PUBLIC_ASSET_PATHS = frozenset({
    "/app/apple-touch-icon.png",
    "/app/favicon-32x32.png",
    "/app/favicon.ico",
    "/app/icon-192.png",
    "/app/icon-512.png",
    "/app/icon-1024.png",
    "/app/manifest.webmanifest",
    "/app/gamepad.js",
})


def _access_accounts() -> list:
    """Every configured Basic credential as (username, password, slot).

    PRIMER_ACCESS_USERNAME/PRIMER_ACCESS_PASSWORD, then numbered pairs
    (PRIMER_ACCESS_USERNAME2/PRIMER_ACCESS_PASSWORD2, ...). These open the
    book for machines only — a Basic header is read as reader 1. People sign
    in with a profile and its PIN.
    """
    accounts = []
    base_password = os.environ.get(ACCESS_PASSWORD_ENV)
    if base_password:
        accounts.append((os.environ.get(ACCESS_USERNAME_ENV) or "primer",
                         base_password, None))
    n = 2
    while True:
        password = os.environ.get(ACCESS_PASSWORD_ENV + str(n))
        if not password:
            break
        username = os.environ.get(ACCESS_USERNAME_ENV + str(n)) or ("primer" + str(n))
        accounts.append((username, password, n))
        n += 1
    return accounts


def _safe_next(raw: Optional[str]) -> str:
    """Only ever bounce back to a path on this same book.

    A `next` that starts with `//` or carries a scheme is an open redirect
    dressed as a convenience, and control characters are header smuggling.
    """
    if not raw or not raw.startswith("/") or raw.startswith("//"):
        return "/"
    if len(raw) > 512:
        return "/"
    # Rebuilt character by character from an allowlist, and REFUSED — not
    # laundered — if anything was lost in the rebuild: a target that arrives
    # carrying a quote, an angle bracket, a CR/LF or a backslash is an attack
    # to send home with "/", not an address to tidy up and honour. What is
    # returned on success is the constructed copy, not the input, so the value
    # provably contains nothing but path characters in every context it is
    # later pasted into (the hidden form field, the Location header) — and no
    # analyser has to take html.escape on faith.
    kept = "".join(c for c in raw[1:]
                   if c.isalnum() or c in "/?=&#%-._~+,@")
    if kept != raw[1:] or kept.startswith("/"):
        return "/"
    return "/" + kept


def _wants_html(request) -> bool:
    """A person navigating, as opposed to the app's own fetch() calls."""
    return "text/html" in request.headers.get("accept", "")


def _no_store(headers: Optional[dict] = None) -> dict:
    out = {
        "Cache-Control": "no-store",
        "Content-Security-Policy": CSP,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Vary": "Authorization, Cookie",
    }
    out.update(headers or {})
    return out


def _access_challenge(status_code: int = 401) -> JSONResponse:
    """The answer for a request that is not a person: the app's own fetch().

    Deliberately no WWW-Authenticate. That header is what made the browser
    draw its own grey credential box over the book — a dialog no stylesheet
    can reach, naming a host and a port to a reader who came for a book.
    People are sent to /sign-in instead; scripts still get honest JSON, and
    a Basic header is still accepted for curl and CI.
    """
    detail = ("Authentication required" if status_code == 401
              else "Hosted access is not configured")
    return JSONResponse({"detail": detail}, status_code=status_code,
                        headers=_no_store())


# Second line of defence behind the HTML sanitizer: even if untrusted article
# markup ever slipped through, it could not load or run code. Applied as
# middleware so it covers every route — including the static mount, which would
# otherwise serve an identical, unprotected copy of the app shell.
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https://radiologyassistant.nl/assets/ "
    "https://radiologyassistant.nl/img/ https://upload.wikimedia.org/wikipedia/commons/ "
    "https://ja2lsnp9uca4bivw.public.blob.vercel-storage.com/radiology-original/traumatic-haemorrhage/ "
    "https://ja2lsnp9uca4bivw.public.blob.vercel-storage.com/radiology-original/acute-stroke/; "
    "connect-src 'self'; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


@app.middleware("http")
async def _hosted_access_guard(request, call_next):
    """Keep every reader's record private.

    A hosted copy always needs a profile session (or the Basic door), and
    fails closed when it has neither a profile nor a setup code. A local book
    needs one once anybody has made a profile or a password is configured;
    before that it opens as reader 1, as it always did.
    """
    # Starlette builds ``request.url`` from the untrusted Host header.  On
    # affected releases, a Host value containing a path can make
    # ``request.url.path`` differ from the path that ASGI actually routed.
    # Authorisation exemptions must therefore use the raw ASGI scope path.
    path = request.scope.get("path")
    # Health monitoring and inert brand/install assets disclose no reader data.
    # Keep the allowlist exact: the rest of /app contains the private client.
    if path == "/healthz" or path in PUBLIC_ASSET_PATHS:
        return await call_next(request)

    # The profile picker and the few calls it makes are the one door that
    # must open while locked out.
    if path in PROFILE_DOOR_PATHS:
        return await call_next(request)

    hosted = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
    accounts = _access_accounts()
    reader_id = _session_reader(request)
    if reader_id is None and _is_signed_in(request, accounts):
        # Health checks, curl and CI: Basic with the setup code, never a person.
        reader_id = 1
    if reader_id is None and learner.profiles.count() == 0:
        if not hosted and not accounts:
            # A local book with no password and no profiles opens as it always did.
            return await call_next(request)
        if hosted and not accounts:
            # Nobody could ever sign in: no profile exists and there is no
            # setup code to make the first parent with. Fail closed.
            return _access_challenge(503)
    if reader_id is not None:
        request.state.reader_id = reader_id
        token = access.set_viewer(lambda: learner.profiles.tier(reader_id))
        try:
            # Checked only where it can matter, so a static file or an
            # ordinary call costs no profile lookup.
            if (path.startswith(access.OWNER_ONLY_PREFIX)
                    and not access.path_allowed(access.current_tier(), path)):
                # Hidden, not forbidden: the same answer as a module that
                # does not exist.
                return JSONResponse({"error": "not found"}, status_code=404,
                                    headers=_no_store())
            response = await call_next(request)
        finally:
            access.reset_viewer(token)
        response.headers.setdefault("Vary", "Authorization, Cookie")
        return response
    if _wants_html(request) and request.method == "GET":
        # Carry the whole target across, query and all: a reader deep-linked to
        # #atlas or /api-less path should land back where they were aiming.
        query = (request.scope.get("query_string") or b"").decode("latin-1")
        wanted = path + ("?" + query if query else "")
        target = SIGN_IN_PATH + "?next=" + urllib.parse.quote(
            _safe_next(wanted), safe="/")
        return RedirectResponse(target, status_code=303, headers=_no_store())
    return _access_challenge()


def _is_signed_in(request, accounts: list) -> bool:
    """A Basic header carrying the setup code (PRIMER_ACCESS_PASSWORD, or a
    numbered PRIMER_ACCESS_PASSWORD2...) — the door for the deployment's own
    health checks, curl and CI. People never see it: they pick a profile and
    give its PIN. Every account is checked rather than stopping at the first
    match, so timing never reveals which one came close.
    """
    if not accounts:
        return False
    try:
        scheme, encoded = request.headers.get("Authorization", "").split(" ", 1)
        if scheme.lower() != "basic" or len(encoded) > 8192:
            raise ValueError
        supplied_user, supplied_password = base64.b64decode(
            encoded, validate=True).split(b":", 1)
    except (ValueError, UnicodeEncodeError, binascii.Error):
        return False
    return any(
        secrets.compare_digest(supplied_user, username.encode("utf-8"))
        and secrets.compare_digest(supplied_password, password.encode("utf-8"))
        for username, password, _slot in accounts)


# ---------------- family profiles ----------------

# Whose book this is is decided by a profile: a name, a role (parent or
# child) and a four-digit PIN — see primer/profiles.py. Choosing a profile and
# giving its PIN mints a session; the session cookie is the only thing that
# says who is reading. With no session, a local book that nobody has made
# profiles for still opens as reader 1, as it always did, and so does a
# request carrying the setup code as Basic (health checks, curl, CI).

READER_COOKIE = "primer_reader"
READER_MAX_AGE = 60 * 60 * 24 * 180      # half a year on one device
PROFILE_DOOR_PATHS = frozenset({
    SIGN_IN_PATH, "/app/profiles.js", "/app/profiles.css",
    "/api/profiles/door", "/api/profiles/setup", "/api/profiles/sign-in",
    "/api/profiles/sign-out",
})


def _session_reader(request) -> Optional[int]:
    token = request.cookies.get(READER_COOKIE, "")
    return learner.reader_for_session(token) if token else None


def current_reader(request: Request) -> int:
    """The reader whose profile this request reads and writes.

    The access guard has already resolved it for any request it let through
    with a session; without one (a local book with no profiles yet, or the
    Basic door) it is reader 1.
    """
    resolved = getattr(request.state, "reader_id", None)
    if resolved is not None:
        return resolved
    reader_id = _session_reader(request)
    return reader_id if reader_id is not None else 1


def _set_reader_cookie(response, token: str):
    response.set_cookie(
        READER_COOKIE, token, max_age=READER_MAX_AGE, httponly=True,
        samesite="lax",
        secure=bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")),
        path="/")
    return response


def _current_account(request) -> Optional[dict]:
    """The signed-in profile, or None on a book with no profiles."""
    return learner.profiles.get(current_reader(request))


def _is_parent(request) -> bool:
    account = _current_account(request)
    # No profiles at all (a local book, or the Basic door before any parent
    # exists) is the book's owner, who may change anything.
    return account is None or account["role"] == "parent"


def _profile_error(e: "profiles_mod.ProfileError") -> JSONResponse:
    # Only the message written for the reader, never the exception itself.
    return JSONResponse({"error": e.public_message}, status_code=e.status,
                        headers=_no_store())


def _parent_only() -> JSONResponse:
    return JSONResponse({"error": "Only a parent can do that."}, status_code=403,
                        headers=_no_store())


def _public_profile(p: dict) -> dict:
    return {"id": p["id"], "name": p["name"], "role": p["role"]}


def _hosted() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


@app.get("/api/profiles/door")
def profiles_door():
    """What the picker needs and nothing more: names and roles to tap."""
    people = learner.profiles.list()
    setup_needed = not people
    return JSONResponse({
        "profiles": [_public_profile(p) for p in people],
        "setup_needed": setup_needed,
        # Only a hosted copy asks for the setup code, so whoever finds the URL
        # first cannot make themselves the parent.
        "setup_code_required": setup_needed and _hosted(),
        "setup_available": not (setup_needed and _hosted()
                                and not profiles_mod.setup_code()),
    }, headers=_no_store())


class SetupIn(BaseModel):
    name: str = Field(..., max_length=200)
    pin: str = Field(..., max_length=16)
    setup_code: str = Field("", max_length=1024)


@app.post("/api/profiles/setup")
def profiles_setup(body: SetupIn):
    if _hosted():
        code = profiles_mod.setup_code()
        if not code:
            return JSONResponse({"error": "This copy has no setup code configured."},
                                status_code=503, headers=_no_store())
        if not secrets.compare_digest(body.setup_code.encode("utf-8"),
                                      code.encode("utf-8")):
            return JSONResponse({"error": "That setup code is not right."},
                                status_code=401, headers=_no_store())
    try:
        account = learner.profiles.create(body.name, "parent", body.pin,
                                          only_if_empty=True)
    except profiles_mod.ProfileError as e:
        return _profile_error(e)
    log.info("first parent profile created: reader_id=%s", account["id"])
    response = JSONResponse({"profile": _public_profile(account)}, headers=_no_store())
    return _set_reader_cookie(response, learner.create_session(account["id"]))


class PinSignInIn(BaseModel):
    id: int
    pin: str = Field(..., max_length=16)


@app.post("/api/profiles/sign-in")
def profiles_sign_in(body: PinSignInIn, request: Request):
    try:
        account = learner.profiles.verify(body.id, body.pin)
    except profiles_mod.ProfileError as e:
        log.info("profile sign-in refused: reader_id=%s status=%s", body.id, e.status)
        # A 401 here is a wrong PIN, not a missing session: the picker reads
        # the message instead of being sent back to itself.
        return _profile_error(e)
    old = request.cookies.get(READER_COOKIE, "")
    if old:
        learner.delete_session(old)
    response = JSONResponse({"profile": _public_profile(account)}, headers=_no_store())
    return _set_reader_cookie(response, learner.create_session(account["id"]))


@app.post("/api/profiles/sign-out")
def profiles_sign_out(request: Request):
    token = request.cookies.get(READER_COOKIE, "")
    if token:
        learner.delete_session(token)
    response = JSONResponse({"signed_out": True}, headers=_no_store())
    response.delete_cookie(READER_COOKIE, path="/")
    response.delete_cookie(ACCESS_COOKIE, path="/")
    return response


@app.get("/api/account")
def account(request: Request):
    me = _current_account(request)
    return {
        "reader_id": current_reader(request),
        "profiles_enabled": me is not None,
        "name": me["name"] if me else None,
        "role": me["role"] if me else "parent",
        "is_parent": me is None or me["role"] == "parent",
        "tier": access.current_tier(),
    }


class FamilyNewIn(BaseModel):
    name: str = Field(..., max_length=200)
    role: Literal["parent", "child"]
    pin: str = Field(..., max_length=16)


class FamilyEditIn(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    pin: Optional[str] = Field(None, max_length=16)


class FamilySettingsIn(BaseModel):
    speak: Optional[bool] = None
    tutor_remote_ok: Optional[bool] = None
    pronouns: Optional[Literal["she", "he"]] = None
    hours_per_week: Optional[float] = Field(None, ge=0.5, le=40)


def _progress(reader_id: int) -> dict:
    prof = learner.get_profile(reader_id=reader_id)
    with learner._conn() as c:
        last = c.execute("SELECT MAX(at) FROM events WHERE reader_id=?",
                         (reader_id,)).fetchone()
        recent_rows = c.execute(
            "SELECT node_id, first_mastered_at FROM mastery "
            "WHERE reader_id=? AND first_mastered_at IS NOT NULL AND assumed=0 "
            "ORDER BY first_mastered_at DESC LIMIT 6", (reader_id,)).fetchall()
    recent = []
    for row in recent_rows:
        node = curr.node(row[0])
        if not node:
            continue  # a module the viewing parent may not see
        recent.append({"node_id": row[0], "title": node.get("title") or row[0],
                       "at": row[1]})
    settings = (prof or {}).get("settings") or {}
    return {
        "onboarded": prof is not None,
        "age": (prof or {}).get("age"),
        "stage": STAGE_NAMES[(prof or {}).get("stage") or 0],
        "hours_per_week": (prof or {}).get("hours_per_week"),
        "xp": learner.total_xp(reader_id=reader_id),
        "xp_today": learner.xp_today(reader_id=reader_id),
        "streak_days": learner.streak_days(reader_id=reader_id),
        "mastered": learner.mastered_count(reader_id=reader_id),
        "last_active": last[0] if last else None,
        "recent": recent,
        "settings": {
            "speak": bool(settings.get("speak")),
            "tutor_remote_ok": settings.get("tutor_remote_ok") is not False,
            "pronouns": settings.get("pronouns"),
        },
    }


@app.get("/api/family")
def family(request: Request):
    if not _is_parent(request):
        return _parent_only()
    me = current_reader(request)
    return {"me": me, "owner": learner.profiles.owner_id(),
            "i_am_owner": access.current_tier() == access.OWNER, "profiles": [
        dict(_public_profile(p), locked=p["locked_until"] > time.time(),
             progress=_progress(p["id"]))
        for p in learner.profiles.list()]}


@app.post("/api/family")
def family_add(body: FamilyNewIn, request: Request):
    if not _is_parent(request):
        return _parent_only()
    try:
        account = learner.profiles.create(body.name, body.role, body.pin,
                                          created_by=current_reader(request))
    except profiles_mod.ProfileError as e:
        return _profile_error(e)
    log.info("profile added: reader_id=%s role=%s", account["id"], account["role"])
    return {"profile": _public_profile(account)}


@app.post("/api/family/{reader_id}")
def family_edit(reader_id: int, body: FamilyEditIn, request: Request):
    if not _is_parent(request):
        return _parent_only()
    if (reader_id == learner.profiles.owner_id()
            and access.current_tier() != access.OWNER):
        return JSONResponse({"error": "Only the owner can change the owner's profile."},
                            status_code=403, headers=_no_store())
    try:
        if body.name is not None:
            learner.profiles.rename(reader_id, body.name)
        if body.pin is not None:
            learner.profiles.set_pin(reader_id, body.pin)
    except profiles_mod.ProfileError as e:
        return _profile_error(e)
    account = learner.profiles.get(reader_id)
    return {"profile": _public_profile(account)}


@app.delete("/api/family/{reader_id}")
def family_delete(reader_id: int, request: Request):
    if not _is_parent(request):
        return _parent_only()
    if reader_id == current_reader(request):
        return JSONResponse({"error": "Ask another parent to remove your own profile."},
                            status_code=409, headers=_no_store())
    try:
        learner.profiles.delete(reader_id)
    except profiles_mod.ProfileError as e:
        return _profile_error(e)
    log.info("profile removed: reader_id=%s", reader_id)
    return {"deleted": reader_id}


@app.get("/api/family/{reader_id}/progress")
def family_progress(reader_id: int, request: Request):
    if not _is_parent(request):
        return _parent_only()
    account = learner.profiles.get(reader_id)
    if not account:
        return JSONResponse({"error": "No such profile."}, status_code=404)
    return dict(_public_profile(account), progress=_progress(reader_id))


@app.post("/api/family/{reader_id}/settings")
def family_settings(reader_id: int, body: FamilySettingsIn, request: Request):
    """The settings a child cannot change for themselves, changed for them."""
    if not _is_parent(request):
        return _parent_only()
    if not learner.profiles.get(reader_id):
        return JSONResponse({"error": "No such profile."}, status_code=404)
    prof = learner.get_profile(reader_id=reader_id)
    if not prof:
        return JSONResponse(
            {"error": "This profile has not opened the book yet."}, status_code=409)
    merged = dict(prof.get("settings") or {})
    for key in ("speak", "tutor_remote_ok", "pronouns"):
        if key in body.model_fields_set:
            merged[key] = getattr(body, key)
    hours = body.hours_per_week if "hours_per_week" in body.model_fields_set \
        and body.hours_per_week is not None else prof["hours_per_week"]
    learner.save_profile(prof["name"], prof["age"], hours, prof["breadth"],
                         prof["stage"], prof["domains"], merged, reader_id=reader_id)
    return {"progress": _progress(reader_id)}


# ---------------- feedback ----------------

# Adults other than the owner suggest edits; the owner answers them. See
# primer/feedback.py.

class FeedbackIn(BaseModel):
    body: str = Field(..., max_length=8000)
    node_id: Optional[str] = Field(None, max_length=200)


class FeedbackAnswerIn(BaseModel):
    status: Optional[Literal["new", "accepted", "implemented", "declined"]] = None
    note: Optional[str] = Field(None, max_length=2000)


def _feedback_view(item: dict, owner: bool) -> dict:
    node = curr.node(item["node_id"]) if item.get("node_id") else None
    out = {k: item[k] for k in ("id", "node_id", "body", "status", "note",
                                "created_at", "updated_at")}
    out["node_title"] = node["title"] if node else None
    if owner:
        out["author"] = item.get("author") or "A removed profile"
    return out


def _feedback_error(e) -> JSONResponse:
    # Only the message written for the reader, never the exception itself.
    return JSONResponse({"error": e.public_message}, status_code=e.status,
                        headers=_no_store())


@app.get("/api/feedback")
def feedback_list(request: Request):
    tier = access.current_tier()
    if tier == access.CHILD:
        return _parent_only()
    owner = tier == access.OWNER
    items = learner.feedback.all() if owner else learner.feedback.mine(current_reader(request))
    return JSONResponse({"owner": owner,
                         "items": [_feedback_view(i, owner) for i in items]},
                        headers=_no_store())


@app.post("/api/feedback")
def feedback_add(body: FeedbackIn, request: Request):
    if access.current_tier() == access.CHILD:
        return _parent_only()
    node_id = body.node_id or None
    if node_id and not curr.node(node_id):
        node_id = None  # unknown or hidden: keep the words, drop the link
    from .feedback import FeedbackError
    try:
        item = learner.feedback.add(current_reader(request), body.body, node_id)
    except FeedbackError as e:
        return _feedback_error(e)
    log.info("feedback added: id=%s reader_id=%s", item["id"], item["reader_id"])
    return JSONResponse({"item": _feedback_view(item, access.current_tier() == access.OWNER)},
                        headers=_no_store())


@app.post("/api/feedback/{feedback_id}")
def feedback_answer(feedback_id: int, body: FeedbackAnswerIn, request: Request):
    if access.current_tier() != access.OWNER:
        return JSONResponse({"error": "Only the owner answers suggestions."},
                            status_code=403, headers=_no_store())
    from .feedback import FeedbackError
    try:
        item = learner.feedback.answer(feedback_id, body.status, body.note)
    except FeedbackError as e:
        return _feedback_error(e)
    return JSONResponse({"item": _feedback_view(item, True)}, headers=_no_store())


@app.middleware("http")
async def _request_id(request, call_next):
    rid = uuid.uuid4().hex[:8]
    token = _request_id_var.set(rid)
    started = time.monotonic()
    try:
        response = await call_next(request)
        # Logged before the reset below so this line, like every log call a
        # route handler makes during the request, carries the same id.
        log.info("%s %s -> %d (%.0fms)", request.method, request.url.path,
                  response.status_code, (time.monotonic() - started) * 1000)
        response.headers["X-Request-Id"] = rid
        return response
    finally:
        _request_id_var.reset(token)


# A browser tells the server where a request came from, and the book had never
# looked. Every state-changing route is a plain same-site call with no token,
# which is exactly right for a local book — and means any page the reader has
# open in another tab could drive this API through their own browser: read the
# whole profile from GET /api/state, re-open a settled placement through
# GET /api/placement/next?recheck=true, write reading history, spend quiz
# items. On a machine bound to 127.0.0.1 the classic route in is DNS
# rebinding; on the hosted copy it is an ordinary cross-origin page.
#
# `Sec-Fetch-Site` closes the class in one place, which is why it is preferred
# here over patching individual routes: fixing the reading-log write on one
# GET leaves every other state-changing GET exactly as it was.
#
# Only `same-origin` and `none` (a typed URL, a bookmark) are the book talking
# to itself. `cross-site` is obvious; `same-site` is refused too, because for
# a book served from 127.0.0.1 another port on the same host is somebody else.
# An ABSENT header is allowed: curl, the test client, and older browsers send
# nothing, and a guard that cannot tell those from an attacker must not
# pretend it can — this raises the floor for real browsers rather than
# claiming an authentication story the book does not have.
_SAME_ORIGIN_FETCH_SITES = {"same-origin", "none"}


@app.middleware("http")
async def _cross_origin_guard(request, call_next):
    site = (request.headers.get("sec-fetch-site") or "").lower()
    if site and site not in _SAME_ORIGIN_FETCH_SITES and request.url.path.startswith("/api/"):
        log.warning("refused %s request to %s from another origin",
                    site, request.url.path)
        return JSONResponse(
            {"error": "this book answers only to its own pages"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def _security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


# ---------------- helpers ----------------

# Fields of a curriculum node that must never leave the server. `quiz` carries
# every `answer` and `explain` in the bank.
_NODE_PRIVATE = ("quiz",)
_NODE_DETAIL_ONLY = ("lesson_media", "radiology_reference", "reference", "music_study", "music_path",
                     "lesson", "learning_outcomes", "visual_spec", "model_family", "model_context")


def _public_node(node: dict, include_detail: bool = False) -> dict:
    """A node as the reader may see it. Anything that serialises a node goes
    through here — stripping the bank route by route is how keys leak. Large
    lesson plates and model copy travel only with the one opened lesson, not
    every Today card."""
    hidden = _NODE_PRIVATE if include_detail else _NODE_PRIVATE + _NODE_DETAIL_ONLY
    out = {k: v for k, v in node.items() if k not in hidden}
    out["question_count"] = len(node.get("quiz") or [])
    # Same digest the Atlas route builds, so the two surfaces file a module
    # under the same name.
    if node.get("reference"):
        out["framework"] = framework_digest(node["reference"])
    return out


def _settle_stage(current: int, target: int, own_result: Optional[int] = None) -> int:
    """The one policy for moving a reader's global stage, whoever is asking.

    Two handlers used to write this column with contradictory rules: the
    placement settle capped every move at one rung in either direction, and
    the ascension ceremony wrote `max(stage, rank)` with no cap at all over a
    lower median the board had already condemned. "At most one rung" was true
    of neither the reader nor the column, and an auditor moved a reader from
    1 to 5 with two passes on a preschool node.

    The cap is on DISTANCE FROM THE EVIDENCE, not on velocity. Downward moves
    are one rung per sitting, because a single bad paper must not rewrite a
    reading level; upward moves go straight to the target, because a reader
    whose only measurement is Forest is not a Seedling for any length of
    time — the earlier version parked exactly that reader in the pre-reader
    interface for a month of weekly re-checks. And a sitting whose own result
    is at or above the current stage never lowers it.
    """
    if target >= current:
        return target
    if own_result is not None and own_result >= current:
        return current
    return max(current - 1, target)


def _general_target(per_domain: Dict[str, int]) -> Optional[int]:
    """Median of the general fields, an even count splitting the difference."""
    measured = sorted(v for d, v in per_domain.items() if not _is_specialist(d))
    if not measured:
        return None
    n = len(measured)
    target = measured[n // 2] if n % 2 else (measured[n // 2 - 1] + measured[n // 2] + 1) // 2
    # Advanced evidence rules out a pre-reader interface even when several
    # other fields are new. It does not claim mastery in those fields.
    return max(target, 2 if max(measured) >= 4 else 0)


def _check_ascension(prof: dict, reader_id: int) -> Optional[dict]:
    """If the reader has newly opened a higher stage in any domain, record a
    stage-ascension ceremony and return it once."""
    gates = learner.gate_map(reader_id=reader_id)
    proven = learner.proven_set(reader_id=reader_id)
    # The reader's level is the lower median over the domains they CHOSE —
    # one strong domain cannot promote them, and domains they never opted
    # into are not evidence against them.
    domains = prof.get("domains") or [d["id"] for d in curr.domains]
    estimates = {d: curr.domain_stage_estimate(d, gates) for d in domains}
    # ...and every field the book has actually MEASURED, chosen or not. The
    # rank used to run over the chosen fields alone, so a history placement
    # of 0 was not evidence against a reader whose only chosen field was
    # maths, and two passes on a preschool node lifted them from 3 to 5.
    # A measurement the reader sat is evidence whether or not they opted
    # into the field afterwards.
    placed = (prof.get("settings") or {}).get("placed") or {}
    for d, v in placed.items():
        if d not in estimates:
            estimates[d] = int(v)
    # The same median the placement settle uses, over the same kind of
    # evidence, through the same writer. A rank from mastery is evidence of
    # ability and may promote; it never demotes.
    rank = _general_target(estimates) or 0
    current = int(prof["stage"] or 0)
    # Against the CURRENT stage, not against the last rank recorded. The old
    # `rank` was a high-water mark: once a placement had demoted a reader,
    # mastery could never promote them back to any stage at or below it, and
    # the only road home was another placement after a week of cooling. The
    # evidence path must always be open from below.
    if rank > current:
        settings = dict(prof.get("settings", {}))
        settings["rank"] = rank
        # Actually promote the reader: the ceremony announced a new stage, so
        # the sidebar, the UI mode and the story window must all move with it.
        learner.save_profile(prof["name"], prof["age"], prof["hours_per_week"],
                             prof["breadth"], _settle_stage(current, max(current, rank)),
                             prof["domains"], settings, reader_id=reader_id)
        info = {"stage": rank, "name": STAGE_NAMES[min(rank, 5)],
                "title": STAGE_TITLES[min(rank, 5)]}
        learner.log_event("ascension", info, reader_id=reader_id)
        return info
    return None


def _book_title(name: str) -> str:
    return story_mod.book_title(STORY, name)


def _personalize(chapter: dict, name: str,
                 pronouns: str = story_mod.DEFAULT_PRONOUNS) -> dict:
    return story_mod.personalize(chapter, name, pronouns)


def _story_cursor(prof: dict, reader_id: int, commit: bool = False):
    """The reader's chapter, whether it may turn, and what it wants — see
    primer.story for the cursor's invariants. commit=True only from a write
    endpoint: a GET must not persist."""
    return story_mod.cursor(STORY, curr, learner, prof, reader_id, commit)


def _story_needs(chapter: Optional[dict], reader_id: int) -> Optional[dict]:
    return story_mod.needs(curr, learner, chapter, reader_id)


# ---------------- profile & onboarding ----------------

class ProfileIn(BaseModel):
    # stage_for_age clamps the derived stage, but the raw numbers are written
    # to the profile as given: an age of -4 or 900 hours a week would be
    # persisted and then shown back to the reader as fact. Bound them at the
    # door, where the bad value is still just a request.
    name: str = Field("Reader", min_length=1, max_length=60)
    # 3 is the youngest reader the stage-0 material is written for; 120 is the
    # far side of plausible. The onboarding slider offers exactly this range.
    age: float = Field(8, ge=3, le=120)
    hours_per_week: float = Field(6, gt=0, le=80)
    # `breadth` was a free string written straight to the profile and read back
    # by the pacing code, which understands exactly these three words: anything
    # else was persisted verbatim and then silently treated as "balanced".
    breadth: Literal["focused", "balanced", "polymath"] = "balanced"
    # A name never tells you someone's pronouns, so the story does not guess:
    # the neutral set is the default, and the reader says otherwise if they
    # wish. Rendered by primer.story.personalize into every chapter.
    pronouns: Literal["she", "he"] = story_mod.DEFAULT_PRONOUNS
    # Checked against the real fields, for the reason `breadth` above is: an
    # id this book does not have was persisted verbatim and then silently
    # matched nothing, so the reader's day was quietly built from fewer fields
    # than they chose and nothing ever said so. A simulated reader who asked
    # for "mathematics" was given a book with no maths in it and no error
    # (tools/simulate_readers.py). `domain_stage` in SettingsIn has been
    # checked this way all along; this is the same check at the other door.
    domains: List[str] = Field(default_factory=list, max_length=32)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("a name cannot be only spaces")
        return v

    @field_validator("domains")
    @classmethod
    def _domains_exist(cls, v: List[str]) -> List[str]:
        known = {d["id"] for d in curr.domains}
        unknown = sorted(set(v) - known)
        if unknown:
            raise ValueError("no such field: %s" % ", ".join(unknown[:3]))
        return v


def _profile_view(prof: Optional[dict]) -> Optional[dict]:
    """The profile as the client sees it.

    `pronouns` is stored in settings but lifted to the top level here: it is a
    fact about the reader that the story renders with, not a UI preference the
    client can take or leave, and every client reads the profile — not the
    settings blob — to find out who the reader is.
    """
    if not prof:
        return prof
    out = dict(prof)
    out["pronouns"] = story_mod.reader_pronouns(prof)
    # Renders-with versus chose: a reader carrying a retired set, or none at
    # all, is rendered with the fallback but must still be asked. Without this
    # the client cannot tell a deliberate "she" from a defaulted one.
    out["pronouns_set"] = story_mod.pronouns_are_set(prof)
    return out


@app.get("/api/state")
def state(request: Request):
    reader_id = current_reader(request)
    profile = _profile_view(learner.get_profile(reader_id=reader_id))
    lib = wiki.library_status()
    tutor_remote = tutor.have_api_key() and _tutor_remote_allowed(profile)
    account = learner.profiles.get(reader_id)
    return {
        "profile": profile,
        "onboarded": profile is not None,
        # The family profile's own name, so onboarding can greet them by it.
        "reader_name": account["name"] if account else None,
        "reader_role": account["role"] if account else None,
        # owner, adult or child: what the shell offers (Radiology for the
        # owner, Feedback for adults). The server enforces it either way.
        "reader_tier": access.current_tier(),
        "feedback_open": (learner.feedback.open_count()
                          if access.current_tier() == access.OWNER and account else 0),
        "library": lib,
        "tutor_engine": "claude" if tutor_remote else "book",
        # Machine-readable disclosure: when true, tutor messages and article
        # excerpts leave this machine for api.anthropic.com. The UI shows it;
        # the flag also rides on every /api/tutor reply (see tutor.ask). The
        # reader can turn it off in-app via the tutor_remote_ok setting.
        "tutor_remote": tutor_remote,
        # Where the record is copied to, and whether those copies would
        # survive this drive failing. Carried on the state every client
        # already fetches so surfacing it costs the UI one field, not a round
        # trip — see backup_status() for why off_disk is a device comparison.
        "backup": backup_status(),
        "stages": [{"i": i, "name": STAGE_NAMES[i], "span": STAGE_SPAN[i],
                    "title": STAGE_TITLES[i]} for i in range(6)],
        "domains": curr.domains,
    }


@app.post("/api/profile")
def save_profile(p: ProfileIn, request: Request):
    reader_id = current_reader(request)
    existing = learner.get_profile(reader_id=reader_id)
    account = learner.profiles.get(reader_id)
    # A child sets up their own book once; after that age, pace and fields
    # are a parent's to change.
    if existing and account and account["role"] == "child":
        return _parent_only()
    if account:
        p.name = account["name"]
    # A new reader starts at the beginning. Age says how old they are, not what
    # they have been taught: placement is what moves stage above zero. Re-saving
    # an existing profile, however, is an edit to name/age/domains — it must not
    # erase the stage that placement and later progress already established.
    stage = existing["stage"] if existing else 0
    # Pronouns live in settings (that is where reader preferences live), so
    # they have to be merged rather than passed positionally — and merged onto
    # the existing settings, or re-saving a profile would wipe the reader's
    # theme and story position along with them.
    settings = dict((existing or {}).get("settings") or {})
    settings["pronouns"] = p.pronouns
    learner.save_profile(p.name, p.age, p.hours_per_week, p.breadth, stage,
                         p.domains, settings, reader_id=reader_id)
    # No assumed credit is seeded here any more, for the same reason: nothing
    # has been measured yet. Placement seeds it (see _settle), where there is
    # evidence behind it.
    log.info("profile saved: %s age=%s stage=%s breadth=%s", p.name, p.age, stage, p.breadth)
    return _profile_view(learner.get_profile(reader_id=reader_id))


# Only the reader's own preferences are writable here — `placed`, `rank` and
# `story_progress` are the book's record of what happened, never client input,
# and no field is accepted that nothing reads back. Typed values; extras are
# tolerated at the parse step (extra="allow") only so they can be refused by
# name in the response — a bare 422 would hide *which* key was the problem.
class SettingsIn(BaseModel):
    model_config = {"extra": "allow"}
    # Bounded like every other client-writable string in this file
    # (ProfileIn.name 60, TutorIn.title 300, CheckIn.answer 2000). These
    # three were the only ones without a ceiling, and they are persisted
    # into the profile, so an 8 MB string was an 8 MB row for ever.
    theme: Optional[str] = Field(None, max_length=40)
    speak: Optional[bool] = None
    reduce_motion: Optional[bool] = None
    font_scale: Optional[float] = None
    name_pronunciation: Optional[str] = Field(None, max_length=120)
    # Reader-owned privacy switch: False keeps the tutor fully local even
    # when an ANTHROPIC_API_KEY is set (see _tutor_remote_allowed).
    tutor_remote_ok: Optional[bool] = None
    # Changeable after onboarding: a reader who was mis-set, or who changes
    # how they are addressed, must not have to rebuild their profile to fix
    # the story's pronouns.
    pronouns: Optional[Literal["she", "he"]] = None
    # Per-domain override of the reader's effective level, keyed by domain
    # id. `profile.stage` remains the fallback for any domain not present
    # here, and the only value story.py and pacing.py ever fall back to when
    # this is absent entirely — see _display_stage / roadmap()'s per-domain
    # weighting.
    domain_stage: Optional[Dict[str, int]] = None

    @field_validator("domain_stage")
    @classmethod
    def _domain_stage_in_range(cls, v):
        if v is None:
            return v
        if any(not (0 <= s <= 5) for s in v.values()):
            raise ValueError("each domain's stage must be 0..5, matching STAGE_NAMES")
        # Keys are checked against the real fields, which bounds this far better
        # than a length cap would: a cap on the number of keys still admits
        # thirty-two keys of a megabyte each, whereas a domain id is a domain id.
        known = {d["id"] for d in curr.domains}
        unknown = sorted(k for k in v if k not in known)
        if unknown:
            raise ValueError("no such field: %s" % ", ".join(unknown[:3]))
        return v


READER_SETTINGS = set(SettingsIn.model_fields)
# What a child cannot change for themselves: the tutor's privacy switch,
# reading aloud, how the story addresses them, and the pace of each field.
# Theme, text size and motion stay theirs — those are comfort, not rules.
PARENT_SETTINGS = {"tutor_remote_ok", "speak", "pronouns", "name_pronunciation",
                   "domain_stage"}


@app.post("/api/profile/settings")
def save_settings(settings: SettingsIn, request: Request):
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    if not prof:
        return JSONResponse({"error": "no profile"}, status_code=400)
    rejected = sorted((settings.model_extra or {}).keys())
    if rejected:
        log.warning("refused client write to server-owned settings: %s", rejected)
    if not _is_parent(request) and settings.model_fields_set & PARENT_SETTINGS:
        return _parent_only()
    merged = dict(prof.get("settings", {}))
    merged.update({k: getattr(settings, k) for k in settings.model_fields_set
                   if k in READER_SETTINGS})
    saved = learner.save_profile(prof["name"], prof["age"], prof["hours_per_week"],
                                 prof["breadth"], prof["stage"], prof["domains"], merged,
                                 reader_id=reader_id)
    saved = _profile_view(saved)
    if rejected:
        saved = dict(saved)
        saved["refused"] = rejected
    return saved


# ---------------- articles & search ----------------

@app.get("/api/article")
def article(request: Request, title: str, simple: Optional[bool] = None,
           log_read: bool = True):
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    stage = None
    if prof:
        domain = curr.domain_for_article(title)
        domain_stage = (prof.get("settings") or {}).get("domain_stage") or {}
        stage = domain_stage.get(domain, prof["stage"]) if domain else prof["stage"]
    prefer_simple = simple if simple is not None else (stage is not None and stage <= 1)
    art = wiki.get_article(title, prefer_simple=bool(prefer_simple))
    if not art:
        remaining = wiki._live_fetch_blocked_until - time.time()
        if remaining > 0:
            return JSONResponse(
                {"error": "article temporarily unavailable", "title": title},
                status_code=503, headers={"Retry-After": str(max(1, math.ceil(remaining)))})
        return JSONResponse({"error": "not found", "title": title}, status_code=404)
    art["rendered"] = rewrite_article(art["html"], art.get("base", ""))
    del art["html"]
    if log_read:
        learner.log_reading(art["title"], reader_id=reader_id)
    return art


class ReadingTimeIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    seconds: float = Field(ge=0, le=60 * 60 * 12)


@app.post("/api/reading/time")
def record_reading_time(r: ReadingTimeIn, request: Request):
    """How long an article was actually open.

    `reading_log.seconds` has existed since the first version of the schema and
    nothing ever wrote to it: `log_reading` takes a `seconds` argument and the
    one production caller never passed one. So the column that says how long
    this reader reads has been zero for every row ever written, and anything
    built on top of it — the roadmap's measured instructional rate — was a
    documented per-reader term wired to a column nobody filled. That is the
    same defect the roadmap call site had with `deck`, one layer down.

    The number comes from the reader's own browser and is treated accordingly:
    the schema caps it, and `usable_reading_seconds` discards a row outside the
    plausible band rather than clamping it, because a clamped overnight tab is
    still a number nobody spent.
    """
    reader_id = current_reader(request)
    usable = usable_reading_seconds(r.seconds)
    if usable is None:
        return {"recorded": False}
    learner.set_reading_seconds(r.title, usable, reader_id=reader_id)
    return {"recorded": True, "seconds": usable}


@app.get("/api/summary")
def summary(title: str):
    s = wiki.get_summary(title)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    return s


@app.get("/api/search")
def search(q: str, limit: int = 14, live: bool = False):
    """`live=true` is sent only when the reader submits, not on every keystroke."""
    return {"query": q, "results": wiki.search(q, limit, live=live)}


@app.get("/api/random")
def random_article():
    return {"title": wiki.random_article()}


# Only these render inline on our own origin. Notably NOT image/svg+xml:
# Wikimedia hosts user-uploaded SVGs, which are documents that can run script.
SAFE_INLINE_MIME = {
    "image/png", "image/jpeg", "image/gif", "image/webp", "image/avif",
    "image/x-icon", "image/bmp",
}
# SVG stays out of the set above on purpose: Commons hosts user-uploaded SVG,
# and an SVG is a document that can carry script. But Wikipedia also draws
# every equation as an SVG, from a different place — the MediaWiki maths
# renderer, whose output is generated from the article's own LaTeX and is not
# user-supplied markup. Excluding that too cost the reader every formula in
# every maths article: a column of broken-image boxes.
#
# So the exception is granted by SOURCE, not by type. Only this one endpoint
# path qualifies, and the response still carries `default-src 'none'; sandbox`
# with nosniff, so even a direct visit to the proxy URL cannot run a script.
_MATH_RENDER_URL = re.compile(
    r"^https://wikimedia\.org/api/rest_v1/media/math/render/svg/[0-9a-f]+$",
    re.IGNORECASE)


def _is_math_render(url: str) -> bool:
    return bool(_MATH_RENDER_URL.match((url or "").strip()))
ASSET_HEADERS = {
    "Cache-Control": "public, max-age=604800",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
}


def _safe_asset_response(data: bytes, mime: str, allow_svg: bool = False) -> Response:
    base = (mime or "").split(";")[0].strip().lower()
    if allow_svg and base == "image/svg+xml":
        return Response(content=data, media_type=base, headers=ASSET_HEADERS)
    if base in SAFE_INLINE_MIME:
        return Response(content=data, media_type=base, headers=ASSET_HEADERS)
    # Anything else (SVG, HTML, unknown) is never rendered inline on our origin.
    headers = dict(ASSET_HEADERS)
    headers["Content-Disposition"] = "attachment"
    return Response(content=data, media_type="application/octet-stream", headers=headers)


@app.get("/api/image")
def image(url: str):
    got = wiki.proxy_image(url)
    if not got:
        return Response(status_code=404)
    data, mime = got
    return _safe_asset_response(data, mime, allow_svg=_is_math_render(url))


@app.get("/zim/{archive_id}/{path:path}")
def zim_asset(archive_id: str, path: str):
    arc = wiki.archive_by_id(archive_id)
    if not arc:
        return Response(status_code=404)
    got = arc.get_entry_raw(path)
    if not got:
        return Response(status_code=404)
    data, mime = got
    base = (mime or "").split(";")[0].strip().lower()
    if base in ("text/css",):  # ZIM stylesheets are safe and needed for layout
        return Response(content=data, media_type=base, headers=ASSET_HEADERS)
    return _safe_asset_response(data, mime)


# ---------------- curriculum ----------------

def _access_basis(node, gates, proven):
    """Name assumed prerequisites without calling the open lesson mastered."""
    if not curr.unlocked(node, gates, proven):
        return "locked"
    if any(gates.get(p, 0) >= 0.999 and p not in proven for p in node.get("prereqs", [])):
        return "assumed_prerequisites"
    return "open"


@app.get("/api/curriculum")
def curriculum(request: Request):
    reader_id = current_reader(request)
    graph = curr.annotated_graph(learner.gate_map(reader_id=reader_id),
                                 learner.proven_set(reader_id=reader_id))
    gates = learner.gate_map(reader_id=reader_id)
    proven = learner.proven_set(reader_id=reader_id)
    ever = learner.ever_proven_set(reader_id=reader_id)
    credited = learner.credited_set(reader_id=reader_id)
    stale = learner.assumed_stale_set(reader_id=reader_id)
    for n in graph["nodes"]:
        nid = n["id"]
        n["proven"] = nid in proven
        n["ever_proven"] = nid in ever
        # `assumed` means credited without ever being earned — age placement or a
        # placement check. A node the reader genuinely proved and has since let
        # fade is `faded`, and saying "assumed" about it erased the difference
        # between work they did and a guess about how old they are.
        n["faded"] = n["ever_proven"] and not n["proven"]
        # Read from `credited` rather than `mastered`: the latter is freshness-
        # gated, so expired placement credit stopped being *any* of the four
        # words instead of becoming the fifth one. `assumed_stale` is what the
        # book says out loud when it re-locks a lesson the reader was placed
        # past — "your placement credit has expired", not silence.
        n["assumed"] = nid in credited and not n["proven"] and not n["ever_proven"]
        n["assumed_stale"] = nid in stale
        n["access_basis"] = _access_basis(curr.nodes[nid], gates, proven)
    return graph


@app.get("/api/curriculum/mathematics/illustrations")
def mathematics_illustrations():
    """The complete, deliberately small catalogue behind the image dashboard.

    Lesson detail is intentionally not reused here: a node contains its quiz
    bank, reading list and interactive-model instructions as well as its plate.
    Projecting an explicit record keeps this browse-all surface useful without
    turning it into a second, much larger curriculum graph (or another place an
    answer key could escape).
    """
    ranked = []
    for authored_order, node in enumerate(curr.nodes.values()):
        if node["domain"] != "math":
            continue
        plates = [entry for entry in node.get("lesson_media", [])
                  if entry.get("kind") == "illustration"]
        # The dashboard promises one explanatory plate for every mathematics
        # lesson.  Failing closed makes a future missing or duplicate plate a
        # content error, not a quietly misleading coverage number.
        if len(plates) != 1:
            raise RuntimeError("{} has {} mathematics illustrations; expected 1".format(
                node["id"], len(plates)))
        plate = plates[0]
        ranked.append((node["stage"], authored_order, {
            "lesson_id": node["id"],
            "title": node["title"],
            "stage": node["stage"],
            "stage_name": STAGE_NAMES[node["stage"]],
            "goal": node["goal"],
            "media_id": plate["id"],
            "src": plate["src"],
            "srcset": plate["srcset"],
            "alt": plate["alt"],
            "caption": plate["caption"],
            "width": plate["width"],
            "height": plate["height"],
        }))
    illustrations = [record for _, _, record in sorted(
        ranked, key=lambda item: (item[0], item[1]))]
    return {"domain": "math", "count": len(illustrations),
            "illustrations": illustrations}


@app.get("/api/curriculum/visuals")
def curriculum_visuals():
    """Return the complete, answer-free catalogue of lesson visuals.

    The full curriculum graph also carries quiz banks, reading metadata and
    adaptive state.  The gallery needs none of that: this deliberately small
    projection exposes one record per explanatory plate and interactive model
    while keeping model props and every assessment field out of the response.
    """
    domain_names = {domain["id"]: domain["name"] for domain in curr.domains}
    domain_counts = {
        domain["id"]: {
            "id": domain["id"],
            "name": domain["name"],
            "illustrations": 0,
            "models": 0,
            "items": 0,
        }
        for domain in curr.domains
    }
    items = []
    illustration_count = 0
    model_count = 0
    for node in curr.nodes.values():
        plates = [entry for entry in node.get("lesson_media", [])
                  if entry.get("kind") == "illustration"]
        # The global gallery promises exact lesson coverage.  As with the
        # original mathematics endpoint, a future omission must fail loudly
        # instead of quietly lowering the number printed in the interface.
        if not plates:
            raise RuntimeError("{} has no explanatory illustration".format(node["id"]))
        domain_id = node["domain"]
        common = {
            "lesson_id": node["id"],
            "lesson_title": node["title"],
            "domain": domain_id,
            "domain_name": domain_names[domain_id],
            "stage": node["stage"],
            "stage_name": STAGE_NAMES[node["stage"]],
            "goal": node["goal"],
        }
        for plate in plates:
            items.append(dict(common, **{
                "kind": "illustration",
                "media_id": plate["id"],
                "src": plate["src"],
                "srcset": plate["srcset"],
                "alt": plate["alt"],
                "caption": plate["caption"],
                "long_description": plate.get("long_description"),
                "width": plate["width"],
                "height": plate["height"],
            }))
            illustration_count += 1
            domain_counts[domain_id]["illustrations"] += 1
            domain_counts[domain_id]["items"] += 1
        for model in (entry for entry in node.get("lesson_media", [])
                      if entry.get("kind") == "model"):
            items.append(dict(common, **{
                "kind": "model",
                "media_id": model["id"],
                "title": model["title"],
                "instructions": model["instructions"],
                "renderer": model["renderer"],
            }))
            model_count += 1
            domain_counts[domain_id]["models"] += 1
            domain_counts[domain_id]["items"] += 1

    return {
        "counts": {
            "lessons": len(curr.nodes),
            "illustrations": illustration_count,
            "models": model_count,
            "items": len(items),
        },
        "domains": list(domain_counts.values()),
        "items": items,
    }


@app.get("/api/radiology/modules")
def radiology_reference_index():
    """A small reporting index, independent of learning progression and quizzes."""
    from .radiology_catalog import index
    from .reporting_bridge import with_descriptor_investigations
    return with_descriptor_investigations(index(curr))


@app.get("/api/radiology/modules/{node_id}")
def radiology_reporting_reference(node_id: str):
    """Reporting content without quiz keys, mastery gating or live wiki fetching."""
    from .radiology_catalog import detail, resolve
    from .report_templates import with_quick_report
    investigation = resolve(node_id)
    if not investigation:
        from .reporting_bridge import descriptor_variant, descriptor_variant_detail, with_structured_form
        variant = descriptor_variant(node_id)
        if variant and (not variant.get('base_investigation_id') or resolve(variant['base_investigation_id'])):
            from .source_native_inspectors import references as native_inspectors
            regional = resolve(variant['base_investigation_id']) if variant.get('base_investigation_id') else None
            response = descriptor_variant_detail(variant, regional)
            inspectors = native_inspectors().get(node_id)
            if inspectors:
                response['radiology_reference']['source_native_inspectors'] = inspectors
            return with_quick_report(with_structured_form(response))
        return JSONResponse({"error": "no such radiology module"}, status_code=404)
    from .reporting_bridge import with_structured_form
    return with_quick_report(with_structured_form(detail(curr, investigation)))


@app.get("/api/curriculum/node/{node_id}")
def curriculum_node(node_id: str, request: Request):
    reader_id = current_reader(request)
    node = curr.node(node_id)
    if not node:
        return JSONResponse({"error": "no such node"}, status_code=404)
    gates = learner.gate_map(reader_id=reader_id)
    proven = learner.proven_set(reader_id=reader_id)
    out = _public_node(node, include_detail=True)
    out["mastery"] = round(learner.mastery_map(reader_id=reader_id).get(node_id, 0), 2)
    out["mastered"] = node_id in learner.mastered_set(reader_id=reader_id)
    out["proven"] = node_id in learner.proven_set(reader_id=reader_id)
    out["ever_proven"] = node_id in learner.ever_proven_set(reader_id=reader_id)
    out["faded"] = out["ever_proven"] and not out["proven"]
    out["assumed"] = (node_id in learner.credited_set(reader_id=reader_id) and not out["proven"]
                      and not out["ever_proven"])
    out["assumed_stale"] = node_id in learner.assumed_stale_set(reader_id=reader_id)
    out["mastery_detail"] = learner.mastery_detail(node_id, reader_id=reader_id,
                                                      passes_needed=_evidence_bar(node).get("passes_needed", 2))
    out["unlocked"] = curr.unlocked(node, gates, learner.proven_set(reader_id=reader_id))
    out["access_basis"] = _access_basis(node, gates, proven)
    if not out["unlocked"] and not out["mastered"]:
        out["unlock_requirements"] = curr.unlock_requirements(node, gates, proven)
    # Two-way tissue: a lesson should say which chapter it opens.
    prof = learner.get_profile(reader_id=reader_id)
    if prof:
        cur, progress, _ = _story_cursor(prof, reader_id)
        if cur and cur.get("leads_to") == node_id:
            needs = _story_needs(cur, reader_id) or {}
            out["opens_chapter"] = {"title": cur["title"], "number": progress + 1}
            out["passes_needed"] = needs.get("passes_needed")
    cards = []
    for title in node["articles"][:6]:
        # The local lesson, illustrations and models must not depend on a
        # live Wikipedia summary. A cold/overloaded upstream previously held
        # this entire response for several serial summary + article fetches.
        try:
            s = wiki.get_cached_summary(title)
        except Exception as exc:
            # Optional decoration must not hide the authored lesson when its
            # separate cache is unavailable or being migrated.
            log.info("optional article-card cache unavailable: %s", exc.__class__.__name__)
            s = None
        cards.append({"title": title, "summary": (s or {}).get("extract", "")[:280],
                      "thumb": (s or {}).get("thumbnail", "")})
    out["article_cards"] = cards
    return out


@app.get("/api/curriculum/node/{node_id}/navigation")
def curriculum_node_navigation(node_id: str, request: Request):
    """The small, explicit projection used by the reader's lesson navigator.

    An article title cannot identify its lesson: more than a hundred readings
    belong to multiple nodes, occasionally in different fields.  The route's
    node id is authoritative, and this endpoint turns it into enough context to
    orient and navigate without shipping the full curriculum graph, lesson
    media, practice instructions, or any answer-bank material.
    """
    reader_id = current_reader(request)
    node = curr.node(node_id)
    if not node:
        return JSONResponse({"error": "no such node"}, status_code=404)
    domain = next((d for d in curr.domains if d["id"] == node["domain"]), None)
    if not domain:  # The loader guarantees this; keep the HTTP boundary total.
        return JSONResponse({"error": "no such domain"}, status_code=404)

    gates = learner.gate_map(reader_id=reader_id)
    proven = learner.proven_set(reader_id=reader_id)
    mastered = learner.mastered_set(reader_id=reader_id)
    lessons = []
    for sibling in curr.nodes.values():
        if sibling["domain"] != node["domain"]:
            continue
        lessons.append({
            "id": sibling["id"],
            "title": sibling["title"],
            "stage": sibling["stage"],
            "stage_name": STAGE_NAMES[sibling["stage"]],
            "section": sibling.get("section", ""),
            "unlocked": curr.unlocked(sibling, gates, learner.proven_set(reader_id=reader_id)),
            "mastered": sibling["id"] in mastered,
        })
    return {
        "domain": {"id": domain["id"], "name": domain["name"],
                   "icon": domain.get("icon", "")},
        "current": {
            "id": node["id"], "title": node["title"], "goal": node.get("goal", ""),
            "stage": node["stage"], "stage_name": STAGE_NAMES[node["stage"]],
            "section": node.get("section", ""), "articles": node.get("articles", []),
        },
        "lessons": lessons,
    }


def _shuffled(question: dict) -> dict:
    """Return a copy with its options reordered.

    Authored items are written answer-first, so serving them verbatim lets a
    test-wise reader score by always picking A. Order is randomised on every
    serve — the answer is matched by value, never by position.
    """
    q = dict(question)
    choices = list(q.get("choices") or [])
    if len(choices) > 1:
        random.shuffle(choices)
        q["choices"] = choices
    # The same reasoning reaches an order item's `items`, and it had been left
    # out. An author writes the steps down in the order they happen — that is
    # the only sane way to write them — so serving them verbatim lets the
    # reader tap left to right and score full marks without knowing the
    # sequence at all. The corpus carried no authored order items when this
    # was found, so nothing was exploitable yet; it would have become
    # exploitable with the first one written. Shuffled here rather than
    # trusted to every future author remembering to scramble by hand.
    items = list(q.get("items") or [])
    if len(items) > 1 and q.get("kind") == "order":
        shuffled = items[:]
        # An order item with two steps has a 50% chance of shuffling to itself,
        # and a fair shuffle may return the identity for any length. Reroll a
        # few times rather than shipping the answer as the starting position.
        for _ in range(8):
            random.shuffle(shuffled)
            if shuffled != items:
                break
        q["items"] = shuffled
    return q


# The sitting store lives in primer.sittings; see that module for the rules a
# sitting obeys (persistence across restarts, single use, TTL). The aliases
# keep this module's historical names, which the tests use.
_SERVED_LIMIT = sittings_mod.SERVED_LIMIT
_SERVED_TTL = sittings_mod.SERVED_TTL
# Sync endpoints run in a threadpool, so two submissions of the same paper can
# be in flight at once. Claiming a paper must be one indivisible step or the
# single-use rule holds only by luck of scheduling.
_SERVED_LOCK = threading.Lock()


def _SittingStore():
    """A sitting store bound to whatever learner store the module holds NOW —
    rebinding `learner` (init_services, tests) rebinds the sittings with it."""
    return sittings_mod.SittingStore(lambda: learner.db_path)


# Served quizzes are remembered here so scoring never trusts a client-supplied
# answer key. Bounded, short-lived, and — since a restart must not void an
# open paper — persisted alongside the rest of the learner record.
_SERVED = _SittingStore()


def _fingerprint(q: dict) -> str:
    """A stable identity for an item across servings.

    Options are shuffled at serve time and ids are per-paper, so the prompt plus
    the key is what actually identifies the question.
    """
    raw = (str(q.get("prompt", "")) + "\x00" + str(q.get("answer", ""))).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _remember(questions: list, purpose: str, subject: str, reader_id: int) -> str:
    """Remember a served paper, bound to what it was issued for and to who it
    was issued to.

    The purpose/subject binding matters: without it a token from a trivial
    counting drill can be redeemed as a graduate-level quiz, or as a stage-5
    placement pass — a paper is only ever valid for the exact thing it was
    handed out for. The reader binding matters the same way across readers: a
    token is unguessable (128 bits), but this is the check that makes that a
    defence in depth rather than the only thing standing between one reader's
    open sitting and another's.
    """
    token = secrets.token_urlsafe(12)
    now = time.time()
    with _SERVED_LOCK:
        _SERVED[token] = {"questions": [dict(q) for q in questions], "at": now,
                          "purpose": purpose, "subject": subject, "committed": {},
                          "issued_at": now, "reader_id": reader_id}
        # Papers were only ever evicted by the size cap, so a token minted months
        # ago stayed redeemable as long as the book had been quiet. A paper is a
        # sitting, and a sitting does not last a day.
        _SERVED.sweep(now)
    return token


def _final_answers(entry: dict, submitted: list) -> list:
    """The answers that count.

    Immediate feedback teaches, but it also shows the key — so whatever the
    reader committed to at feedback time is what gets graded, no matter what
    they send at submit time. Without this, a reader (or a script) can walk the
    paper with blank answers, collect every key, and hand in a perfect sheet.
    """
    committed = entry.get("committed") or {}
    if not committed:
        return submitted
    out = list(submitted)
    for i, q in enumerate(entry["questions"]):
        if q.get("id") in committed:
            first = committed[q["id"]]["answer"]
            while len(out) <= i:
                out.append("")
            out[i] = first
    return out


def _public(questions: list) -> list:
    """The copy that goes over the wire. The answer key never leaves the book —
    otherwise the reader's device holds the marking scheme."""
    out = []
    for q in questions:
        pub = {k: v for k, v in q.items()
               if k not in ("answer", "keywords", "ephemeral", "explain")}
        out.append(pub)
    return out


def _live_paper(token: str):
    """The served paper behind this token if it is still a live sitting.

    Expiry lives here, in one place, because two entry points consult the
    same papers and only one of them used to check: `_recall` (redeeming a
    finished paper) enforced the TTL, while `/api/quiz/check` (marking one
    item mid-sitting) read `_SERVED` directly and enforced nothing. Since
    papers are only swept when a new one is minted or one is recalled, a
    quiet book let an expired paper keep marking items — revealing each
    answer and burning each missed item for a week — right up until the
    submit its sibling then refused with a 409. The sitting was lost and
    the node's bank was spent for it.

    Callers still differ in what they do next: `_recall` claims the paper
    (single use), a mid-sitting check leaves it in place.
    """
    entry = _SERVED.get(token or "")
    if entry is None:
        return None
    if time.time() - entry["at"] > _SERVED_TTL:
        _SERVED.pop(token, None)
        log.info("paper %s expired unredeemed", (token or "")[:6])
        return None
    return entry


def _recall(token: str, purpose: str, subject: str, reader_id: int):
    """The server's own copy of a served paper, or None.

    There is deliberately NO fallback to a client-supplied copy: the token is
    caller-controlled, so any fallback can be forced simply by omitting it —
    which is exactly how an earlier version of this was defeated. Tokens are
    single-use, and are only honoured for the purpose, subject and reader they
    were issued against. A paper minted before this reader check existed
    carries no "reader_id" key at all; it defaults to reader 1 rather than
    None so it stays redeemable by the one reader every such paper was ever
    actually issued to.
    """
    with _SERVED_LOCK:
        entry = _live_paper(token)
        if entry is None:
            return None
        if (entry["purpose"] != purpose or entry["subject"] != subject
                or entry.get("reader_id", 1) != reader_id):
            log.warning("token issued for %s/%s/%s redeemed as %s/%s/%s — refused",
                        entry["purpose"], entry["subject"][:40], entry.get("reader_id", 1),
                        purpose, subject[:40], reader_id)
            return None
        # The pop itself is an atomic DELETE ... RETURNING claim. The process
        # lock covers threads here; its return value is what prevents a second
        # serverless instance from walking away with the stale pre-delete read.
        claimed = _SERVED.pop(token, None)
    return claimed


# Which ordering drill suits each domain's early lessons.
_ORDER_FOR_YOUNG = {
    "math": "order-numbers",
    "language": "order-letters",
    "biology": "order-lifecycle",
    "earth": "order-time",
    "history": "order-time",
    "cs": "order-numbers",
    "physics": "order-numbers",
    "chemistry": "order-lifecycle",
    "arts": "order-time",
    "mind": "order-time",
}


def _daily_seed() -> int:
    lt = time.localtime()
    return lt.tm_year * 1000 + lt.tm_yday


# How many of today's five lessons may be ones already started. Two is the
# whole safety margin: uncapped, a reader with six half-proved lessons opens
# the book to a day made entirely of debt, which is the opposite of the point.
RESUME_MAX = 2
TODAY_LESSONS = 5
# Appointments not shown among today's five. Bounded for the same reason the
# refresh list is: this is a row of chips on a page, not a report.
PENDING_SHOWN = 6
# Mirrors learner.streak_milestone's ladder. Duplicated deliberately rather
# than imported: that function answers "did one land today", this one answers
# "which is next", and the two must be readable side by side to stay in step.
STREAK_MILESTONES = (3, 7, 30, 100, 365)

# The day's review ask, and the smaller one a returning reader meets.
REVIEW_GOAL = 12
REVIEW_GOAL_RETURNING = 5

# ---------------- how long tonight will take ----------------
# The book had never once told a reader what it was asking of them: not for a
# card, not for a quiz, not for the day. These are the numbers it uses BEFORE
# it has watched this particular reader do anything — stated here rather than
# buried, so they can be argued with, and superseded the moment there is a
# real measurement (learner.pace). The book says "about" either way, and says
# which of the two it is using.
DEFAULT_CARD_SECONDS = 25.0
DEFAULT_QUESTION_SECONDS = 55.0
# What `startQuiz` actually asks the server for. If that cap ever moves, the
# estimate moves with it or the book starts lying about its own quiz.
QUIZ_QUESTIONS = 5
# An article is the one step with no natural unit, and the reader chooses how
# deep to go. A deliberately modest figure: the step asks for one article
# read, not one article exhausted.
ARTICLE_MINUTES = 6


def _round_minutes(mins: float) -> int:
    """Minutes as a person would say them. Never zero: a step the reader has
    to actually do is never "about 0 minutes", and rounding it there would be
    the one kind of dishonesty this whole block exists to remove."""
    return max(1, int(round(mins)))


def _review_goal(deck: dict, days_away: Optional[int] = None,
                 done_today: int = 0) -> int:
    """How many cards the book asks for today.

    A module function because the quest tile and the deck itself must name the
    same number — a tile reading "of 12" over a deck that never stops is worse
    than no number at all.

    Never more than the deck actually holds: a goal above what is available is
    a task the reader cannot finish, which is precisely what `step()`'s excusal
    rule exists to prevent, and `goal == 0` is how that rule now recognises it.

    `done_today` is added back in so the ask cannot shrink under the reader as
    they work. Pricing the goal against the cards still due would re-read "five
    of twenty done" as "five of fifteen", and the day would recede exactly as
    fast as it was met.

    A reader three days away meets a smaller day. The backlog is not a debt to
    be collected on the first afternoon back.
    """
    cap = REVIEW_GOAL_RETURNING if (days_away or 0) >= 3 else REVIEW_GOAL
    return max(0, min(int(done_today) + int(deck.get("due") or 0), cap))


# Beyond this the events log has been thinned to one representative row per
# day (learner.prune), so "when were you last here" stops being a measurement.
# Unknown is the honest answer, and the ordinary greeting stands.
ABSENCE_HORIZON_DAYS = 400


def _elapsed_days(last_seen: Optional[float]) -> Optional[int]:
    """Whole local days between the reader's last visit and today, or None.

    None has one meaning and it is not "long ago": either the reader's whole
    history is today's (a first afternoon, which must never be greeted as a
    lapse) or it is older than the retention window can vouch for. Counted in
    calendar days rather than by dividing seconds, because a day is not always
    86400 seconds long and a DST transition must not invent or erase one.
    """
    if last_seen is None:
        return None
    days = _local_day(time.time()) - _local_day(last_seen)
    if days < 0 or days > ABSENCE_HORIZON_DAYS:
        return None
    return days


@app.get("/api/today")
def today(request: Request):
    """The adaptive home: a stable daily quest — review first, then new
    lessons across the reader's domains, then mixed practice."""
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    if not prof:
        return JSONResponse({"error": "no profile"}, status_code=400)
    gates = learner.gate_map(reader_id=reader_id)
    proven = learner.proven_set(reader_id=reader_id)
    domains = prof["domains"] or [d["id"] for d in curr.domains]
    lessons = [_public_node(n) for n in curr.next_lessons(gates, domains, proven=proven, per_domain=1)]
    # Stable order for the day (no reshuffle on refresh), but varied day to day.
    rng = random.Random(_daily_seed() + int(prof.get("created_at", 0)))
    rng.shuffle(lessons)

    # An open loop outranks a new one. A lesson standing one earned pass short
    # of mastery already has a dated appointment — `_apply_attempt` refuses to
    # master it until the proving gap has elapsed — and until now the book
    # never mentioned it, leaving it a coin flip whether the reader met that
    # lesson again at all.
    #
    # The shuffle above runs ONCE, over the whole candidate list, and the
    # partition is read off its result. Shuffling the two halves separately
    # would make the draw sequence depend on how many lessons are pending, so
    # passing one lesson would silently re-order the rest of the day — the
    # reshuffle-on-refresh bug the seeded rng exists to prevent, wearing a
    # different hat.
    now = time.time()
    pend = {p["node_id"]: p for p in learner.pending_proofs(reader_id=reader_id,
        spaced_nodes={nid for nid, node in curr.nodes.items() if _young(node)})}
    for n in lessons:
        appointment = pend.get(n["id"])
        if appointment:
            n["passes"] = appointment["passes"]
            n["ready_at"] = appointment["ready_at"]
            n["resume"] = True
    resume = [n for n in lessons if n.get("resume")]
    fresh = [n for n in lessons if not n.get("resume")]
    # Ready now ahead of ready later; the seeded order holds within each group
    # because sort is stable. An elapsed ready_at is an invitation, never a
    # date the reader appears to have missed.
    resume.sort(key=lambda n: n["ready_at"] > now)
    lessons = (resume[:RESUME_MAX] + fresh)[:TODAY_LESSONS]
    shown = {n["id"] for n in lessons}
    # The appointments that did not fit. Named rather than dropped: the cap
    # protects the shape of the day, and it should not cost the reader the
    # knowledge that the work is still there and still theirs.
    # An appointment can be RE-LOCKED between sittings: one failed attempt nulls
    # `mastered_at`, gate_map caps the node at 0.79, and every dependent — and
    # the node itself, if a prereq of its own faded — closes behind it. This
    # list was built with no gate check at all, so the chip went on saying
    # "ready now" for a lesson the reader could not open, and the lesson page
    # met them with a lock. The chip stays either way (it is the reader's only
    # reminder that half-proved work is still theirs), but it now says which of
    # the two states it is in, and what stands in the way. `curr.node` can
    # return None for a retired id, which is why the title lookup guards — the
    # gate check needs the same guard rather than throwing on it.
    pending = []
    for nid, p in pend.items():
        if nid in shown:
            continue
        node = curr.node(nid)
        entry = {"id": nid, "title": (node or {}).get("title", nid),
                 "ready_at": p["ready_at"],
                 "open": bool(node) and curr.unlocked(node, gates, learner.proven_set(reader_id=reader_id))}
        if node is not None and not entry["open"]:
            needs = curr.unlock_requirements(node, gates, proven)
            if needs:
                entry["blocked_by"] = needs[0]
        pending.append(entry)
        if len(pending) >= PENDING_SHOWN:
            break

    deck = learner.deck_stats(reader_id=reader_id)
    # How long the reader has been away, read before the quest is built
    # because a returning day asks for less.
    last_seen = learner.last_active_before_today(reader_id=reader_id)
    days_away = _elapsed_days(last_seen)
    reading = learner.reading_stats(reader_id=reader_id)
    refresh = learner.nodes_needing_refresh(4, reader_id=reader_id)
    refresh_titles = [{"id": nid, "title": (curr.node(nid) or {}).get("title", nid)}
                      for nid in refresh]

    # The day's quest — completion reflects work actually done today. Every
    # step is built through this one function so the excusal rule cannot
    # diverge between steps: a step with nothing available to do (empty deck,
    # exhausted frontier) is excused, never left blocking the crown.
    attempts_today = learner.attempts_today(reader_id=reader_id)

    def step(label, done_count, goal, count, hint=None):
        # `goal` is what the book asks for today; `count` stays exactly what it
        # always was — what is available — because pacing and the current
        # client read it, and this round may only add.
        #
        # `max(goal, 1)` keeps the old yes/no meaning of `done` wherever the
        # goal is zero: with nothing to do, having done nothing is not done.
        # Without it, `0 >= 0` would quietly hand the reader the crown for an
        # empty deck instead of excusing the step, which is a different claim.
        done = done_count >= max(goal, 1)
        return {"label": label, "done": done, "count": count,
                # What the day asks for and how much of it is behind them.
                "done_count": done_count, "goal": goal,
                # Excused only when the reader has not already done it AND
                # there is genuinely nothing available to do. `goal == 0` is
                # the same condition `count == 0` used to state: every goal
                # below is bounded by what is available.
                "excused": not done and goal == 0,
                "hint": hint if not done and goal == 0 else None}

    practice_nodes = [n for n in lessons if n.get("practice")]
    practiced_today = learner.events_today_count("practice", reader_id=reader_id)
    reviewed_today = learner.events_today_count("review", reader_id=reader_id)
    quest = {
        "review": step("Strengthen your memory", reviewed_today,
                       _review_goal(deck, days_away, reviewed_today), deck["due"],
                       "Deck is clear — nothing due" if deck["total"]
                       else "Pass a lesson quiz and the book will start your deck"),
        # Counted by what LANDED, not by what was sat. An attempt event is
        # written whatever the score, so a paper at 17% used to tick the day's
        # learning off and collect the crown — while the same paper earned no
        # growth, so the tile and the ledger disagreed about the same sitting.
        "learn": step("Learn something new",
                      attempts_today["landed"],
                      min(len(lessons), 1), len(lessons),
                      "You are at the frontier of every subject you chose — "
                      "add another from your profile, or review to keep it solid"),
        "practice": step("Practise what needs another try", practiced_today,
                         min(len(practice_nodes), 1), len(practice_nodes),
                         "No drill waiting — explore a lesson or keep your memory fresh"),
        # No count to exhaust: an article is always available to read, so this
        # step can never be excused. `None` is not zero.
        "read": step("Read one article",
                     learner.events_today_count("read", reader_id=reader_id), 1, None),
    }
    if practice_nodes:
        quest["practice"]["node_id"] = practice_nodes[0]["id"]
        quest["practice"]["generator"] = practice_nodes[0]["practice"]
        quest["practice"]["stage"] = practice_nodes[0]["stage"]
    # A paper sat that did not land is neither "not started" nor "done", and the
    # reader should be told which of the two they are in. The tile carries the
    # fact; the client turns it into a sentence and a route to the drill.
    if not quest["learn"]["done"] and attempts_today["sat"]:
        quest["learn"]["sat"] = attempts_today["sat"]
    quest_done = sum(1 for k in quest.values() if k["done"])
    quest_total = sum(1 for k in quest.values() if not k["excused"])

    # What the day costs, in minutes, priced per step. Only steps the reader
    # still has to do are counted: a day two-thirds finished should say what is
    # LEFT, which is the number a reader deciding whether to sit down needs.
    article_rate = instructional_rate(curr.graph(),
        learner.reading_minutes_by_title(reader_id=reader_id))
    card_s = learner.pace("review", reader_id=reader_id)
    quiz_s = learner.pace("attempt", reader_id=reader_id)
    # Two independent clocks, and the label has to speak for the numbers
    # actually on the bill. A single `or` here meant six graded cards made
    # the *quiz* estimate wear the "timed from you" label — the exact
    # estimate-presented-as-measurement the label exists to prevent.
    card_measured = card_s is not None
    quiz_measured = quiz_s is not None
    card_s = card_s or DEFAULT_CARD_SECONDS
    quiz_s = quiz_s or DEFAULT_QUESTION_SECONDS
    step_minutes = {}
    for key, q in quest.items():
        if q["done"] or q["excused"]:
            step_minutes[key] = 0
            continue
        left = max(0, (q["goal"] or 0) - (q["done_count"] or 0))
        if key == "review":
            step_minutes[key] = _round_minutes(left * card_s / 60.0)
        elif key in ("learn", "practice"):
            priced_nodes = practice_nodes if key == "practice" else lessons
            items = (YOUNG_DRILL_ITEMS if priced_nodes and priced_nodes[0]["stage"] <= 1
                     else QUIZ_QUESTIONS)
            step_minutes[key] = _round_minutes(items * quiz_s / 60.0)
        else:
            step_minutes[key] = _round_minutes(ARTICLE_MINUTES * article_rate["factor"])
    # `measured` is true only when every kind still being priced is priced
    # from the reader's own record; `partly` says the honest middle out loud.
    flags = {"review": card_measured, "learn": quiz_measured,
             "practice": quiz_measured, "read": article_rate["measured"] and not article_rate["clamped"]}
    relevant = [k for k, q in quest.items()
                if not q["done"] and not q["excused"] and k in flags]
    measured = bool(relevant) and all(flags[k] for k in relevant)
    partly = (bool(relevant) and any(flags[k] for k in relevant)
              and not measured)
    # The smallest honest sitting. Which door it opens is read off what the day
    # still OWES — never off the deck alone. `"review" if deck["due"] else
    # "learn"` had no idea whether either step was still on the bill, so a
    # reader who had sat their lesson that morning and whose deck was clear was
    # offered "One lesson quiz, about 5 minutes" — a five-minute door into the
    # only room they had already left — while the one step still owed went
    # unnamed. An empty `short_kind` is a real answer: there is no smaller
    # honest sitting than what is left, and the client draws no door for it.
    # `short_cards` is the number a short sitting would ACTUALLY be, not the
    # cap: promising five when two are due is the same class of small lie as
    # rounding 0.4 GB up to "about a gigabyte".
    owed = [k for k, q in quest.items() if not q["done"] and not q["excused"]]
    short_cards = min(SHORT_DOSE_CARDS, max(0, deck["due"]))
    if "review" in owed and short_cards:
        short_kind = "review"
        short_minutes = _round_minutes(short_cards * card_s / 60.0)
    elif "learn" in owed:
        short_kind = "learn"
        short_minutes = step_minutes["learn"]
    else:
        # Only the article is left (or nothing is). There is no shorter version
        # of "read one article" than reading one article, so no door is drawn.
        short_kind, short_minutes = "", 0
    pace = {
        "measured": measured,
        "partly": partly,
        "card_seconds": round(card_s, 1),
        "question_seconds": round(quiz_s, 1),
        "steps": step_minutes,
        "minutes_left": sum(step_minutes.values()),
        "short_cards": short_cards,
        "short_minutes": short_minutes,
        "short_kind": short_kind,
    }

    story, progress, story_can_advance = _story_cursor(prof, reader_id, commit=True)

    best_streak = learner.best_streak_days(reader_id=reader_id)
    standing = learner.proven_count_current(reader_id=reader_id)

    # A day with a tomorrow. Every clause is something waiting, never
    # something forfeited by not returning — the reader may be five.
    streak = int(prof["streak"] or 0)
    milestone = next((m for m in STREAK_MILESTONES if m > streak), None)
    horizon = _end_of_tomorrow(now)
    ready_soon = [p["ready_at"] for p in pend.values() if p["ready_at"] < horizon]
    tomorrow = {
        "due_tomorrow": deck.get("due_tomorrow", 0),
        "next_due": deck.get("next_due"),
        # May already be in the past, which means ready now — pending_proofs
        # never nulls an elapsed appointment, and neither does this.
        "next_ready": min(ready_soon) if ready_soon else None,
        "streak_next": streak + 1,
        "milestone": ({"days": milestone, "away": milestone - streak}
                      if milestone else None),
    }

    # Where the reader was, and what the book kept while they were gone.
    # Omitted entirely when there is nothing honest to say.
    absence = None if days_away is None else {
        "days_away": days_away,
        "last_seen": last_seen,
        "best_streak": best_streak,
        "standing": standing,
        "chapter_title": (story or {}).get("title"),
    }

    return {
        "profile": prof,
        "lessons": lessons,
        "pending": pending,
        "tomorrow": tomorrow,
        "absence": absence,
        "deck": deck,
        "reading": reading,
        "refresh": refresh_titles,
        "mastered": standing,
        # Both sides of this subtraction now come from the same decay-aware
        # definition. Before, `mastered_count()` was decay-aware while
        # `proven_count()` counted every node ever earned regardless of
        # freshness — so a faded node counted on the proven side but not the
        # mastered side, and the difference went negative.
        "assumed": max(0, learner.mastered_count(reader_id=reader_id)
                       - learner.proven_count_current(reader_id=reader_id)),
        "xp_today": learner.xp_today(reader_id=reader_id),
        "streak": prof["streak"],
        "best_streak": best_streak,
        "streak_milestone": learner.streak_milestone(reader_id=reader_id),
        "freezes_left": learner.freezes_left(reader_id=reader_id),
        "active_today": learner.active_today(reader_id=reader_id),
        "quest": quest,
        "pace": pace,
        "quest_done": quest_done,
        "quest_total": quest_total,
        "story": story,
        "story_progress": progress,
        "story_can_advance": story_can_advance,
        "story_needs": None if story_can_advance else _story_needs(story, reader_id),
        "story_title": _book_title(prof["name"]),
    }


# A graded paper is never one question long. A single item can be lucky, and a
# lone constructed-response item is worth a whole node's mastery only if the
# reader can be trusted not to want that — which is not a safe assumption to
# build an education on.
QUIZ_MIN_ITEMS = 4
QUIZ_MAX_ITEMS = 12


def _locked_lesson_response(node: dict, reader_id: int) -> Optional[JSONResponse]:
    """Return a conflict response when this lesson is not currently open.

    Standing mastery remains revisitable even if a prerequisite later fades;
    that matches the Atlas, which allows both open and mastered tiles. Everything
    else must satisfy the same decay-aware curriculum gates shown by the UI.
    """
    gates = learner.gate_map(reader_id=reader_id)
    proven = learner.proven_set(reader_id=reader_id)
    if gates.get(node["id"], 0) >= 0.8 or curr.unlocked(node, gates, learner.proven_set(reader_id=reader_id)):
        return None
    return JSONResponse({
        "error": "this lesson is still locked",
        "node_id": node["id"],
        "unlock_requirements": curr.unlock_requirements(node, gates),
    }, status_code=409)


# ---------------- practice ----------------

@app.get("/api/practice/{gen_key}")
def practice_set(gen_key: str, request: Request, n: int = 6, level: int = 1,
                 node_id: str = ""):
    reader_id = current_reader(request)
    # A young lesson's drill is ten items, whatever the client asked for:
    # see _evidence_bar. The client may ask for more, never fewer.
    if node_id and _young(curr.node(node_id)):
        n = max(n, YOUNG_DRILL_ITEMS)
    # Binding the token to a *caller-supplied* subject repeats the mistake it was
    # meant to fix. If this paper is to count towards a lesson, the drill must be
    # that lesson's own drill, at that lesson's own level — otherwise six ducks
    # would be a sitting for quantum field theory.
    if node_id:
        node = curr.node(node_id)
        if not node:
            return JSONResponse({"error": "no such node"}, status_code=404)
        if node.get("practice") != gen_key:
            return JSONResponse(
                {"error": "that drill does not belong to that lesson"}, status_code=409)
        locked = _locked_lesson_response(node, reader_id)
        if locked is not None:
            return locked
        level = node["stage"]
    # The same floor as a quiz. Without it `?n=1` served a single item, and a
    # single item scores 0 or 1 against a 0.8 pass mark — so one lucky click was
    # a full pass, retryable without limit, feeding mastery exactly as a quiz
    # does. Guessing alone proved undergraduate differential calculus.
    n = max(QUIZ_MIN_ITEMS, min(int(n), QUIZ_MAX_ITEMS)) if node_id else max(1, min(int(n), 20))
    qs = practice.generate_set(gen_key, n, level)
    # Prefer what this reader has already got wrong. The deck is the record of
    # exactly that — every card in it was minted from a missed item — and the
    # drill had never once read it, so a child who cannot tell a mammal from a
    # bird met that question no more often than any other. Drawn wider than
    # asked for, then sorted so the sore spots come first; the paper is still
    # the same size, and a reader with a clean deck sees no change at all.
    if node_id and n >= QUIZ_MIN_ITEMS:
        # Exposure and evidence are two different things, and the draw has to
        # serve both. A burned item — one whose key this reader has already
        # been shown — cannot COUNT (see _drop_burned), but it is exactly the
        # thing she needs to MEET again. The previous draw excluded burned
        # items from the paper altogether, so over a week a struggling reader's
        # papers converged on what she already knew: an auditor simulated a
        # child who knew half of bio.0.animals and watched her master it in
        # six days without learning a thing. So: the sore spots lead, burned
        # or not, and the rest of the paper is filled with items that can
        # still count, so honest evidence stays possible on every sitting.
        sore = set(learner.missed_fronts(node_id, reader_id=reader_id))
        if sore or len({q.get("prompt") for q in qs}) < len(qs):
            burned = learner.burned_map(node_id, window_days=_burn_days(reader_id), reader_id=reader_id)
            wider = practice.generate_set(gen_key, n * 2, level)
            if len(wider) >= n:
                lead = [q for q in wider if q.get("prompt") in sore][:max(1, n // 3)]
                rest = [q for q in wider if q not in lead]
                countable = [q for q in rest if _fingerprint(q) not in burned]
                spent = [q for q in rest if _fingerprint(q) in burned]
                # One prompt per paper. A category pick asks the same question
                # of a different member, so the wide draw can carry "Which one is
                # a bird?" twice with two keys — fine across sittings, odd on one
                # page, and it made a ten-item paper eight questions long.
                qs, seen = [], set()
                for q in lead + countable + spent:
                    if q.get("prompt") in seen:
                        continue
                    seen.add(q.get("prompt"))
                    qs.append(q)
                    if len(qs) == n:
                        break
                for i, q in enumerate(qs):
                    q["id"] = i
    if not qs:
        return JSONResponse({"error": "unknown generator", "available": practice.list_generators()},
                            status_code=404)
    # Bound to the lesson it will be recorded against, so a trivial drill's
    # token cannot be spent as a graduate-level attempt.
    return {"generator": gen_key, "token": _remember(qs, "practice", node_id, reader_id),
            "questions": _public(qs)}


class AttemptIn(BaseModel):
    node_id: str
    answers: List[str] = Field(default_factory=list, max_length=24)
    token: str = ""
    # How long the paper took, by the reader's own clock. Untrusted and
    # non-load-bearing: see learner._per_item_seconds. Nothing about grading,
    # mastery or XP reads it; it exists only so the book can answer "how long
    # will this take me" with the reader's own number instead of a guess.
    seconds: Optional[float] = None

    @field_validator("answers")
    @classmethod
    def _bounded_answers(cls, values: List[str]) -> List[str]:
        if any(len(value) > 2000 for value in values):
            raise ValueError("each answer must be at most 2000 characters")
        return values


@app.post("/api/attempt")
def record_attempt(a: AttemptIn, request: Request):
    reader_id = current_reader(request)
    # Practice is graded here, from the book's own copy of the paper. There is
    # no self-reported score to accept.
    entry = _recall(a.token, "practice", a.node_id, reader_id)
    graded = entry["questions"] if entry else None
    if graded is None:
        return JSONResponse({"error": "this practice was not issued for this lesson"},
                            status_code=409)
    node = curr.node(a.node_id) if a.node_id else None
    if node is not None:
        locked = _locked_lesson_response(node, reader_id)
        if locked is not None:
            return locked
    given = _final_answers(entry, a.answers)
    scorable, scorable_given, _spent = _drop_burned(graded, given, a.node_id, reader_id, entry)
    # A practice sitting is never refused. The 409 here existed to stop a
    # reader harvesting keys and posting them back as a pass, and it still
    # does that — but it did it by refusing the whole sitting, which meant the
    # child who had just LEARNED the items she kept missing was told "come
    # back in a few days" on the sitting where she finally got them right.
    # Evidence and exposure are separate: a paper with too few countable items
    # is graded, explained, and its misses become cards, and simply records
    # no mastery. Nothing is harvested and nobody is locked out.
    unscored = len(scorable) < (YOUNG_DRILL_ITEMS if _young(node) else QUIZ_MIN_ITEMS)
    if unscored:
        scorable, scorable_given = graded, given
    marks = quiz.score_quiz(scorable, scorable_given)
    score = marks["score"]
    # The marks the book actually recorded, so the practice splash can show the
    # same thing the quiz splash does. Without this the drill screen tallied its
    # own per-item booleans against a paper the server may have shortened
    # (`_drop_burned`) and scored with partial credit — one paper, two marks,
    # which is exactly what "One paper, one mark" fixed on the quiz path and
    # left standing on this one.
    result = {"score": round(score, 3), "right": marks["right"],
              "total": marks["total"]}
    # A drill can be run without a lesson behind it (/api/practice/{gen} with
    # no node_id mints a token bound to ""), and that is fine to *do* — but it
    # must not be recorded. Writing mastery and XP against the empty-string
    # node created a ledger row for a lesson that does not exist and paid for
    # it. Grade it, return the marks, record nothing.
    if not a.node_id or node is None:
        return {"score": score, "result": result, "xp_gained": 0,
                "unlessoned": True, "cards_added": 0, "ascension": None}
    if unscored:
        res = {"node_id": a.node_id, "score": round(score, 3), "xp_gained": 0,
               "mastered": False, "newly_mastered": False, "unscored": True,
               "reason": "bank_spent",
               "note": "Practised, not marked: the book had already shown you "
                       "most of these answers. Everything you missed will come "
                       "back as a card."}
    else:
        res = learner.record_attempt(a.node_id, score, seconds=a.seconds,
                                     items=len(a.answers), reader_id=reader_id,
                                     **_evidence_bar(node))
    # Completion is practice, not a claim of mastery. Count even an unmarked
    # sitting, but only once: _recall consumes the issued paper.
    if len(given) == len(graded) and all(str(answer).strip() for answer in given):
        learner.log_event("practice", {"node_id": a.node_id, "unscored": unscored},
                          reader_id=reader_id)
    # Practice is a study event too: whatever was missed should come back.
    cards_added = 0
    if graded and given:
        article = node["articles"][0] if node and node["articles"] else ""
        missed = [q for q in quiz.cards_from_missed(graded, given, a.node_id, article)
                  if not _is_ephemeral(graded, q)]
        cards_added = learner.add_cards(missed, reader_id=reader_id)
    res["cards_added"] = cards_added
    res["result"] = result
    res["ascension"] = (_check_ascension(learner.get_profile(reader_id=reader_id), reader_id)
                        if res.get("newly_mastered") else None)
    return res


def _is_ephemeral(questions: list, card: dict) -> bool:
    """Whether this card would drill a one-off instance rather than a fact.

    Every practice generator stamps `ephemeral: True` on every item it makes.
    That is right for "5 + 3 = ?" and wrong for "Which shape has 8 sides?" or
    "Is 53 a prime number?" — durable facts that happen to come from a
    generator. Trusting the blanket flag meant the 41 nodes assessed through
    practice could never contribute a single review card, however badly the
    reader did, which flatly contradicts building cards from every error.

    The prompt is the better judge, and `is_ephemeral_prompt` already reads it.
    """
    front = card.get("front", "")
    for q in questions:
        prompt = (q.get("prompt") or "").strip()
        if prompt and prompt in front:
            return quiz.is_ephemeral_prompt(prompt, q.get("kind", ""),
                                            q.get("ephemeral"), q.get("gen", ""),
                                            q.get("level", 0))
    return False


# ---------------- quizzes ----------------

def _draw_from_bank(bank, n, rng):
    """Choose n authored items, guaranteeing one that must be produced.

    Two-option items go last because those can be passed by luck. Everything
    else competes on equal footing: listing the choice items first meant a
    node's *other* produced items were never drawn at all, so a guaranteed slot
    for one had quietly become a cap of one.

    Membership is by identity, not equality — comparing whole dicts is quadratic
    and would drop both copies of a genuinely duplicated bank item.
    """
    produced = [q for q in bank if q.get("kind") in ("numeric", "short")]
    chosen, taken = [], set()
    if produced:
        keep = rng.choice(produced)
        chosen.append(keep)
        taken.add(id(keep))
    rest = [q for q in bank if id(q) not in taken]
    rng.shuffle(rest)
    rest.sort(key=lambda q: len(q.get("choices") or []) == 2)
    chosen.extend(rest[:max(0, n - len(chosen))])
    rng.shuffle(chosen)                      # no positional tell
    return chosen


def _add_young_ordering(questions, node, n, stage):
    """Give the youngest readers something to put in order.

    Recognition only ever asks "which of these?"; ordering asks a child to
    produce a sequence. Room is made by dropping a *recognition* item, never the
    guaranteed produced one — the old splice took whatever sat last.
    """
    gen = _ORDER_FOR_YOUNG.get(node["domain"])
    if not gen:
        return questions
    extra = practice.generate_set(gen, 1, level=stage)
    if not extra:
        return questions
    # `tally` belongs here with the other produced answers: it asks the child
    # to count and hand back a number. Left out, the one question shape built
    # for these readers is classified as droppable recognition and dropped —
    # for exactly the readers it was built for.
    keep = [q for q in questions
            if q.get("kind") in ("numeric", "short", "order", "tally")]
    drop = [q for q in questions if q not in keep]
    return (keep + drop)[:max(0, n - 1)] + extra


def _add_young_production(questions, node, n, stage):
    """Guarantee the youngest readers something to PRODUCE, not just recognise.

    From Sapling up every paper closes with a written reflection, so a produced
    answer is guaranteed. Below that there was no equivalent: all 622 authored
    items at stages 0-1 are multiple choice, and a paper is drawn from the
    authored bank first, so the generators never got a look in. The reader's
    first years — priced in years, not weeks — asked them to recognise an
    answer and never once to produce one.

    The instrument for this already existed and was simply never minted onto a
    paper: `g_count_tally` scores counting AS counting (touch each object, the
    book counting along), so a child who counts five apples but cannot yet read
    the numeral 5 is marked right rather than wrong. It has a touch UI, a
    validator in check_banks, and its own tests.

    Written against the node's own generator rather than against a hard-coded
    list, so any young generator that later grows a produced form arrives on
    the paper for free. A recognition item makes room; the ordering item added
    beside it is never the one dropped.
    """
    gen = node.get("practice")
    if not gen:
        return questions
    extra = [q for q in practice.generate_set(gen, 2, level=stage)
             if q.get("kind") in ("tally", "numeric", "short", "order")]
    if not extra:
        return questions
    if any(q.get("kind") in ("tally", "numeric", "short") for q in questions):
        return questions          # this paper already asks for something produced
    keep = [q for q in questions
            if q.get("kind") in ("numeric", "short", "order", "tally")]
    drop = [q for q in questions if q not in keep]
    return (keep + drop)[:max(0, n - 1)] + extra[:1]


@app.get("/api/quiz/{node_id}")
def quiz_for_node(node_id: str, request: Request, n: int = 6):
    """Draw a paper from the node's bank — assembled in ONE pass, deliberately;
    layered patches here have fought each other before.

    Order of business: draw from the bank, top up from the node's own drill,
    give the youngest an ordering item, then append the unmarked reflection
    item. Auto-generated cloze is deliberately absent — successive hand audits
    put its defect rate at 65%, then 90%, then 55% after the 2026-08 precision
    pass (tools/hand-audit-cloze-2026-08.md) — and as of that audit it is
    absent from the whole app: the self-check that served it is withdrawn.
    """
    reader_id = current_reader(request)
    node = curr.node(node_id)
    if not node:
        return JSONResponse({"error": "no such node"}, status_code=404)
    locked = _locked_lesson_response(node, reader_id)
    if locked is not None:
        return locked
    n = max(YOUNG_DRILL_ITEMS if _young(node) else QUIZ_MIN_ITEMS,
            min(int(n), QUIZ_MAX_ITEMS))
    stage = node["stage"]

    bank = list(node.get("quiz", []))
    random.shuffle(bank)
    questions = [_shuffled(q) for q in _draw_from_bank(bank, n, random)]

    # Top up from the node's own drill so a quiz exercises skill, not only
    # recall — and so stage 0-1 has a real, non-reading assessment.
    if node.get("practice") and len(questions) < n:
        questions.extend(practice.generate_set(node["practice"], n - len(questions), level=stage))

    if stage <= 1:
        questions = _add_young_ordering(questions, node, n, stage)
        questions = _add_young_production(questions, node, n, stage)

    questions = questions[:n]

    # From middle school up, close with something to write. It is not marked —
    # its key is the node's published goal — but it is worth writing, and it is
    # *added* to the paper rather than displacing a graded item.
    if stage >= 2:
        sa = quiz.short_answer_from_node(node["title"], node.get("goal", ""), node["articles"])
        if sa:
            questions.append(sa)

    # The paper is already the right length: n graded items plus the unmarked
    # reflection item. A blanket `questions[:n]` here was silently cutting that
    # reflection item straight back off again.
    for i, q in enumerate(questions):
        q["id"] = i
    return {"node_id": node_id, "title": node["title"], "stage": stage,
            "token": _remember(questions, "quiz", node_id, reader_id),
            "questions": _public(questions)}


class CheckIn(BaseModel):
    token: str
    id: int
    answer: str = Field("", max_length=2000)


# Ten taps, every one right, three times over spaced sittings. Eight and
# three left a fixed half-knower who taps the rest at random credited on about
# one run in twelve over 45 daily sittings (2.3% per sitting, three needed);
# ten takes one sitting to 0.9% and the run to under one in a hundred. The
# honest learner is not slowed by it: she gets them right.
YOUNG_DRILL_ITEMS = 10


def _young(node) -> bool:
    return bool(node) and int(node.get("stage", 0) or 0) <= 1


def _evidence_bar(node) -> dict:
    """What a sitting has to be before it counts as a pass, by stage.

    A five-item four-choice paper with one miss allowed is passed 38% of the
    time by a child who knows half and taps the rest at random, and two such
    passes were mastery: an auditor credited a half-knower on every seed. For
    the two youngest stages, where every item is a tap among four, the paper
    is longer (YOUNG_DRILL_ITEMS), every item must be right, and it takes
    three spaced passes. Everything above stage 1 keeps the bar it had.
    """
    if _young(node):
        return {"pass_bar": 1.0, "passes_needed": 3}
    return {}


def _burn_days(reader_id: int) -> float:
    """How long a shown key keeps an item out of the evidence, by age.

    Seven days is the right window for an adult and the wrong one for a
    five-year-old, whose proving gap is six hours: a Seedling who learned an
    item from its explanation could not have it count for a week, so the
    honest loop closed in a fortnight when it should close in days. Scaled
    like the proving gap.
    """
    prof = learner.get_profile(reader_id=reader_id) or {}
    age = prof.get("age")
    try:
        age = float(age)
    except (TypeError, ValueError):
        return 7.0
    if age < 7:
        return 2.0
    if age < 12:
        return 4.0
    return 7.0


def _drop_burned(questions: list, given: list, node_id: str, reader_id: int,
                 entry: dict = None):
    """Keep only the items this reader answered without having been told.

    The rule is per item, and it is about order: an item counts if the reader
    committed an answer to it *before* its key was ever shown. That is exactly
    what honest use looks like — the app checks every answer as it is given, so
    the commitment always precedes the reveal — and it is exactly what harvesting
    is not.

    Keying this to the *paper's* issue time instead was defeated by asking for
    the paper first: fetch a clean paper, burn the bank through a second one,
    then submit the first. Every burn postdated its issue, so nothing was
    dropped and a 0.83 was scored from no knowledge. A paper is free to request;
    a commitment is not.
    """
    if not node_id:
        return questions, given, 0
    burned = learner.burned_map(node_id, window_days=_burn_days(reader_id), reader_id=reader_id)
    if not burned:
        return questions, given, 0
    committed = (entry or {}).get("committed") or {}
    keep_q, keep_a = [], []
    for i, q in enumerate(questions):
        stamps = [burned.get(_fingerprint(q)),
                  burned.get(learner.review_fingerprint(q.get("prompt", "")))]
        burn_at = min((at for at in stamps if at is not None), default=None)
        if burn_at is not None:
            mine = committed.get(q.get("id"))
            # No commitment on this paper, or one made after the reveal: the
            # reader had the answer in hand either way.
            if not mine or mine.get("at", 0) > burn_at:
                continue
        keep_q.append(q)
        keep_a.append(given[i] if i < len(given) else "")
    return keep_q, keep_a, len(questions) - len(keep_q)


@app.post("/api/quiz/check")
def check_one(c: CheckIn, request: Request):
    """Grade a single item so the reader gets immediate feedback.

    The answer is revealed only *after* they commit to one — which is what
    teaches — while the key itself never ships with the paper.
    """
    reader_id = current_reader(request)
    # Same liveness rule as the submit this sitting ends with — an expired
    # paper must not still be marking items (and burning them) here only to
    # be refused there. Looked up inside the lock, like every other read of
    # _SERVED: this entry is mutated below.
    with _SERVED_LOCK:
        entry = _live_paper(c.token)
    # A foreign-owned token reads identically to an unknown one — otherwise
    # the distinct error would confirm another reader has a paper open.
    if not entry or entry.get("reader_id", 1) != reader_id:
        return JSONResponse({"error": "unknown quiz token"}, status_code=409)
    if entry["purpose"] == "placement":
        # A placement check measures what the reader already knows; walking it
        # item by item for the answers turns it into a coaching session and then
        # a clean pass. Placement is sat once, in the dark.
        return JSONResponse({"error": "a placement check is marked at the end"},
                            status_code=409)
    if entry["purpose"] in ("quiz", "practice") and entry.get("subject"):
        node = curr.node(entry["subject"])
        if node is not None:
            locked = _locked_lesson_response(node, reader_id)
            if locked is not None:
                return locked
    questions = entry["questions"]
    q = next((x for x in questions if x.get("id") == c.id), None)
    if q is None:
        return JSONResponse({"error": "no such question"}, status_code=404)
    if not (c.answer or "").strip():
        return JSONResponse({"error": "answer first — then the book will tell you"},
                            status_code=400)
    # First commitment stands: seeing the key cannot retroactively improve it.
    # The store performs a compare-and-swap update, so this remains true across
    # serverless instances and cannot recreate a token that submit just claimed.
    with _SERVED_LOCK:
        committed = _SERVED.commit_answer(c.token, c.id, c.answer)
    if committed is None:
        return JSONResponse({"error": "this quiz token was already submitted"},
                            status_code=409)
    locked = committed["answer"]
    # The closing reflection item every paper from Sapling up carries is
    # `ungraded` by construction (quiz.py:934): its key is the node's published
    # goal, which the reader can read on the lesson page, so it is worth writing
    # and worth comparing against a model answer, but it is not worth marks.
    # `score_quiz` skips ungraded items and then floors the denominator at 1, so
    # asking it to mark one returns 0.0 — and this endpoint duly told the reader
    # they were wrong, on every paper, whatever they wrote, capping every lesson
    # quiz at five out of six. It then burned the item for a week for having
    # been "missed". An item the book has declined to grade cannot be graded
    # wrong, and cannot be spent as evidence either. `correct` is null here
    # rather than false: there is no verdict to report.
    ungraded = bool(q.get("ungraded"))
    correct = None if ungraded else (
        quiz.score_quiz([q], [locked])["score"] >= (0.6 if q.get("kind") == "short" else 1.0))
    # A wrong answer spends the item: the reader is about to be told, and for the
    # next week that item cannot be the evidence they know it — otherwise a paper
    # is read for its answers, discarded, and a clean one sat a moment later.
    # A *correct* answer spends nothing. Being shown the answer you already gave
    # teaches nothing and reveals nothing, and burning it refused an honest
    # reader their own pass on every sitting, permanently.
    node_for = q.get("node_id") or (entry["subject"] if entry["purpose"] in
                                    ("quiz", "practice") else "")
    if node_for and correct is False:
        learner.burn_item(node_for, _fingerprint(q), reader_id=reader_id)
    return {"correct": correct, "ungraded": ungraded, "answer": q.get("answer", ""),
            "explain": q.get("explain", ""), "keywords": q.get("keywords", []),
            "locked": locked}


# Deliberately NO `questions` field: the server grades from its own copy of
# the paper, so a client-supplied bank is never even parsed. (It used to be
# accepted and ignored, which reads like an input when it is not one.)
class QuizSubmitIn(BaseModel):
    node_id: str
    answers: List[str] = Field(..., max_length=24)
    make_cards: bool = True
    token: str = ""
    confidence: List[int] = Field(default_factory=list, max_length=24)
    seconds: Optional[float] = None

    @field_validator("answers")
    @classmethod
    def _bounded_answers(cls, values: List[str]) -> List[str]:
        if any(len(value) > 2000 for value in values):
            raise ValueError("each answer must be at most 2000 characters")
        return values


@app.post("/api/quiz/submit")
def submit_quiz(s: QuizSubmitIn, request: Request):
    reader_id = current_reader(request)
    entry = _recall(s.token, "quiz", s.node_id, reader_id)
    if entry is None:
        return JSONResponse({"error": "this paper was not issued for this lesson"},
                            status_code=409)
    node = curr.node(s.node_id)
    if node is not None:
        locked = _locked_lesson_response(node, reader_id)
        if locked is not None:
            return locked
    questions = entry["questions"]
    given = _final_answers(entry, s.answers)
    # Measurement drops the items whose keys were shown; the deck does not. An
    # item the reader got wrong and was then told the answer to is exactly what
    # should come back tomorrow, whether or not it still counts for anything.
    scorable, scorable_given, spent = _drop_burned(questions, given, s.node_id, reader_id, entry)
    # The floor is on what is *scored*, not on what was served. Enforcing it only
    # at serve time let a burnt-out bank be graded on the one or two procedural
    # top-ups that were left — a thirteen-item paper marked `total: 1`, and
    # random guessing proved undergraduate calculus in seven sittings.
    unscored = _young(node) and len(scorable) < YOUNG_DRILL_ITEMS
    if len(scorable) < QUIZ_MIN_ITEMS and not unscored:
        return JSONResponse(
            {"error": "the book has already shown you the answers to most of "
                      "these. Come back to this one in a few days.",
             "reason": "bank_spent", "spent": spent}, status_code=409)
    if unscored:
        scorable, scorable_given = questions, given
    result = quiz.score_quiz(scorable, scorable_given)
    mastery = ({"unscored": True, "mastered": False, "newly_mastered": False,
                "xp_gained": 0, "reason": "bank_spent"} if unscored else learner.record_attempt(s.node_id, result["score"],
                                     seconds=s.seconds, items=len(s.answers),
                                     reader_id=reader_id,
                                     **_evidence_bar(node)))
    cards_added = 0
    if s.make_cards:
        article = node["articles"][0] if node and node["articles"] else ""
        # Errors are exactly what should come back tomorrow — always build cards
        # from missed items, regardless of overall score.
        missed = quiz.cards_from_missed(questions, given, s.node_id, article)
        cards_added += learner.add_cards(missed, reader_id=reader_id)
        # Young lessons always yield concept cards: a child who failed needs the
        # review most, and their questions are procedural so misses mint nothing.
        if node and node["stage"] <= 1:
            cards_added += learner.add_cards(quiz.cards_from_lesson(
                node["title"], node.get("goal", ""), node.get("kid_text", ""), s.node_id),
                reader_id=reader_id)
        elif result["score"] >= 0.5 and node:
            if node["stage"] >= 2 and node["articles"]:
                # Older readers: durable cards drawn from the article itself.
                art = wiki.get_article(node["articles"][0])
                if art:
                    text = wiki.article_plaintext(art["html"], 4000)
                    cards_added += learner.add_cards(
                        quiz.cards_from_text(node["articles"][0], text, s.node_id),
                        reader_id=reader_id)
    calibration = None
    if any(s.confidence):
        # Knowing how well you know something is itself a skill worth tracking.
        def _right(q, a):
            """Marked the way the paper is marked — one rule, not a third one.

            This did its own exact/numeric comparison, which disagreed with the
            two graders either side of it. A short answer covering most of its
            keywords is a pass at the quiz door (>=0.6) and was counted WRONG
            here, so a reader who wrote a good answer confidently was recorded
            as overconfident about it. And the closing reflection — which the
            book explicitly declines to grade, and tells the reader it is not
            marking — was counted wrong on every paper from Sapling up, which
            both inflated overconfidence and discounted the sitting's credit.
            An item the book will not grade cannot be evidence about the
            reader's judgement either: it is skipped, not failed.
            """
            if q.get("ungraded"):
                return None
            marked = quiz.score_quiz([q], [a])["score"]
            return marked >= (0.6 if q.get("kind") == "short" else 1.0)
        pairs = [(c, q, a) for c, q, a in zip(s.confidence, questions, s.answers)
                 if c and _right(q, a) is not None]
        # Each direction is counted over its OWN population. Overconfidence is
        # "of the answers you were confident about, how many were wrong" — so
        # its denominator is the confident answers, not every rated answer.
        # Sharing len(pairs) between the two made each figure a rate over a
        # population neither of them was about: a reader who rates most answers
        # mid-confidence (c==2, in neither direction) diluted both denominators
        # with answers that could not contribute to either numerator, and so
        # was systematically under-flagged against the 1/3 limit.
        confident = [p for p in pairs if p[0] >= 3]
        hesitant = [p for p in pairs if p[0] <= 1]
        overconfident = sum(1 for c, q, a in confident if not _right(q, a))
        underconfident = sum(1 for c, q, a in hesitant if _right(q, a))
        calibration = {"overconfident": overconfident, "underconfident": underconfident,
                       "confident_total": len(confident), "hesitant_total": len(hesitant),
                       # `total` stays: it is the sitting's rated-answer count,
                       # which is the honest sample size for the minimum-sample
                       # floor, and older stored events carry only this field.
                       "total": len(pairs)}
        learner.log_event("calibration", {"node": s.node_id, **calibration}, reader_id=reader_id)
    ascension = (_check_ascension(learner.get_profile(reader_id=reader_id), reader_id)
                if mastery.get("newly_mastered") else None)
    # The page turns where it was earned. This is a READ of the story cursor
    # and nothing else: /api/story/advance stays the only writer, or a splash
    # re-opened from history would grant the chapter's 15 XP a second time.
    # Read after the ascension, which may have moved the reader's stage and so
    # the window the cursor walks, and from the profile that ascension saved.
    story_unlocked = None
    if mastery.get("newly_mastered"):
        chapter, progress, can_advance = _story_cursor(
            learner.get_profile(reader_id=reader_id), reader_id, commit=False)
        # Only when this very lesson is the one the open chapter was waiting
        # for. A reader who masters something unrelated has not turned a page.
        if can_advance and (chapter or {}).get("leads_to") == s.node_id:
            story_unlocked = {"number": progress + 1,
                              "title": chapter.get("title", ""),
                              "chapter": chapter}
    return {"result": result, "mastery": mastery, "cards_added": cards_added,
            "ascension": ascension, "calibration": calibration,
            "story_unlocked": story_unlocked}


# The self-check that used to live here — machine-generated fill-in-the-blank
# over raw article prose, at GET /api/selfcheck — is withdrawn. The 2026-08
# hand audit (tools/hand-audit-cloze-2026-08.md) measured 22 of 40 items
# defective (55%, Wilson 40-69%) after the precision pass that had already
# halved it from 90%: roughly a quarter of items had a second defensible
# answer, and a quarter carried a distractor that could not be the answer. A
# feature that is wrong half the time teaches the wrong thing half the time,
# and a "provisional" label is a disclaimer, not a fix. Retired rather than
# shipped behind a warning.


# ---------------- spaced repetition ----------------

# The smallest sitting the book will admit to being worth doing. Named here
# because the quest tile, the deck and the copy that offers it must all quote
# the same number.
SHORT_DOSE_CARDS = 5


@app.get("/api/review/due")
def review_due(request: Request, limit: int = 20, dose: str = ""):
    reader_id = current_reader(request)
    limit = max(1, min(50, limit))
    # The deck ships the day's ask with the cards, from the same function the
    # quest tile is priced by — a deck that stops at a different number from
    # the one the tile promised would be worse than a deck that never stops.
    stats = learner.deck_stats(reader_id=reader_id)
    goal = _review_goal(stats, _elapsed_days(learner.last_active_before_today(reader_id=reader_id)),
                        learner.events_today_count("review", reader_id=reader_id))
    # A reader who asked for a short sitting gets a short sitting. The ask is
    # lowered, never the deck: the cards behind it are untouched and the full
    # day is one tap away, so this is a smaller door into the same room rather
    # than a different, lesser deck.
    if dose == "short" and goal > 0:
        goal = min(goal, SHORT_DOSE_CARDS)
    return {"cards": learner.due_cards(limit, reader_id=reader_id), "stats": stats, "goal": goal,
            "dose": dose or "full", "short_goal": SHORT_DOSE_CARDS}


class ReviewIn(BaseModel):
    card_id: int
    quality: int
    seconds: Optional[float] = None


@app.post("/api/review")
def review(r: ReviewIn, request: Request):
    reader_id = current_reader(request)
    return learner.review_card(r.card_id, max(0, min(5, r.quality)),
                               seconds=r.seconds, reader_id=reader_id)


class ReviewGameIn(ReviewIn):
    quality: int = Field(ge=0, le=5)
    expected_due: float = Field(ge=0, allow_inf_nan=False)
    expected_reviews: int = Field(ge=0)


@app.post("/api/review/game")
def review_game(r: ReviewGameIn, request: Request):
    """Save a due-card game turn at most once, including after a lost reply."""
    return learner.review_card(r.card_id, r.quality, seconds=r.seconds,
                               reader_id=current_reader(request),
                               expected_due=r.expected_due,
                               expected_reviews=r.expected_reviews)


class CardIn(BaseModel):
    front: str
    back: str
    article: str = ""
    node_id: str = ""


@app.post("/api/review/add")
def add_card(c: CardIn, request: Request):
    """A card the reader writes for themselves. Marked as theirs, so it can be
    studied like any other but cannot stand in as evidence of mastery."""
    reader_id = current_reader(request)
    card = c.model_dump() if hasattr(c, "model_dump") else c.dict()
    card["origin"] = "reader"
    return {"added": learner.add_cards([card], reader_id=reader_id)}


# ---------------- placement ----------------

def _is_specialist(domain: str) -> bool:
    """A field a reader enters from elsewhere, not one the spine starts in."""
    for d in curr.domains:
        if d["id"] == domain:
            return int(d.get("entry_stage", 0) or 0) > 0
    return False


def _askable_stages(domain: str) -> list:
    """The stages this domain can actually set a paper at.

    Not every field spans the ladder. Radiology is 84 modules and every one of
    them is stage 5 — it is a specialist field that begins where the general
    spine ends. The staircase assumed 0-5 everywhere, so a reader who chose it
    was served five consecutive papers containing ZERO questions, each graded
    0.0 as though they had failed it, and was then recorded at stage 0: the
    exact opposite of the truth about a field whose content is all graduate
    work. A rung the book cannot ask about is not a rung.
    """
    return sorted({n["stage"] for n in curr.nodes.values()
                   if n["domain"] == domain and (n.get("quiz") or n.get("practice"))})


def _snap_to_askable(stage: Optional[int], domain: str) -> Optional[int]:
    """The nearest rung this domain can actually ask about, or None if it has none."""
    available = _askable_stages(domain)
    if not available:
        return None
    if stage is None:
        return available[0]
    return min(available, key=lambda s: (abs(s - stage), s))


def _placement_runs(asked: list) -> list:
    """The asked-history split into staircases, oldest first.

    `reopen_placement` drops a marker where each new run begins. The last
    element is the run in progress; the ones before it are finished
    measurements, and the most recent of those is where the reader actually
    stands today.
    """
    runs, current = [], []
    for entry in asked or []:
        if not isinstance(entry, dict):
            continue          # legacy rows stored bare strings here
        if entry.get("reopened"):
            runs.append(current)
            current = []
        elif "stage" in entry:
            current.append(entry)
    runs.append(current)
    return runs


def _run_frontier(run: list) -> int:
    """Where a finished staircase landed: one above its highest passed rung."""
    return max([h["stage"] for h in run if h.get("passed")], default=-1) + 1


def _placement_run(asked: list) -> list:
    """The rungs belonging to the CURRENT staircase.

    `reopen_placement` keeps the whole asked-history so a re-measurement does
    not repeat items the reader has already seen, and drops a marker where the
    new run starts. Everything that reasons about the staircase — which rung is
    next, whether the neighbours are exhausted, where it settles — has to read
    only the current run, or the previous run's passes go on holding the floor
    and a reader who has forgotten can be re-measured upward but never
    downward.
    """
    run = []
    for entry in asked or []:
        if not isinstance(entry, dict):
            continue          # legacy rows stored bare strings here
        if entry.get("reopened"):
            run = []
        elif "stage" in entry:
            run.append(entry)
    return run


def _placement_rung(domain: str, prof: Optional[dict], reader_id: int) -> Optional[int]:
    """The rung the book is willing to offer next for this domain.

    The staircase used to be entirely the client's to walk: it named the stage
    it wanted, so a reader could open at stage 5, pass one paper and settle
    there. The server now decides where the ladder starts and where it goes
    next, and refuses papers for any other rung.
    """
    state = learner.placement_state(reader_id=reader_id).get(domain, {})
    if state.get("done"):
        return None
    history = state.get("asked") or []
    asked = _placement_run(history)
    if not asked:
        # A RE-measurement resumes at the frontier the LAST run reached — that
        # is where growth or forgetting since would show — computed from the
        # previous run's own passes rather than from the `stage` column, which
        # records the last rung asked and not where the reader landed. Only the
        # starting rung is inherited: the new run settles on its own answers,
        # which is what stops a re-check ratcheting upward for ever.
        # The frontier of the MOST RECENT finished run — not the highest rung
        # ever passed across every run there has been. Reading the whole
        # history put a reader who had been measured down to Seedling back at
        # the top of the ladder on their next re-check, where a single passing
        # paper restored the level they had just lost: an upward ratchet at the
        # entry, and a placement decided by one quiz. Both are the things this
        # staircase exists to refuse.
        finished = [r for r in _placement_runs(history)[:-1] if r]
        if finished:
            frontier = _run_frontier(finished[-1])
            return _snap_to_askable(max(0, min(frontier, 5)), domain)
        # A first placement starts from where their age would put them.
        return _snap_to_askable(
            learner.stage_for_age(float((prof or {}).get("age") or 6)), domain)
    last = asked[-1]
    nxt = last["stage"] + 1 if last["passed"] else last["stage"] - 1
    if nxt < 0 or nxt > 5 or any(h["stage"] == nxt for h in asked):
        # A staircase with every neighbouring rung already tried normally
        # means settled — but a *re-opened* placement (reopen_placement
        # clears `done` while keeping the history, so the next sitting need
        # not repeat items) arrives here unsettled. Re-measure at the rung
        # the reader settled on: the frontier is exactly where growth since
        # the last sitting would show.
        placed = _run_frontier(asked)
        return _snap_to_askable(max(0, min(placed, 5)), domain)
    snapped = _snap_to_askable(nxt, domain)
    # Snapping can land back on a rung already sat — a field with one askable
    # rung has nowhere else to go — and re-serving it would loop for ever.
    if snapped is None or any(h["stage"] == snapped for h in asked):
        placed = _run_frontier(asked)
        settled_at = _snap_to_askable(max(0, min(placed, 5)), domain)
        return None if settled_at is None or any(
            h["stage"] == settled_at for h in asked) else settled_at
    return snapped


# A settled placement is not settled forever: a reader grows, and re-measuring
# after a cooling period is how the book notices.


def _placement_reopen(domain: str, reader_id: int) -> bool:
    """Ask the store to reopen a settled domain; True only when it happened.

    The interface is fixed: `LearnerStore.reopen_placement(domain)` owns the
    whole decision — settled-or-not and the cooling period alike — and
    returns True only when the domain actually reopened. (This used to probe
    a tuple of candidate method names while the store method was still being
    written; now that it has landed, guessing would only hide a typo.)
    """
    fn = getattr(learner, "reopen_placement", None)
    if not callable(fn):
        return False   # a stub store without the feature: a graceful no-op
    try:
        return bool(fn(domain, reader_id=reader_id))
    except Exception as exc:
        log.warning("placement reopen for %s failed: %s", domain, exc)
        return False


@app.get("/api/placement/next")
def placement_next(domain: str, request: Request, stage: Optional[int] = None,
                   n: int = 6, recheck: bool = False):
    """Serve a short, server-scored placement check at the rung the book chooses.

    Prefers the expert-authored item bank (the most valid measure we have),
    topped up with the node's own practice generator. `recheck=true` asks to
    re-measure a settled domain; honoured only when the store supports
    reopening and its cooling period has passed.
    """
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    rung = _placement_rung(domain, prof, reader_id)
    if rung is None and recheck and _placement_reopen(domain, reader_id):
        rung = _placement_rung(domain, prof, reader_id)
    if rung is None:
        return JSONResponse({"error": "placement for this field is already settled",
                             "domain": domain,
                             "reopen_supported": callable(
                                 getattr(learner, "reopen_placement", None))},
                            status_code=409)
    if stage is not None and int(stage) != rung:
        # Not an error the reader can cause, but worth being loud about.
        log.warning("placement rung %s requested for %s; serving %s", stage, domain, rung)
    stage = rung
    n = max(4, min(int(n), 12))
    nodes = [nd for nd in curr.nodes.values()
             if nd["domain"] == domain and nd["stage"] == stage]
    random.shuffle(nodes)
    questions = []
    for node in nodes:
        if len(questions) >= n:
            break
        for q in (node.get("quiz") or [])[:2]:
            q = _shuffled(q)
            q["node_id"] = node["id"]
            questions.append(q)
    for node in nodes:
        if len(questions) >= n:
            break
        if node.get("practice"):
            for q in practice.generate_set(node["practice"], 2, level=stage):
                q["node_id"] = node["id"]
                questions.append(q)
    for i, q in enumerate(questions):
        q["id"] = i
    served = questions[:n]
    return {"domain": domain, "stage": stage,
            "token": _remember(served, "placement", "{}:{}".format(domain, stage), reader_id),
            "questions": _public(served)}


class PlacementSubmitIn(BaseModel):
    domain: str
    stage: int
    # No `questions` field, same rule as QuizSubmitIn: the server's copy grades.
    answers: List[str] = Field(..., max_length=24)
    token: str = ""

    @field_validator("answers")
    @classmethod
    def _bounded_answers(cls, values: List[str]) -> List[str]:
        if any(len(value) > 2000 for value in values):
            raise ValueError("each answer must be at most 2000 characters")
        return values


@app.post("/api/placement/submit")
def placement_submit(s: PlacementSubmitIn, request: Request):
    """Score placement answers *on the server* (never the client's word) and
    walk an adaptive staircase: pass → try the next stage up; fail → step down.
    When the staircase settles, the reader's stage is actually updated."""
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    expected = _placement_rung(s.domain, prof, reader_id)
    if expected is None or int(s.stage) != expected:
        return JSONResponse({"error": "that is not the rung this check is on",
                             "expected_stage": expected}, status_code=409)
    entry = _recall(s.token, "placement", "{}:{}".format(s.domain, s.stage), reader_id)
    questions = entry["questions"] if entry else None
    if questions is None:
        return JSONResponse({"error": "this paper was not issued for this check"},
                            status_code=409)
    if len(s.answers) != len(questions):
        return JSONResponse({
            "error": "answer count does not match the issued paper",
            "expected": len(questions),
            "received": len(s.answers),
        }, status_code=400)
    given = _final_answers(entry, s.answers)
    result = quiz.score_quiz(questions, given)
    passed = result["score"] >= 0.7
    credited_through = -1
    state = learner.placement_state(reader_id=reader_id).get(s.domain, {})
    history = list(state.get("asked", []))
    history.append({"stage": s.stage, "score": round(result["score"], 2), "passed": passed})
    # The whole history is stored (it is what keeps a re-measurement from
    # repeating items), but only the CURRENT run decides where this staircase
    # goes and where it lands. Reading the lot meant a previous run's passes
    # went on holding the floor, so a re-check could raise a reader and never
    # lower one — and "can place a reader down" is half of what makes it a
    # measurement rather than a ceremony.
    run = _placement_run(history)

    if passed:
        next_stage = s.stage + 1 if s.stage < 5 else None
    else:
        next_stage = s.stage - 1 if s.stage > 0 else None
    # …and it has to be a rung this field can actually ask about. A specialist
    # field whose nodes all sit at one stage has exactly one rung; stepping to a
    # neighbour it cannot set a paper for is how a reader ended up sitting five
    # empty papers, each marked 0.0, and being recorded at stage 0.
    if next_stage is not None:
        next_stage = _snap_to_askable(next_stage, s.domain)

    # The staircase stops when it reverses direction or runs off either end.
    tried = {h["stage"] for h in run}
    settled = next_stage is None or next_stage in tried
    if settled:
        placed = max([h["stage"] for h in run if h["passed"]], default=-1) + 1
        placed = max(0, min(placed, 5))
        # A field that only asks about one rung cannot record a level below it.
        # Failing the single graduate paper radiology has means "not placed into
        # radiology" — it does not mean the reader reads at preschool level in
        # radiology, and writing 0 there put a floor-5 field on the floor.
        askable_here = _askable_stages(s.domain)
        floor_here = askable_here[0] if askable_here else 0
        not_placed = placed < floor_here
        # Credit is granted once, at settle time — not on every passing rung.
        credited_through = placed - 1
        if placed > 0:
            learner.seed_assumed(curr.seed_mastery_for_stage(placed, [s.domain]),
                                 reader_id=reader_id)
        # Placement can also place a reader *down*. Age-seeded credit above where
        # they actually landed is not evidence of anything and must not stand.
        stale = [nid for nid, nd in curr.nodes.items()
                 if nd["domain"] == s.domain and nd["stage"] >= placed]
        learner.revoke_assumed(stale, reader_id=reader_id)
        if prof:
            # Placement is evidence, so it may move the reader either way — but
            # a single domain's result must not overwrite their whole reading
            # level. The global stage is the median of what has been measured.
            settings = dict(prof.get("settings", {}))
            per_domain = dict(settings.get("placed", {}))
            # A specialist field is not evidence about general reading level.
            # Radiology's only rung is graduate; a reader who cannot yet sit it
            # is not thereby a pre-reader, and letting that result into the
            # median said they were. It is not evidence the other way either:
            # sitting radiology FIRST used to count as "a prior measurement",
            # which skipped the first-measurement rule and froze a later
            # perfect maths placement at 0.
            if not_placed:
                # Below the field's own floor there is no level to record. The
                # reader has not entered the field; that is not a measurement
                # of how they read, and a stale higher record would be worse.
                per_domain.pop(s.domain, None)
            else:
                per_domain[s.domain] = placed
            settings["placed"] = per_domain
            general = {d: v for d, v in per_domain.items() if not _is_specialist(d)}
            measured = sorted(general.values())
            current = int(prof["stage"] or 0)
            if not_placed or _is_specialist(s.domain) or not measured:
                # This sitting added no evidence about general reading level,
                # so it moves nothing.
                overall = current
            else:
                # The first general measurement and every later one go through
                # the same writer. The first used to write the raw result: with
                # nothing else measured, 0 was "not neutrality but a claim the
                # reader is a preschooler", so the measurement was simply taken
                # — and that bypassed the one-rung cap for exactly the reader it
                # protects least. A reader who had EARNED stage 2 by proving
                # thirteen nodes sat their first placement, failed it, and was
                # written to 0 in one sitting. Upward the writer already goes
                # straight to the evidence, so the first-measurement case loses
                # nothing by using it.
                overall = _settle_stage(current, _general_target(general), own_result=placed)
            learner.save_profile(prof["name"], prof["age"], prof["hours_per_week"],
                                 prof["breadth"], overall, prof["domains"], settings,
                                 reader_id=reader_id)
        next_stage = None
        log.info("placement settled: %s at stage %d", s.domain, placed)
    learner.placement_update(s.domain, s.stage, history, settled, reader_id=reader_id)
    # The lowest rung this field can be asked at. A specialist field begins
    # where the general spine ends — radiology's 84 modules are all Forest — so
    # "the book has found where to open, a little below Forest" is not a kind
    # framing of a low result there, it is a false statement about a field with
    # nothing below Forest in it. The client needs the fact to say something
    # true instead.
    askable = _askable_stages(s.domain)
    return {"domain": s.domain, "score": round(result["score"], 2), "passed": passed,
            "credited_through_stage": credited_through, "suggest_stage": next_stage,
            "settled": settled,
            "field_floor": askable[0] if askable else 0,
            "single_rung": len(askable) == 1}


# ---------------- opening a specialist field ----------------

class DomainOpenIn(BaseModel):
    domain: str


@app.post("/api/domain/open")
def domain_open(s: DomainOpenIn, request: Request):
    """Let a reader who already has the grounding open a specialist field.

    General learning pathways start with concrete foundations. The clinical
    reference stage also supports readers arriving already holding
    the anatomy and the physics its modules are gated on. Making them prove
    Systems Physiology to the book before it will show them PI-RADS is a ritual
    that teaches nobody anything.

    So the reader may say so, once, and the book takes them at their word — and
    then says so out loud. The grounding is credited as ASSUMED, which is the
    same standing placement gives and which every surface already renders as
    "assumed, not yet proved". Nothing here is recorded as mastery earned, no
    growth is paid, and the reader can prove any of it later, at which point the
    assumption is replaced by the real thing.

    Only a declared specialist entry or reference stage can be opened this
    way. The introductory spine has no door of this kind: a reader cannot
    skip their own education by asserting it.
    """
    domain = next((d for d in curr.domains if d["id"] == s.domain), None)
    if domain is None:
        return JSONResponse({"error": "no such field"}, status_code=404)
    reference_stage = int(domain.get("reference_stage", domain.get("entry_stage", 0)))
    if reference_stage <= 0:
        return JSONResponse(
            {"error": "this field is travelled from the beginning, not opened"},
            status_code=409)

    own = [n for n in curr.nodes.values()
           if n["domain"] == s.domain and n["stage"] >= reference_stage]
    # Only what stands OUTSIDE the field: crediting its own nodes would be
    # crediting the very thing the reader came to learn.
    outside = sorted({p for n in own for p in n["prereqs"]
                      if curr.nodes.get(p, {}).get("domain") != s.domain})
    if not outside:
        return JSONResponse({"error": "this field has nothing to open"},
                            status_code=409)

    # Every write and read here belongs to the reader who asked, not to the
    # default profile. This endpoint predates Google sign-in by a few hours and
    # was written when reader_id=1 was the only reader there was; left alone
    # through the rebase it would have credited a signed-in reader's grounding
    # to the legacy profile, reported "66 modules opened" off that profile's
    # gates, and left the actual reader's field still locked.
    reader_id = current_reader(request)
    learner.seed_assumed(outside, reader_id=reader_id)
    learner.log_event("domain_opened", {"domain": s.domain, "credited": outside},
                      reader_id=reader_id)
    gates = learner.gate_map(reader_id=reader_id)
    proven = learner.proven_set(reader_id=reader_id)
    return {"domain": s.domain,
            "credited": [{"id": p, "title": curr.nodes[p]["title"]} for p in outside],
            "opened": sum(1 for n in own if curr.unlocked(n, gates, proven)),
            "total": len(own)}


# ---------------- tutor ----------------

# A tutor turn is relayed — to the local rule engine, or (once switched on) to
# api.anthropic.com. Both ends expect a chat transcript, so both fields are
# bounded at the door: an unconstrained `role` reaches the remote API as an
# invalid message, and an unconstrained `content` makes POST /api/tutor a relay
# for arbitrarily large payloads at this machine's expense. 8000 characters is
# far more than any reader types and far less than a paste of a whole article.
MAX_TUTOR_CHARS = 8000
MAX_TUTOR_MESSAGES = 60


class TutorMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=MAX_TUTOR_CHARS)


class TutorIn(BaseModel):
    messages: List[TutorMessage] = Field(..., max_length=MAX_TUTOR_MESSAGES)
    title: str = Field("", max_length=300)
    excerpt: str = Field("", max_length=MAX_TUTOR_CHARS)


def _tutor_remote_allowed(prof: Optional[dict]) -> bool:
    """Whether the reader has switched the remote (Claude) tutor ON.

    Opt-in, and deliberately so. An API key in the environment says the
    installation *could* answer remotely; it is not a child's consent to send
    their questions — and the article excerpt they are reading — to
    api.anthropic.com. Until someone deliberately turns this on from inside the
    app (POST /api/profile/settings {"tutor_remote_ok": true}), the local
    rule-based engine answers and nothing leaves the machine, exactly as if no
    key were configured. The switch works in both directions.
    """
    settings = (prof or {}).get("settings") or {}
    return bool(settings.get("tutor_remote_ok", False))


@app.post("/api/tutor", response_class=JSONResponse)
def ask_tutor(t: TutorIn, request: Request) -> JSONResponse:
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    stage = prof["stage"] if prof else 2
    if prof and t.title:
        domain = curr.domain_for_article(t.title)
        if domain:
            domain_stage = (prof.get("settings") or {}).get("domain_stage") or {}
            stage = domain_stage.get(domain, stage)
    excerpt = t.excerpt
    if not excerpt and t.title:
        s = wiki.get_summary(t.title)
        excerpt = (s or {}).get("extract", "")
    messages = [m.model_dump() for m in t.messages]
    # State the response type explicitly.  Tutor text is untrusted (it may
    # include user input or a remote model's reply), and must never be inferred
    # or served as HTML by a framework/analyser.
    # The name travels only now that the disclosure the reader is shown says so.
    # It named the conversation, the passage and the reading level but not the
    # name, and it could not be wired until that sentence was true — which it
    # now is (see the tutor-disclosure line in web/app.js).
    return JSONResponse(tutor.ask(
        messages, t.title, excerpt, stage,
        allow_remote=_tutor_remote_allowed(prof),
        reader=(prof or {}).get("name") or "",
    ))


# ---------------- roadmap & journal ----------------

@app.get("/api/roadmap")
def roadmap_api(request: Request):
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    if not prof:
        return JSONResponse({"error": "no profile"}, status_code=400)
    # Pace against what the reader can still be expected to need to learn.
    # Placement-assumed nodes are treated as covered for scheduling, but the
    # headline "mastered" count reports only what has actually been proven.
    # `deck` and `reading` are what make this plan THIS reader's: the first
    # prices maintenance from their own card count and lapse rate, the second
    # scales the instructional half by the rate their reading log actually
    # shows. Both were built with a documented per-reader term and then never
    # passed from here, so every reader saw the flat model.
    r = roadmap(prof, curr.graph(), learner.gate_map(reader_id=reader_id),
               proven=learner.proven_set(reader_id=reader_id),
               deck=learner.deck_stats(reader_id=reader_id),
               reading=learner.reading_minutes_by_title(reader_id=reader_id))
    r["nodes_mastered"] = learner.proven_count_current(reader_id=reader_id)
    r["nodes_assumed"] = max(0, learner.mastered_count(reader_id=reader_id)
                             - learner.proven_count_current(reader_id=reader_id))
    return r


@app.get("/api/journal")
def journal_api(request: Request):
    reader_id = current_reader(request)
    items = learner.journal(60, reader_id=reader_id)
    for it in items:
        if it.get("kind") == "mastered":
            node = curr.node(it.get("node_id", ""))
            if node:
                it["title"] = node["title"]
                it["domain"] = node["domain"]
    # The Journey page is where a reader looks for durable proof of who they
    # are becoming — the natural home for a record that outlives any one
    # streak, not something buried in the daily-quest sidebar.
    return {"items": items, "best_streak": learner.best_streak_days(reader_id=reader_id)}


# ---------------- story ----------------

@app.get("/api/story")
def story(request: Request):
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    if not prof:
        # Even the un-onboarded preview must be rendered: the source chapters
        # are tokenised, and raw {SUBJ}/{NAME} on the page is not a story.
        # Nothing is set aside before a reader has chosen fields, so the preview
        # numbers straight through — but it must carry `number` like the real
        # thing, or the page falls back to a different scheme for this one case.
        preview = []
        for i, ch in enumerate(STORY["chapters"]):
            c = _personalize(ch, "")
            c["set_aside"], c["read"], c["number"] = False, False, i + 1
            preview.append(c)
        return {"title": STORY["title"], "about": STORY["about"],
                "chapters": preview, "progress": 0, "can_advance": False}
    cur, progress, can_advance = _story_cursor(prof, reader_id)
    name = prof["name"]
    domains = prof.get("domains") or [d["id"] for d in curr.domains]
    chapters = []
    number = 0
    for i, ch in enumerate(STORY["chapters"]):
        c = _personalize(ch, name, story_mod.reader_pronouns(prof))
        node = curr.unfiltered.node(ch.get("leads_to", "") or "")
        if node and not curr.node(node["id"]):
            # A lesson this reader may not open is not one to point them at.
            c.pop("leads_to", None)
        # A chapter skipped because its field was never chosen was not "read".
        c["set_aside"] = bool(node) and node["domain"] not in domains
        c["read"] = i < progress and not c["set_aside"]
        c["current"] = i == progress
        # The reader's own numbering, counted over the reader's own story. The
        # page took its total from the chapters that are NOT set aside while
        # numbering every card from the raw array index, so the same screen
        # could say "11 of 15 chapters earned" and head a card "Chapter 19".
        # A chapter belonging to a field this reader never chose is not their
        # chapter number seven; it has no number in their story at all.
        if not c["set_aside"]:
            number += 1
            c["number"] = number
        else:
            c["number"] = None
        chapters.append(c)
    return {"title": _book_title(name), "about": STORY["about"],
            "chapters": chapters, "progress": progress,
            "can_advance": can_advance,
            "needs": None if can_advance else _story_needs(cur, reader_id)}


@app.post("/api/story/advance")
def story_advance(request: Request):
    reader_id = current_reader(request)
    prof = learner.get_profile(reader_id=reader_id)
    if not prof:
        return JSONResponse({"error": "no profile"}, status_code=400)
    chapter, progress, can_advance = _story_cursor(prof, reader_id, commit=True)
    if not can_advance:
        # The next page opens only once its lesson is mastered.
        return {"progress": progress, "advanced": False,
                "needs": chapter.get("leads_to") if chapter else None}
    settings = dict(prof.get("settings", {}))
    next_progress = progress + 1
    chapters = STORY["chapters"]
    settings["story_chapter_id"] = (chapters[next_progress]["id"]
                                     if next_progress < len(chapters) else chapters[-1]["id"])
    settings.pop("story_progress", None)
    learner.save_profile(prof["name"], prof["age"], prof["hours_per_week"],
                         prof["breadth"], prof["stage"], prof["domains"], settings,
                         reader_id=reader_id)
    learner.log_event("chapter", {"title": chapter.get("title", ""),
                                  "number": next_progress}, xp=15, reader_id=reader_id)
    return {"progress": next_progress, "advanced": True, "xp_gained": 15}


# ---------------- library management ----------------

@app.get("/api/library")
def library_catalog():
    return {"status": wiki.library_status(),
            "catalog": library.catalog_with_status(),
            "downloads": library.downloads_status()}


@app.post("/api/library/download")
def library_download(key: str = Body(..., embed=True)):
    return library.start_download(key)


@app.post("/api/library/rescan")
def library_rescan():
    wiki.rescan()
    return wiki.library_status()


# ---------------- static frontend ----------------

def _asset_tag(name: str) -> str:
    """A short fingerprint of a static file, for cache-busting its URL."""
    try:
        with open(os.path.join(WEB_DIR, name), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:10]
    except OSError:
        return "0"


@app.get("/app/", include_in_schema=False)
@app.get("/app/index.html", include_in_schema=False)
def app_shell():
    """The shell, with the stylesheet and scripts stamped by content hash.

    Without this the browser happily runs today's JavaScript against last
    week's stylesheet: the URLs never changed and the static mount sends no
    Cache-Control. It is not a hypothetical — an accessibility audit measured
    contrast against a stale stylesheet and reported failures the served CSS
    did not have.
    """
    with open(os.path.join(WEB_DIR, "index.html")) as fh:
        html = fh.read()
    html = html.replace("/app/styles.css", "/app/styles.css?v=" + _asset_tag("styles.css"))
    html = html.replace("/app/music-listening.js", "/app/music-listening.js?v=" + _asset_tag("music-listening.js"))
    html = html.replace("/app/lesson-models.js", "/app/lesson-models.js?v=" + _asset_tag("lesson-models.js"))
    for filename in ("spatial-models.js", "spatial-math.js", "spatial-molecular.js", "spatial-physical.js",
                     "spatial-cross-subject.js", "spatial-radiology.js", "spatial-module-objects.js",
                     "radiology-reference-models.js", "radiology-detailed-anatomy.js", "concept-models.js",
                     "review-game.js", "review-game.css", "prenatal-sequence.js", "prenatal-sequence.css",
                     "radiology-structured.js", "radiology-structured.css",
                     "math-integral-lab.js", "math-integral-lab.css",
                     "energy-momentum-lab.js", "energy-momentum-lab.css",
                     "fractions-lab.js", "fractions-lab.css",
                     "percentage-core.js", "percentage-lab.js", "percentage-lab.css",
                     "circuits-induction-core.js", "circuits-induction-lab.js", "circuits-induction-lab.css",
                     "math-ode-lab.js", "math-ode-lab.css", "math-eigenspace.js", "math-eigenspace.css",
                     "math-field-lab.js", "math-field-lab.css", "math-wave-lab.js", "math-wave-lab.css",
                     "math-probability-lab.js", "math-probability-lab.css", "speech-chunks.js", "physics-buoyancy-lab.js", "physics-buoyancy-lab.css", "physics-thermal-lab.js", "physics-thermal-lab.css", "physics-phase-lab.js", "physics-phase-lab.css", "math-measure-lab.js", "math-measure-lab.css", "physics-cycle-lab.js", "physics-cycle-lab.css", "math-operator-lab.js", "math-operator-lab.css", "physics-ensemble-lab.js", "physics-ensemble-lab.css", "math-curvature-lab.js", "math-curvature-lab.css", "physics-constraints-lab.js", "physics-constraints-lab.css", "spatial-fidelity.js", "spatial-quantum-information.js", "spatial-algebra.js", "spatial-logic.js", "spatial-number-theory.js", "math-systems-lab.js", "math-systems-lab.css", "math-number-theory-lab.js", "math-number-theory-lab.css", "number-theory-diagrams.js", "number-theory-diagrams.css", "spatial-number-theory-relations.js", "spatial-maxwell.js", "spatial-cosmology.js", "math-logic-lab.js", "math-logic-lab.css", "physics-maxwell-lab.js", "physics-maxwell-lab.css", "physics-cosmology-lab.js", "physics-cosmology-lab.css", "lesson-state.js", "math-topology-lab.js", "math-topology-lab.css", "math-algebra-lab.js", "math-algebra-lab.css", "physics-qft-lab.js", "physics-qft-lab.css", "spatial-qft.js", "physics-quantum-info-lab.js", "physics-quantum-info-lab.css", "physics-relativity-lab.js", "physics-relativity-lab.css", "math-complex-lab.js", "math-complex-lab.css", "physics-quantum-lab.js", "physics-quantum-lab.css", "math-convergence-lab.js", "math-convergence-lab.css", "math-numerical-lab.js", "math-numerical-lab.css",
                     "decimal-core.js", "decimal-lab.js", "decimal-lab.css", "decimal-spatial.js",
                     "ratio-core.js", "ratio-lab.js", "ratio-lab.css", "ratio-spatial.js",
                     "base-ten-core.js", "base-ten-lab.js", "base-ten-lab.css", "base-ten-spatial.js",
                     "algebra-functions-core.js", "algebra-functions-lab.js", "algebra-functions-lab.css", "algebra-functions-spatial.js", "coordinate-plane-core.js", "coordinate-plane-spatial.js", "coordinate-plane-lab.js", "coordinate-plane-lab.css", "geometry-measures-core.js", "geometry-measures-lab.js", "geometry-measures-lab.css", "vector-components-core.js", "vector-components-scene.js", "vector-components-lab.js", "vector-components-lab.css"):
        html = html.replace("/app/" + filename, "/app/" + filename + "?v=" + _asset_tag(filename))
    html = html.replace("/app/app.js", "/app/app.js?v=" + _asset_tag("app.js"))
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/")
def index():
    return app_shell()


# ---------------- the door ----------------

# The picker: each profile's name to tap, then its four-digit PIN. The page
# and its script are self-contained and public (PROFILE_DOOR_PATHS), because
# the stylesheet and app behind the door are not. It carries no user input:
# the names arrive by fetch from /api/profiles/door and are set as text.

@app.get(SIGN_IN_PATH)
def sign_in_form():
    return FileResponse(os.path.join(WEB_DIR, "profiles.html"),
                        media_type="text/html", headers=_no_store())


@app.get("/family")
def family_page(request: Request):
    if not _is_parent(request):
        return RedirectResponse("/", status_code=303, headers=_no_store())
    return FileResponse(os.path.join(WEB_DIR, "family.html"),
                        media_type="text/html", headers=_no_store())


@app.get("/feedback")
def feedback_page(request: Request):
    if access.current_tier() == access.CHILD:
        return RedirectResponse("/", status_code=303, headers=_no_store())
    return FileResponse(os.path.join(WEB_DIR, "feedback.html"),
                        media_type="text/html", headers=_no_store())


@app.post("/sign-out")
def sign_out(request: Request):
    response = RedirectResponse(SIGN_IN_PATH, status_code=303,
                                headers=_no_store())
    response.delete_cookie(ACCESS_COOKIE, path="/")
    token = request.cookies.get(READER_COOKIE, "")
    if token:
        learner.delete_session(token)
    response.delete_cookie(READER_COOKIE, path="/")
    return response


@app.get("/healthz")
def healthz():
    # A healthy process must also be able to load the reference galleries.
    # This checks metadata/provenance integrity, not clinical approval.
    from .radiology_catalog import _structure_atlases, _source_anatomy_references, _source_motion_references, _source_study_references
    _structure_atlases()
    _source_anatomy_references()
    _source_motion_references()
    _source_study_references()
    from .source_native_inspectors import references as native_inspectors
    native_inspectors()
    from .source_blob_delivery import validate_raster_bindings, validate_context_documents
    from . import radiology_catalog
    with open(os.path.join(ROOT, 'data/radiology/radiology-static-rasters.json'), encoding='utf-8') as source:
        raster_inventory = json.load(source)['files']
    atlas = _structure_atlases()
    validate_raster_bindings([row for rows in atlas.values() for row in rows], raster_inventory)
    from .stroke_source_delivery import validate_raster_bindings as validate_stroke_rasters
    validate_stroke_rasters([row for rows in atlas.values() for row in rows], raster_inventory)
    validate_context_documents(radiology_catalog.detail(curr, radiology_catalog.resolve('ra.ct-traumatic-haemorrhage'))['radiology_reference']['source_context_documents'])
    return {"ok": True, "nodes": len(curr.nodes), "archives": len(wiki.archives),
            "source_gallery_metadata_validated": True, "source_model_metadata_validated": True, "source_motion_metadata_validated": True,
            "source_study_metadata_validated": True, "source_native_inspector_metadata_validated": True,
            "source_blob_metadata_validated": True, "source_stroke_metadata_validated": True,
            "source_pulmonary_metadata_validated": True}




# Large, already-public source media live on the CDN in hosted builds. The
# original app route still crosses the reader access gate before redirecting.
@app.api_route("/app/studies/{study}/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def source_study_delivery(study: str, asset: str, request: Request):
    from .radiology_catalog import _source_study_references
    rows = [row for entries in _source_study_references().values() for row in entries]
    row = next((r for r in rows if r['id'] == study), None)
    if row is None:
        return JSONResponse({"detail": "Unknown source study file"}, status_code=404)
    filename = next((name for name in row['files'] if name == asset), None)
    if filename is None:
        return JSONResponse({"detail": "Unknown source study file"}, status_code=404)
    if os.environ.get("VERCEL"):
        return RedirectResponse('/source-media/studies/' + row['id'] + '/' + filename, status_code=307)
    # Study viewers verify the original gzip container before decompressing it.
    # Mesh delivery instead uses gzip as HTTP content encoding; keep them distinct.
    if filename.endswith('.bin.gz'):
        return FileResponse(os.path.join(WEB_DIR, 'studies', row['id'], filename),
                            media_type='application/octet-stream', headers={'Cache-Control': 'no-cache'})
    return await app.state.source_static.get_response('studies/' + row['id'] + '/' + filename, request.scope)


@app.api_route("/app/anatomy/brain-fine-massp2/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def native_brain_payload_delivery(asset: str, request: Request):
    from .source_native_inspectors import delivery, PREFIX
    src = PREFIX + asset
    row = delivery()['files'].get(src)
    if row is None:
        # Inspector code, metadata and attribution remain authenticated app files.
        if asset in {'reference.html', 'reference.js', 'manifest.json', 'ATTRIBUTION.md'}:
            response = await app.state.source_static.get_response('anatomy/brain-fine-massp2/' + asset, request.scope)
            if asset == 'reference.html':
                host = delivery()['blob_hostname']
                response.headers['Content-Security-Policy'] = CSP.replace("connect-src 'self';", "connect-src 'self' https://" + host + ";")
            return response
        return JSONResponse({'detail': 'Unknown native source payload'}, status_code=404)
    if os.environ.get('VERCEL'):
        return RedirectResponse(row['url'], status_code=307, headers={'Cache-Control': 'private, no-store'})
    # The selected path comes from the reviewed inventory, not arbitrary input.
    return await app.state.source_static.get_response(src.removeprefix('/app/'), request.scope)


@app.api_route("/app/anatomy/soop-stroke-sub342/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def native_stroke_payload_delivery(asset: str, request: Request):
    from .stroke_source_delivery import delivery, NATIVE_PREFIX, NATIVE_BLOB_PREFIX
    from .stroke_native_inspectors import references
    references()
    src = NATIVE_PREFIX + asset
    row = delivery()['files'].get(src)
    if row is None:
        if asset in {'reference.html', 'reference.js', 'manifest.json'}:
            response = await app.state.source_static.get_response('anatomy/soop-stroke-sub342/' + asset, request.scope)
            response.headers['Cache-Control'] = 'private, no-store'
            if asset == 'reference.html':
                response.headers['Content-Security-Policy'] = CSP.replace("connect-src 'self';", "connect-src 'self' " + NATIVE_BLOB_PREFIX + ";")
            return response
        return JSONResponse({'detail': 'Unknown native stroke source file'}, status_code=404)
    if os.environ.get('VERCEL'):
        return RedirectResponse(row['url'], status_code=307, headers={'Cache-Control': 'private, no-store'})
    return FileResponse(os.path.join(WEB_DIR, src.removeprefix('/app/')), media_type=row['content_type'], headers={'Cache-Control': 'private, no-store'})


@app.api_route("/app/anatomy/lidc-idri-0525/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def native_pulmonary_payload_delivery(asset: str, request: Request):
    from .pulmonary_source_delivery import (AUTHORED_FILES, BLOB_PREFIX, PREFIX,
                                            delivery, expected_files, validate_local_file)
    from .pulmonary_native_inspectors import references
    src = PREFIX + asset
    # Authorisation has already run in the outer guard. Compare the raw ASGI
    # path as well as the decoded identifier: encoded separators, aliases and
    # traversal must not turn into a legitimate source selection.
    if (request.scope.get('raw_path', b'') != src.encode('ascii', errors='replace')
            or asset not in AUTHORED_FILES and asset not in expected_files()):
        return JSONResponse({'detail': 'Unknown native pulmonary source file'}, status_code=404,
                            headers={'Cache-Control': 'private, no-store'})
    references()
    if asset in AUTHORED_FILES:
        response = await app.state.source_static.get_response('anatomy/lidc-idri-0525/' + asset, request.scope)
        response.headers['Cache-Control'] = 'private, no-store'
        if asset == 'reference.html':
            response.headers['Content-Security-Policy'] = CSP.replace(
                "connect-src 'self';", "connect-src 'self' " + BLOB_PREFIX + ";"
            ).replace("frame-ancestors 'none';", "frame-ancestors 'self';")
        return response
    row = delivery()['files'][src]
    # Check a selected local file again even when metadata has been cached.
    # A present corrupt file must never silently fall back to the hosted copy.
    validate_local_file(src, row)
    if os.environ.get('VERCEL'):
        return RedirectResponse(row['url'], status_code=307, headers={'Cache-Control': 'private, no-store'})
    return FileResponse(os.path.join(WEB_DIR, src.removeprefix('/app/')),
                        media_type=row['content_type'], headers={'Cache-Control': 'private, no-store'})


@app.api_route("/app/anatomy/glioblastoma-ba2/index.html", methods=["GET", "HEAD"], include_in_schema=False)
async def glioblastoma_viewer(request: Request):
    response = await app.state.source_static.get_response("anatomy/glioblastoma-ba2/index.html", request.scope)
    response.headers["Content-Security-Policy"] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/bp3d-thoracic-4.3/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def thoracic_source_delivery(asset: str, request: Request):
    from .thoracic_native_inspectors import AUTHORED, PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if (not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii')
            or asset not in registry()['files']):
        return JSONResponse({'detail': 'Unknown thoracic source asset'}, status_code=404,
                            headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/bp3d-thoracic-4.3/' + asset,
                                status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/bp3d-thoracic-4.3/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'reference.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/totalseg-s0028-lungs/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def thoracic_lung_delivery(asset: str, request: Request):
    from .thoracic_lung_native import AUTHORED, PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown lung source asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/totalseg-s0028-lungs/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/totalseg-s0028-lungs/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/totalseg-s0028-basal-context/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def thoracic_basal_delivery(asset: str, request: Request):
    from .thoracic_basal_context import AUTHORED, PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown basal source asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/totalseg-s0028-basal-context/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/totalseg-s0028-basal-context/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/totalseg-v1-s0028-cardiac/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def cardiac_native_delivery(asset: str, request: Request):
    from .cardiac_native_inspector import AUTHORED, ATLAS, PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown cardiac source asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/hippunfold-hcp101006-registered/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def hippocampal_reference_delivery(asset: str, request: Request):
    from .hippunfold_reference import AUTHORED, ATLAS, PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown hippocampal reference asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/spl-nac-limbic/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def spl_limbic_reference_delivery(asset: str, request: Request):
    from .spl_limbic_reference import AUTHORED, ATLAS, PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown SPL limbic reference asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/spl-nac-reporting/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def spl_reporting_reference_delivery(asset: str, request: Request):
    from .spl_reporting_reference import AUTHORED, ATLAS, PREFIX, registry, references, validate_file, manifest_bytes
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown SPL reporting asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset == 'manifest.json':
        return Response(manifest_bytes(), media_type='application/json', headers={'Cache-Control': 'private, no-store'})
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response

@app.api_route("/app/anatomy/spl-epilepsy-context/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def epilepsy_context_reference_delivery(asset: str, request: Request):
    from .spl_epilepsy_reference import ATLAS, AUTHORED, PREFIX, references, validate_file, manifest_bytes
    from . import spl_reporting_reference as source
    src = PREFIX + asset
    if (not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or
            asset not in AUTHORED and asset not in set(source.registry()['files']) - source.AUTHORED):
        return JSONResponse({'detail': 'Unknown epilepsy source context resource'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    if asset not in AUTHORED:
        return RedirectResponse(source.PREFIX + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    validate_file(asset)
    if asset == 'manifest.json':
        return Response(manifest_bytes(), media_type='application/json', headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/spl-additional-source/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def spl_additional_reference_delivery(asset: str, request: Request):
    from .spl_additional_reference import ATLAS, PREFIX, registry, references, validate_file, manifest_bytes
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown additional SPL source resource'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset == 'manifest.json':
        return Response(manifest_bytes(), media_type='application/json', headers={'Cache-Control': 'private, no-store'})
    if asset.endswith('.gz') and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/spl-sellar-interfaces/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def sellar_interface_delivery(asset: str, request: Request):
    from .sellar_interface_reference import ATLAS, PREFIX, registry, references, validate_file, metadata_bytes
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown sellar source resource'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset in registry()['virtual_metadata']:
        return Response(metadata_bytes(asset), media_type='application/json', headers={'Cache-Control': 'private, no-store'})
    if asset.endswith(('.svg', '.mesh.gz')) and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'viewer/index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/cavernous-source-photographs/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def cavernous_photo_delivery(asset: str, request: Request):
    from .cavernous_photo_reference import ATLAS, PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown dissection resource'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'viewer/index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("img-src 'self' data:", "img-src 'self' blob: data:")
    return response


@app.api_route("/app/anatomy/pituitary-pandit-case1/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def pituitary_case_delivery(asset: str, request: Request):
    from .pituitary_case_reference import ATLAS, PREFIX, registry, references, validate_file, metadata_bytes, local_payload
    src = PREFIX + asset
    data = registry()
    if (not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or
            asset not in set(data['files']) | set(data['payloads']) | set(data['originals'])):
        return JSONResponse({'detail': 'Unknown processed pituitary source resource'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    if asset in data['payloads'] or asset in data['originals']:
        row = data['payloads'].get(asset, data['originals'].get(asset))
        requested_range = request.headers.get('range')
        if requested_range:
            import re
            match = re.fullmatch(r'bytes=(\d+)-(\d+)', requested_range)
            if not match or not 0 <= int(match[1]) <= int(match[2]) < row['bytes']:
                return Response(status_code=416, headers={'Content-Range': 'bytes */' + str(row['bytes']), 'Cache-Control': 'private, no-store'})
        path = local_payload(asset) if asset in data['payloads'] else None
        if path is not None:
            return FileResponse(path, media_type='application/octet-stream', headers={'Cache-Control': 'private, no-store'})
        if requested_range:
            from .pituitary_case_reference import remote_range
            start, end = int(match[1]), int(match[2])
            if end - start + 1 > 2 * 1024 * 1024:
                return Response(status_code=416, headers={'Content-Range': 'bytes */' + str(row['bytes']), 'Cache-Control': 'private, no-store'})
            if request.method == 'HEAD':
                return Response(status_code=206, headers={'Content-Range': f'bytes {start}-{end}/{row["bytes"]}', 'Content-Length': str(end-start+1), 'Cache-Control': 'private, no-store'})
            try:
                content = await remote_range(asset, start, end)
            except (ValueError, OSError):
                return JSONResponse({'detail': 'Source range temporarily unavailable'}, status_code=502, headers={'Cache-Control': 'private, no-store'})
            return Response(content, status_code=206, media_type='application/octet-stream', headers={'Content-Range': f'bytes {start}-{end}/{row["bytes"]}', 'Accept-Ranges': 'bytes', 'Cache-Control': 'private, no-store'})
        if asset.startswith('source-models/'):
            from .pituitary_case_reference import remote_range
            if request.method == 'HEAD':
                return Response(headers={'Content-Length': str(row['bytes']), 'Cache-Control': 'private, no-store'})
            try:
                content = await remote_range(asset, 0, row['bytes'] - 1)
            except (ValueError, OSError):
                return JSONResponse({'detail': 'Source model temporarily unavailable'}, status_code=502, headers={'Cache-Control': 'private, no-store'})
            return Response(content, media_type='application/octet-stream', headers={'Cache-Control': 'private, no-store'})
        return RedirectResponse(row['url'], status_code=307, headers={'Cache-Control': 'private, no-store'})
    validate_file(asset)
    if asset in data['virtual_metadata']:
        return Response(metadata_bytes(asset), media_type='application/json', headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'provided-plane-viewer/index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("connect-src 'self';", "connect-src 'self' https://ja2lsnp9uca4bivw.public.blob.vercel-storage.com;")
    return response


@app.api_route("/app/anatomy/holiatlas/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def holiatlas_reference_delivery(asset: str, request: Request):
    from .holiatlas_reference import AUTHORED, ATLAS, PREFIX, registry, references, validate_file, metadata_bytes
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown holiAtlas asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset in {'manifest.json', 'labels.json', 'hierarchy.json'}:
        return Response(metadata_bytes(asset), media_type='application/json', headers={'Cache-Control': 'private, no-store'})
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response



@app.api_route("/app/anatomy/schirmer-vascular/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def schirmer_vascular_reference_delivery(asset: str, request: Request):
    from .schirmer_vascular_reference import AUTHORED, ATLAS, PREFIX, registry, references, validate_file, metadata_bytes
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown vascular template asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    if asset in {'manifest.json', 'labels.json', 'hierarchy.json'}:
        return Response(metadata_bytes(asset), media_type='application/json', headers={'Cache-Control': 'private, no-store'})
    if asset not in AUTHORED and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/anatomy/' + ATLAS + '/' + asset, status_code=307, headers={'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
    return response


@app.api_route("/app/anatomy/nextbrain/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def nextbrain_reference_delivery(asset: str, request: Request):
    from .nextbrain_reference import AUTHORED, PREFIX, BLOB_HOST, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in AUTHORED:
        return JSONResponse({'detail': 'Unknown NextBrain reference asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    response = await app.state.source_static.get_response('anatomy/nextbrain/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("connect-src 'self';", "connect-src 'self' " + BLOB_HOST + ";")
    return response


@app.api_route("/app/anatomy/openear-zeta-native/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def openear_native_reference_delivery(asset: str, request: Request):
    from .openear_native_reference import AUTHORED, ATLAS, PREFIX, BLOB_HOST, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in AUTHORED:
        return JSONResponse({'detail': 'Unknown OpenEar native reference asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("connect-src 'self';", "connect-src 'self' " + BLOB_HOST + ";")
    return response


@app.api_route("/app/anatomy/dryad-hippocampal-case10/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def hippocampal_rater_reference_delivery(asset: str, request: Request):
    from .hippocampal_rater_reference import AUTHORED, ATLAS, PREFIX, BLOB_HOST, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in AUTHORED:
        return JSONResponse({'detail': 'Unknown hippocampal reference asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("connect-src 'self';", "connect-src 'self' " + BLOB_HOST + ";")
    return response


@app.api_route("/app/anatomy/bonn-fcd-case4/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def bonn_fcd_reference_delivery(asset: str, request: Request):
    from .bonn_fcd_reference import AUTHORED, ATLAS, PREFIX, BLOB_HOST, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in AUTHORED:
        return JSONResponse({'detail': 'Unknown FCD reference asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("connect-src 'self';", "connect-src 'self' " + BLOB_HOST + ";")
    return response


@app.api_route("/app/anatomy/spl-source-contacts/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def cortical_contact_reference_delivery(asset: str, request: Request):
    from .cortical_contact_reference import AUTHORED, ATLAS, PREFIX, BLOB_HOST, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in AUTHORED:
        return JSONResponse({'detail': 'Unknown source contact reference asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    response = await app.state.source_static.get_response('anatomy/' + ATLAS + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("connect-src 'self';", "connect-src 'self' " + BLOB_HOST + ";")
    return response


async def cardiac_wall_context_delivery(identifier: str, asset: str, request: Request):
    from .cardiac_wall_context import registry, references, validate_file
    group = registry()['groups'][identifier]
    src = group['prefix'] + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in group['files']:
        return JSONResponse({'detail': 'Unknown cardiac context resource'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(identifier, asset)
    if asset not in group['authored'] and os.environ.get('VERCEL'):
        return RedirectResponse('/source-media/' + group['directory'].removeprefix('web/') + '/' + asset,
                                status_code=307, headers={'Cache-Control': 'private, no-store'})
    if identifier == 'baskaran-2020-cardiac-comparisons' and asset == 'image-inventory.json.gz':
        return Response(validate_file(identifier, asset).read_bytes(), media_type='application/json',
                        headers={'Content-Encoding': 'gzip', 'Cache-Control': 'private, no-store'})
    response = await app.state.source_static.get_response(group['directory'].removeprefix('web/') + '/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';")
        if identifier == 'baskaran-2020-cardiac-comparisons':
            response.headers['Content-Security-Policy'] = response.headers['Content-Security-Policy'].replace("img-src 'self' data: ", "img-src 'self' data: blob: ")
    return response


@app.api_route("/app/anatomy/bp3d-cardiac-4.3/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def cardiac_curated_context_delivery(asset: str, request: Request):
    return await cardiac_wall_context_delivery('bp3d-cardiac-original-context', asset, request)


@app.api_route("/app/reference-media/cardiac-comparisons-2020/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def cardiac_comparison_context_delivery(asset: str, request: Request):
    return await cardiac_wall_context_delivery('baskaran-2020-cardiac-comparisons', asset, request)


@app.api_route("/app/source-labels/thoracic/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def thoracic_source_label_delivery(asset: str, request: Request):
    from .thoracic_source_labels import PREFIX, registry, references, validate_file
    src = PREFIX + asset
    if not src.isascii() or request.scope.get('raw_path', b'') != src.encode('ascii') or asset not in registry()['files']:
        return JSONResponse({'detail': 'Unknown source-label asset'}, status_code=404, headers={'Cache-Control': 'private, no-store'})
    references()
    validate_file(asset)
    response = await app.state.source_static.get_response('source-labels/thoracic/' + asset, request.scope)
    response.headers['Cache-Control'] = 'private, no-store'
    if asset == 'index.html':
        response.headers['Content-Security-Policy'] = CSP.replace("frame-ancestors 'none';", "frame-ancestors 'self';").replace("img-src 'self' data: ", "img-src 'self' data: blob: ")
    return response


@app.api_route("/app/anatomy/cptac-endometrial/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def endometrial_source_delivery(asset: str, request: Request):
    directory = os.path.join(WEB_DIR, "anatomy", "cptac-endometrial")
    with open(os.path.join(directory, "source.json"), encoding="utf-8") as source:
        manifest = json.load(source)
    chunks = {chunk["file"] for sequence in manifest["sequences"].values() for chunk in sequence["chunks"]}
    if asset not in chunks | {"index.html", "viewer.js", "viewer.css", "source.json"}:
        return JSONResponse({"detail": "Unknown endometrial source asset"}, status_code=404)
    if asset in chunks and os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/anatomy/cptac-endometrial/" + asset, status_code=307)
    return await app.state.source_static.get_response("anatomy/cptac-endometrial/" + asset, request.scope)


@app.api_route("/app/anatomy/colonvessels-pat012/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def colonvessels_source_delivery(asset: str, request: Request):
    with open(os.path.join(WEB_DIR, "anatomy", "colonvessels-pat012", "delivery.json"), encoding="utf-8") as source:
        files = json.load(source)["files"]
    if asset not in files and asset != "delivery.json":
        return JSONResponse({"detail": "Unknown vessel source asset"}, status_code=404)
    if asset.endswith(".gz") and os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/anatomy/colonvessels-pat012/" + asset, status_code=307)
    return await app.state.source_static.get_response("anatomy/colonvessels-pat012/" + asset, request.scope)


@app.api_route("/app/anatomy/liver-regions-mri/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def liver_region_delivery(asset: str, request: Request):
    with open(os.path.join(WEB_DIR, "anatomy", "liver-regions-mri", "delivery.json"), encoding="utf-8") as source:
        files = json.load(source)["files"]
    if asset not in files and asset != "delivery.json":
        return JSONResponse({"detail": "Unknown liver source asset"}, status_code=404)
    if asset.endswith(".gz") and os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/anatomy/liver-regions-mri/" + asset, status_code=307)
    return await app.state.source_static.get_response("anatomy/liver-regions-mri/" + asset, request.scope)


@app.api_route("/app/anatomy/bp3d-biliary-4.3/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def biliary_source_delivery(asset: str, request: Request):
    with open(os.path.join(WEB_DIR, "anatomy", "bp3d-biliary-4.3", "delivery.json"), encoding="utf-8") as source:
        files = json.load(source)["files"]
    if asset not in files and asset != "delivery.json":
        return JSONResponse({"detail": "Unknown biliary source asset"}, status_code=404)
    if asset.endswith(".gz") and os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/anatomy/bp3d-biliary-4.3/" + asset, status_code=307)
    return await app.state.source_static.get_response("anatomy/bp3d-biliary-4.3/" + asset, request.scope)


@app.api_route("/app/anatomy/phlf-center2-24/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def phlf_tumour_delivery(asset: str, request: Request):
    with open(os.path.join(WEB_DIR, "anatomy", "phlf-center2-24", "delivery.json"), encoding="utf-8") as source:
        files = json.load(source)["files"]
    if asset not in files and asset != "delivery.json":
        return JSONResponse({"detail": "Unknown PHLF source asset"}, status_code=404)
    if asset.endswith(".gz") and os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/anatomy/phlf-center2-24/" + asset, status_code=307)
    return await app.state.source_static.get_response("anatomy/phlf-center2-24/" + asset, request.scope)


@app.api_route("/app/anatomy/hva-ct-318/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def hva_ct_delivery(asset: str, request: Request):
    with open(os.path.join(WEB_DIR, "anatomy", "hva-ct-318", "delivery.json"), encoding="utf-8") as source:
        files = json.load(source)["files"]
    if asset not in files and asset != "delivery.json":
        return JSONResponse({"detail": "Unknown HVA-CT source asset"}, status_code=404)
    if asset.endswith(".gz") and os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/anatomy/hva-ct-318/" + asset, status_code=307)
    return await app.state.source_static.get_response("anatomy/hva-ct-318/" + asset, request.scope)


# Resolve the route parameter to a directory constructed solely from registered names.
from .lnq_nodal_reference import ATLAS as LNQ_NODE_ATLAS, delivery as lnq_nodal_delivery
from .lynos_pat9_reference import ATLAS as LYNOS_NODE_ATLAS, delivery as lynos_nodal_delivery
from .recist_pelvic_reference import CASES as RECIST_NODE_CASES, delivery as recist_nodal_delivery

NODE_SOURCE_ATLASES = frozenset((*RECIST_NODE_CASES, LNQ_NODE_ATLAS, LYNOS_NODE_ATLAS))
MESH_SOURCE_DIRECTORIES = {
    name: "anatomy/" + name
    for name in (
        *NODE_SOURCE_ATLASES, "medseg-liver-001", "ct-torso-s0028", "segthy-001", "zanatomy-salivary", "aneurysm-cta-018", "cmha-mca-005", "rhuh-sah-001",
        "bp3d-dural-4.3", "ward-swi-s1", "illinois-uterus", "endometriosis-mri-evidence",
        "hyperpic-venous", "venat", "ccth-a01-roi",
    )
}


@app.api_route("/app/anatomy/{atlas}/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def source_mesh_delivery(atlas: str, asset: str, request: Request):
    directory = MESH_SOURCE_DIRECTORIES.get(atlas)
    if directory is not None:
        registered_atlas = directory.removeprefix("anatomy/")
        if registered_atlas in RECIST_NODE_CASES:
            files = recist_nodal_delivery(registered_atlas)
        elif registered_atlas == LNQ_NODE_ATLAS:
            files = lnq_nodal_delivery()
        elif registered_atlas == LYNOS_NODE_ATLAS:
            files = lynos_nodal_delivery()
        else:
            with open(os.path.join(WEB_DIR, directory, "delivery.json"), encoding="utf-8") as source:
                files = json.load(source)["files"]
        if asset not in files and asset != "delivery.json":
            return JSONResponse({"detail": "Unknown source study asset"}, status_code=404)
        if asset.endswith(".gz") and os.environ.get("VERCEL"):
            return RedirectResponse("/source-media/" + directory + "/" + asset, status_code=307)
        response = await app.state.source_static.get_response(directory + "/" + asset, request.scope)
        if ((registered_atlas in NODE_SOURCE_ATLASES and asset in {"index.html", "surfaces.html", "comparison.html"})
                or (registered_atlas in {"medseg-liver-001", "ct-torso-s0028", "segthy-001", "zanatomy-salivary"} and asset == "index.html")):
            response.headers["Content-Security-Policy"] = CSP.replace(
                "frame-ancestors 'none';", "frame-ancestors 'self';"
            )
        return response

    allowed = {"bodyparts3d", "hra-female-pelvis-v1.10", "bp3d-carotid-4.3", "bp3d-sella-4.3", "msk-atlas", "msk-cervical", "msk-mri-knee", "msk-mri-ankle", "liu-lumbosacral-sub03", "verse521", "hvsmr2-pat7", "openear-zeta", "totalseg-v3-s0358", "totalseg-v3-esophagus-s0358", "ispy1-expert1002", "prostate-biopsy0001"}
    mri_atlases = {"ispy1-expert1002", "prostate-biopsy0001", "fedbca-center1-001", "fedbca-center2-01", "fedbca-center3-01", "fedbca-center4-01"}
    allowed |= mri_atlases
    if (os.environ.get("VERCEL") and atlas in allowed
            and (asset.endswith((".bin", ".bin.gz")) or (atlas in {"verse521", "totalseg-v3-s0358", "totalseg-v3-esophagus-s0358"} | mri_atlases and asset == ('mri-reference.html' if atlas in mri_atlases else 'ct-reference.html')))
            and all(part not in {"", ".", ".."} for part in asset.split("/"))
            and "\\" not in asset):
        from urllib.parse import quote, urlencode
        target = "/source-media/anatomy/" + atlas + "/" + quote(asset, safe="/")
        query = urlencode(request.query_params.multi_items())
        if query:
            target += "?" + query
        return RedirectResponse(target, status_code=307)
    return await app.state.source_static.get_response("anatomy/" + atlas + "/" + asset, request.scope)


@app.api_route("/app/illustrations/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def lesson_illustration_delivery(asset: str, request: Request):
    from .curriculum import LESSON_ILLUSTRATION_URLS
    url = "/app/illustrations/" + asset
    if url not in LESSON_ILLUSTRATION_URLS:
        return JSONResponse({"detail": "Unknown lesson illustration"}, status_code=404)
    if os.environ.get("VERCEL"):
        from urllib.parse import quote, urlencode
        target = "/source-media/illustrations/" + quote(asset, safe="/")
        query = urlencode(request.query_params.multi_items())
        if query:
            target += "?" + query
        return RedirectResponse(target, status_code=307)
    return await app.state.source_static.get_response("illustrations/" + asset, request.scope)


@app.api_route("/app/reference-media/radiology-motion/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def source_motion_delivery(asset: str, request: Request):
    from .radiology_catalog import _source_motion_references
    url = "/app/reference-media/radiology-motion/" + asset
    if not any(url in {r["src"], r["original_src"]} for rows in _source_motion_references().values() for r in rows):
        return JSONResponse({"detail": "Unknown source motion reference"}, status_code=404)
    if os.environ.get("VERCEL"):
        from urllib.parse import quote, urlencode
        target = "/source-media/reference-media/radiology-motion/" + quote(asset, safe="")
        query = urlencode(request.query_params.multi_items())
        return RedirectResponse(target + ("?" + query if query else ""), status_code=307)
    return await app.state.source_static.get_response("reference-media/radiology-motion/" + asset, request.scope)


@app.api_route("/app/reference-media/annotated-ct/{reference}/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def annotated_ct_delivery(reference: str, asset: str, request: Request):
    from .radiology_catalog import annotated_ct_frames
    path = "reference-media/annotated-ct/" + reference + "/" + asset
    if "/app/" + path not in annotated_ct_frames():
        return JSONResponse({"detail": "Unknown annotated CT frame"}, status_code=404)
    if os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/" + path, status_code=307)
    return await app.state.source_static.get_response(path, request.scope)


@app.api_route("/app/reference-media/radiology-open/traumatic-haemorrhage/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def publication_blob_delivery(asset: str, request: Request):
    from .source_blob_delivery import delivery, PREFIX
    src = PREFIX + asset
    row = delivery()['files'].get(src)
    if row is None:
        return JSONResponse({'detail': 'Unknown original publication asset'}, status_code=404)
    if os.environ.get('VERCEL'):
        return RedirectResponse(row['url'], status_code=307, headers={'Cache-Control': 'private, no-store'})
    return await app.state.source_static.get_response(src.removeprefix('/app/'), request.scope)


@app.api_route("/app/reference-media/radiology-open/acute-stroke/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def stroke_publication_blob_delivery(asset: str, request: Request):
    from .stroke_source_delivery import delivery, PUBLICATION_PREFIX
    src = PUBLICATION_PREFIX + asset
    row = delivery()['files'].get(src)
    if row is None:
        return JSONResponse({'detail': 'Unknown original stroke publication asset'}, status_code=404)
    if os.environ.get('VERCEL'):
        return RedirectResponse(row['url'], status_code=307, headers={'Cache-Control': 'private, no-store'})
    return FileResponse(os.path.join(WEB_DIR, src.removeprefix('/app/')), media_type=row['content_type'], headers={'Cache-Control': 'private, no-store'})


@app.api_route("/app/reference-media/radiology-open/{asset:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def radiology_image_delivery(asset: str, request: Request):
    import json
    url = "/app/reference-media/radiology-open/" + asset
    with open(os.path.join(ROOT, "data/radiology/radiology-open-images.json"), encoding="utf-8") as source:
        registry = json.load(source)
    from .salivary_ultrasound_reference import SRC as salivary_src, figures as salivary_figures
    from .cervical_node_figures import by_url as published_node_figures
    if url == salivary_src:
        salivary_figures()  # Verify the independent photographic source before delivery.
    elif not any(row.get("src") == url or row.get("original_publication_pdf", {}).get("src") == url
                 for rows in registry.values() for row in rows) and url not in published_node_figures():
        return JSONResponse({"detail": "Unknown source image"}, status_code=404)
    if os.environ.get("VERCEL"):
        from urllib.parse import quote, urlencode
        target = "/source-media/reference-media/radiology-open/" + quote(asset, safe="/")
        query = urlencode(request.query_params.multi_items())
        if query:
            target += "?" + query
        return RedirectResponse(target, status_code=307)
    return await app.state.source_static.get_response("reference-media/radiology-open/" + asset, request.scope)


@app.api_route("/app/reference-media/prenatal-development/prenatal-development.gif", methods=["GET", "HEAD"], include_in_schema=False)
async def prenatal_gif_delivery():
    if os.environ.get("VERCEL"):
        return RedirectResponse("/source-media/reference-media/prenatal-development/prenatal-development.gif", status_code=307)
    return FileResponse(os.path.join(WEB_DIR, "reference-media/prenatal-development/prenatal-development.gif"), media_type="image/gif")


@app.api_route("/app/reference-media/prenatal-development/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
async def prenatal_frame_delivery(asset: str, request: Request):
    # The original lossless frames join the GIF on the CDN. The app URL still
    # crosses the same reader access gate, and the manifest stays in Python.
    if os.environ.get("VERCEL") and re.fullmatch(r"day-[0-9]{3}\.webp", asset):
        from urllib.parse import urlencode
        target = "/source-media/reference-media/prenatal-development/" + asset
        query = urlencode(request.query_params.multi_items())
        if query:
            target += "?" + query
        return RedirectResponse(target, status_code=307)
    return await app.state.source_static.get_response("reference-media/prenatal-development/" + asset, request.scope)


class _ActivityPage(FileResponse):
    """Stream the existing static page, then load the shared controller."""
    _controls = b'\n<script src="/app/gamepad.js"></script>'

    async def __call__(self, scope, receive, send):
        # Preserve Starlette's normal byte ranges. A full GET and HEAD must
        # agree on the size, even for an activity with a large embedded atlas.
        if any(name.lower() == b"range" for name, _ in scope["headers"]):
            return await super().__call__(scope, receive, send)
        self.headers["content-length"] = str(self.stat_result.st_size + len(self._controls))

        async def stream(message):
            if (message["type"] == "http.response.body" and not message.get("more_body")
                    and scope["method"] != "HEAD"):
                message = {**message, "body": message.get("body", b"") + self._controls}
            await send(message)

        # A zero-copy path response has no final body chunk to append to.
        await super().__call__({**scope, "extensions": {}}, receive, stream)


class _CachedStatic(StaticFiles):
    """Fingerprinted assets may be cached hard; everything else revalidates."""

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        full_path = kwargs.get("full_path") or (args[0] if args else None)
        scope = kwargs.get("scope") or (args[2] if len(args) > 2 else None)
        if (full_path and os.fspath(full_path).endswith(".html")
                and self is app.state.source_static and resp.status_code == 200
                and os.path.dirname(os.fspath(full_path)) != os.path.realpath(WEB_DIR)):
            # Enrich only navigations. Fetches and downloads of a source document
            # must keep the original bytes for offline use and hash verification.
            dest = dict(scope.get("headers", ())).get(b"sec-fetch-dest") if scope else None
            if dest in (b"document", b"iframe"):
                resp = _ActivityPage(resp.path, stat_result=resp.stat_result, media_type="text/html")
            resp.headers.add_vary_header("Authorization, Cookie, Sec-Fetch-Dest")
        # Some slim serverless Python images do not ship an OS MIME database
        # entry for WebP, so Starlette falls back to text/plain.  The app also
        # sends nosniff; make the raster contract explicit and portable rather
        # than relying on the host's /etc/mime.types.
        if full_path is not None and os.fspath(full_path).lower().endswith(".webp"):
            resp.headers["Content-Type"] = "image/webp"
        if full_path is not None and os.fspath(full_path).lower().endswith(".bin.gz"):
            # Lossless anatomical meshes are compressed at build time. Fetch
            # transparently decodes them before constructing typed arrays.
            resp.headers["Content-Type"] = "application/octet-stream"
            resp.headers["Content-Encoding"] = "gzip"
        query = ""
        if isinstance(scope, dict):
            query = (scope.get("query_string") or b"").decode("latin-1")
        if "v=" in query:
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            resp.headers["Cache-Control"] = "no-cache"
        return resp


if os.path.isdir(WEB_DIR):
    app.state.source_static = _CachedStatic(directory=WEB_DIR, html=True)
    # Vercel serves these public source assets through its existing /source-media route.
    lesson_sources = os.path.join(WEB_DIR, "reference-media", "lesson-sources")
    if os.path.isdir(lesson_sources):
        app.mount("/source-media/reference-media/lesson-sources", _CachedStatic(directory=lesson_sources), name="lesson-sources")
    app.mount("/app", app.state.source_static, name="static")
