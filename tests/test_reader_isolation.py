"""Cross-reader isolation between family profiles.

These are the load-bearing tests for the boundary family profiles depend on:
one reader's profile, mastery, deck, journal and in-flight quiz papers are
genuinely invisible and unwritable from another reader's session.
Everything runs against a throwaway database; the reader's real record is
never touched. The profiles themselves (PINs, roles, the door) are tested in
test_family_profiles.py.
"""

import os
import sys
from urllib.parse import quote as urllib_quote

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def client(tmp_path):
    """A fresh app and database per test: reader isolation is exactly the
    property under test, so no state should carry between cases."""
    import primer.server as srv
    from primer.learner import LearnerStore
    from primer.wiki import WikiService
    db = str(tmp_path / "test.db")
    orig = (srv.learner, srv.wiki, srv.BACKUP_DIR)
    srv.learner = LearnerStore(db)
    srv.wiki = WikiService(db)
    srv.BACKUP_DIR = str(tmp_path / "backups")
    with TestClient(srv.app) as c:
        yield c
    srv.learner, srv.wiki, srv.BACKUP_DIR = orig


# The profile behind each test identity, named as the tests onboard it: a
# profile's name is the one the story uses, so onboarding keeps it.
PROFILE_NAMES = {"sub-a": "Ada", "sub-b": "Bea"}


def _sign_in_as(client, key, email="", name=None):
    """Mint a real session for a family profile directly against the store.
    The PIN door is exercised in test_family_profiles.py. Profiles are
    parents here so onboarding and settings are never refused. Returns the
    reader_id the session resolves to."""
    import primer.server as srv
    name = PROFILE_NAMES.get(key, key)
    existing = [p for p in srv.learner.profiles.list() if p["name"] == name]
    reader_id = existing[0]["id"] if existing else \
        srv.learner.profiles.create(name, "parent", "1234")["id"]
    token = srv.learner.create_session(reader_id)
    # Matches the domain TestClient's own Set-Cookie responses land under
    # (single-label "testserver" normalises to "testserver.local" in
    # http.cookiejar) — setting it unqualified instead lands on a second,
    # separate jar entry that a later real response cannot overwrite,
    # leaving a stale value behind it.
    client.cookies.set(srv.READER_COOKIE, token, domain="testserver.local")
    return reader_id


def _reader_cookie(client, srv):
    """The session cookie's current value, regardless of which domain httpx
    filed it under — see _sign_in_as for why more than one can exist."""
    for cookie in client.cookies.jar:
        if cookie.name == srv.READER_COOKIE:
            return cookie.value
    return None


def _onboard(client, name, domains=("math", "physics")):
    r = client.post("/api/profile", json={
        "name": name, "age": 9, "hours_per_week": 6,
        "breadth": "balanced", "domains": list(domains)})
    assert r.status_code == 200
    return r.json()


@pytest.fixture
def open_assessment_gate(monkeypatch):
    """Same fixture as test_api.py's: keeps sitting-mechanics tests
    independent of curriculum prerequisites, which are not what a token's
    reader-ownership check is about."""
    import primer.server as srv
    monkeypatch.setattr(srv, "_locked_lesson_response", lambda node, reader_id: None)


def _answer_key(token):
    """The graded key for a served paper, read from the book's own copy — see
    test_api.py's identical helper for why a test cannot get this over the
    wire."""
    import primer.server as srv
    served = srv._SERVED[token]["questions"]
    return {q.get("id"): q.get("answer", "") for q in served}


# ---------------- a session with no cookie is unaffected ----------------

def test_no_session_cookie_still_reaches_the_legacy_profile(client):
    """A local book nobody has made profiles for needs no sign-in: no cookie
    resolves to reader_id=1 exactly as every request did before profiles."""
    import primer.server as srv
    _onboard(client, "Legacy")
    assert client.get("/api/state").json()["profile"]["name"] == "Legacy"
    assert srv.learner.get_profile(reader_id=1)["name"] == "Legacy"


# ---------------- profile & state ----------------

def test_two_readers_get_two_separate_profiles(client):
    _sign_in_as(client, "sub-a", name="Reader A")
    a = _onboard(client, "Ada")
    client.cookies.clear()

    _sign_in_as(client, "sub-b", name="Reader B")
    b = _onboard(client, "Bea")
    assert a["name"] == "Ada" and b["name"] == "Bea"
    assert client.get("/api/state").json()["profile"]["name"] == "Bea"

    client.cookies.clear()
    _sign_in_as(client, "sub-a")
    assert client.get("/api/state").json()["profile"]["name"] == "Ada", \
        "signing back in as A must not have picked up B's edits"


def test_settings_saved_by_one_reader_do_not_touch_another(client):
    _sign_in_as(client, "sub-a")
    _onboard(client, "Ada")
    client.post("/api/profile/settings", json={"theme": "dark"})

    client.cookies.clear()
    _sign_in_as(client, "sub-b")
    _onboard(client, "Bea")
    saved = client.post("/api/profile/settings", json={"theme": "light"}).json()
    assert saved["settings"]["theme"] == "light"

    client.cookies.clear()
    _sign_in_as(client, "sub-a")
    assert client.get("/api/state").json()["profile"]["settings"]["theme"] == "dark"


# ---------------- mastery, decks and journal are invisible across readers --

