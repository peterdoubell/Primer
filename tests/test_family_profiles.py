"""Family profiles: a name, a role (parent or child) and a four-digit PIN.

The door, the PIN lockout, what a parent may do that a child may not, and the
one-time reset of databases from before profiles. Every case runs against a
throwaway database.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

import primer.server as srv
from primer import profiles
from primer.learner import LearnerStore
from primer.wiki import WikiService


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    db = str(tmp_path / "test.db")
    monkeypatch.setattr(srv, "learner", LearnerStore(db))
    monkeypatch.setattr(srv, "wiki", WikiService(db))
    monkeypatch.setattr(srv, "BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr(srv, "_maintenance_loop", lambda *_a: None)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv(srv.ACCESS_PASSWORD_ENV, raising=False)
    clients = []

    def make(**kw):
        c = TestClient(srv.app, **kw)
        c.__enter__()
        clients.append(c)
        return c
    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()


def _setup_parent(client, name="Mum", pin="1357"):
    r = client.post("/api/profiles/setup", json={"name": name, "pin": pin})
    assert r.status_code == 200, r.text
    return r.json()["profile"]


def _sign_in(client, reader_id, pin):
    return client.post("/api/profiles/sign-in", json={"id": reader_id, "pin": pin})


def _onboard(client, name="Reader", age=9):
    return client.post("/api/profile", json={
        "name": name, "age": age, "hours_per_week": 4,
        "breadth": "balanced", "domains": ["math"]})


# ---------------- the door ----------------

def test_a_new_book_asks_for_its_first_parent(client):
    door = client.get("/api/profiles/door").json()
    assert door == {"profiles": [], "setup_needed": True,
                    "setup_code_required": False, "setup_available": True}
    parent = _setup_parent(client)
    assert parent["role"] == "parent"
    # Setting up signs the parent in.
    assert client.get("/api/account").json()["name"] == "Mum"
    # And only once.
    again = client.post("/api/profiles/setup", json={"name": "Other", "pin": "1111"})
    assert again.status_code == 409


def test_a_hosted_book_needs_the_setup_code_for_its_first_parent(make_client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv(srv.ACCESS_PASSWORD_ENV, "setup-secret")
    client = make_client(base_url="https://testserver")
    door = client.get("/api/profiles/door").json()
    assert door["setup_code_required"] is True
    wrong = client.post("/api/profiles/setup",
                        json={"name": "Stranger", "pin": "0000", "setup_code": "guess"})
    assert wrong.status_code == 401
    assert client.get("/api/profiles/door").json()["setup_needed"] is True
    right = client.post("/api/profiles/setup",
                        json={"name": "Mum", "pin": "1357", "setup_code": "setup-secret"})
    assert right.status_code == 200
    assert client.get("/api/state").status_code == 200


def test_a_hosted_book_without_a_setup_code_cannot_be_set_up(make_client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    client = make_client()
    assert client.get("/api/profiles/door").json()["setup_available"] is False
    r = client.post("/api/profiles/setup", json={"name": "Mum", "pin": "1357"})
    assert r.status_code == 503


def test_the_door_lists_names_and_roles_only(client):
    parent = _setup_parent(client)
    client.post("/api/family", json={"name": "Sam", "role": "child", "pin": "2468"})
    client.cookies.clear()
    door = client.get("/api/profiles/door").json()
    assert door["setup_needed"] is False
    assert [set(p) for p in door["profiles"]] == [{"id", "name", "role"}] * 2
    assert {p["name"]: p["role"] for p in door["profiles"]} == {"Mum": "parent", "Sam": "child"}
    assert door["profiles"][0]["id"] == parent["id"], "parents are listed first"


def test_once_a_profile_exists_a_local_book_needs_a_pin(client):
    _onboard(client, "Before")
    assert client.get("/api/state").status_code == 200, "no profiles yet: open"
    parent = _setup_parent(client)
    client.cookies.clear()
    assert client.get("/api/state").status_code == 401
    page = client.get("/", headers={"accept": "text/html"}, follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"].startswith("/sign-in")
    assert _sign_in(client, parent["id"], "1357").status_code == 200
    assert client.get("/api/state").status_code == 200


def test_the_picker_and_its_files_are_public_and_carry_no_names(client):
    _setup_parent(client, name="Mum")
    client.cookies.clear()
    page = client.get("/sign-in")
    assert page.status_code == 200
    assert "Who is reading?" in page.text and "Mum" not in page.text
    assert client.get("/app/profiles.js").status_code == 200
    assert client.get("/app/profiles.css").status_code == 200
    assert client.get("/app/family.js").status_code == 401, "the family page is behind the door"


# ---------------- PINs ----------------

def test_a_wrong_pin_is_refused_and_a_right_one_opens(client):
    parent = _setup_parent(client)
    client.cookies.clear()
    wrong = _sign_in(client, parent["id"], "0000")
    assert wrong.status_code == 401
    assert srv.READER_COOKIE not in wrong.cookies
    assert _sign_in(client, parent["id"], "1357").status_code == 200
    assert client.get("/api/account").json()["reader_id"] == parent["id"]


@pytest.mark.parametrize("pin", ["123", "12345", "abcd", "12 4", ""])
def test_a_pin_is_exactly_four_digits(client, pin):
    r = client.post("/api/profiles/setup", json={"name": "Mum", "pin": pin})
    assert r.status_code == 400
    assert "four digits" in r.json()["error"]


def test_five_wrong_pins_lock_the_profile_and_a_parent_unlocks_it(client, monkeypatch):
    _setup_parent(client)
    kid = client.post("/api/family", json={"name": "Sam", "role": "child", "pin": "2468"}).json()["profile"]
    parent_cookie = client.cookies.get(srv.READER_COOKIE)
    client.cookies.clear()
    for _ in range(4):
        assert _sign_in(client, kid["id"], "0000").status_code == 401
    locked = _sign_in(client, kid["id"], "0000")
    assert locked.status_code == 429 and "locked" in locked.json()["error"]
    # Even the right PIN waits out the lock.
    assert _sign_in(client, kid["id"], "2468").status_code == 429
    # Each further miss doubles it.
    now = profiles.time.time()
    with monkeypatch.context() as m:
        m.setattr(profiles.time, "time", lambda: now + 6 * 60)
        assert _sign_in(client, kid["id"], "0000").status_code == 429
        row = srv.learner.profiles.get(kid["id"])
    assert row["locked_until"] - (now + 6 * 60) == pytest.approx(10 * 60, abs=2)
    # A parent resets the PIN, which clears the lock.
    client.cookies.set(srv.READER_COOKIE, parent_cookie, domain="testserver.local")
    assert client.post("/api/family/%d" % kid["id"], json={"pin": "9753"}).status_code == 200
    client.cookies.clear()
    assert _sign_in(client, kid["id"], "9753").status_code == 200


def test_pins_are_stored_hashed(client):
    _setup_parent(client, pin="1357")
    with srv.learner._conn() as c:
        rows = c.execute("SELECT pin_hash, pin_salt FROM accounts").fetchall()
    assert rows and all("1357" not in r[0] and len(r[0]) == 64 for r in rows)


# ---------------- parents and children ----------------

def _family(client):
    parent = _setup_parent(client)
    parent_cookie = client.cookies.get(srv.READER_COOKIE)
    kid = client.post("/api/family", json={"name": "Sam", "role": "child", "pin": "2468"}).json()["profile"]
    return parent, parent_cookie, kid


def _as(client, cookie):
    client.cookies.clear()
    client.cookies.set(srv.READER_COOKIE, cookie, domain="testserver.local")


def test_a_child_cannot_reach_the_family_routes(client):
    parent, parent_cookie, kid = _family(client)
    client.cookies.clear()
    assert _sign_in(client, kid["id"], "2468").status_code == 200
    assert client.get("/api/account").json()["is_parent"] is False
    assert client.get("/api/family").status_code == 403
    assert client.post("/api/family", json={"name": "X", "role": "parent", "pin": "1111"}).status_code == 403
    assert client.post("/api/family/%d" % parent["id"], json={"pin": "0000"}).status_code == 403
    assert client.delete("/api/family/%d" % parent["id"]).status_code == 403
    assert client.get("/api/family/%d/progress" % kid["id"]).status_code == 403
    page = client.get("/family", follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"] == "/"


def test_a_child_sets_up_once_and_keeps_only_comfort_settings(client):
    parent, parent_cookie, kid = _family(client)
    client.cookies.clear()
    _sign_in(client, kid["id"], "2468")
    first = _onboard(client, name="Typed differently", age=8)
    assert first.status_code == 200
    assert first.json()["name"] == "Sam", "the profile's own name is the one the book uses"
    assert _onboard(client, age=30).status_code == 403
    assert client.post("/api/profile/settings", json={"theme": "dark"}).status_code == 200
    for blocked in ({"speak": True}, {"tutor_remote_ok": True}, {"pronouns": "he"},
                    {"domain_stage": {"math": 3}}):
        r = client.post("/api/profile/settings", json=blocked)
        assert r.status_code == 403, blocked


def test_a_parent_changes_a_childs_settings_and_sees_progress(client):
    parent, parent_cookie, kid = _family(client)
    client.cookies.clear()
    _sign_in(client, kid["id"], "2468")
    _onboard(client, age=8)
    _as(client, parent_cookie)
    r = client.post("/api/family/%d/settings" % kid["id"],
                    json={"speak": True, "tutor_remote_ok": False, "hours_per_week": 2.5})
    assert r.status_code == 200
    progress = r.json()["progress"]
    assert progress["settings"]["speak"] is True
    assert progress["settings"]["tutor_remote_ok"] is False
    assert progress["hours_per_week"] == 2.5
    assert srv.learner.get_profile(reader_id=kid["id"])["settings"]["speak"] is True
    view = client.get("/api/family/%d/progress" % kid["id"]).json()
    assert view["name"] == "Sam" and view["progress"]["onboarded"] is True
    assert {"xp", "streak_days", "mastered", "recent", "last_active"} <= set(view["progress"])
    family = client.get("/api/family").json()
    assert family["me"] == parent["id"]
    assert [p["name"] for p in family["profiles"]] == ["Mum", "Sam"]


def test_a_parent_adds_another_parent_who_can_manage_too(client):
    parent, parent_cookie, kid = _family(client)
    dad = client.post("/api/family", json={"name": "Dad", "role": "parent", "pin": "1111"}).json()["profile"]
    client.cookies.clear()
    _sign_in(client, dad["id"], "1111")
    assert client.get("/api/family").status_code == 200
    assert client.delete("/api/family/%d" % kid["id"]).status_code == 200
    # The first parent is the book's owner, whom nobody removes.
    assert client.delete("/api/family/%d" % parent["id"]).status_code == 409


def test_names_are_unique_and_renames_reach_the_profile(client):
    parent, parent_cookie, kid = _family(client)
    clash = client.post("/api/family", json={"name": "sam", "role": "child", "pin": "1111"})
    assert clash.status_code == 409
    client.cookies.clear()
    _sign_in(client, kid["id"], "2468")
    _onboard(client)
    _as(client, parent_cookie)
    assert client.post("/api/family/%d" % kid["id"], json={"name": "Samuel"}).status_code == 200
    assert srv.learner.get_profile(reader_id=kid["id"])["name"] == "Samuel"
    assert client.post("/api/family/%d" % kid["id"], json={"name": "Mum"}).status_code == 409


def test_removing_a_profile_deletes_its_history_and_ends_its_sessions(client):
    parent, parent_cookie, kid = _family(client)
    client.cookies.clear()
    _sign_in(client, kid["id"], "2468")
    kid_cookie = client.cookies.get(srv.READER_COOKIE)
    _onboard(client)
    _as(client, parent_cookie)
    assert client.delete("/api/family/%d" % kid["id"]).status_code == 200
    assert srv.learner.get_profile(reader_id=kid["id"]) is None
    assert srv.learner.reader_for_session(kid_cookie) is None
    assert [p["name"] for p in client.get("/api/profiles/door").json()["profiles"]] == ["Mum"]


def test_the_last_parent_and_your_own_profile_cannot_be_removed(client):
    parent, parent_cookie, kid = _family(client)
    assert client.delete("/api/family/%d" % parent["id"]).status_code == 409
    with pytest.raises(profiles.ProfileError):
        srv.learner.profiles.delete(parent["id"])


def test_switching_profile_ends_the_session(client):
    parent = _setup_parent(client)
    token = client.cookies.get(srv.READER_COOKIE)
    assert client.post("/api/profiles/sign-out").status_code == 200
    assert srv.learner.reader_for_session(token) is None
    assert client.get("/api/state").status_code == 401


# ---------------- the reset ----------------

def _legacy_db(path):
    """A database as the code before profiles left it."""
    c = sqlite3.connect(path)
    c.executescript("""
        CREATE TABLE profile (reader_id INTEGER PRIMARY KEY, name TEXT, age REAL,
            hours_per_week REAL, breadth TEXT, stage INTEGER, domains TEXT,
            settings TEXT, created_at REAL);
        CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL,
            kind TEXT, payload TEXT, reader_id INTEGER DEFAULT 1, xp INTEGER DEFAULT 0);
        CREATE TABLE readers (id INTEGER PRIMARY KEY AUTOINCREMENT,
            google_sub TEXT UNIQUE, email TEXT, name TEXT, created_at REAL);
        CREATE TABLE sessions (token TEXT PRIMARY KEY, reader_id INTEGER,
            created_at REAL, expires_at REAL);
        CREATE TABLE article_cache (title TEXT PRIMARY KEY, html TEXT);
        INSERT INTO profile VALUES (1, 'Old', 30, 5, 'balanced', 2, '[]', '{}', 0);
        INSERT INTO profile VALUES (2, 'Google', 9, 5, 'balanced', 0, '[]', '{}', 0);
        INSERT INTO events(at, kind, payload, reader_id) VALUES (1, 'read', '{}', 1);
        INSERT INTO readers(google_sub, email, name) VALUES ('123', 'a@b.c', 'A');
        INSERT INTO sessions VALUES ('tok', 2, 0, 9e12);
        INSERT INTO article_cache VALUES ('Cat', '<p>cat</p>');
    """)
    c.commit()
    c.close()


def test_the_hosted_database_from_before_profiles_is_reset_once(tmp_path, monkeypatch):
    # The hosted copy is the Turso database; locally that is a stand-in file.
    monkeypatch.setattr(profiles.store, "using_turso", lambda: True)
    db = str(tmp_path / "legacy.db")
    _legacy_db(db)
    store = LearnerStore(db)
    with store._conn() as c:
        for table in ("profile", "events", "sessions"):
            assert c.execute("SELECT COUNT(*) FROM " + table).fetchone()[0] == 0, table
        assert c.execute("SELECT COUNT(*) FROM readers WHERE google_sub IS NOT NULL"
                         ).fetchone()[0] == 0, "no Google identity survives"
        assert c.execute("SELECT COUNT(*) FROM article_cache").fetchone()[0] == 1, \
            "the library cache is not anybody's record"
    assert store.profiles.count() == 0
    # The first parent made afterwards is never wiped by a later open.
    store.profiles.create("Mum", "parent", "1357")
    store.save_profile("Mum", 40, 3, "balanced", 0, ["math"], {}, reader_id=1)
    again = LearnerStore(db)
    assert again.profiles.count() == 1
    assert again.get_profile(reader_id=1)["name"] == "Mum"


def test_a_local_database_from_before_profiles_keeps_its_history(tmp_path):
    db = str(tmp_path / "legacy.db")
    _legacy_db(db)
    store = LearnerStore(db)
    assert store.get_profile(reader_id=1)["name"] == "Old"
    assert store.profiles.count() == 0
    # The first profile made is reader 1, and reads the history already there.
    assert store.profiles.create("Mum", "parent", "1357")["id"] == 1


def test_a_database_this_code_made_is_never_reset(tmp_path, monkeypatch):
    monkeypatch.setattr(profiles.store, "using_turso", lambda: True)
    db = str(tmp_path / "new.db")
    store = LearnerStore(db)
    store.save_profile("Local", 10, 3, "balanced", 0, ["math"], {}, reader_id=1)
    assert LearnerStore(db).get_profile(reader_id=1)["name"] == "Local"