def test_attempt_by_one_reader_does_not_appear_in_another_readers_curriculum(
        client, open_assessment_gate):
    import primer.server as srv
    node_id = "math.1.addition"
    assert srv.curr.node(node_id), "fixture assumes this node exists"

    _sign_in_as(client, "sub-a")
    _onboard(client, "Ada")
    paper = client.get("/api/quiz/" + node_id).json()
    keys = _answer_key(paper["token"])
    answers = [keys.get(q["id"], "") for q in paper["questions"]]
    sub = client.post("/api/quiz/submit", json={
        "node_id": node_id, "answers": answers, "token": paper["token"]})
    assert sub.status_code == 200

    a_node = client.get("/api/curriculum/node/" + node_id).json()
    assert a_node["mastery"] > 0, "setup: reader A must actually have progress here"

    client.cookies.clear()
    _sign_in_as(client, "sub-b")
    _onboard(client, "Bea")
    b_node = client.get("/api/curriculum/node/" + node_id).json()
    assert b_node["mastery"] == 0 and not b_node["proven"] and not b_node["mastered"], \
        "reader B must not see reader A's progress on a shared curriculum node"
    assert client.get("/api/today").json()["mastered"] == 0
    assert client.get("/api/roadmap").json()["nodes_mastered"] == 0
    assert client.get("/api/journal").json()["items"] == []


def test_a_review_card_cannot_be_seen_or_graded_by_a_different_reader(client):
    import primer.server as srv
    reader_a = _sign_in_as(client, "sub-a")
    _onboard(client, "Ada")
    added = client.post("/api/review/add", json={
        "front": "2+2", "back": "4", "node_id": "math.1.addition"}).json()["added"]
    assert added == 1
    # A fresh card is due after RELEARN_DELAY, not the instant it is written
    # (see add_cards) — /api/review/due is the wrong tool for "does the row
    # exist", so read the deck directly the way test_aaa_server.py does.
    with srv.learner._conn() as conn:
        card_id = conn.execute(
            "SELECT id FROM srs_cards WHERE reader_id=?", (reader_a,)).fetchone()[0]

    client.cookies.clear()
    _sign_in_as(client, "sub-b")
    _onboard(client, "Bea")
    assert client.get("/api/review/due").json()["cards"] == [], \
        "reader B must not see reader A's deck"
    graded = client.post("/api/review", json={"card_id": card_id, "quality": 5})
    # The lookup is scoped by (id, reader_id): a foreign id reads as "no such
    # card" — the row genuinely does not exist for this reader — not as a
    # successful grade of someone else's card.
    assert graded.status_code == 200
    assert graded.json() == {"error": "no such card"}

    # Reader B's refused grade must not have touched reader A's actual row —
    # in particular, must not have advanced it past its own due date.
    with srv.learner._conn() as conn:
        row = conn.execute(
            "SELECT reps, reviews FROM srs_cards WHERE id=? AND reader_id=?",
            (card_id, reader_a)).fetchone()
    assert row["reps"] == 0 and row["reviews"] == 0


# ---------------- a served paper belongs to the reader it was issued to ----

def test_a_quiz_papers_token_cannot_be_redeemed_by_a_different_reader(
        client, open_assessment_gate):
    node_id = "math.1.addition"

    _sign_in_as(client, "sub-a")
    _onboard(client, "Ada")
    paper = client.get("/api/quiz/" + node_id).json()
    token = paper["token"]

    client.cookies.clear()
    _sign_in_as(client, "sub-b")
    _onboard(client, "Bea")
    keys = _answer_key(token)
    answers = [keys.get(q["id"], "") for q in paper["questions"]]

    # /api/quiz/check: a foreign-owned token reads exactly like an unknown one.
    check = client.post("/api/quiz/check", json={
        "token": token, "id": paper["questions"][0]["id"], "answer": "x"})
    assert check.status_code == 409

    # /api/quiz/submit: refused, and nothing is recorded against reader B.
    sub = client.post("/api/quiz/submit", json={
        "node_id": node_id, "answers": answers, "token": token})
    assert sub.status_code == 409
    assert client.get("/api/curriculum/node/" + node_id).json()["mastery"] == 0

    # A refused foreign attempt must not have consumed the paper — it is
    # still reader A's to redeem.
    client.cookies.clear()
    _sign_in_as(client, "sub-a")
    keys_a = _answer_key(token)
    answers_a = [keys_a.get(q["id"], "") for q in paper["questions"]]
    sub_a = client.post("/api/quiz/submit", json={
        "node_id": node_id, "answers": answers_a, "token": token})
    assert sub_a.status_code == 200


def test_a_practice_papers_token_cannot_be_redeemed_by_a_different_reader(
        client, open_assessment_gate):
    node_id = "math.1.addition"

    _sign_in_as(client, "sub-a")
    _onboard(client, "Ada")
    paper = client.get("/api/practice/addition?node_id=" + node_id).json()

    client.cookies.clear()
    _sign_in_as(client, "sub-b")
    _onboard(client, "Bea")
    keys = _answer_key(paper["token"])
    answers = [keys.get(q["id"], "") for q in paper["questions"]]
    r = client.post("/api/attempt", json={
        "node_id": node_id, "answers": answers, "token": paper["token"]})
    assert r.status_code == 409
    assert client.get("/api/curriculum/node/" + node_id).json()["mastery"] == 0


def test_a_placement_papers_token_cannot_be_redeemed_by_a_different_reader(client):
    _sign_in_as(client, "sub-a")
    _onboard(client, "Ada")
    paper = client.get("/api/placement/next?domain=math").json()

    client.cookies.clear()
    _sign_in_as(client, "sub-b")
    _onboard(client, "Bea")
    r = client.post("/api/placement/submit", json={
        "domain": "math", "stage": paper["stage"],
        "answers": [""] * len(paper["questions"]), "token": paper["token"]})
    assert r.status_code == 409
